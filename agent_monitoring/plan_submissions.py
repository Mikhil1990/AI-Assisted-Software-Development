"""The one server helper behind both `POST /api/runtime/plan-submissions` and the
hosted planning path (`agent_core/cli/plan_build.py::_run_feature_planning`) — unit
R19, ADR 0152 §3-§7, ADR 0151 §3, spec phase-d/30 `tasks/07` (VD13/VD14/VD15).

A plan submitted from the app and one submitted by Claude Code create the exact same
`feature_spec` packet / `feature_spec_build` approval shape, through this one function —
never two copies (ADR 0149 §3).
"""
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

from agent_monitoring import db
from agent_monitoring.api._helpers import (
    Identity,
    LEVEL_1_ELIGIBLE_PERSONAS,
    _require_packet_owner,
    _resolve_org_persona_assignee,
    dossier_persona_claims,
    dossier_required_personas,
    queue_pending_stage_questions,
    spec_decision_questions,
    split_questions_by_target_stage,
    SPEC_DECISION_ORIGIN,
    _close_spec_decisions,
)
from agent_monitoring.notifications import notify_approval_created
from agent_monitoring.personas import GATE_QUESTION_ROUTING, QUESTION_KIND_OWNERS, QUESTION_STANDIN


def _subject(body: dict):
    dossier_id = body.get("dossier_id")
    if dossier_id:
        return "dossier", dossier_id
    return "run", body.get("run_id")


def _find_feature_spec_build_approval(conn, org_id: str, packet_id: str) -> Optional[dict]:
    for approval in db.list_approvals(conn, org_id):
        if approval["type"] != "feature_spec_build":
            continue
        try:
            data = json.loads(approval.get("patch_data") or "{}")
        except (TypeError, ValueError):
            continue
        if data.get("feature_spec_packet_id") == packet_id:
            return approval
    return None


def _existing_submission(conn, org_id: str, subject_type: str, subject_id: Optional[str], submission_key: Optional[str]) -> Optional[dict]:
    if not submission_key:
        return None
    for packet in db.list_packets(conn, org_id, subject_type=subject_type, subject_id=subject_id, type="feature_spec"):
        if (packet.get("payload_json") or {}).get("submission_key") == submission_key:
            return packet
    return None


def _normalize_question_text(text: str) -> str:
    """ADR 0177 §3 (spec phase-b/50 VD6): trim, casefold, strip punctuation, collapse
    whitespace. Deterministic string equality only — the join stays LLM-free; a miss just
    asks again, which is today's behaviour."""
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").casefold()).split())


# ADR 0246 (D3): two questions are the same decision when they carry the same `decision_id`
# (minted on a brief decision), or — when either has none — their wording is equal, or they
# are put to the same persona and share this much of their words. Deterministic, no model
# call; on the SMS request's four repeats the same-persona overlap was 0.66–1.0.
_SAME_DECISION_OVERLAP = 0.6


def _same_decision(a: dict, b: dict) -> bool:
    if a.get("decision_id") and b.get("decision_id"):
        return a["decision_id"] == b["decision_id"]
    wa, wb = _normalize_question_text(a.get("question")), _normalize_question_text(b.get("question"))
    if not wa or not wb:
        return False
    if wa == wb:
        return True
    if not a.get("persona") or a.get("persona") != b.get("persona"):
        return False
    sa, sb = set(wa.split()), set(wb.split())
    return len(sa & sb) / len(sa | sb) >= _SAME_DECISION_OVERLAP


def _row_questions(row: dict) -> List[dict]:
    """A stored question's dicts, each carrying its row's persona when it has none of its own."""
    payload = json.loads(row["patch_data"] or "{}") or {}
    return [{**q, "persona": q.get("persona") or row.get("persona")} for q in payload.get("questions") or []]


def _link_duplicate_questions(
    open_rows: List[dict], persona_questions: List[dict], stage: str,
) -> Optional[dict]:
    """The open `planning_question` approval on the same dossier whose questions are the same
    decision as **every** question of this group, as `{duplicates_approval_id,
    duplicates_question_index}` — one source index per new question, so its answers can be
    copied across. Anything short of a full match links nothing (conservative: copying an
    answer to a question that was not asked would be worse than asking twice).

    ADR 0246 (D3) widens ADR 0197 §4: the link no longer requires the same producing `stage`
    — the same decision asked at intake and again by Analysis or Design is one decision."""
    for row in open_rows:
        theirs = _row_questions(row)
        index = []
        for q in persona_questions:
            hit = next((i for i, t in enumerate(theirs) if _same_decision(q, t)), None)
            if hit is None:
                break
            index.append(hit)
        else:
            if index:
                return {"duplicates_approval_id": row["id"], "duplicates_question_index": index}
    return None


def _answered_twin(existing: List[dict], question: dict) -> Optional[tuple]:
    """ADR 0246 (D3): the first answered `planning_question` on this request that is the same
    decision as `question`, as `(approval, answer, answer_source)` — the first answer counts."""
    for row in sorted(existing, key=lambda r: r["created_at"]):
        if row["status"] != "approved":
            continue
        payload = json.loads(row["patch_data"] or "{}") or {}
        answers, sources = payload.get("answers") or [], payload.get("answer_sources") or []
        for i, t in enumerate(_row_questions(row)):
            if i < len(answers) and (answers[i] or "").strip() and _same_decision(question, t):
                return row, answers[i], (sources[i] if i < len(sources) else None)
    return None


