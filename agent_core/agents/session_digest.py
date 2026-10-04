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

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from agent_core.baseline_deriver import canonical_json
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient

_NONE_RECORDED = "_none recorded_"

_SESSION_PROMPT_ROOT = Path(__file__).parent.parent / "prompts" / "session_digest"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")


class SessionDigestError(RuntimeError):
    pass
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
            lines.extend(f"- {q['question']}" for q in ctx.feature_plan.questions)
        if ctx.code_correction and ctx.code_correction.status in ("no_patch_proposed", "skipped_no_incident"):
            lines.append(f"- Code Correction: {ctx.code_correction.detail or ctx.code_correction.status}")
    return "\n".join(lines) if lines else _NONE_RECORDED


_DECISION_RECORD_HEADING = "## The decision record"
_VERDICT_WORDS = {"partly_met": "partly met", "not_met": "not met", "cant_tell": "can't tell"}


def _who(name: Optional[str]) -> str:
    return name or "unknown"


def _on(at: Optional[str]) -> str:
    return f" on {at[:10]}" if at else ""


def _close_line(closed: Optional[Dict[str, Any]]) -> str:
    if not closed:
        return _NONE_RECORDED
    line = f"- {closed.get('event') or 'closed'} by {_who(closed.get('by'))}{_on(closed.get('at'))}"
    if closed.get("reason"):
        line += f" — {closed['reason']}"
    return line


def _gate_line(g: Dict[str, Any]) -> str:
    verb = (g.get("verb") or "resolved").replace("_", " ")
    who = _who(g.get("resolved_by"))
    if g.get("agent_decided"):
        label = f"Decided by an agent — turned on by {_who(g.get('agent_enabled_by'))}"
    else:
        label = f"Resolved by {who}" + (" — standing in for the assignee" if g.get("standing_in") else "")
    persona = f" ({g['persona']})" if g.get("persona") else ""
    line = f"- {verb}: {g.get('gate') or 'gate'}{persona} · {label}{_on(g.get('resolved_at'))}"
    if g.get("reason") and g.get("verb") in ("reject", "kill"):
        line += f" — {g['reason']}"
    if g.get("conditions"):
        line += "\n  - Conditions: " + "; ".join(str(c) for c in g["conditions"])
    return line


def _decision_record_section(record: Optional[Dict[str, Any]]) -> str:
    """Deterministic, never model-written (ADR 0188 §1 / ADR 0006). Rendered from inputs the
    caller assembled — this module never touches the DB. Always present; each empty
    subsection degrades to `_none recorded_`."""
    record = record or {}
    gates = record.get("gates") or []
    send_backs = record.get("send_backs") or []
    owed = record.get("owed_evidence") or []
    parts = [
        f"{_DECISION_RECORD_HEADING}\n"
        f"### Close\n{_close_line(record.get('closed'))}",
        "### Sign-offs\n" + ("\n".join(_gate_line(g) for g in gates) if gates else _NONE_RECORDED),
        "### Sent back\n"
        + (
            "\n".join(
                f"- {sb.get('section')}: sent back by {_who(sb.get('by'))}{_on(sb.get('at'))}"
                + (f" — {sb['reason']}" if sb.get("reason") else "")
                for sb in send_backs
            )
            if send_backs
            else _NONE_RECORDED
        ),
    ]
    not_met = record.get("not_met")
    if not_met is not None:
        # ADR 0250 §2: recorded, never asked — no person classifies these after close.
        lines = [f"- Changed but not planned: {x}" for x in not_met.get("unpredicted") or []]
        lines += [f"- Planned but not changed: {x}" for x in not_met.get("unreached") or []]
        lines += [
            f"- PR review — {_VERDICT_WORDS.get(i.get('verdict'), i.get('verdict') or 'not met')}: "
            f"{i.get('criterion') or 'criterion'} ({i.get('pr_url')})"
            for i in not_met.get("pr_review") or []
        ]
        parts.append("### Not met at close\n" + ("\n".join(lines) if lines else _NONE_RECORDED))
    if owed:
        ack = "acknowledged" if record.get("acknowledged_missing_evidence") else "not acknowledged"
        parts.append(
            "### Owed at close\n"
            + "\n".join(f"- {o}" for o in owed)
            + f"\n- Missing documents {ack} by the closer."
        )
    parts += [_build_record_part(b) for b in record.get("build_records") or []]
    return "\n\n".join(parts) + "\n"


