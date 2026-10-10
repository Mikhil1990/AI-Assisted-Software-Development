"""The Design run's evidence page (ADR 0252 §1, spec phase-b/92 VD2–VD5).

After a Design reply parses, one separate step lists the product-brain and repo-docs statements
the spec plan and task file rely on, contradict or change. Each is quoted word for word and
marked "not checked against code" — the local Mode A (spec 93) tests them against the code.

Every source is read: sources are packed into calls of at most `READING_PASS_CHUNK_CHARS`, an item
is never cut, and one item that alone exceeds a call is split at line boundaries (ADR 0244 §7).
"""
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional

from agent_core.agents.feature_planning import READING_PASS_CHUNK_CHARS
from agent_core.close_proposals import _norm
from agent_core.models.client import read_timeout

_PROMPT_ROOT = Path(__file__).parent / "prompts" / "evidence_page"
CHECK_MARK = "not checked against code"

# ADR 0259 §3: the Design job is killed at DESIGN_TIMEOUT_SECONDS (the hosted job queue imports it
# from here) and a killed run submits nothing, so evidence calls stop RESERVE seconds before it.
# Each call waits at most CALL_CAP; a batch needs MIN_START seconds left, a retry MIN_RETRY.
DESIGN_TIMEOUT_SECONDS = 3600
EVIDENCE_RESERVE_SECONDS = 300
EVIDENCE_CALL_CAP_SECONDS = 1200
EVIDENCE_MIN_START_SECONDS = 120
EVIDENCE_MIN_RETRY_SECONDS = 300
NOT_READ = "not read — the run's 60-minute limit was near"


class Source(NamedTuple):
    source: str  # "brain" | "repo_docs"
    ref: str  # section number | page_key
    text: str


def build_sources(bundle: dict) -> List[Source]:
    """VD2 order: brain sections 01–12 with text, by number; then repo-docs pages, by page_key."""
    sections = ((bundle or {}).get("product") or {}).get("sections") or []
    out = [
        Source("brain", str(s["arc42_section"]), s["text"])
        for s in sorted(sections, key=lambda s: str(s["arc42_section"])) if (s.get("text") or "").strip()
    ]
    pages = sorted((bundle or {}).get("repo_docs") or [], key=lambda p: p["page_key"])
    out += [Source("repo_docs", p["page_key"], p["body_md"]) for p in pages if (p.get("body_md") or "").strip()]
    return out


def _heading(src: Source) -> str:
    return f"[brain §{src.ref}]" if src.source == "brain" else f"[repo_docs {src.ref}]"


def _split(text: str, size: int) -> List[str]:
    """Consecutive parts of at most `size` characters, cut at line boundaries (a single line longer
    than `size` is the only thing cut inside)."""
    parts: List[str] = []
    cur = ""
    for line in text.splitlines(keepends=True):
        while len(line) > size:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:size])
            line = line[size:]
        if len(cur) + len(line) > size:
            parts.append(cur)
            cur = ""
        cur += line
    if cur:
        parts.append(cur)
    return parts


def pack(sources: List[Source], size: int = READING_PASS_CHUNK_CHARS) -> List[List[str]]:
    """Calls of at most `size` source characters. Each entry is one headed item (or one part of an
    oversize item); `[brain §03] (part 2 of 3)` marks a split."""
    items: List[str] = []
    for src in sources:
        head = _heading(src)
        if len(src.text) + len(head) + 1 <= size:
            items.append(f"{head}\n{src.text}")
            continue
        parts = _split(src.text, size - len(head) - 30)
        items += [f"{head} (part {i} of {len(parts)})\n{p}" for i, p in enumerate(parts, 1)]
    calls: List[List[str]] = []
    used = 0
    for item in items:
        if not calls or used + len(item) > size:
            calls.append([])
            used = 0
        calls[-1].append(item)
        used += len(item)
    return calls


def _parse_items(raw: str) -> List[dict]:
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw or "")
    if not text.strip():
        raise ValueError("the reply was empty")
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("the reply was not a JSON list")
    return [d for d in data if isinstance(d, dict)]


def _batch_sources(batch: List[str]) -> List[str]:
    """What one batch held, as `brain 04` / `repo_docs <page_key>`, each once, in order."""
    out: List[str] = []
    for item in batch:
        m = re.match(r"\[(?:brain §(?P<b>[^\]]+)|repo_docs (?P<r>[^\]]+))\]", item)
        name = (f"brain {m['b']}" if m["b"] is not None else f"repo_docs {m['r']}") if m else item.split("\n", 1)[0]
        if name not in out:
            out.append(name)
    return out


