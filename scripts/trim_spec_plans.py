#!/usr/bin/env python3
"""Trim built spec-plans down to their durable acceptance record.

Demotes a *built* spec-plan (status line says ``built``) to what the workflow
still reads after the build is done:

- the ``# Spec Plan -- <title>`` line and the ``**Status:**`` block  (verbatim)
- the ``**Unit:** / **Inherits:**`` header lines                     (verbatim)
- ``## Start here``   -> task table verbatim; prose compressed by the LLM
- ``## Review Notes`` -> verbatim (unique regressions, read at review time)
- ``## Success Criteria`` -> verbatim (the acceptance record)
- ``## Verified Decisions`` -> only rows the LLM confirms are NOT already
  carried by a linked ADR; spec-only rows survive, ADR-carried rows are
  dropped. Unique content found anywhere else is flagged for human review,
  never silently deleted.

The LLM (gpt-oss-120b on Fireworks) never writes the Status line, never
renames files, and never edits ADRs -- the script does all extraction and
assembly deterministically.

Usage:
  # pilot: preview 3 specs, nothing written into the repo
  FIREWORKS_API_KEY=... python scripts/trim_spec_plans.py --all-built --limit 3

  # single spec, write preview to /tmp/spec-trim-preview/
  python scripts/trim_spec_plans.py --spec docs/constitution/specs/phase-b/20-webhook-request-path-deblocking/spec-plan.md

  # in-place (run scripts/spec_status_rollup.py --check afterwards)
  python scripts/trim_spec_plans.py --spec <path> --apply

Requires FIREWORKS_API_KEY in the environment (export it locally before running).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPECS_ROOT = REPO / "docs" / "constitution" / "specs"
DEFAULT_MODEL = "accounts/fireworks/models/gpt-oss-120b"
FIREWORKS_URL = "https://api.fireworks.ai/inference/v1/chat/completions"
# The deploy flow (deploy-dashboard.yml) copies the Fireworks key into Azure Key
# Vault at deploy time; the value is readable there with `az login` — unlike the
# GitHub Actions secret, which is write-only by platform design.
KV_VAULT = os.environ.get("FIREWORKS_KV_VAULT", "vyomgriddashboardkv")
KV_SECRET = os.environ.get("FIREWORKS_KV_SECRET", "fireworks-api-key")
# Phases 0/1/B/C specs are review baselines, not build instructions (CLAUDE.md §8).
BASELINE_PHASES = {"phase-0", "phase-1", "phase-b", "phase-c"}

STATUS_BLOCK_RE = re.compile(r"^\*\*Status:\*\*", re.MULTILINE)
TITLE_RE = re.compile(r"^# Spec Plan\b", re.MULTILINE)
TRIM_MARKER = "> Demoted to an acceptance record"


# ---------------------------------------------------------------- extraction

def read_status_block(text: str) -> str:
    """Mirror scripts/spec_status_rollup.py: the Status line plus its wrapped
    continuation lines (until a blank line, heading, bold text, or quote)."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("**Status:**")), None)
    if start is None:
        raise ValueError("no **Status:** line found")
    out = [lines[start]]
    for ln in lines[start + 1:]:
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("**") or s.startswith(">"):
            break
        out.append(ln)
    return "\n".join(out)


def split_sections(text: str) -> dict[str, str]:
    """Map '## Heading' -> body, preserving order. Preamble lives under ''."""
    sections: dict[str, str] = {"": ""}
    current = ""
    for line in text.splitlines():
        m = re.match(r"^## (.+?)\s*$", line)
        if m:
            current = m.group(1).strip()
            sections[current] = ""
        else:
            sections[current] += line + "\n"
    return {k: v.rstrip("\n") for k, v in sections.items()}