def _build_record_part(build: Dict[str, Any]) -> str:
    """spec phase-b/93 VD4: one native build's report, as sent (ADR 0252 §7). Rendered inside
    the decision record, so Stage 2 never rewrites it (Review Note 8)."""
    answers = [f"- {a.get('question')} — {a.get('answer')}" for a in build.get("tech_answers") or []]
    results = [
        " — ".join(
            str(x)
            for x in (
                f"- {r.get('id')}",
                r.get("result"),
                f"\"{r['quote']}\"" if r.get("quote") else None,
                r.get("code_ref"),
                r.get("note"),
            )
            if x
        )
        for r in build.get("evidence_results") or []
    ]
    changed = [f"- {c.get('file')} — {c.get('what')}" for c in build.get("changed") or []]
    return (
        f"### Build record — {build.get('repo')}\n"
        f"**Answered by the developer**\n{chr(10).join(answers) or _NONE_RECORDED}\n\n"
        f"**Evidence checked against code**\n{chr(10).join(results) or _NONE_RECORDED}\n\n"
        f"**What changed**\n{chr(10).join(changed) or _NONE_RECORDED}"
    )


def render_digest(
    session: Dict,
    runs: List[Dict],
    context_jsons: List[Optional[str]],
    decision_record: Optional[Dict[str, Any]] = None,
) -> str:
    """`decision_record` is optional so the other callers (standalone session close, digest
    PATCH) keep working; None renders an all-empty record. `context_jsons` is one `agent_monitoring.db.get_context_snapshot(conn,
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
        f"## Still open\n{_open_section(contexts)}\n\n"
        f"{_decision_record_section(decision_record)}"
    )
    return f"---\n{front}\n---\n\n{body}"


# --- Stage 2: the input-gated LLM re-draft (task 03, D9 / ADR 0049) --------
#
# Stage 1 (render_digest, above) runs synchronously at dossier close and always
# produces a valid digest. Stage 2 is an async `write-session-digest` job that
# re-drafts the four narrative sections with an LLMClient — but only when the
# deterministic input document has changed since the last draft (the input gate,
# mirroring agent_core/baseline_deriver.py's compute_input_digest / ADR 0048 §2).
# Every failure path in Stage 2 is a no-op that leaves Stage 1 standing (fail-open).

_FRONTMATTER_DELIM = "\n---\n\n"


def load_session_digest_prompt() -> tuple[str, str, str]:
    """`(system_prompt, user_template, prompt_version)`. `prompt_version` is the
    `<!-- prompt_version: N -->` marker in `system.md` — it is folded into the input
    digest, so bumping it forces a re-draft of every session."""
    system = (_SESSION_PROMPT_ROOT / "system.md").read_text(encoding="utf-8")
    user = (_SESSION_PROMPT_ROOT / "user.md").read_text(encoding="utf-8")
    match = _PROMPT_VERSION_RE.search(system)
    if not match:
        raise SessionDigestError(
            f"{_SESSION_PROMPT_ROOT / 'system.md'} has no '<!-- prompt_version: N -->' marker"
        )
    return system, user, match.group(1)


def assemble_session_input_document(
    session: Dict,
    runs: List[Dict],
    context_jsons: List[Optional[str]],
    dossier: Optional[Dict] = None,
    closing_gate_resolved_by: Optional[str] = None,
    decision_record: Optional[str] = None,
) -> Dict[str, Any]:
    """A deterministic dict describing everything the digest is drawn from — the linked
    runs' `ContextBus` result models plus the bound dossier's ratified section map and
    closing-gate resolver. Nothing here calls a model; `canonical_json` of this dict is
    the identity the input gate hashes."""
    contexts = [c for c in (_parse_context(j) for j in context_jsons) if c is not None]

    run_docs: List[Dict[str, Any]] = []
    for ctx in contexts:
        pu = ctx.product_understanding
        run_docs.append(
            {
                "modified_files": sorted(ctx.modified_files),
                "product_understanding": pu.model_dump() if pu else None,
                "change_impact_report": ctx.change_impact_report,
                "past_incidents": [r.model_dump() for r in ctx.past_incidents],
                "code_correction": ctx.code_correction.model_dump() if ctx.code_correction else None,
                "feature_plan": ctx.feature_plan.model_dump() if ctx.feature_plan else None,
                "feature_build": ctx.feature_build.model_dump() if ctx.feature_build else None,
            }
        )

    doc: Dict[str, Any] = {
        "session_id": session["id"],
        "title": session["title"],
        "files": _collect_files(contexts),
        "runs": run_docs,
    }
    if dossier:
        doc["dossier_sections"] = json.loads(dossier.get("sections_json") or "{}")
        doc["dossier_pr_url"] = dossier.get("pr_url")
    if closing_gate_resolved_by:
        doc["closing_gate_resolved_by"] = closing_gate_resolved_by
    if decision_record is not None:
        doc["decision_record"] = decision_record
    return doc


def compute_session_input_digest(input_document: Dict[str, Any], prompt_version: str) -> str:
    """`"sha256:" + sha256(canonical_json(input_document) + "\\n" + prompt_version)` —
    byte-for-byte the approach `baseline_deriver.compute_input_digest` uses."""
    payload = canonical_json(input_document) + "\n" + str(prompt_version)
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def extract_decision_record(markdown: str) -> Optional[str]:
    """The stored `## The decision record` block (heading to end of document), or None.
    Stage 2 reads the record back from the persisted digest rather than re-assembling it, so
    this module and the CLI stay storage-free (ADR 0188 §1)."""
    idx = markdown.find(f"\n{_DECISION_RECORD_HEADING}\n")
    return markdown[idx + 1:] if idx != -1 else None


def splice_llm_body(existing_markdown: str, llm_body: str) -> str:
    """Replace the digest body under the four narrative headings with the LLM draft, keeping
    the deterministic frontmatter block, the `# {title}` line and the `## The decision
    record` block byte-identical (ADR 0188 §1 — the record is never model-written)."""
    record_block = extract_decision_record(existing_markdown) or ""
    if record_block:
        # The draft must not carry its own copy of the record.
        cut = llm_body.find(_DECISION_RECORD_HEADING)
        if cut != -1:
            llm_body = llm_body[:cut]
        record_block = "\n" + record_block
    head, _, rest = existing_markdown.partition(_FRONTMATTER_DELIM)
    if not rest:
        # No recognisable frontmatter delimiter — keep nothing but the draft and the record.
        return llm_body.strip() + "\n" + record_block
    front = head + _FRONTMATTER_DELIM
    first_line = rest.split("\n", 1)[0]
    h1 = f"{first_line}\n\n" if first_line.startswith("# ") else ""
    return f"{front}{h1}{llm_body.strip()}\n{record_block}"


class SessionDigestDeriver:
    """One LLM call turning a session input document into the four narrative sections."""

    def __init__(self, llm_client: LLMClient):
        if llm_client is None:
            raise SessionDigestError("SessionDigestDeriver requires an LLMClient")
        self.llm_client = llm_client

    def derive(self, input_document: Dict[str, Any]) -> str:
        system, user_template, _version = load_session_digest_prompt()
        user_content = user_template.replace(
            "{{INPUT_DOCUMENT}}", canonical_json(input_document)
        )
        text = self.llm_client.call(system, user_content)
        if not text or not text.strip():
            raise SessionDigestError("empty session digest draft")
        return text
