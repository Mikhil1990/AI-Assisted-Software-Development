"""The QE agent — unit U17 (ADR 0200, ADR 0201).

Replaces the regex `agent_core.cli.plan_build` used to derive a `test_plan` packet's
`cases` from the added lines of a diff — that function is deleted by this unit, no
fallback branch. One class-D model call, made by the hosted `qe-draft` job when a
feature build is reported (unit U18, ADR 0202 — moved out of Feature Build's own
self-check), reads the admitted feature-spec payload, the build's PR diff, the
dossier's Feature Brief, and a deterministic listing of the repo's existing test
layout, and drafts the plan a human `qa_test_owner` signs (ADR 0200 §3-4:
drafting-only, the human always ratifies).

A malformed or empty reply raises `QeDraftError` at this module (ADR 0122 §4's posture,
VD8) — the caller (`agent_core.cli.qe_draft.cmd_qe_draft`) decides fail-open: no
packet, the run's own `error` field carries the marker, never a silent regex fallback
(ADR 0201 §1, amended ADR 0202 §4).
"""

import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_monitoring.personas import GATE_QUESTION_RULES_TEXT

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106). No plugin skill
# renders this today (the QE agent runs only inside the hosted `qe-draft` job, never as a
# coding-tool step) — kept as a module constant so a future render target has one
# place to point at, matching feature_build.py's SHARED_RULES convention.
SHARED_RULES = """- Every case you draft must name the spec section or acceptance criterion it tests — a case that cannot name what it tests is not a test plan, it is a guess. A case that tests an acceptance criterion begins its `source` with `Acceptance criterion <N>`, N being that criterion's number in the spec's list (1 = the first).
- You draft; you never execute anything and never propose an executable test command. Test-run evidence comes from the build's own sandbox run, not from you.
- The tests this pull request adds or changes are given to you separately: review those — say which cases they already cover and which the plan still needs — before drafting anything new.
- Read the existing test layout before drafting: prefer cases that extend or parallel how this repository already tests, in its own language and framework — do not invent a foreign test style.
- `coverage_notes` must say something real: what is covered, what is deliberately not covered, and what the human signer should look at before signing. Never a placeholder sentence.
- `plain_summary` is one paragraph a signer reads before the details.
- Ask a question only if the plan is genuinely blocked without an answer — most features need none (a purposeful question, never one for its own sake). Leave it out when you have nothing to ask.
- If you cannot draft a plan at all (the diff and spec give you nothing to test), say so plainly rather than inventing filler cases.
- unit U21 (ADR 0208 §2): `risks` names only risks the diff itself gives you a reason for — something the diff touches that the product's past incidents (given to you below) already flagged, or a gap you can see in the diff against the spec. Every entry must name its `source`; leave `risks` empty when nothing is grounded."""

DEFAULT_SYSTEM_PROMPT = f"""You are the QE Agent.

Given an approved feature spec, the diff Feature Build proposed, the dossier's Feature
Brief so far, and a listing of the repository's existing test layout, draft the test
plan a human `qa_test_owner` will sign before the change can merge.

Rules:
{SHARED_RULES}
{GATE_QUESTION_RULES_TEXT}

Reply with a single JSON object, either as a fenced ```json code block or bare, with
this exact shape:
{{
  "cases": [{{"name": "...", "description": "...", "source": "the spec section or acceptance criterion this case tests"}}],
  "coverage_notes": "...",
  "plain_summary": "...",
  "question": "optional — omit or leave empty when you have nothing to ask",
  "risks": [{{"risk": "...", "why": "...", "source": "the incident, touched block or spec section this is grounded in"}}]
}}
`cases` must be non-empty and every entry must carry a non-empty `source`. `risks` is
optional — omit it or leave it empty when nothing is grounded; every entry given must
carry a non-empty `source`.

ADR 0247: when the spec's `spec_markdown` has a `### Required checks` list (the security
reviewer's constraints and the UX designer's intent), every line of it needs at least one
case in `cases` whose `source` names that line — a required check no case covers is a gap
the signer must see, so say so in `coverage_notes` rather than leaving it out.
"""

