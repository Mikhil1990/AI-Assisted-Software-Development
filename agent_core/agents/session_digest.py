"""Session digest writer (Phase D spec 09, task 01, Step 3).

Renders a closed session's linked runs into a durable Markdown digest with `files:`
frontmatter — the same `title`/`files:` convention
`agent_core/agents/incident_learning.py::_parse_postmortem` already reads for postmortems,
so the doc bridge (`agent_core/context/docs_bridge.py`) indexes a digest with no format
change. Deterministic template render from each run's persisted `ContextBus` JSON
(`agent_monitoring.db.get_context_snapshot`) — no LLM call, matching the spec's own framing
("the work is the writer... not a memory system") and `_compute_blast_radius_score`'s
no-LLM-for-structure precedent in `product_understanding.py`.

D3 (Verified Decisions, spec-plan.md): review is optional, not a gate — every digest here
renders with `reviewed: false`; nothing in this module marks a digest reviewed. That is the
API layer's job (`PATCH /api/sessions/{id}/digest`, task 02) after a human edits it.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional

import yaml

from agent_core.context.context_bus import ContextBus

_NONE_RECORDED = "_none recorded_"
_DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def compute_expires_at(closed_at: str, retention_months: Optional[int] = None) -> str:
    """D6 (Verified Decisions, spec-plan.md): digests expire after N months, computed
    once at session-close time. N is `SESSION_DIGEST_RETENTION_MONTHS` (default 6), read
    directly via `os.environ` — matching `agent_monitoring/notifications.py`'s
    direct-env-var convention for feature-local config that doesn't belong in
    `cli_config.py::load_config` (LLM/sandbox config only)."""
    months = (
        retention_months
        if retention_months is not None
        else int(os.environ.get("SESSION_DIGEST_RETENTION_MONTHS", "6"))
    )
    closed = datetime.fromisoformat(closed_at)
    total_month = closed.month - 1 + months
    year = closed.year + total_month // 12
    month = total_month % 12 + 1
    max_day = 29 if (month == 2 and _is_leap(year)) else _DAYS_IN_MONTH[month - 1]
    day = min(closed.day, max_day)
    return closed.replace(year=year, month=month, day=day).isoformat()


def _parse_context(context_json: Optional[str]) -> Optional[ContextBus]:
    if not context_json:
        return None
    try:
        return ContextBus.from_json(context_json)
    except Exception:
        return None


def _collect_files(contexts: List[ContextBus]) -> List[str]:
    files = set()
    for ctx in contexts:
        files.update(ctx.modified_files)
        if ctx.product_understanding:
            files.update(ctx.product_understanding.modified_files)
            files.update(ctx.product_understanding.related_files)
    return sorted(files)


def _investigated_section(contexts: List[ContextBus]) -> str:
    lines = []
    for ctx in contexts:
        if ctx.change_impact_report:
            first_line = ctx.change_impact_report.strip().splitlines()[0]
            lines.append(f"- {first_line}")
    return "\n".join(lines) if lines else _NONE_RECORDED


def _changed_section(contexts: List[ContextBus]) -> str:
    lines = []
    for ctx in contexts:
        if ctx.code_correction and ctx.code_correction.status == "proposed":
            lines.append(f"- Code Correction: {ctx.code_correction.explanation or ctx.code_correction.branch}")
        if ctx.feature_build and ctx.feature_build.status == "proposed":
            lines.append(f"- Feature Build: {ctx.feature_build.explanation or ctx.feature_build.branch}")
    return "\n".join(lines) if lines else _NONE_RECORDED


def _decided_section(contexts: List[ContextBus]) -> str:
    lines = []
    for ctx in contexts:
        if ctx.feature_plan and ctx.feature_plan.status == "planned":
            lines.append(f"- {ctx.feature_plan.spec_plan or ctx.feature_plan.task_file}")
    return "\n".join(lines) if lines else _NONE_RECORDED


def _open_section(contexts: List[ContextBus]) -> str:
    lines = []
    for ctx in contexts:
        if ctx.feature_plan and ctx.feature_plan.status == "needs_clarification":
            lines.extend(f"- {q}" for q in ctx.feature_plan.questions)
        if ctx.code_correction and ctx.code_correction.status in ("no_patch_proposed", "skipped_no_incident"):
            lines.append(f"- Code Correction: {ctx.code_correction.detail or ctx.code_correction.status}")
    return "\n".join(lines) if lines else _NONE_RECORDED


def render_digest(session: Dict, runs: List[Dict], context_jsons: List[Optional[str]]) -> str:
    """`context_jsons` is one `agent_monitoring.db.get_context_snapshot(conn,
    run["run_id"])` result per entry in `runs`, same order — this module never touches the
    DB directly (it lives in `agent_core/`, which stays independent of `agent_monitoring/`
    storage, per the existing agent-independence contract), so callers own the fetch."""
    contexts = [c for c in (_parse_context(j) for j in context_jsons) if c is not None]
    files = _collect_files(contexts)

    frontmatter = {
        "title": session["title"],
        "session_id": session["id"],
        "files": files,
        "opened_by": session.get("opened_by") or "unknown",
        "opened_at": session["opened_at"],
        "closed_at": session.get("closed_at") or "",
        "reviewed": False,
    }
    front = yaml.safe_dump(frontmatter, sort_keys=False).strip()

    body = (
        f"# {session['title']}\n\n"
        f"## What was investigated\n{_investigated_section(contexts)}\n\n"
        f"## What changed\n{_changed_section(contexts)}\n\n"
        f"## What was decided\n{_decided_section(contexts)}\n\n"
        f"## Still open\n{_open_section(contexts)}\n"
    )
    return f"---\n{front}\n---\n\n{body}"