def _open_twin(open_rows: List[dict], question: dict) -> Optional[tuple]:
    """ADR 0246 (D3): the open row already asking `question`'s decision, as `(row, index)`."""
    for row in open_rows:
        for i, t in enumerate(_row_questions(row)):
            if _same_decision(question, t):
                return row, i
    return None


def _share_open_question(conn, row: dict, index: int, question: dict) -> None:
    """ADR 0246 (D3): `question` is the decision `row` already asks, so it is not asked a second
    time. When it stands for a spec's open decision, the open row is told to close that spec row
    with its own answer (`closes_spec_rows`, read by `_close_spec_decisions`)."""
    if question.get("origin") != SPEC_DECISION_ORIGIN:
        return
    payload = json.loads(row["patch_data"] or "{}") or {}
    payload["closes_spec_rows"] = list(payload.get("closes_spec_rows") or []) + [
        {"question": question["question"], "index": index}
    ]
    db.update_approval_patch_data(conn, row["id"], json.dumps(payload))
    row["patch_data"] = json.dumps(payload)


def _reuse_answer(
    conn, org_id: str, run_id: Optional[str], dossier_id: str, question: dict, twin: tuple,
    *, stage: str, round_number: int, asked_by: Optional[str],
) -> None:
    """ADR 0246 (D3): a question whose decision was already answered on this request is not
    asked again — a row is written already resolved with the earlier answer (`resolved_via` =
    the answered row), so the spec row it stands for closes and the record shows it."""
    source_row, answer, source = twin
    payload = {
        "dossier_id": dossier_id, "asked_by": asked_by, "round": round_number, "stage": stage,
        "questions": [question], "planning_replay_action": None, "planning_replay_argv": [],
        "answers": [answer], "answer_sources": [source] if source else [],
        "resolved_via": source_row["id"], "reused_answer": True,
    }
    approval_id = db.create_planning_question_approval(
        conn, run_id, json.dumps(payload), persona=question.get("persona"), assigned_to=None, tenant_id=org_id,
    )
    resolved_by = source_row.get("resolved_by")
    db.resolve_approval(conn, approval_id, status="approved", resolved_by=resolved_by)
    _close_spec_decisions(conn, org_id, db.get_approval(conn, org_id, approval_id), payload, [answer])