DEFAULT_USER_TEMPLATE = """## Feature spec

{{SPEC_PAYLOAD}}

## Tests this pull request adds or changes — review these

{{CHANGED_TESTS}}

## Rest of the diff proposed by Feature Build

{{PATCH}}

## Feature Brief so far

{{BRIEF}}

## Existing test layout in this repository

{{TEST_LAYOUT}}

## This product's recorded risks (may be empty)

{{PRODUCT_RISKS}}

Draft the test plan per your system instructions.
"""

# Deterministic, LLM-free test-path recognition (VD1's "a listing, never file contents
# wholesale"). Matches the common cross-language conventions rather than one stack's.
_TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|androidTest|testFixtures)/|(^|/)test[_-]|[_-]test\.|\.test\.|\.spec\.",
    re.IGNORECASE,
)
# ADR 0229 §5: CamelCase test files (Kotlin/Java/Swift/Scala — `SmsCollectorTest.kt`,
# `FooTests.swift`, `BarSpec.kt`), matched on the file name, case-sensitive so `latest.py`
# never reads as a test.
_TEST_NAME_RE = re.compile(r"[a-z0-9](Tests?|Spec)\.[A-Za-z]+$")
_TEST_LAYOUT_CAP = 200


class QeDraftError(RuntimeError):
    """Raised on an empty, malformed, or shape-invalid QE reply (ADR 0122 §4's posture,
    spec decision 8). The caller — `agent_core.cli.qe_draft.cmd_qe_draft` — decides
    fail-open; this module never manufactures a fake case to make a bad reply look
    whole."""


def list_test_layout(repo_path: Path) -> List[str]:
    """A deterministic, LLM-free listing of the repo's existing test file paths — via
    `git ls-files` filtered to common test-path conventions, sorted, capped at
    `_TEST_LAYOUT_CAP` entries. Never reads file contents. Any failure (not a git repo,
    `git` missing) degrades to an empty list — this is context, not a required input."""
    try:
        output = subprocess.run(
            ["git", "ls-files"],
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout
    except Exception as e:
        logger.warning(f"QE agent: could not list repo files for test layout: {e}")
        return []
    paths = [p for p in output.splitlines() if p and is_test_path(p)]
    return sorted(paths)[:_TEST_LAYOUT_CAP]


def is_test_path(path: str) -> bool:
    """A test file by folder name or file name — deterministic, never a model call."""
    return bool(_TEST_PATH_RE.search(path) or _TEST_NAME_RE.search(path.rsplit("/", 1)[-1]))


def changed_test_files(diff_text: str) -> tuple:
    """ADR 0229 §5: the pull request's own test files, found over the WHOLE PR's diff (the
    GitHub files listing stops at 30). Returns `(paths, test_diff, rest_diff)` — the test
    files' changes and everything else, split so the QE prompt carries the same diff once."""
    chunks = re.split(r"(?m)^(?=diff --git )", diff_text or "")
    paths, tests, rest = [], [], []
    for chunk in chunks:
        header = re.match(r"diff --git a/(\S+) b/(\S+)", chunk)
        if header and is_test_path(header.group(2)):
            paths.append(header.group(2))
            tests.append(chunk)
        else:
            rest.append(chunk)
    return paths, "".join(tests), "".join(rest)


def _extract_json(text: str) -> dict:
    """Same shape as `product_understanding.py::_extract_json` /
    `infrastructure.py::_extract_json` — a fenced ```json block if present, else the
    first balanced ``{...}``."""
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text or "", re.DOTALL)
    candidate = fence.group(1) if fence else None
    if candidate is None:
        start = (text or "").find("{")
        end = (text or "").rfind("}")
        candidate = text[start : end + 1] if start != -1 and end != -1 else (text or "")
    return json.loads(candidate)


