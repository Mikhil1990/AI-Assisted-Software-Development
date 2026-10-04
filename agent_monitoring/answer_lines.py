"""Answer and learning lines a planning run reads, shared by the server (`api._helpers`) and
the native `plan-context`/`context` commands (`agent_core/cli/run_inputs.py`). Kept free of
FastAPI so a customer install without the `monitoring` extra can import it (2026-10-04)."""
import re
from typing import List, Optional


# ADR 0246 (D4): the "AI can decide" button fills the answer box with this text; the server
# reads it back by text, like an option, and records the answer as a delegation. A hand-typed
# "ai can decide ..." counts too — the owner's own wording on request 6467c069.
AI_DECIDES_ANSWER = "AI can decide"


def _answer_line(answer: str, source: Optional[str], resolved_by: Optional[str]) -> str:
    """spec phase-b/88 VD5: the answer line a brief or a re-run reads; `A: <text>` when the
    row predates answer sources (VD6)."""
    who = resolved_by or "unknown"
    if source == "delegated_to_ai":
        # ADR 0248 §2: a typed "AI can decide, but …" keeps the person's words; a bare one stays as VD5.
        bare = " ".join(re.sub(r"[^\w\s]", " ", (answer or "").casefold()).split()) == AI_DECIDES_ANSWER.casefold()
        said = AI_DECIDES_ANSWER if bare or not (answer or "").strip() else answer.strip()
        return f"A (delegated to the AI by {who}): {said} — the AI picks and states which option it chose"
    if source == "recommendation":
        return f"A (recommendation accepted by {who}): {answer}"
    if source == "other_option":
        return f"A (option picked by {who}): {answer}"
    if source == "own_words":
        return f"A (own words, {who}): {answer}"
    return f"A: {answer}"


def _append_answer_lines(lines: List[str], approval: dict, payload: dict) -> None:
    persona_label = approval.get("persona") or "unassigned"
    answers = payload.get("answers") or []
    sources = payload.get("answer_sources") or []
    for i, q in enumerate(payload.get("questions") or []):
        answer = answers[i] if i < len(answers) else "(no answer recorded)"
        source = sources[i] if i < len(sources) and i < len(answers) else None
        # unit U13: the approval id rides the label so a re-draft can cite this answer.
        lines.append(f"[{persona_label} · {approval['id']}] Q: {q.get('question')}")
        lines.append(_answer_line(answer, source, approval.get("resolved_by")))
        lines.append("")


def dossier_learning_block(e: dict) -> str:
    """One learning as a front-matter block (ids in the front matter, never in the prose
    line — ADR 0024). Shared by the replay file below and a planning run's learnings slot
    (spec phase-b/87 VD4), so a U13 citation by `origin_id` reads the same in both."""
    return (
        "---\n"
        + "".join(
            f"{k}: {e.get(k) if e.get(k) is not None else ''}\n"
            for k in ("event", "origin_kind", "origin_type", "origin_id",
                      "author_persona", "author_user_id", "created_at")
        )
        + "---\n"
        + f"{e['text']}\n"
    )