def draft_evidence_page(
    client: Any, spec_markdown: str, task_file: str, bundle: dict,
    run_started: Optional[float] = None, clock: Callable[[], float] = time.monotonic,
) -> Dict[str, Any]:
    """VD4's `{"status", "items", "calls"[, "error", "failed_batches"]}`. Never raises (VD5). ADR 0259:
    a failed batch is retried once and never discards the others; `run_started` (`time.monotonic()`
    at the run's start) bounds every call so the Design job is never killed by this step."""
    calls = 0
    try:
        deadline = (clock() if run_started is None else run_started) + DESIGN_TIMEOUT_SECONDS - EVIDENCE_RESERVE_SECONDS
        sources = build_sources(bundle)
        texts = {(s.source, s.ref): _norm(s.text) for s in sources}
        system = (_PROMPT_ROOT / "system.md").read_text(encoding="utf-8")
        template = (_PROMPT_ROOT / "user.md").read_text(encoding="utf-8")
        batches = pack(sources)
        kept: List[dict] = []
        failed: List[dict] = []
        read = 0
        # one item per normalised quote (VD3 note 2026-10-04): the same statement on another
        # page is listed under the first item's `also_in`, not as a new item
        by_quote: Dict[str, dict] = {}
        for n, batch in enumerate(batches, 1):
            if deadline - clock() < EVIDENCE_MIN_START_SECONDS:
                failed += [
                    {"batch": m, "of": len(batches), "sources": _batch_sources(batches[m - 1]), "error": NOT_READ}
                    for m in range(n, len(batches) + 1)
                ]
                break
            user = (
                template.replace("{{BATCH_NUMBER}}", str(n)).replace("{{BATCH_COUNT}}", str(len(batches)))
                .replace("{{SPEC_PLAN}}", spec_markdown or "").replace("{{TASK_FILE}}", task_file or "")
                .replace("{{SOURCES}}", "\n\n".join(batch))  # last: a source may hold `{{...}}` text
            )
            raw_items: Optional[List[dict]] = None
            error = ""
            for attempt in (1, 2):
                if attempt == 2 and deadline - clock() < EVIDENCE_MIN_RETRY_SECONDS:
                    break
                calls += 1
                try:
                    with read_timeout(client, deadline, EVIDENCE_CALL_CAP_SECONDS):
                        raw_items = _parse_items(client.call(system, user))
                    break
                except Exception as exc:  # noqa: BLE001 - empty/truncated reply (ADR 0122), transport, bad JSON
                    error = error or str(exc) or type(exc).__name__  # the first try's reason is the cause
            if raw_items is None:
                failed.append({"batch": n, "of": len(batches), "sources": _batch_sources(batch), "error": error})
                continue
            read += 1
            for it in raw_items:
                source = str(it.get("source") or "")
                ref = str(it.get("ref") or "").strip().lstrip("§")
                quote = _norm(str(it.get("quote") or ""))
                # a brain section number the model wrote without its leading zero
                if source == "brain" and ref.isdigit():
                    ref = ref.zfill(2)
                # VD3: only a verbatim part of that source's own text is kept
                if not quote or quote not in texts.get((source, ref), ""):
                    continue
                first = by_quote.get(quote)
                if first is None:
                    first = by_quote[quote] = {
                        "quote": quote, "source": source, "ref": ref, "why": str(it.get("why") or "").strip(),
                    }
                    kept.append(first)
                    continue
                where = {"source": source, "ref": ref}
                if (source, ref) != (first["source"], first["ref"]) and where not in first.get("also_in", []):
                    first.setdefault("also_in", []).append(where)
        # source order: brain by number, then repo docs by key (the order `build_sources` gave);
        # an item takes the earliest place it was found, and `also_in` follows the same order
        order = {(s.source, s.ref): i for i, s in enumerate(sources)}
        for k in kept:
            places = sorted([{"source": k["source"], "ref": k["ref"]}, *k.pop("also_in", [])],
                            key=lambda w: order[(w["source"], w["ref"])])
            k["source"], k["ref"] = places[0]["source"], places[0]["ref"]
            if len(places) > 1:
                k["also_in"] = places[1:]
        kept.sort(key=lambda k: order[(k["source"], k["ref"])])
        items = [{"id": f"E{i}", **k, "check": CHECK_MARK} for i, k in enumerate(kept, 1)]
        if not failed:
            return {"status": "written" if items else "empty", "items": items, "calls": calls}
        numbers = ", ".join(str(f["batch"]) for f in failed)
        reason = failed[0]["error"].removeprefix("not read — ").rstrip(".")
        error = f"batch{'es' if len(failed) > 1 else ''} {numbers} of {len(batches)} not read: {reason}"
        if not read:
            return {"status": "failed", "items": [], "calls": calls, "error": error, "failed_batches": failed}
        return {"status": "partial", "items": items, "calls": calls, "error": error, "failed_batches": failed}
    except Exception as exc:  # noqa: BLE001 - the plan is still submitted (ADR 0039)
        return {"status": "failed", "items": [], "calls": calls, "error": str(exc)}