def _render_brief(brief_text: Any) -> str:
    if not brief_text:
        return "(no feature brief recorded yet)"
    if isinstance(brief_text, str):
        return brief_text
    try:
        return json.dumps(brief_text, indent=2, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return str(brief_text)


class QeAgent:
    """Not a `BaseAgent`: it has no `ContextBus`-shaped `execute(context)` entry point
    (VD4 — it runs inline inside the hosted `qe-draft` job, not as a pipeline step with
    its own context slot). `draft(...)` is the one public call."""

    def __init__(self, llm_client, prompt_dir: Optional[Path] = None):
        if llm_client is None:
            raise QeDraftError("QeAgent requires an LLMClient")
        self.llm_client = llm_client
        self.prompt_dir = prompt_dir

    def draft(
        self,
        spec_payload: Any,
        patch: str,
        brief_text: Any,
        test_layout: List[str],
        product_risks_text: str = "",
        changed_tests: str = "",
    ) -> Dict[str, Any]:
        """One LLM call. Returns `{cases, coverage_notes, plain_summary, question, risks}`
        (`question` is `""` when the model asked nothing; `risks` defaults to `[]`).
        Raises `QeDraftError` on an empty reply, invalid JSON, empty `cases`, a case
        missing `name`/`description`/`source`, or an empty `coverage_notes`/
        `plain_summary` — never returns a placeholder to look whole (spec decision 8).
        `risks` is informational (unit U21, ADR 0208 §2, VD5): a malformed entry or one
        missing `source` is dropped with a warning, never raised."""
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "test_plan")
        sys_file = prompt_path / "system.md"
        user_file = prompt_path / "user_template.md"
        if sys_file.is_file():
            try:
                system_prompt = sys_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read QE system prompt file: {e}")
        if user_file.is_file():
            try:
                user_template = user_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read QE user template file: {e}")

        spec_json = json.dumps(spec_payload, indent=2, sort_keys=True, default=str) if spec_payload is not None else "(no feature spec payload)"
        test_layout_text = "\n".join(f"- {p}" for p in test_layout) if test_layout else "(no existing test files found)"
        user_content = (
            user_template.replace("{{SPEC_PAYLOAD}}", spec_json)
            .replace("{{CHANGED_TESTS}}", changed_tests or "(this pull request adds or changes no test files)")
            .replace("{{PATCH}}", patch or "(no diff)")
            .replace("{{BRIEF}}", _render_brief(brief_text))
            .replace("{{TEST_LAYOUT}}", test_layout_text)
            .replace("{{PRODUCT_RISKS}}", product_risks_text or "(none recorded)")
        )

        output = self.llm_client.call(system_prompt, user_content)
        usage = getattr(self.llm_client, "last_usage", None)

        if not output or not output.strip():
            raise QeDraftError("empty QE draft reply")
        try:
            data = _extract_json(output)
        except (ValueError, TypeError) as e:
            raise QeDraftError(f"QE draft reply was not valid JSON: {e}") from e

        cases = data.get("cases")
        if not isinstance(cases, list) or not cases:
            raise QeDraftError("QE draft reply had no cases")
        for case in cases:
            if not isinstance(case, dict) or not all(
                (case.get(k) or "").strip() if isinstance(case.get(k), str) else case.get(k)
                for k in ("name", "description", "source")
            ):
                raise QeDraftError("QE draft reply had a case missing name/description/source")

        coverage_notes = (data.get("coverage_notes") or "").strip()
        if not coverage_notes:
            raise QeDraftError("QE draft reply had empty coverage_notes")
        plain_summary = (data.get("plain_summary") or "").strip()
        if not plain_summary:
            raise QeDraftError("QE draft reply had empty plain_summary")

        risks: List[Dict[str, str]] = []
        for entry in data.get("risks") or []:
            if not isinstance(entry, dict):
                logger.warning("QE draft reply: malformed risk entry dropped: %r", entry)
                continue
            risk, why, source = (
                (entry.get("risk") or "").strip(),
                (entry.get("why") or "").strip(),
                (entry.get("source") or "").strip(),
            )
            if not risk or not why or not source:
                logger.warning("QE draft reply: risk entry missing risk/why/source dropped: %r", entry)
                continue
            risks.append({"risk": risk, "why": why, "source": source})

        return {
            "cases": cases,
            "coverage_notes": coverage_notes,
            "plain_summary": plain_summary,
            "risks": risks,
            "question": (data.get("question") or "").strip(),
            "_usage": usage,
        }