def _open_planning_question_gates(
    conn,
    org_id: str,
    run_id: Optional[str],
    dossier_id: str,
    questions: List[dict],
    *,
    replay_action: Optional[str],
    replay_argv: Optional[List[str]],
    stage: str,
    asked_by: Optional[str] = None,
) -> List[str]:
    """Unit D16 (ADR 0108 §1/§2, VD2/VD4/VD8/VD9), widened by unit U16 (ADR 0197) — moved
    here from `plan_build.py` (unit R19 tasks/07, VD13), not copied: this is the only
    place a `planning_question` (in prose, "gate question") gate opens. One approval per
    **distinct persona present** among `questions` — never one for all of them, never one
    per question (VD2).

    unit U16 (ADR 0197 §3): before any gate opens, every question whose persona AND kind
    are both present is validated as a `(stage, persona, kind)` triple against
    `GATE_QUESTION_ROUTING` — a triple the stage's row does not admit raises a 422
    **before** any approval row is created (an out-of-vocabulary persona or kind never
    reaches here; that degraded to unset at parse time). `stage` is written onto every
    question payload.

    Assignment follows the same fallback `_maybe_open_closing_gate` already runs (VD4),
    narrowed by kind first (ADR 0197 §3): a persona-unset question whose kind survived
    picks its assignee from the kind's owners' claims at this stage before falling
    through; a kind-less question keeps the full existing chain unchanged — the ratified
    persona's own claim; else an eligible `level_1_decision` signer's claim
    (`LEVEL_1_ELIGIBLE_PERSONAS`); else unassigned, for an org admin to resolve as tier-1b
    substitute. `approvals.persona` always records the *question's* target persona (which
    may be unset), never the fallback signer. `replay_action`/`replay_argv` are stashed on
    `patch_data` verbatim.

    unit U19 (ADR 0204 §4, VD9): `asked_by` is the run's or the dossier's `initiated_by`
    when known, else `None` — approvals carry no asker column, so it rides `patch_data`
    beside `dossier_id` rather than a migration. Returns the opened approval ids."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    persona_claims = dossier_persona_claims(dossier)
    ratified = set(dossier_required_personas(dossier)["ratified"] or [])

    routing_row = GATE_QUESTION_ROUTING.get(stage, {})
    for q in questions:
        persona, kind = q.get("persona"), q.get("kind")
        if not persona or not kind:
            continue
        if kind not in routing_row.get(persona, frozenset()):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"a gate question naming (stage={stage!r}, persona={persona!r}, "
                    f"kind={kind!r}) is not admitted by this stage's routing row — "
                    "refusing rather than mis-routing the question"
                ),
            )

    # VD8: the round is surfaced, never capped — one more than the highest round already
    # opened for this dossier (across every earlier run of this same gate).
    existing = db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id)
    round_number = 1
    for approval in existing:
        prior_round = (json.loads(approval["patch_data"] or "{}") or {}).get("round") or 0
        round_number = max(round_number, prior_round + 1)

    # VD6: only OPEN questions on this dossier can be linked; a linked row is never itself
    # a link target (its own answer arrives from the source, so it is not "the" answer).
    open_rows = [
        a for a in existing
        if a["status"] == "pending"
        and not (json.loads(a["patch_data"] or "{}") or {}).get("duplicates_approval_id")
    ]

    opened: List[str] = []
    if replay_action is None:
        # ADR 0246 (D3): no replay to feed, so a question already answered on this request is
        # reused rather than asked again. A planning run's own questions (replay set) are
        # always asked — its answers are what the re-run needs.
        fresh = []
        for q in questions:
            twin = _answered_twin(existing, q)
            open_twin = None if twin else _open_twin(open_rows, q)
            if twin:
                _reuse_answer(conn, org_id, run_id, dossier_id, q, twin, stage=stage,
                              round_number=round_number, asked_by=asked_by)
            elif open_twin:
                _share_open_question(conn, open_twin[0], open_twin[1], q)
            else:
                fresh.append(q)
        questions = fresh
    groups: Dict[Optional[str], List[dict]] = {}
    for q in questions:
        groups.setdefault(q.get("persona"), []).append(q)

    for persona, persona_questions in groups.items():
        assigned_to = None
        if persona and persona in ratified and persona_claims.get(persona):
            assigned_to = persona_claims[persona]
        elif not persona or persona not in ratified:
            # ADR 0246 (N5): a persona outside the ratified set has no one to route to, so it
            # narrows by kind exactly like an unset one — a ratified, claimed owner of the same
            # kind, else the existing chain (and finally the admin as substitute).
            # unit U16 (ADR 0197 §3): a persona-unset group narrows by kind before the
            # existing chain — every question in the group shares the same (unset)
            # persona, but may carry different kinds; try each in the group's own order.
            # The product manager has no sign-off step of its own (its level-1 approval is the
            # scope sign-off), so a product-manager question goes to the business stakeholder.
            standin = QUESTION_STANDIN.get(persona)
            if standin in ratified and persona_claims.get(standin):
                assigned_to = persona_claims[standin]
            for q in ([] if assigned_to else persona_questions):
                kind = q.get("kind")
                if not kind:
                    continue
                for candidate in sorted(QUESTION_KIND_OWNERS.get(kind, frozenset())):
                    if candidate in ratified and persona_claims.get(candidate):
                        assigned_to = persona_claims[candidate]
                        break
                if assigned_to:
                    break
        if not assigned_to:
            for candidate in LEVEL_1_ELIGIBLE_PERSONAS:
                if persona_claims.get(candidate):
                    assigned_to = persona_claims[candidate]
                    break
        payload = {
            "dossier_id": dossier_id,
            "asked_by": asked_by,
            "round": round_number,
            "stage": stage,
            "questions": persona_questions,
            # namespaced distinct from D12's `_recycle_action`/`_recycle_argv`.
            "planning_replay_action": replay_action,
            "planning_replay_argv": list(replay_argv or []),
        }
        payload.update(_link_duplicate_questions(open_rows, [{**q, "persona": persona} for q in persona_questions], stage) or {})
        approval_id = db.create_planning_question_approval(
            conn, run_id, json.dumps(payload), persona=persona, assigned_to=assigned_to,
            tenant_id=org_id,
        )
        notify_approval_created(
            "planning_question", run_id, conn=conn, org_id=org_id, approval_id=approval_id,
        )
        opened.append(approval_id)
    return opened


def _ledger_rows(rows, keys: tuple) -> list:
    """Decision-ledger rows reduced to exactly `keys` (string values); anything malformed is dropped."""
    return [
        {k: str(r[k]) for k in keys}
        for r in (rows if isinstance(rows, list) else [])
        if isinstance(r, dict) and all(r.get(k) for k in keys)
    ]


def _with_options(reduced: list, source_rows, keys: tuple) -> None:
    """spec phase-b/98 VD3: put each source row's `options` (a non-empty list, as sent) back on
    its `_ledger_rows`-reduced row. `reduced` holds the source rows that passed the filter, in order."""
    passed = [
        r for r in (source_rows if isinstance(source_rows, list) else [])
        if isinstance(r, dict) and all(r.get(k) for k in keys)
    ]
    for row, src in zip(reduced, passed):
        if isinstance(src.get("options"), list) and src["options"]:
            row["options"] = src["options"]


def _compose_feature_brief_entry_text(
    conn, org_id: str, dossier_id: str, payload: dict,
    repo_connection_id: Optional[str], handoff_packet_id: Optional[str],
) -> str:
    """The prose for a planning/level-2 feature-brief append (unit U15, ADR 0195 §1) —
    written from the same strings `submit_plan` already composed for the packet, never a
    second summarization pass. Names what the plan decides, one line per still-open
    decision, and — for a level-2 entry — which repo and which hand-off it plans against.
    A resubmission after an answered round of `planning_question` gates names the round
    (ADR 0108 VD8: rounds are surfaced, unbounded), derived from the dossier's own
    resolved rows rather than threaded through the submission body."""
    lines = [payload.get("summary") or "A plan was drafted."]
    if repo_connection_id:
        lines[0] = f"{lines[0]} (repo {repo_connection_id}"
        lines[0] += f", from hand-off {handoff_packet_id})" if handoff_packet_id else ")"
    for row in payload.get("decisions_required") or []:
        lines.append(f"Open: {row.get('question')}")
    try:
        resolved_rounds = [
            (json.loads(a["patch_data"] or "{}") or {}).get("round") or 0
            for a in db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id)
            if a["status"] in ("approved", "rejected")
        ]
    except Exception:  # noqa: BLE001 - best-effort context, never blocks the append
        resolved_rounds = []
    if resolved_rounds:
        lines.append(f"Resubmitted after round {max(resolved_rounds)} of clarifying questions.")
    return "\n".join(lines)


def _ask_spec_decisions(
    conn, org_id: str, run_id: Optional[str], dossier_id: str, open_rows: List[dict], *,
    target_stage: str, stage: str, asked_by: Optional[str],
) -> None:
    """ADR 0243: each open `decisions_required` row becomes a question to its owner through
    the one question channel (ADR 0206) — opened now, or queued until `target_stage` is
    live. A row already asked on this request (any status, by normalized text) is never
    asked again, so a resubmitted spec opens nothing new. `origin` lets the answer close
    the row on the spec and the sign check find what is still open."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        return
    asked = {
        _normalize_question_text(q.get("question"))
        for q, a in spec_decision_questions(conn, org_id, dossier_id)
        if not a or a["status"] != "withdrawn"
    }
    questions = []
    for r in open_rows:
        key = _normalize_question_text(r["question"])
        if key in asked:
            continue
        asked.add(key)
        question = {
            "question": r["question"],
            "persona": None if r["owner_persona"] == "unassigned" else r["owner_persona"],
            "target_stage": target_stage,
            "origin": SPEC_DECISION_ORIGIN,
            # spec phase-b/98 VD3/VD5: the person sees why it blocks, and the row's options.
            "why_blocks": r["why_blocks"],
        }
        if r.get("options"):
            question["options"] = r["options"]
        questions.append(question)
    if not questions:
        return
    open_now, deferred = split_questions_by_target_stage(dossier, questions, conn, org_id)
    if open_now:
        _open_planning_question_gates(
            conn, org_id, run_id, dossier_id, open_now,
            replay_action=None, replay_argv=None, stage=stage, asked_by=asked_by,
        )
    if deferred:
        queue_pending_stage_questions(
            conn, org_id, dossier_id, deferred,
            replay_action=None, replay_argv=None, stage=stage, asked_by=asked_by,
        )


