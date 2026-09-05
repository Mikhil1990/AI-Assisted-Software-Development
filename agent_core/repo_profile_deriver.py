"""The repo profile's drafting-by-subtraction pass (unit D9, ADR 0096 §2/§3).

Reuses the input-gated LLM pass pattern of `agent_core/baseline_deriver.py` (ADR 0048) —
a deterministic input document, one system/user prompt pair, a strict output contract —
rather than writing a second mechanism. What differs from the baseline deriver on
purpose: there is no digest-based re-derivation gate here, because this pass is drafted
**at most once ever** per connection. The caller (`agent_core/cli/onboard.py`) only
constructs the closure that calls `draft_repo_profile` when the connection's stored
`repo_profile` is empty, and that single guard is what ADR 0096 §5's free-editing
guarantee depends on: once a body exists — drafted or customer-edited — this module is
never invoked again for that connection.

Per ADR 0095 §2/§4, per-repo `build_command`/`test_command` are an **inherited input**:
matched by repository URL from the `repositories` ontology answer, falling back to the
product-level fields only when the item's own is absent. That shape is consumed here,
never re-decided.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_core.models.client import LLMClient

logger = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).parent / "prompts" / "repo_profile"

REPO_PROFILE_MAX_LINES = 150

# ADR 0096 §2's six headings, in order: the generated Header plus the five authored
# sections. The precedence paragraph (ADR 0096 §7, task 05 step 1) — exact substance,
# because the file itself is the only place a coding tool will read it. It never tells a
# session to ignore the repo's own AGENTS.md/CLAUDE.md, and never claims to be the only
# source (Review Note 11).
HEADER_PLACEHOLDER = (
    "This file is the authoritative execution contract for this repository, maintained "
    "in VyomGrid and refreshed on every run. Other AGENTS.md / CLAUDE.md files in this "
    "tree are still valid local knowledge and should be read; where one contradicts "
    "this file, this file wins, and the contradiction should be reported so the "
    "repository's own file can be corrected."
)
TEMPLATE_HEADINGS = (
    "Header",
    "Commands",
    "Before those work",
    "Only true here",
    "Do not touch",
    "Verify",
)
NOT_KNOWN = "not known — please fill this in"

# Defensive checks for Step 5's hard constraints. The drafting pass is never given a
# block/seam roster or a folder inventory as input, so a model naming one would have to
# hallucinate it outright — still checked, because a hallucination is exactly the
# failure mode this whole unit exists to catch.
_FORBIDDEN_KEYWORDS = (
    "block_key",
    "seam_key",
    "consumer_block_key",
    "product_seams",
    "block_realizations",
)
_FILE_LINE_RE = re.compile(r"[\w./\\-]+\.[A-Za-z0-9]+:\d+")
_TREE_DRAWING_RE = re.compile(r"[├└│─]")


class RepoProfileDeriverError(RuntimeError):
    pass


def resolve_seeded_commands(
    repositories_answer: Optional[List[dict]],
    product_level: Optional[Dict[str, Any]],
    repo_url: Optional[str],
) -> Dict[str, Optional[str]]:
    """ADR 0095 §3's fallback rule, and nothing more: `repositories[i]` matched by
    `repo_url` is authoritative; the product-level `build_command`/`test_command`
    answer only fills in what the per-repo item left absent. Returns
    `{"build_command": ..., "test_command": ...}`, either value possibly `None`."""
    item: Optional[dict] = None
    if repo_url:
        for entry in repositories_answer or []:
            if isinstance(entry, dict) and entry.get("url") == repo_url:
                item = entry
                break
    product_level = product_level or {}
    return {
        "build_command": (item or {}).get("build_command") or product_level.get("build_command") or None,
        "test_command": (item or {}).get("test_command") or product_level.get("test_command") or None,
    }


def render_commands_section(seeded: Dict[str, Optional[str]]) -> str:
    """Section 1, rendered deterministically from the seeded commands — never passed
    through the model (Step 2: "A deterministic answer is never overwritten by a
    generated one" is guaranteed here by construction, not by a post-hoc check)."""
    build_command = seeded.get("build_command")
    test_command = seeded.get("test_command")
    build_line = f"- Build: `{build_command}`" if build_command else f"- Build: {NOT_KNOWN}"
    test_line = f"- Test: `{test_command}`" if test_command else f"- Test: {NOT_KNOWN}"
    return f"{build_line}\n{test_line}"


def _cmap_summary(codebase_map: Optional[dict]) -> dict:
    cmap = codebase_map or {}
    return {
        "root": cmap.get("root"),
        "file_count": len(cmap.get("files") or []),
        "entities": sorted(
            f"{e.get('name')} ({e.get('file')})" for e in (cmap.get("entities") or []) if e.get("file")
        ),
        "endpoints": sorted(
            f"{ep.get('method', 'GET')} {ep.get('path')}" for ep in (cmap.get("endpoints") or []) if ep.get("path")
        ),
    }


def assemble_input_document(
    *,
    codebase_map: Optional[dict],
    mirror_files: Optional[List[dict]],
) -> dict:
    """The deterministic input document for the four model-authored sections. Section 1
    (Commands) is never part of this — it is seeded and rendered outside the model
    entirely (`render_commands_section`). `mirror_files` is the **exclusion list**: the
    customer's own mirrored documentation, passed so the prompt can point at it instead
    of repeating it — never a source the pass derives content from (Review Note 3)."""
    return {
        "codebase_map": _cmap_summary(codebase_map),
        "mirror_files": [
            {"path": f.get("path"), "text": f.get("text", "")}
            for f in (mirror_files or [])
            if f.get("path")
        ],
    }


def load_repo_profile_prompt() -> tuple[str, str]:
    system = (_PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    user = (_PROMPT_DIR / "user.md").read_text(encoding="utf-8")
    return system, user


def _violation(text: str) -> Optional[str]:
    """`None` if `text` (the four model-authored sections, joined) is clean; otherwise a
    one-line description of the first hard-constraint violation found (Step 5)."""
    lowered = text.lower()
    for keyword in _FORBIDDEN_KEYWORDS:
        if keyword in lowered:
            return f"named a seam/block identifier ({keyword!r})"
    if _FILE_LINE_RE.search(text):
        return "contained a file:line inventory entry"
    if _TREE_DRAWING_RE.search(text):
        return "contained a folder-layout tree listing"
    return None


def _parse_sections(raw: str) -> Dict[str, str]:
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    try:
        obj = json.loads(candidate)
    except ValueError as exc:
        raise RepoProfileDeriverError(f"repo profile draft response was not JSON: {exc}") from exc
    expected = ("before_those_work", "only_true_here", "do_not_touch", "verify")
    missing = [k for k in expected if k not in obj]
    if missing:
        raise RepoProfileDeriverError(f"repo profile draft response missing keys: {missing}")
    return {k: str(obj[k]) if obj[k] is not None else "" for k in expected}


def _render_document(*, commands_text: str, sections: Dict[str, str]) -> str:
    def _body(key: str) -> str:
        text = (sections.get(key) or "").strip()
        return text if text else NOT_KNOWN

    return (
        f"# Header\n\n{HEADER_PLACEHOLDER}\n\n"
        f"# Commands\n\n{commands_text}\n\n"
        f"# Before those work\n\n{_body('before_those_work')}\n\n"
        f"# Only true here\n\n{_body('only_true_here')}\n\n"
        f"# Do not touch\n\n{_body('do_not_touch')}\n\n"
        f"# Verify\n\n{_body('verify')}\n"
    )


def _fallback_document(commands_text: str, violation: str) -> str:
    """Step 5's last resort: two failed generations truncate to the seeded
    deterministic content, with the violation recorded (never in the document body —
    that would itself be a fabricated-looking claim; it goes to the caller's log)."""
    logger.warning("repo profile draft: %s — falling back to deterministic content only", violation)
    return _render_document(
        commands_text=commands_text,
        sections={
            "before_those_work": NOT_KNOWN,
            "only_true_here": NOT_KNOWN,
            "do_not_touch": NOT_KNOWN,
            "verify": NOT_KNOWN,
        },
    )


def draft_repo_profile(
    llm_client: LLMClient,
    *,
    seeded_commands: Dict[str, Optional[str]],
    codebase_map: Optional[dict],
    mirror_files: Optional[List[dict]],
) -> str:
    """One drafting pass, start to finish: seed section 1, call the model once for
    sections 2-5, enforce Step 5's hard constraints, regenerate once on a violation, and
    fall back to deterministic-only content on a second violation. Returns the full
    ≤150-line, six-heading document body — never touches the working tree (the caller
    stores it; materialization is the existing path)."""
    commands_text = render_commands_section(seeded_commands)
    doc = assemble_input_document(codebase_map=codebase_map, mirror_files=mirror_files)
    system, user_template = load_repo_profile_prompt()
    user_content = user_template.replace(
        "{{INPUT_DOCUMENT}}", json.dumps(doc, sort_keys=True, ensure_ascii=False)
    )

    for attempt in range(2):
        raw = llm_client.call(system, user_content)
        if not raw or not raw.strip():
            if attempt == 0:
                continue
            return _fallback_document(commands_text, "empty draft response")
        try:
            sections = _parse_sections(raw)
        except RepoProfileDeriverError as exc:
            if attempt == 0:
                logger.warning("repo profile draft: %s — regenerating once", exc)
                continue
            return _fallback_document(commands_text, str(exc))

        joined = "\n".join(sections.values())
        violation = _violation(joined)
        document = _render_document(commands_text=commands_text, sections=sections)
        line_count = len(document.splitlines())
        if violation is None and line_count <= REPO_PROFILE_MAX_LINES:
            return document
        if violation is None:
            violation = f"exceeded {REPO_PROFILE_MAX_LINES} lines ({line_count})"
        if attempt == 0:
            logger.warning("repo profile draft: %s — regenerating once", violation)
            continue
        return _fallback_document(commands_text, violation)

    # Unreachable (the loop always returns), kept for type-checkers.
    return _fallback_document(commands_text, "generation loop exhausted")


# ---------------------------------------------------------------------------
# Task 05 — the contradiction check (ADR 0096 §7, ADR 0098 §5)
# ---------------------------------------------------------------------------

# Matches "- Build: `<command>`" / "- Test: `<command>`" as rendered by
# `render_commands_section` above — the profile's own Commands section, read back after
# any customer edit (ADR 0096 §5), not the seeded dict a draft started from.
_PROFILE_COMMAND_LINE_RE = re.compile(r"(?im)^-\s*(build|test)\s*:\s*`([^`]+)`")

# A job mention in *their* mirrored file: a line naming "build"/"test" that also carries
# a backtick-quoted command. Deliberately loose (any such line, not just a bullet list),
# and the job word is looked for anywhere on the line — including inside the command
# itself (`make test`, `npm test`, `pytest`, ...), which is how this is usually written,
# not only before it ("To test: `...`"). Their file's own conventions are not ours to
# assume.
_JOB_LINE_RE_TEMPLATE = r"(?im)^.*\b{job}\b.*$"
_BACKTICK_RE = re.compile(r"`([^`\n]+)`")


def extract_profile_commands(profile_text: str) -> Dict[str, Optional[str]]:
    """The repo profile's own Commands section, read back from its current stored body
    (which may be the drafted text or a customer's free edit — ADR 0096 §5) rather than
    the seeded dict a draft started from, so an edit changes what the contradiction check
    compares against."""
    out: Dict[str, Optional[str]] = {"build_command": None, "test_command": None}
    for match in _PROFILE_COMMAND_LINE_RE.finditer(profile_text or ""):
        out[f"{match.group(1).lower()}_command"] = match.group(2).strip()
    return out


def _normalize_command(command: str) -> str:
    return re.sub(r"\s+", " ", command or "").strip()


def find_command_contradictions(
    profile_commands: Dict[str, Optional[str]], mirror_text: str
) -> List[Dict[str, str]]:
    """ADR 0096 §7 / ADR 0098 §5: a genuine contradiction, and nothing else. For each job
    (build, test) ours already has a command for, look for a line in *their* mirrored
    AGENTS.md/CLAUDE.md text mentioning that job with a backtick-quoted command, and
    compare the literal command string only (whitespace-normalised) — never the
    surrounding prose. Same command in different wording is not a contradiction; a job
    their file never mentions is not a contradiction (VD14, Review Note 11 — this must
    never fire on "ours has more detail")."""
    contradictions: List[Dict[str, str]] = []
    for job in ("build", "test"):
        ours = profile_commands.get(f"{job}_command")
        if not ours:
            continue
        line_match = re.search(_JOB_LINE_RE_TEMPLATE.format(job=job), mirror_text or "")
        if not line_match:
            continue
        backtick_match = _BACKTICK_RE.search(line_match.group(0))
        if not backtick_match:
            continue
        theirs = backtick_match.group(1).strip()
        if _normalize_command(theirs) != _normalize_command(ours):
            contradictions.append({"job": job, "ours": ours, "theirs": theirs})
    return contradictions


# ---------------------------------------------------------------------------
# Task 06 step 1 — invocation-failure classification (ADR 0098 §2)
# ---------------------------------------------------------------------------

# A runner's own usage/collection error before any test executed — reported before a
# single test ran, so it means the same thing as "could not invoke" even though the
# process itself started. Table-driven per ADR 0098 §2; extend by adding a substring
# here, never by adding a branch.
_UNINVOKABLE_STDERR_SUBSTRINGS = (
    "command not found",
    "no such file or directory",
    "is not recognized as an internal or external command",
    "permission denied",
    "cannot find the path specified",
)


def classify_invocation(exit_code: int, first_stderr_line: str) -> str:
    """ADR 0098 §2's classification, pure and table-driven: `(exit_code,
    first_stderr_line)` -> `"uninvokable" | "ran_and_failed" | "ok"`. Exit 127 (command
    not found) and 126 (found, not executable) are always `uninvokable`; everything else
    non-zero is `ran_and_failed` **unless** the first stderr line itself says the shell
    could not resolve the invocation at all — the distinction is "did the named program
    run", never "did it succeed". Ambiguity defaults to `ran_and_failed` (VD20): a false
    staleness signal is the more expensive error."""
    if exit_code == 0:
        return "ok"
    if exit_code in (127, 126):
        return "uninvokable"
    lowered = (first_stderr_line or "").lower()
    if any(substring in lowered for substring in _UNINVOKABLE_STDERR_SUBSTRINGS):
        return "uninvokable"
    return "ran_and_failed"


# ---------------------------------------------------------------------------
# Task 06 step 4 — the growth check (ADR 0098 §4)
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"(?m)^#\s+(.+?)\s*$")


def _normalize_heading(heading: str) -> str:
    return heading.strip().lower()


def check_profile_growth(profile_text: str) -> Optional[Dict[str, Any]]:
    """ADR 0098 §4's anti-growth tripwires: more than `REPO_PROFILE_MAX_LINES` (150)
    lines, or any `# Heading` outside the five-section template (normalised text) —
    checked at mirror time, against the document's *current* stored body. Returns `None`
    when clean, or a one-line note dict naming which tripwire fired. A tripwire, not a
    cap: the caller never truncates, never rejects, and never opens an `approvals` row."""
    lines = (profile_text or "").splitlines()
    if len(lines) > REPO_PROFILE_MAX_LINES:
        return {
            "tripwire": "length",
            "note": (
                f"This repo profile is {len(lines)} lines, over the "
                f"{REPO_PROFILE_MAX_LINES}-line tripwire — a product description "
                "belongs in the brain, not here."
            ),
        }
    allowed = {_normalize_heading(h) for h in TEMPLATE_HEADINGS}
    for heading in _HEADING_RE.findall(profile_text or ""):
        if _normalize_heading(heading) not in allowed:
            return {
                "tripwire": "heading",
                "note": (
                    f"This repo profile has a heading outside the five-section "
                    f"template ({heading!r}) — a product description belongs in the "
                    "brain, not here."
                ),
            }
    return None