def linked_adrs_from(spec_path: Path, text: str) -> list[Path]:
    adrs: dict[Path, None] = {}
    spec_dir = spec_path.parent
    for m in re.finditer(r"\]\(([^)#]+)\)", text):
        target = m.group(1).strip()
        if target.startswith(("http", "#", "mailto:")) or "decisions/" not in target:
            continue
        p = (spec_dir / target).resolve()
        if p.exists() and p.suffix == ".md":
            adrs.setdefault(p, None)
    return list(adrs)


def table_lines(body: str) -> list[str]:
    return [ln for ln in body.splitlines() if ln.strip().startswith("|")]


# ------------------------------------------------------------------- the LLM

def resolve_key_from_keyvault() -> str | None:
    """Read the Fireworks key from Azure Key Vault via the local az CLI.
    Returns None if az is missing, not logged in, or the secret is denied."""
    try:
        out = subprocess.run(
            ["az", "keyvault", "secret", "show",
             "--vault-name", KV_VAULT, "--name", KV_SECRET,
             "--query", "value", "-o", "tsv"],
            capture_output=True, text=True, timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    key = out.stdout.strip()
    return key or None




SYSTEM_PROMPT = """You shrink built spec-plan documents for a software process.
A spec is BUILT: the code exists, the tests pass, decisions are recorded in ADRs.
The final document is a thin acceptance record. You will receive the original
spec-plan and the full text of every ADR it links.

Rules:
1. DECISIONS: for each row of the "Verified Decisions" table, decide whether the
   linked ADR carries that decision. If yes -> it is droppable (the ADR is the
   record). If the row says it is recorded in "this spec" or you cannot find it
   in any ADR -> it must be KEPT (put the full original row text in keep_rows).
2. START-HERE PROSE: compress to at most 6 lines total. Keep what the feature
   does and why it exists. Drop session logistics, test-baseline narration,
   K7/K8 grant notes, and anything addressed to the implementer ("record the
   baseline", "asked and granted this session").
3. FLAGS: if any dropped content looks like information that exists NOWHERE
   else (a unique warning, a constraint, an unpromoted decision), put it in
   flags with a suggested home. When in doubt, KEEP via keep_rows — losing
   unique content is the only unacceptable failure.
4. Never invent content. Never rephrase decision rows.

Respond with ONLY a JSON object:
{
  "start_here_summary": "<=6 lines of markdown prose",
  "keep_rows": ["full markdown table rows (starting with |) of decisions to KEEP"],
  "drop_rows": [{"id": "D1", "carried_by": "ADR 0059"}],
  "flags": [{"text": "quoted dropped content", "reason": "why it looks unique",
             "suggest": "ADR | tests | map | keep-in-spec"}]
}"""


def call_fireworks(api_key: str, model: str, user_prompt: str, max_retries: int = 6) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 8192,
        # Mechanical spec-plan trimming with strict JSON output — pinned "low" (the
        # near-zero-reasoning tier) so the model never silently rides gpt-oss's
        # medium default. Explicit: an unpinned value is whatever the model does
        # when the field is absent (the ADR 0156 lesson).
        "reasoning_effort": "low",
    }).encode()

    def once() -> dict:
        req = urllib.request.Request(
            FIREWORKS_URL, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {api_key}"},
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            payload = json.load(resp)
        content = payload["choices"][0]["message"]["content"]
        # gpt-oss may wrap JSON in reasoning or code fences; grab the object
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if not m:
            raise ValueError(f"no JSON object in model output: {content[:200]!r}")
        return json.loads(m.group(0))

    last_err: Exception | None = None
    for attempt in range(max_retries):
        try:
            return once()
        except urllib.error.HTTPError as err:
            last_err = err
            if err.code in (400, 401, 403, 404):
                # never recoverable — retrying only wastes the quota you have left
                raise RuntimeError(f"non-retryable HTTP {err.code}: "
                                   f"{err.read()[:200]!r}") from err
            # 429 rate limit / 5xx: honor Retry-After, else exponential backoff
            retry_after = err.headers.get("Retry-After") if err.headers else None
            wait = float(retry_after) if retry_after else min(90.0, 2.0 ** attempt * 5.0)
            if attempt == max_retries - 1:
                break
            print(f"    HTTP {err.code} — backing off {wait:.0f}s "
                  f"(attempt {attempt + 1}/{max_retries})")
            time.sleep(wait)
        except Exception as err:  # noqa: BLE001 - timeouts, JSON, network hiccups
            last_err = err
            if attempt == max_retries - 1:
                break
            wait = min(90.0, 2.0 ** attempt * 5.0)
            print(f"    {type(err).__name__} — retrying in {wait:.0f}s "
                  f"(attempt {attempt + 1}/{max_retries})")
            time.sleep(wait)
    raise RuntimeError(f"Fireworks call failed after {max_retries} attempts: {last_err}")


# ----------------------------------------------------------------- assembly

def build_trimmed(spec_path: Path, original: str, llm: dict) -> str:
    sections = split_sections(original)
    status_block = read_status_block(original)
    title = next((ln for ln in original.splitlines() if TITLE_RE.match(ln)), "")
    header = "\n".join(
        ln for ln in original.splitlines()
        if ln.startswith(("**Unit:**", "**Inherits:**"))
    )

    start_here = sections.get("Start here", "")
    task_table = "\n".join(table_lines(start_here))

    parts = [title, "", header, "", status_block, "", "---", ""]
    parts += ["## Start here", "", llm["start_here_summary"].strip(), ""]
    if task_table:
        parts += [task_table, ""]
    parts += ["---", "", "## Review Notes", "", sections.get("Review Notes", "").strip(), ""]

    keep_rows = llm.get("keep_rows", [])
    if keep_rows:
        parts += ["## Verified Decisions", "",
                  "| # | Decision | Where recorded |",
                  "|---|---|---|"]
        parts += [r if r.startswith("|") else f"| — | {r} | |" for r in keep_rows]
        parts += [""]

    parts += ["## Success Criteria", "", sections.get("Success Criteria", "").strip(), ""]

    # Governing ADRs: re-emit every decisions/ link the original carried, even
    # when it lived in a dropped header line or prose section (deterministic).
    adrs = linked_adrs_from(spec_path, original)
    if adrs:
        parts += ["## Governing ADRs", ""]
        parts += [f"- [{p.stem}]({os.path.relpath(p, spec_path.parent)})"
                  for p in adrs]
        parts += [""]

    parts += ["---", "",
              f"{TRIM_MARKER} {time.strftime('%Y-%m-%d')} by `scripts/trim_spec_plans.py`;"
              " build narration lives in the implementation"
              " log, decisions in the linked ADRs, full original in git history.", ""]
    return "\n".join(parts)


def collect_flags(spec_path: Path, llm: dict) -> list[dict]:
    return [{"spec": str(spec_path.relative_to(REPO)), **f} for f in llm.get("flags", [])]


# -------------------------------------------------------------------- driving

def is_built(status_block: str) -> bool:
    return bool(re.match(r"^\*\*Status:\*\*\s*`built`", status_block))


def find_built_specs() -> list[Path]:
    out = []
    for plan in sorted(SPECS_ROOT.rglob("spec-plan.md")):
        phase = plan.relative_to(SPECS_ROOT).parts[0]
        if phase in BASELINE_PHASES:
            continue
        try:
            if is_built(read_status_block(plan.read_text())):
                out.append(plan)
        except ValueError:
            continue
    return out


def criteria_stats(text: str) -> tuple[int, int]:
    """(checked, unchecked) Success-Criteria checkboxes — deterministic signal
    for whether every executed task's criteria closed."""
    boxes = re.findall(r"^- \[(x| |)\]", text, re.MULTILINE)
    checked = sum(1 for b in boxes if b.lower() == "x")
    return checked, len(boxes) - checked


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    scope = ap.add_mutually_exclusive_group(required=True)
    scope.add_argument("--spec", action="append", help="spec-plan.md path (repeatable)")
    scope.add_argument("--all-built", action="store_true",
                       help="every built spec, excluding review baselines")
    ap.add_argument("--apply", action="store_true",
                    help="write in place (default: preview under /tmp/spec-trim-preview/)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--limit", type=int, default=0, help="stop after N specs (pilot)")
    ap.add_argument("--include-baselines", action="store_true",
                    help="also trim phase-0/1/b/c review baselines (not advised)")
    ap.add_argument("--list", action="store_true",
                    help="print deterministic candidates and exit (no API calls)")
    args = ap.parse_args()

    specs = ([Path(p) for p in args.spec] if args.spec else find_built_specs())
    if not args.include_baselines and not args.spec:
        specs = [s for s in specs if s.relative_to(SPECS_ROOT).parts[0] not in BASELINE_PHASES]
    if args.limit:
        specs = specs[: args.limit]
    if not specs:
        print("nothing to do")
        return 0

    if args.list:
        print(f"{len(specs)} trimmable built specs (baselines excluded, "
              "already-trimmed skipped on run):\n")
        for s in specs:
            text = s.read_text()
            chk, unchk = criteria_stats(text)
            done = "all criteria closed" if unchk == 0 else f"{unchk} criterion/ta OPEN"
            print(f"  {s.relative_to(REPO)}  [{done}]")
        return 0

    api_key = os.environ.get("FIREWORKS_API_KEY")
    if not api_key:
        api_key = resolve_key_from_keyvault()
    if not api_key:
        print("FIREWORKS_API_KEY not found.\n"
              "  1. export FIREWORKS_API_KEY=...   (from the Fireworks dashboard), or\n"
              "  2. az login + read it from Azure Key Vault (what the deploy flow uses):\n"
              f"     az keyvault secret show --vault-name {KV_VAULT} --name {KV_SECRET} --query value -o tsv")
        return 2

    out_root = Path("/tmp/spec-trim-preview")

    flags: list[dict] = []
    failures: list[str] = []
    for i, spec in enumerate(specs, 1):
        rel = spec.relative_to(REPO)
        print(f"[{i}/{len(specs)}] {rel}")
        original = spec.read_text()
        if TRIM_MARKER in original:
            print("    already trimmed — skipped (resume-safe)")
            continue
        try:
            adrs = linked_adrs_from(spec, original)
            adr_text = "\n\n".join(
                f"=== {p.name} ===\n{p.read_text()}" for p in adrs) or "(no linked ADRs)"
            user_prompt = (
                f"### Original spec-plan ({rel})\n\n{original}\n\n"
                f"### Linked ADRs ({len(adrs)})\n\n{adr_text}"
            )
            llm = call_fireworks(api_key, args.model, user_prompt)
            trimmed = build_trimmed(spec, original, llm)

            # hard gate: Status block and title must survive byte-identically
            assert read_status_block(trimmed) == read_status_block(original), "Status drift"
            assert TITLE_RE.match(trimmed.splitlines()[0]), "title drift"

            dest = spec if args.apply else out_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(trimmed)
            old_n, new_n = len(original.splitlines()), len(trimmed.splitlines())
            print(f"    {old_n} -> {new_n} lines; ADRs read: {len(adrs)}; "
                  f"kept {len(llm.get('keep_rows', []))} decision rows; "
                  f"{len(llm.get('flags', []))} flags")
            flags += collect_flags(spec, llm)
        except Exception as err:  # noqa: BLE001
            failures.append(f"{rel}: {err}")
            print(f"    FAILED: {err}")

        time.sleep(1)  # be polite to the API

    report = REPO / (".spec-trim-report.json" if args.apply else "/tmp/spec-trim-report.json")
    report.write_text(json.dumps(flags, indent=2))
    print(f"\nflags for human review -> {report} ({len(flags)})")
    if failures:
        print(f"{len(failures)} FAILED specs:")
        for f in failures:
            print(f"  {f}")
    if not args.apply:
        print(f"preview only — diff with: diff <spec> {out_root}/<same-path>")
    else:
        print("now verify: uv run python scripts/spec_status_rollup.py --check")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