def submit_plan(
    conn,
    org_id: str,
    identity: Optional[Identity],
    body: dict,
    *,
    check_only: bool = False,
    run_id: Optional[str] = None,
    analysis_only: bool = False,
) -> Optional[dict]:
    """ADR 0152 §3. `identity=None` is the system identity for an automatic trigger (a
    level-1 approval queueing level-2, a ticket ingress, a recycle replay) — those run on
    our servers (ADR 0149 §1) and are not a person drafting, so ADR 0151 §3's drafting
    check is skipped. Any other identity is checked as the `feature_spec` packet's owner
    (the Tech Lead slot or the admin, dossier claim first) — raises
    `agent_monitoring.api._helpers.DossierGateForbidden` otherwise, for the caller to map
    to `403`.

    `check_only=True` runs only that check and writes nothing, returning `None` (VD15) —
    the caller only wanted the 403-or-not answer, before it spends any model tokens.

    A writing call must name its subject — `dossier_id`, else `run_id` (the ticket-ingress,
    headless and CI shapes) — or it raises `ValueError` for the caller to map to `422`. A
    `check_only` call is exempt: it asks only the drafting-persona question.

    Otherwise returns `{"packet_id", "approval_id", "idempotent", "questions"}`.
    `packet_id`/`approval_id` are `None` when the submission carried **questions** and
    opened `planning_question` gates instead of a plan (VD2). A repeat with the same
    `submission_key` (in the same org, same subject) is idempotent: no new row, the
    existing ids returned, `idempotent=True`.

    `analysis_only=True` (unit U34, ADR 0217 §3, spec phase-b/77 VD3) writes the
    `feature_spec` packet as usual but opens no `feature_spec_build` gate — the packet is
    signed by a Domain Expert ratifying dossier section 12, not built from directly. In
    that case `approval_id` is `None` and `questions` is `None` (not the `False` a normal
    plan submission returns) — there is no gate here to answer either question about.
    """
    subject_type, subject_id = _subject(body)
    if identity is not None:
        _require_packet_owner(conn, org_id, "feature_spec", subject_type, subject_id, identity)
    if check_only:
        # Deliberately BEFORE the subject guard below: the `POST /api/jobs` pre-flight for
        # a ticket-ingress `plan` has no `--dossier-id` to pass and is only asking the
        # drafting-persona question, which needs no subject.
        return None

    if not subject_id:
        # `packets.subject_id` is NOT NULL, so a body naming neither subject used to reach
        # the insert and fail with an opaque IntegrityError. Refuse here instead — one
        # guard for every writing caller, rather than each one remembering the field.
        raise ValueError(
            "a plan submission must name its subject: 'dossier_id' for dossier-bound "
            "work, else 'run_id' for the ticket-ingress, headless and CI shapes"
        )

    submission_key = body.get("submission_key")
    existing = _existing_submission(conn, org_id, subject_type, subject_id, submission_key)
    if existing is not None:
        approval = _find_feature_spec_build_approval(conn, org_id, existing["id"])
        return {
            "packet_id": existing["id"],
            "approval_id": approval["id"] if approval else None,
            "idempotent": True,
            "questions": False,
        }

    questions = body.get("questions")
    if questions:
        # unit U16 (ADR 0197 §2): the producing stage, not the resolved approval type —
        # absent means "plan" (the only producer before this unit, no backfill).
        stage = body.get("stage", "plan")
        replay_action = body.get("replay_action")
        replay_argv = body.get("replay_argv") or []
        asked_by = identity.user_id if identity is not None else None
        # unit U36 (ADR 0218 §2/§3): a question about a stage strictly ahead of the
        # dossier's current live one is queued, not opened, until that stage goes live
        # (VD3). A headless/CI subject (`subject_type == "run"`, no dossier) has nothing
        # to consult for liveness — every question keeps opening now, unchanged.
        open_now, deferred = questions, {}
        if subject_type == "dossier":
            dossier = db.get_dossier(conn, org_id, subject_id)
            if dossier:
                open_now, deferred = split_questions_by_target_stage(dossier, questions, conn, org_id)
        if open_now:
            _open_planning_question_gates(
                conn, org_id, run_id, subject_id, open_now,
                replay_action=replay_action, replay_argv=replay_argv, stage=stage, asked_by=asked_by,
            )
        if deferred:
            queue_pending_stage_questions(
                conn, org_id, subject_id, deferred,
                replay_action=replay_action, replay_argv=replay_argv, stage=stage, asked_by=asked_by,
            )
        return {"packet_id": None, "approval_id": None, "idempotent": False, "questions": True}

    feature_spec = dict(body.get("feature_spec") or {})
    payload = {
        "summary": feature_spec.get("summary", ""),
        "acceptance_criteria": feature_spec.get("acceptance_criteria", []),
        "spec_markdown": feature_spec.get("spec_markdown", ""),
    }
    # unit A7 (VD4, VD7): omitted, never ""/[], when the agent produced nothing.
    if feature_spec.get("plain_summary"):
        payload["plain_summary"] = feature_spec["plain_summary"]
    if feature_spec.get("alternatives_considered"):
        payload["alternatives_considered"] = feature_spec["alternatives_considered"]
    # unit U21 (ADR 0208 §2, VD4/VD6): carried the same way as `plain_summary` — omitted,
    # never [], when the caller sent none.
    if feature_spec.get("risks"):
        payload["risks"] = feature_spec["risks"]
    # ADR 0247 (P5): the Design phase's own risks, a separate key from the carried `risks`.
    if feature_spec.get("design_risks"):
        payload["design_risks"] = feature_spec["design_risks"]
    # spec phase-b/92 (ADR 0252 §1, VD4): the Design run's evidence page, carried as sent — only the
    # Design phase sends one, and a re-run Design sends a fresh page (the supersede builds a new payload).
    if isinstance(feature_spec.get("evidence"), dict):
        payload["evidence"] = feature_spec["evidence"]
    # unit U13 (ADR 0190 §1/§2): the decision ledger, kept to its declared row shapes and
    # omitted, never []/null, when empty. An open row of the packet this one supersedes that
    # the re-draft neither lists nor closes is carried forward — a row only leaves the open
    # set by being cited closed (Review Note 3); the old packet itself is never edited.
    open_rows = _ledger_rows(feature_spec.get("decisions_required"), ("question", "owner_persona", "why_blocks"))
    closed_rows = _ledger_rows(
        feature_spec.get("decisions_verified"), ("question", "answer", "closed_by_persona", "origin_id"),
    )
    # ADR 0248 §3: a row the AI decided keeps `delegated_to_ai` (only when true) and `ai_choice`
    # (a string, "" when the model stated none) — `_ledger_rows` reduces to the required keys only.
    _verified_in = [
        r for r in (feature_spec.get("decisions_verified") if isinstance(feature_spec.get("decisions_verified"), list) else [])
        if isinstance(r, dict) and all(r.get(k) for k in ("question", "answer", "closed_by_persona", "origin_id"))
    ]
    for _row, _src in zip(closed_rows, _verified_in):
        if _src.get("delegated_to_ai") is True:
            _row["delegated_to_ai"] = True
            _row["ai_choice"] = str(_src.get("ai_choice") or "")
    # spec phase-b/98 VD3: an open row keeps its `options` (a non-empty list, as sent) beside
    # the required keys — the same pattern as `delegated_to_ai` above; on submit and on the carry.
    _open_keys = ("question", "owner_persona", "why_blocks")
    _with_options(open_rows, feature_spec.get("decisions_required"), _open_keys)
    if body.get("supersedes_packet_id"):
        prior = db.get_packet(conn, org_id, body["supersedes_packet_id"]) or {}
        seen = {r["question"] for r in open_rows + closed_rows}
        prior_rows = (prior.get("payload_json") or {}).get("decisions_required")
        carried = _ledger_rows(prior_rows, _open_keys)
        _with_options(carried, prior_rows, _open_keys)
        open_rows += [r for r in carried if r["question"] not in seen]
    if open_rows:
        payload["decisions_required"] = open_rows
    if closed_rows:
        payload["decisions_verified"] = closed_rows
    if subject_type == "dossier":
        # spec phase-b/60 (ADR 0189 §3c): the request's ledger rides the payload as structured
        # references — composed here from the rows, never client-supplied. Absent (not null/[])
        # when there are none.
        learnings = [
            {k: e[k] for k in ("event", "text", "origin_type", "origin_id", "author_persona", "created_at")}
            for e in reversed(db.list_dossier_learnings(conn, org_id, subject_id))
        ]
        if learnings:
            payload["dossier_learnings"] = learnings
    if submission_key:
        payload["submission_key"] = submission_key
    if body.get("context_version"):
        payload["context_version"] = body["context_version"]
    # spec phase-b/87 VD7 (ADR 0238): what the run read — brief, answers, learnings,
    # digests, repo docs, profile, code facts — each with its size or why it was left out.
    if body.get("context_manifest"):
        payload["context_manifest"] = body["context_manifest"]
    if body.get("replay_action") and body.get("replay_argv"):
        # unit D12 tasks/02: stashed on every feature_spec packet so a *future* recycle
        # of this one has something to replay.
        payload["_recycle_action"] = body["replay_action"]
        payload["_recycle_argv"] = body["replay_argv"]

    repo_connection_id = body.get("repo_connection_id")
    repo_connection_ids = [repo_connection_id] if repo_connection_id else None

    supersedes = body.get("supersedes_packet_id")
    if supersedes:
        old_approval = _find_feature_spec_build_approval(conn, org_id, supersedes)
        feature_spec_packet = db.supersede_packet(
            conn, org_id, supersedes, payload_json=payload, producer="agent", produced_by="feature_planning",
        )
        # `pending` (superseded before the Tech Lead looked at it) or `rejected`
        # (the ordinary sent-back-then-revised flow, ADR 0152 §6) both move to
        # `withdrawn` — an `approved` gate already signed the old packet and stays as
        # the historical record.
        if old_approval is not None and old_approval["status"] in ("pending", "rejected"):
            db.resolve_approval(
                conn, old_approval["id"], status="withdrawn",
                reason="superseded by a resubmitted plan", resolved_by=None,
            )
    else:
        feature_spec_packet = db.create_packet(
            conn, org_id,
            type="feature_spec", producer="agent", produced_by="feature_planning",
            subject_type=subject_type, subject_id=subject_id, payload_json=payload,
            repo_connection_ids=repo_connection_ids, status="draft",
        )

    if subject_type == "dossier":
        # unit U15 (ADR 0195 §1): one append, from this same call's own strings — never a
        # second summarization pass, never a second write path. Best-effort: a failure here
        # never fails the plan submission itself (ADR 0194 §2's fail-open contract extends
        # to every writer of the brief, not just the intake producer).
        try:
            entry = {
                "gate": "level_2" if repo_connection_id else "feature_spec",
                "text": _compose_feature_brief_entry_text(
                    conn, org_id, subject_id, payload,
                    repo_connection_id, body.get("handoff_packet_id"),
                ),
                "packet_id": feature_spec_packet["id"],
            }
            if run_id:
                entry["run_id"] = run_id
            if repo_connection_id:
                entry["repo_connection_id"] = repo_connection_id
            if body.get("handoff_packet_id"):
                entry["handoff_packet_id"] = body["handoff_packet_id"]
            db.append_dossier_feature_brief(conn, org_id, subject_id, entry)
        except Exception:  # noqa: BLE001 - fail-open (ADR 0194 §2)
            logger.warning("feature brief append failed for dossier %s", subject_id, exc_info=True)

    if subject_type == "dossier" and open_rows:
        _ask_spec_decisions(
            conn, org_id, run_id, subject_id, open_rows,
            target_stage="analysis" if analysis_only else "design",
            stage=body.get("stage", "plan"),
            asked_by=identity.user_id if identity is not None else None,
        )

    # unit U34 (ADR 0217 §3, spec phase-b/77 VD3): an Analysis-phase submission writes only
    # the `feature_spec` packet above — it is signed by a Domain Expert ratifying §12, not
    # a Tech Lead marking a build ready, so no `feature_spec_build` gate opens here.
    if analysis_only:
        return {
            "packet_id": feature_spec_packet["id"],
            "approval_id": None,
            "idempotent": False,
            "questions": None,
        }

    # ADR 0151 §1 (spec phase-d/30 VD7): the plan is the Tech Lead's to mark ready — the
    # dossier's Tech Lead claim, else the org `tech_lead` slot, else the earliest admin as
    # substitute (flagged on `patch_data`, the `cloud_change` shape).
    dossier = db.get_dossier(conn, org_id, subject_id) if subject_type == "dossier" and subject_id else None
    dossier_tech_lead = dossier_persona_claims(dossier).get("tech_lead") if dossier else None
    if dossier_tech_lead:
        assignee, assignee_is_substitute = dossier_tech_lead, False
    else:
        assignee, assignee_is_substitute = _resolve_org_persona_assignee(conn, org_id, "tech_lead")

    approval_payload = {
        "spec_markdown": payload["spec_markdown"],
        "task_file_content": body.get("task_file", ""),
        "repo_root": repo_connection_id or "",
        "request_summary": payload["summary"],
        "feature_spec_packet_id": feature_spec_packet["id"],
        "assignee_is_substitute": assignee_is_substitute,
        # unit U28 (ADR 0214 §1, spec phase-b/73 VD10): the §03 card's binding to the
        # `feature_spec` packet version this gate opened against — a re-cut spec supersedes
        # with a new packet id and a higher version, so an approve against the old version
        # is refused (`_require_current_gate_artifact`), never silently swapped underneath.
        "artifact_refs": [
            {"kind": "feature_spec", "id": feature_spec_packet["id"], "version": feature_spec_packet["version"]}
        ],
    }
    if payload.get("plain_summary"):
        approval_payload["plain_summary"] = payload["plain_summary"]
    # unit U13 (ADR 0190 §3): the mark-ready card reads this copy, so the ledger rides it too
    # — display only, nothing on the resolve path reads it (ADR 0039).
    for _k in ("decisions_verified", "decisions_required"):
        if payload.get(_k):
            approval_payload[_k] = payload[_k]
    if payload.get("alternatives_considered"):
        approval_payload["alternatives_considered"] = payload["alternatives_considered"]

    approval_id = db.create_feature_spec_build_approval(
        conn, run_id, json.dumps(approval_payload), persona="tech_lead", assigned_to=assignee,
        tenant_id=org_id,
    )
    notify_approval_created(
        "feature_spec_build", run_id, conn=conn, org_id=org_id, approval_id=approval_id,
    )
    return {
        "packet_id": feature_spec_packet["id"],
        "approval_id": approval_id,
        "idempotent": False,
        "questions": False,
    }


