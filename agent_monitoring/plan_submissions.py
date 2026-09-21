"""The one server helper behind both `POST /api/runtime/plan-submissions` and the
hosted planning path (`agent_core/cli/plan_build.py::_run_feature_planning`) — unit
R19, ADR 0152 §3-§7, ADR 0151 §3, spec phase-d/30 `tasks/07` (VD13/VD14/VD15).

A plan submitted from the app and one submitted by Claude Code create the exact same
`feature_spec` packet / `feature_spec_build` approval shape, through this one function —
never two copies (ADR 0149 §3).
"""
import json
import re
from typing import Dict, List, Optional

from agent_monitoring import db
from agent_monitoring.api._helpers import (
    Identity,
    LEVEL_1_ELIGIBLE_PERSONAS,
    _require_packet_owner,
    _resolve_org_persona_assignee,
    dossier_persona_claims,
    dossier_required_personas,
)
from agent_monitoring.notifications import notify_approval_created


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


def _link_duplicate_questions(open_rows: List[dict], persona_questions: List[dict]) -> Optional[dict]:
    """The open `planning_question` approval on the same dossier whose questions equal
    **every** question of this group (normalized), as `{duplicates_approval_id,
    duplicates_question_index}` — one source index per new question, so its answers can be
    copied across. Anything short of a full match links nothing (conservative: copying an
    answer to a question that was not asked would be worse than asking twice)."""
    wanted = [_normalize_question_text(q.get("question")) for q in persona_questions]
    for row in open_rows:
        theirs = [
            _normalize_question_text(q.get("question"))
            for q in (json.loads(row["patch_data"] or "{}").get("questions") or [])
        ]
        if wanted and all(w and w in theirs for w in wanted):
            return {
                "duplicates_approval_id": row["id"],
                "duplicates_question_index": [theirs.index(w) for w in wanted],
            }
    return None


def _open_planning_question_gates(
    conn,
    org_id: str,
    run_id: Optional[str],
    dossier_id: str,
    questions: List[dict],
    *,
    replay_action: Optional[str],
    replay_argv: Optional[List[str]],
) -> None:
    """Unit D16 (ADR 0108 §1/§2, VD2/VD4/VD8/VD9) — moved here from `plan_build.py`
    (unit R19 tasks/07, VD13), not copied: this is the only place a `planning_question`
    gate opens. One approval per **distinct persona present** among `questions` — never
    one for all of them, never one per question (VD2). Assignment follows the same
    fallback `_maybe_open_closing_gate` already runs (VD4): the ratified persona's own
    claim; else an eligible `level_1_decision` signer's claim (`LEVEL_1_ELIGIBLE_PERSONAS`);
    else unassigned, for an org admin to resolve as tier-1b substitute. `approvals.persona`
    always records the *question's* target persona (which may be unset), never the
    fallback signer. `replay_action`/`replay_argv` are stashed on `patch_data` verbatim."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    persona_claims = dossier_persona_claims(dossier)
    ratified = set(dossier_required_personas(dossier)["ratified"] or [])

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

    groups: Dict[Optional[str], List[dict]] = {}
    for q in questions:
        groups.setdefault(q.get("persona"), []).append(q)

    for persona, persona_questions in groups.items():
        assigned_to = None
        if persona and persona in ratified and persona_claims.get(persona):
            assigned_to = persona_claims[persona]
        else:
            for candidate in LEVEL_1_ELIGIBLE_PERSONAS:
                if persona_claims.get(candidate):
                    assigned_to = persona_claims[candidate]
                    break
        payload = {
            "dossier_id": dossier_id,
            "round": round_number,
            "questions": persona_questions,
            # namespaced distinct from D12's `_recycle_action`/`_recycle_argv`.
            "planning_replay_action": replay_action,
            "planning_replay_argv": list(replay_argv or []),
        }
        payload.update(_link_duplicate_questions(open_rows, persona_questions) or {})
        approval_id = db.create_planning_question_approval(
            conn, run_id, json.dumps(payload), persona=persona, assigned_to=assigned_to,
            tenant_id=org_id,
        )
        notify_approval_created(
            "planning_question", run_id, conn=conn, org_id=org_id, approval_id=approval_id,
        )


def _ledger_rows(rows, keys: tuple) -> list:
    """Decision-ledger rows reduced to exactly `keys` (string values); anything malformed is dropped."""
    return [
        {k: str(r[k]) for k in keys}
        for r in (rows if isinstance(rows, list) else [])
        if isinstance(r, dict) and all(r.get(k) for k in keys)
    ]


def submit_plan(
    conn,
    org_id: str,
    identity: Optional[Identity],
    body: dict,
    *,
    check_only: bool = False,
    run_id: Optional[str] = None,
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
        _open_planning_question_gates(
            conn, org_id, run_id, subject_id, questions,
            replay_action=body.get("replay_action"),
            replay_argv=body.get("replay_argv") or [],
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
    # unit U13 (ADR 0190 §1/§2): the decision ledger, kept to its declared row shapes and
    # omitted, never []/null, when empty. An open row of the packet this one supersedes that
    # the re-draft neither lists nor closes is carried forward — a row only leaves the open
    # set by being cited closed (Review Note 3); the old packet itself is never edited.
    open_rows = _ledger_rows(feature_spec.get("decisions_required"), ("question", "owner_persona", "why_blocks"))
    closed_rows = _ledger_rows(
        feature_spec.get("decisions_verified"), ("question", "answer", "closed_by_persona", "origin_id"),
    )
    if body.get("supersedes_packet_id"):
        prior = db.get_packet(conn, org_id, body["supersedes_packet_id"]) or {}
        seen = {r["question"] for r in open_rows + closed_rows}
        open_rows += [
            r for r in _ledger_rows((prior.get("payload_json") or {}).get("decisions_required"),
                                    ("question", "owner_persona", "why_blocks"))
            if r["question"] not in seen
        ]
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


def ready_work(conn, org_id: str, identity: Identity) -> dict:
    """`GET /api/runtime/ready-work` (VD14, ADR 0152 §5) — for the calling person,
    scoped to the slots they hold (dossier assignment or org-scoped slot, ADR 0151 §2; an
    admin sees the whole org). Four lists:

    - **ready** — signed `feature_spec` packets with no successful `feature_build` run
      recorded against their id yet (Review Note 10 — computed from `runs`, never from
      approval status alone).
    - **sent_back** — `feature_spec_build` approvals `rejected` and not yet superseded,
      with the reason.
    - **fix_ready** — approved `code_correction_patch` items (`patch_data.ready_for_developer`,
      ADR 0153 §4) waiting to be applied.
    - **waiting_on_questions** — the caller's own submissions with open `planning_question`
      gates.
    """
    is_admin = db.get_org_role(conn, org_id, identity.user_id) == "admin"

    def _mine(assigned_to: Optional[str]) -> bool:
        if is_admin:
            return True
        return assigned_to is not None and assigned_to == identity.user_id

    ready: List[dict] = []
    sent_back: List[dict] = []
    fix_ready: List[dict] = []
    waiting_on_questions: List[dict] = []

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
            if not _mine(approval.get("assigned_to")):
                continue
            try:
                data = json.loads(approval.get("patch_data") or "{}")
            except (TypeError, ValueError):
                data = {}
            waiting_on_questions.append({
                "approval_id": approval["id"],
                "dossier_id": data.get("dossier_id"),
                "repo_connection_id": None,
            })

    return {
        "ready": ready,
        "sent_back": sent_back,
        "fix_ready": fix_ready,
        "waiting_on_questions": waiting_on_questions,
    }