# unit U19 (VD9): how far back `answered_questions` looks — a module constant, not a setting.
ANSWERED_QUESTIONS_WINDOW_DAYS = 14


def ready_work(conn, org_id: str, identity: Identity) -> dict:
    """`GET /api/runtime/ready-work` (VD14, ADR 0152 §5) — for the calling person,
    scoped to the slots they hold (dossier assignment or org-scoped slot, ADR 0151 §2; an
    admin sees the whole org). Four lists:

    - **ready** — signed `feature_spec` packets with no successful `feature_build` run
      recorded against their id yet (Review Note 10 — computed from `runs`, never from
      approval status alone).
    - **sent_back** — `feature_spec_build` approvals `rejected` and not yet superseded,
      with the reason.
    - **waiting_on_tech_lead** — `feature_spec_build` still `pending` with its packet unsigned:
      the plan is drafted and waits for the Tech Lead to mark it ready (ADR 0245). Plans of
      a closed request appear in no list.
    - **fix_ready** — approved `code_correction_patch` items (`patch_data.ready_for_developer`,
      ADR 0153 §4) waiting to be applied.
    - **waiting_on_questions** — open `planning_question` gates assigned to the caller (an
      admin sees every open one). It filters on `assigned_to`, not on who asked.
    - **answered_questions** — (unit U19, VD9) one entry per question the caller asked
      (`patch_data.asked_by`) that was answered in the last `ANSWERED_QUESTIONS_WINDOW_DAYS`
      days. Not widened for an admin — `_mine()` is not used.
    - **asked_pending** — (spec phase-b/93 VD2, ADR 0252 §5) one entry per open
      `planning_question` the caller asked (`patch_data.asked_by`), with who holds it. No age
      limit. Not widened for an admin. The skill reads it once at the start of a run — no poll.
    """
    is_admin = db.get_org_role(conn, org_id, identity.user_id) == "admin"

    def _mine(assigned_to: Optional[str]) -> bool:
        if is_admin:
            return True
        return assigned_to is not None and assigned_to == identity.user_id

    ready: List[dict] = []
    sent_back: List[dict] = []
    fix_ready: List[dict] = []
    waiting_on_tech_lead: List[dict] = []
    waiting_on_questions: List[dict] = []
    answered_questions: List[dict] = []
    asked_pending: List[dict] = []
    members: Optional[Dict[str, str]] = None
    answered_since = datetime.now(timezone.utc) - timedelta(days=ANSWERED_QUESTIONS_WINDOW_DAYS)

    # The packet ids a succeeded `feature-build` run has already been recorded against —
    # read ONCE (2026-09-18). This used to be a full `list_runs` scan per approval, so a
    # route the runtime polls cost O(approvals x runs) table reads. Same answer, one pass.
    built_packet_ids = {
        run.get("packet_id")
        for run in db.list_runs(conn, org_id, limit=100000)
        if run.get("action") == "feature-build" and run.get("status") == "succeeded"
    }

    for approval in db.list_approvals(conn, org_id):
        if approval["type"] == "feature_spec_build":
            try:
                data = json.loads(approval.get("patch_data") or "{}")
            except (TypeError, ValueError):
                data = {}
            packet_id = data.get("feature_spec_packet_id")
            if not packet_id:
                continue
            packet = db.get_packet(conn, org_id, packet_id)
            if packet is None:
                continue
            # ADR 0245: a plan of a closed request is finished business, in no list.
            if packet["subject_type"] == "dossier":
                owner = db.get_dossier(conn, org_id, packet["subject_id"])
                if owner and owner.get("status") == "closed":
                    continue
            if approval["status"] == "pending" and packet["status"] != "signed":
                # Drafted and submitted, not yet marked ready by the Tech Lead (ADR 0245).
                if _mine(approval.get("assigned_to")):
                    waiting_on_tech_lead.append({
                        "packet_id": packet_id,
                        "approval_id": approval["id"],
                        "dossier_id": packet["subject_id"] if packet["subject_type"] == "dossier" else None,
                        "repo_connection_id": (packet.get("repo_connection_ids") or [None])[0],
                    })
                continue
            if approval["status"] == "rejected" and packet["status"] not in ("superseded", "withdrawn"):
                if _mine(approval.get("assigned_to")):
                    sent_back.append({
                        "packet_id": packet_id,
                        "approval_id": approval["id"],
                        "dossier_id": packet["subject_id"] if packet["subject_type"] == "dossier" else None,
                        "repo_connection_id": (packet.get("repo_connection_ids") or [None])[0],
                        "reason": approval.get("reason"),
                    })
                continue
            if packet["status"] != "signed":
                continue
            if not _mine(approval.get("assigned_to")):
                continue
            if packet_id not in built_packet_ids:
                ready.append({
                    "packet_id": packet_id,
                    "approval_id": approval["id"],
                    "dossier_id": packet["subject_id"] if packet["subject_type"] == "dossier" else None,
                    "repo_connection_id": (packet.get("repo_connection_ids") or [None])[0],
                })
        elif approval["type"] == "code_correction_patch" and approval["status"] == "approved":
            if not _mine(approval.get("assigned_to")):
                continue
            try:
                data = json.loads(approval.get("patch_data") or "{}")
            except (TypeError, ValueError):
                data = {}
            if data.get("ready_for_developer"):
                fix_ready.append({
                    "approval_id": approval["id"],
                    "dossier_id": None,
                    "repo_connection_id": None,
                })
        elif approval["type"] == "planning_question" and approval["status"] == "pending":
            try:
                data = json.loads(approval.get("patch_data") or "{}")
            except (TypeError, ValueError):
                data = {}
            if data.get("asked_by") == identity.user_id:
                if members is None:
                    members = {
                        m["user_id"]: " ".join(x for x in (m.get("first_name"), m.get("last_name")) if x)
                        or m.get("email")
                        for m in db.list_org_members(conn, org_id)
                    }
                assignee = approval.get("assigned_to")
                asked_pending.append({
                    "approval_id": approval["id"],
                    "dossier_id": data.get("dossier_id"),
                    "question": "\n".join(
                        str(q.get("text") or q.get("question") or "") for q in data.get("questions") or []
                    ),
                    "persona": approval.get("persona"),
                    "assigned_to": members.get(assignee, assignee) if assignee else None,
                })
            if not _mine(approval.get("assigned_to")):
                continue
            waiting_on_questions.append({
                "approval_id": approval["id"],
                "dossier_id": data.get("dossier_id"),
                "repo_connection_id": None,
            })

        elif approval["type"] == "planning_question" and approval["status"] == "approved":
            try:
                data = json.loads(approval.get("patch_data") or "{}")
                resolved_at = datetime.fromisoformat(approval["resolved_at"])
            except (TypeError, ValueError):
                continue
            if resolved_at.tzinfo is None:
                resolved_at = resolved_at.replace(tzinfo=timezone.utc)
            if data.get("asked_by") != identity.user_id or resolved_at < answered_since:
                continue
            answers = data.get("answers") or []
            for i, q in enumerate(data.get("questions") or []):
                answered_questions.append({
                    "approval_id": approval["id"],
                    "dossier_id": data.get("dossier_id"),
                    "stage": data.get("stage"),
                    "question": q.get("text") or q.get("question"),
                    "answer": answers[i] if i < len(answers) else None,
                })

    return {
        "ready": ready,
        "sent_back": sent_back,
        "fix_ready": fix_ready,
        "waiting_on_tech_lead": waiting_on_tech_lead,
        "waiting_on_questions": waiting_on_questions,
        "answered_questions": answered_questions,
        "asked_pending": asked_pending,
    }
