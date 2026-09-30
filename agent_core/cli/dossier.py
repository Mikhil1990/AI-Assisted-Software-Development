"""agent-cli open-dossier and auto-persona-decision (unit S6, ADR 0053)."""
import argparse
import contextlib
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.onboarding import RepoOnboarder
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_pr_connection_id,
)
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, truncate_diff
from agent_monitoring import db as monitoring_db
from agent_monitoring import request_heading
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
def cmd_open_dossier(args: argparse.Namespace) -> int:
    """Open a Feature Dossier product-scoped (spec phase-b/49, ADR 0176). The default path
    clones nothing, maps nothing and calls no model for the sections: 01/03/12 are already
    derived product-scoped, so they are marked for review against the stored rows, and 10/11
    wait for a PR. Only when a PR is given is *that PR's own connection* cloned per run
    (R19) for its diff, Incident Learning + Change Impact and the blast-radius score.
    Section 10 (Feature Build evidence) is never re-run here; it is looked up from a prior
    successful `build` run for the same PR.
    """
    org_id = args.org_id
    dossier_id = args.dossier_id
    pr_url = args.pr_url
    pr_connection_id = getattr(args, "pr_connection_id", None)

    def get_state() -> dict:
        conn = monitoring_db.get_connection()
        try:
            return json.loads(monitoring_db.get_dossier(conn, org_id, dossier_id)["sections_json"])
        finally:
            conn.close()

    def persist_state(state: dict) -> None:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.update_dossier_sections(conn, org_id, dossier_id, state)
        finally:
            conn.close()

    state = get_state()

    # unit D15 (ADR 0104 §2/§3): the dossier's own human-set kind/write-up (`0047`).
    conn = monitoring_db.get_connection()
    try:
        _dossier_row = monitoring_db.get_dossier(conn, org_id, dossier_id)
        _org = monitoring_db.get_org(conn, org_id)
        product_label = (_org or {}).get("name") or "Product"
        connections = monitoring_db.list_repo_connections(conn, org_id)
    finally:
        conn.close()
    _work_kind = _dossier_row.get("work_kind")
    _request_text = _dossier_row.get("request_text")

    def _finish_failed(run_id: str, context: ContextBus, reason: str) -> int:
        finish_run_record(run_id, status="failed", context=context, error=reason)
        print(f"error: {reason}", file=sys.stderr)
        return 1

    # The PR path: re-verify the resolution here (never a fallback to another connection).
    pr_ref = None
    if pr_url:
        try:
            pr_ref = parse_pr_url(pr_url)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if not pr_connection_id or resolve_pr_connection_id(connections, pr_ref.full_name) != pr_connection_id:
            print(f"error: no connected repository matches {pr_ref.full_name}", file=sys.stderr)
            return 1

    repo_label = pr_ref.full_name if pr_ref else product_label
    pr_number = pr_ref.number if pr_ref else 0
    diff = ""
    modified_files: List[str] = []
    pr_metadata: dict = {}
    context = ContextBus(git_diff="", modified_files=[], metadata={})

    with contextlib.ExitStack() as clone_stack:
        clone_dir: Optional[Path] = None
        if pr_ref:
            try:
                from agent_core.cli import _clone
                clone_dir = clone_stack.enter_context(_clone.per_run_checkout(org_id, pr_connection_id))
                RepoOnboarder()._generate_map(clone_dir, "src")
                diff, modified_files, pr_metadata = fetch_pr_diff(pr_ref, repo_path=clone_dir)
            except Exception as exc:
                state = {k: "error" for k in state}
                persist_state(state)
                print(f"error: {redact_git_output(str(exc))}", file=sys.stderr)
                return 1
            diff = truncate_diff(diff)
            context = ContextBus(
                git_diff=diff, modified_files=modified_files, metadata={"repo_root": str(clone_dir)}
            )
            # Blast radius comes from *this* clone's map (VD5); deterministic, no LLM call.
            ProductUnderstandingAgent().execute(context)

        state["01"] = "pending_review"
        state["03"] = "pending_review"
        state["12"] = "pending_review"
        persist_state(state)

        # unit U15 (ADR 0194 §1): the brief's `drafted_run_id` names the run that drafted
        # it, so the run record starts here — before the fail-open passes below, which is
        # otherwise a no-op reordering (nothing between here and its old position at the
        # bottom of this block depends on run ordering).
        run_record = start_run_record(
            tenant_id=org_id,
            repo=repo_label,
            pr_number=pr_number,
            action="open-dossier",
            initiated_by=_resolve_initiated_by(args, clone_dir or Path.cwd()),
        )
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.set_dossier_primary_run_id(conn, org_id, dossier_id, run_record.run_id)
            # Spec 09 task 03 (D8 / ADR 0049): link this run to the dossier's bound session.
            _session = monitoring_db.get_session_by_dossier_id(conn, org_id, dossier_id)
            if _session:
                monitoring_db.add_run_to_session(conn, _session["id"], run_record.run_id)
        finally:
            conn.close()

        # Spec phase-b/57 (ADR 0185 §2 amendment): mark the sign-off order AND the required-
        # persona set "being computed" the instant `primary_run_id` lands — the same instant
        # `_approve_level_1_decision`'s guards start allowing scope to be approved. Without
        # this, a fast approval can race ahead of `_compute_and_store_required_personas` (an
        # LLM call, tens of seconds) and `_compute_and_store_signoff_order` below and
        # ratify with an empty/wrong persona set, or fall this dossier through to the legacy
        # sequencing branch — observed in prod on dossier 1d2139ff-a859-48db-a5f0-527be1ff0f93
        # (the order race) and confirmed by the owner for the persona race the same way (the
        # "Approve scope · ask 0 people" screen, before the suggestion landed).
        from agent_monitoring.api._helpers import merge_dossier_meta

        conn = monitoring_db.get_connection()
        try:
            merge_dossier_meta(
                conn, org_id, dossier_id,
                {"sequence_pending": True, "required_personas_pending": True},
            )
        finally:
            conn.close()

        # unit D10 (ADR 0100 §1): over-inclusive required-persona set for the architect to
        # ratify at the level-1 gate. Best-effort; opens no gate. unit U15 (ADR 0194 §2):
        # the same call also drafts the feature brief.
        _feature_desc = " — ".join(
            p for p in (
                pr_metadata.get("title"),
                repo_label,
                pr_url or None,
                ("touches: " + ", ".join(modified_files[:30])) if modified_files else None,
            ) if p
        ) or repo_label
        _suggestion_error, _brief_error = _compute_and_store_required_personas(
            org_id=org_id, dossier_id=dossier_id, feature_description=_feature_desc,
            context=context, work_kind=_work_kind, request_text=_request_text,
            run_id=run_record.run_id, initiated_by=run_record.initiated_by,
        )

        # Spec phase-b/57 (ADR 0185 §2), narrowed by spec phase-b/82 (ADR 0220 §5): mark the
        # request sequenced — the stages decide the order, no model call.
        _compute_and_store_signoff_order(org_id=org_id, dossier_id=dossier_id)

        # Spec phase-b/55 (ADR 0183 §3): the request's short heading. Fail-open, like the
        # persona pass — a failure keeps the intake fallback and never fails the run.
        _heading, _heading_error = _compute_and_store_heading(
            org_id=org_id, dossier_id=dossier_id, work_kind=_work_kind, request_text=_request_text,
        )

        # Spec phase-b/54 (ADR 0182 §3): the report opens with the request it is for.
        _report_header = f"Request ({_work_kind}): {_request_text}"
        if pr_url:
            _report_header += f"\nPR: {pr_url}"
        _report_header += "\n\n"
        _report_footer = (
            f"\n\npersona suggestion failed: {_suggestion_error} — ratify by hand"
            if _suggestion_error else ""
        )
        _report_footer += (
            f"\n\nheading failed: {_heading_error} — the fallback heading stands"
            if _heading_error else (f"\n\nheading: {_heading} (written by the model)" if _heading else "")
        )
        _report_footer += (
            f"\n\nfeature brief failed: {_brief_error} — the brief stays absent"
            if _brief_error else ""
        )

        if not pr_ref:
            # unit U14 (ADR 0192 §4): §11's text is product-scoped from mirrored incidents
            # (ADR 0136 §1) — nothing about it needs a PR, so it opens `pending_review` like
            # §12 rather than parking at `waiting_for_pr` forever. §10's build evidence
            # genuinely needs a PR, so it keeps waiting.
            state["11"] = "pending_review"
            state["10"] = "waiting_for_pr"
            persist_state(state)
            finish_run_record(
                run_record.run_id, status="succeeded", context=context,
                report=(
                    _report_header
                    + "No PR given: sections 01/03/11/12 are read from the product's stored, "
                    "product-scoped rows (no repository was cloned); 10 waits for a PR's build "
                    "evidence."
                    + _report_footer
                ),
            )
            # unit D10 (ADR 0100 §3): persona gates open on level-1 approval, not here.
            print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
            return 0

        IncidentLearningAgent().execute(context)

        config = load_config(clone_dir)
        if not config_has_credentials(config):
            state["11"] = "error"
            persist_state(state)
            return _finish_failed(run_record.run_id, context, "LLM API key not found")

        cia_agent = ChangeImpactAnalysisAgent(build_llm_client(load_config(clone_dir, agent="change_impact")))
        cia_agent.execute(context)
        state["11"] = "pending_review"
        persist_state(state)

        # Unit D12 tasks/03 (ADR 0102 §4): the advisory RICE row's first version — Impact is
        # partly derived from this run's `BlastRadiusScore`, read in-process.
        _blast_for_score = (
            context.product_understanding.blast_radius_score
            if context.product_understanding
            else None
        )
        from agent_monitoring import feature_score

        _fs_conn = monitoring_db.get_connection()
        try:
            feature_score.rescore(
                _fs_conn, org_id, dossier_id,
                created_by="system:change_impact",
                blast_radius_score=_blast_for_score.model_dump() if _blast_for_score else None,
            )
        finally:
            _fs_conn.close()

        # Sections 11 and 10 baseline rows are derived product-scoped, never here (gap G4b,
        # ADR 0136 §1/§2); the dossier's own `state["11"]`/`state["10"]` is its per-PR work
        # state and is unrelated.

        # Section 10's evidence: an existing successful Feature Build run against this PR —
        # never re-invoked. `pr_number` is the only reliable join key (`runs.repo` is not a
        # consistent identifier across call sites). Hosted or native build alike (ADR 0216
        # correction 2026-09-30 (b)).
        from agent_monitoring.api._helpers import FEATURE_BUILD_ACTIONS

        conn = monitoring_db.get_connection()
        try:
            build_runs = [
                r for r in monitoring_db.list_runs(conn, org_id, status="succeeded", limit=200)
                if r.get("action") in FEATURE_BUILD_ACTIONS and r.get("pr_number") == pr_number
            ]
        finally:
            conn.close()
        state["10"] = "pending_review" if build_runs else "waiting_for_build"
        persist_state(state)

        report = _report_header + (context.change_impact_report or "No change impact report generated.") + _report_footer
        finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)
        print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
        return 0


def _compute_and_store_required_personas(
    *,
    org_id: str,
    dossier_id: str,
    feature_description: str,
    context: ContextBus,
    work_kind: Optional[str] = None,
    request_text: Optional[str] = None,
    run_id: Optional[str] = None,
    initiated_by: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """unit D10 (ADR 0100 §1): compute the over-inclusive required-persona set (Product
    Understanding, class-A LLM) and store it on the dossier for the architect to ratify at
    the existing `level_1_decision` gate.

    **Product-scoped inputs (spec phase-b/49 VD6):** the product profile, the mirrored docs
    of every connected repo (`product_import._load_product_inputs`, no second loader) and
    every connection's stored repo profile — never one connection's slice.

    **Best-effort**: a missing model or a transport error leaves an empty proposed set and
    never blocks opening the dossier. It opens **no** gate itself. Returns
    ``(suggestion_error, brief_error)`` (also stored as `suggestion_error`/`brief_error`,
    spec phase-b/54 ADR 0182 §3 / spec phase-b/65 ADR 0194 §2).

    ``work_kind``/``request_text`` (D15, ADR 0104) are seeds for the prompt, never a rule.

    unit U15 (ADR 0194 §2): the same call also drafts the FEATURE BRIEF — its half of the
    reply is parsed and stored **independently** of the persona set above; a malformed
    brief never discards a well-formed persona set, and vice versa (spec phase-b/65 Review
    Note 2). ``run_id`` names the run that drafted it, stored as `drafted_run_id`.

    unit U19 (ADR 0206 §1, VD6): every `decisions_needed` item carrying both `persona` and
    `kind` opens a `planning_question` gate at intake, right after the brief is stored — the
    only opening path, `_open_planning_question_gates` itself, called with `stage="intake"`.
    Fails open per-item and never over the whole brief (Review Note 3): any exception is
    caught, recorded as `intake_question_error` on the dossier's meta, and this function
    still returns normally. ``initiated_by`` is the run's `initiated_by`, threaded through
    as VD9's `asked_by`.

    unit U33 (ADR 0217 §1/§2, spec phase-b/76 VD1–VD3): the same call also proposes a
    `stage_path` (which of `REQUEST_STAGES`'s seven keys this request needs) and,
    independently, a `kind_suggestion`. **VD2 is the one place `stage_path` differs from
    every sibling field on this call**: an empty or unparseable `stage_path` is not a legal
    stored answer — it is stored as `list(REQUEST_STAGES)` (the full path), never the empty
    list `compute_required_personas` itself may have returned on a parse failure."""
    from agent_core.agents.product_import import _load_product_inputs
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION
    from agent_monitoring.api._helpers import REQUEST_STAGES, merge_dossier_meta, store_dossier_proposed_personas

    proposed: list = []
    over_inclusive = False
    note = None
    suggestion_error: Optional[str] = None
    brief: Optional[dict] = None
    brief_error: Optional[str] = None
    terms: list = []
    terms_error: Optional[str] = None
    constraints: list = []
    constraints_error: Optional[str] = None
    ux_intent: list = []
    ux_intent_error: Optional[str] = None
    stage_path: list = []
    stage_path_error: Optional[str] = None
    suggested_kind: Optional[str] = None
    suggested_kind_reason: Optional[str] = None
    kind_suggestion_error: Optional[str] = None
    try:
        config = load_config(Path.cwd(), agent="product_understanding")
        if not config_has_credentials(config):
            suggestion_error = "no LLM credentials configured"
            brief_error = "no LLM credentials configured"
            terms_error = "no LLM credentials configured"
            constraints_error = "no LLM credentials configured"
            ux_intent_error = "no LLM credentials configured"
            stage_path_error = "no LLM credentials configured"
            kind_suggestion_error = "no LLM credentials configured"
        else:
            conn = monitoring_db.get_connection()
            try:
                org = monitoring_db.get_org(conn, org_id)
                product = monitoring_db.get_or_create_org_product_profile(
                    conn, org_id, name=(org or {}).get("name") or "Product",
                    ontology_version=CURRENT_ONTOLOGY_VERSION,
                )
                mirrored = _load_product_inputs(conn, org_id, product["id"])
                repo_profiles = [
                    {
                        "repository": c.get("remote_url"),
                        "repo_profile": (
                            monitoring_db.get_repo_connection_repo_profile(conn, org_id, c["id"]) or {}
                        ).get("repo_profile"),
                    }
                    for c in monitoring_db.list_repo_connections(conn, org_id)
                ]
            finally:
                conn.close()
            result = ProductUnderstandingAgent(llm_client=build_llm_client(config)).compute_required_personas(
                feature_description,
                product_profile=product,
                mirrored_docs=mirrored,
                repo_profile=repo_profiles,
                work_kind=work_kind,
                request_text=request_text,
            )
            proposed = result["required_personas"]
            over_inclusive = result["over_inclusive"]
            note = result["over_inclusive_note"]
            brief = result.get("brief")
            brief_error = result.get("brief_error")
            terms = result.get("terms") or []
            terms_error = result.get("terms_error")
            constraints = result.get("constraints") or []
            constraints_error = result.get("constraints_error")
            ux_intent = result.get("ux_intent") or []
            ux_intent_error = result.get("ux_intent_error")
            stage_path = result.get("stage_path") or []
            stage_path_error = result.get("stage_path_error")
            suggested_kind = result.get("suggested_kind")
            suggested_kind_reason = result.get("suggested_kind_reason")
            kind_suggestion_error = result.get("kind_suggestion_error")
    except Exception as exc:  # noqa: BLE001 - never blocks dossier open
        logger.warning("required-persona computation skipped during dossier open: %s", exc)
        suggestion_error = str(exc) or type(exc).__name__
        if brief_error is None:
            brief_error = suggestion_error
        if terms_error is None:
            terms_error = suggestion_error
        if constraints_error is None:
            constraints_error = suggestion_error
        if ux_intent_error is None:
            ux_intent_error = suggestion_error
        if stage_path_error is None:
            stage_path_error = suggestion_error
        if kind_suggestion_error is None:
            kind_suggestion_error = suggestion_error

    conn = monitoring_db.get_connection()
    try:
        store_dossier_proposed_personas(
            conn, org_id, dossier_id,
            proposed=proposed, over_inclusive=over_inclusive, over_inclusive_note=note,
            suggestion_error=suggestion_error,
        )
        # Spec phase-b/54 (ADR 0182 §1): the gate opened at submission with an empty set;
        # refresh it while it is still pending (a resolved gate is never rewritten).
        monitoring_db.refresh_level_1_dispatch_personas(
            conn, org_id, dossier_id,
            {
                "proposed": list(proposed or []),
                "over_inclusive": bool(over_inclusive),
                "over_inclusive_note": note,
                "suggestion_error": suggestion_error,
            },
        )
        # unit U15 (ADR 0194 §2): stored independently of the persona set above — a
        # failure here never touches `proposed`/`over_inclusive`/`suggestion_error`.
        if brief is not None:
            from datetime import datetime, timezone

            monitoring_db.set_dossier_feature_brief(
                conn, org_id, dossier_id,
                {
                    "version": 1,
                    "drafted_at": datetime.now(timezone.utc).isoformat(),
                    "drafted_run_id": run_id,
                    "meaning": brief["meaning"],
                    "touches": brief["touches"],
                    "decisions_needed": brief["decisions_needed"],
                    "sources": brief["sources"],
                    "appends": [],
                },
            )
            # unit U19 (ADR 0206 §1, VD6): a tagged decision opens the same one question
            # channel every other stage uses — never a second path, and never at the cost
            # of the brief already stored above.
            try:
                from agent_monitoring.api._helpers import (
                    queue_pending_stage_questions,
                    split_questions_by_target_stage,
                )
                from agent_monitoring.plan_submissions import _open_planning_question_gates

                _questions = [
                    {
                        "question": d["question"],
                        "persona": d["persona"],
                        "kind": d["kind"],
                        "target_stage": d.get("target_stage") or "intake",
                        **({"options": d["options"]} if d.get("options") else {}),
                    }
                    for d in (brief["decisions_needed"] or [])
                    if d.get("persona") and d.get("kind")
                ]
                if _questions:
                    # unit U36 (ADR 0218 §2/§3): a decisions_needed item tagged to a stage
                    # strictly ahead of "intake" (the LLM may name one) is queued instead
                    # of opened, mirroring every other producer's caller.
                    _intake_dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
                    _open_now, _deferred = (
                        split_questions_by_target_stage(_intake_dossier, _questions, conn, org_id)
                        if _intake_dossier else (_questions, {})
                    )
                    if _open_now:
                        _open_planning_question_gates(
                            conn, org_id, run_id, dossier_id, _open_now,
                            replay_action=None, replay_argv=None, stage="intake",
                            asked_by=initiated_by,
                        )
                    if _deferred:
                        queue_pending_stage_questions(
                            conn, org_id, dossier_id, _deferred,
                            replay_action=None, replay_argv=None, stage="intake",
                            asked_by=initiated_by,
                        )
            except Exception as _intake_exc:  # noqa: BLE001 - never costs the brief
                merge_dossier_meta(
                    conn, org_id, dossier_id,
                    {"intake_question_error": f"{type(_intake_exc).__name__}: {_intake_exc}"},
                )
        merge_dossier_meta(conn, org_id, dossier_id, {"brief_error": brief_error})
        # unit U24 (ADR 0212 §4, spec phase-b/73 VD1): stored independently of the persona
        # set and brief above — a failure here never touches either.
        merge_dossier_meta(conn, org_id, dossier_id, {"terms": terms or [], "terms_error": terms_error})
        # unit U25 (ADR 0212 §4, spec phase-b/73 VD5): a fourth and fifth independent
        # half, stored the same way — never touching the writes above on failure.
        merge_dossier_meta(
            conn, org_id, dossier_id,
            {"constraints": constraints or [], "constraints_error": constraints_error},
        )
        merge_dossier_meta(
            conn, org_id, dossier_id,
            {"ux_intent": ux_intent or [], "ux_intent_error": ux_intent_error},
        )
        # unit U33 (ADR 0217 §1, spec phase-b/76 VD2): fail-open to the FULL path, not an
        # empty one — an empty/unparseable stage_path would make every stage's gate look
        # unreachable, unlike every other side-channel on this call. Enforced here, at
        # storage, not inside `compute_required_personas` itself.
        _valid_stage_path = bool(stage_path) and not stage_path_error
        merge_dossier_meta(
            conn, org_id, dossier_id,
            {"stage_path": {
                "proposed": stage_path if _valid_stage_path else list(REQUEST_STAGES),
                "suggestion_error": stage_path_error,
            }},
        )
        # unit U33 (ADR 0217 §1, VD3/VD4): stored independently of `stage_path` and every
        # other half above — a failure in one never blocks or blanks the other.
        merge_dossier_meta(
            conn, org_id, dossier_id,
            {"kind_suggestion": {
                "suggested": suggested_kind,
                "reason": suggested_kind_reason,
                "error": kind_suggestion_error,
            }},
        )
    finally:
        conn.close()
    return suggestion_error, brief_error


_HEADING_SYSTEM_PROMPT = (
    "You write the heading of a work request. Reply with ONLY a few words (at most 8) that "
    "name what is being asked for — no kind prefix, no quotes, no trailing full stop."
)


def _compute_and_store_signoff_order(*, org_id: str, dossier_id: str) -> None:
    """Mark this request as sequenced (spec phase-b/57's `sequence` meta — its presence is the
    flag `stored_signoff_order` reads) and clear `sequence_pending` in the same write, so the
    level-1 race guard (`signoff_order_pending`) still closes. Spec phase-b/82 (ADR 0220 §5,
    owner ruling 2026-09-27): the stages set who signs when, so the LLM ordering pass ADR 0185
    §2 ran here is gone — the default order is stored only as the flag, never read for order."""
    from agent_monitoring.api._helpers import _SIGNOFF_ORDER, merge_dossier_meta

    conn = monitoring_db.get_connection()
    try:
        merge_dossier_meta(
            conn, org_id, dossier_id,
            {"sequence": list(_SIGNOFF_ORDER), "sequence_error": None, "sequence_pending": False},
        )
    finally:
        conn.close()


def _compute_and_store_heading(
    *, org_id: str, dossier_id: str, work_kind: Optional[str], request_text: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    """Spec phase-b/55 (ADR 0183 §3): replace the intake fallback heading with a few words
    from the model. Clone-free; config resolves worker-side. **Fail-open**: returns
    ``(heading, None)`` on success, ``(None, reason)`` otherwise — the reason is stored as
    `heading_error` in the dossier's meta (the `suggestion_error` shape, ADR 0182 §3) and the
    fallback stands. The kind prefix is deterministic (`request_heading`), never the model's."""
    heading: Optional[str] = None
    error: Optional[str] = None
    try:
        config = load_config(Path.cwd(), agent="product_understanding")
        if not config_has_credentials(config):
            error = "no LLM credentials configured"
        else:
            raw = build_llm_client(config).call(_HEADING_SYSTEM_PROMPT, (request_text or "")[:4000])
            heading = request_heading.model_heading(work_kind, raw)
            if not heading:
                error = "the model returned no heading"
    except Exception as exc:  # noqa: BLE001 - never blocks dossier open
        logger.warning("heading generation skipped during dossier open: %s", exc)
        error = str(exc) or type(exc).__name__

    from agent_monitoring.api._helpers import merge_dossier_meta

    conn = monitoring_db.get_connection()
    try:
        if heading:
            monitoring_db.set_dossier_title(conn, org_id, dossier_id, heading)
        merge_dossier_meta(conn, org_id, dossier_id, {"heading_error": error})
    finally:
        conn.close()
    return heading, error


# unit D10 (ADR 0100 §3): `_enqueue_auto_decision_if_delegated` was removed with the
# dossier-creation gate opening. Persona gates now open in `_approve_level_1_decision`
# (hosted), which calls `agent_monitoring.api._helpers._enqueue_auto_persona_decision` —
# the single auto-coverage enqueue path. Auto coverage narrows in reach (only a ratified
# persona), not in mechanism (ADR 0053 unchanged).


# --- unit S6: admin-enabled auto persona coverage (ADR 0053 §4) --------------

# `feature_scope` (§01) and `feature_spec` (§01+§03) read the *product* baseline, which is
# product-scoped and correctly derived — unchanged by gap G4b.
#
# `test_coverage` is deliberately **absent**, not repointed at another section (VD6). It
# read the product §10 row, which ADR 0136 §2 stopped deriving; its context now comes from
# *that dossier's own* build evidence attached to the gate itself
# (`_helpers._test_coverage_build_evidence`, ADR 0073's shape) — see
# `_auto_persona_gate_context` below. Spec phase-d/29 `tasks/03`, 2026-09-15.
_AUTO_PERSONA_GATE_SECTIONS = {
    "feature_scope": ("01",),
    "feature_spec": ("01", "03"),
}

_AUTO_PERSONA_MANDATE = {
    "business_stakeholder": (
        "the Business Stakeholder — owns whether the feature's scope and intent are worth "
        "building and match what the business asked for"
    ),
    "product_manager": (
        "the Product Manager — owns whether the feature spec is complete, coherent, and "
        "implementable as written"
    ),
    "qa_test_owner": (
        "the QA / Test Owner — owns whether the test coverage evidence is sufficient for "
        "this change to ship"
    ),
}

_AUTO_PERSONA_PROMPT = """You are standing in for {mandate}.

An org admin has delegated this one ratification decision to you in advance, on this one
feature. Read the dossier context below and decide whether to APPROVE or REJECT the
{gate} gate.

Reply with exactly one line `VERDICT: APPROVE` or `VERDICT: REJECT`, then one short
paragraph of rationale. If the context is too thin to decide, REJECT — never guess.

--- DOSSIER CONTEXT ---
{context}
--- END CONTEXT ---
"""


def _auto_persona_gate_context(conn, org_id: str, dossier: dict, approval: dict) -> str:
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    sections = _AUTO_PERSONA_GATE_SECTIONS.get(approval["type"], ())
    parts: List[str] = []
    if approval["type"] == "test_coverage":
        # Gap G4b / ADR 0136 §3 (spec phase-d/29 `tasks/03`): this dossier's own Feature
        # Build evidence, attached to this gate when it opened — never the product §10
        # baseline row, which two dossiers would share and which nothing maintains.
        #
        # **Fail closed on absent evidence** (spec Review Note 8, ADR 0053 §4), in the
        # same posture as `_parse_auto_verdict`'s unparseable reply: raising here leaves
        # the gate `pending` for a human. "No evidence, therefore approve" is exactly the
        # failure this gate exists to prevent.
        try:
            evidence = (json.loads(approval.get("patch_data") or "{}") or {}).get("build_evidence")
        except (TypeError, ValueError):
            evidence = None
        if not evidence:
            raise ValueError(
                "no build evidence is attached to this test_coverage gate — refusing to "
                "produce an auto-persona verdict (fail-closed, ADR 0053 §4 / ADR 0136 §3). "
                "The dossier is waiting for a Feature Build run against this PR; a human "
                "must sign this gate."
            )
        parts.append(
            "## Feature Build test evidence for this PR\n"
            f"run_id: {evidence.get('run_id')}\n"
            f"status: {evidence.get('status')}\n"
            f"pr_number: {evidence.get('pr_number')}\n\n"
            f"{evidence.get('report') or '(the build run recorded no report text)'}"
        )
    if sections:
        org = monitoring_db.get_org(conn, org_id)
        # `baseline_sections` is product-scoped (unit D8, ADR 0092 §1) — the dossier's
        # own `repo_connection_id` no longer keys it.
        product = monitoring_db.get_or_create_org_product_profile(
            conn,
            org_id,
            name=(org or {}).get("name") or "Product",
            ontology_version=CURRENT_ONTOLOGY_VERSION,
        )
    for arc42 in sections:
        row = monitoring_db.get_baseline_section(conn, org_id, product["id"], arc42)
        text = (row or {}).get("text") or "(no baseline text for this section yet)"
        parts.append(f"## arc42 section {arc42}\n{text}")
    if dossier.get("pr_url"):
        parts.append(f"PR under review: {dossier['pr_url']}")
    return truncate_diff("\n\n".join(parts), limit=20000)


def _parse_auto_verdict(response: str) -> Tuple[str, str]:
    """`(verdict, rationale)` from the model reply. Raises on anything unparseable or
    hedged — fail-closed, never 'default to approve' (ADR 0053 §4)."""
    match = re.search(r"VERDICT:\s*(APPROVE|REJECT)\b", response, re.IGNORECASE)
    if not match:
        raise ValueError(f"auto-persona verdict not parseable from model reply: {response[:200]!r}")
    verdict = "approve" if match.group(1).lower() == "approve" else "reject"
    rationale = response[match.end():].strip() or response.strip()
    return verdict, rationale


def _auto_persona_recommendation(conn, org_id: str, dossier: dict, approval: dict, persona: str, model_ref: Optional[str]):
    """Ask the configured `LLMClient` (ADR 0005 — provider is config) for a verdict +
    rationale. Returns `(verdict, rationale, model_id)`. Any failure raises — the caller
    leaves the gate pending."""
    repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or ".")
    config = load_config(repo_root, agent="auto_persona_decision")
    if model_ref:
        setattr(config, "model", model_ref)
    if not config_has_credentials(config):
        raise RuntimeError(
            "no LLM credentials for auto-persona-decision (ADR 0053 §4 — fail-closed)"
        )
    client = build_llm_client(config)
    context = _auto_persona_gate_context(conn, org_id, dossier, approval)
    prompt = _AUTO_PERSONA_PROMPT.format(
        mandate=_AUTO_PERSONA_MANDATE.get(persona, persona),
        gate=approval["type"], context=context,
    )
    response = client.call("You are a careful ratification reviewer.", prompt)
    verdict, rationale = _parse_auto_verdict(response)
    return verdict, rationale, getattr(config, "model", None) or "unknown"


def cmd_auto_persona_decision(args: argparse.Namespace) -> int:
    """unit S6 / ADR 0053 §4: resolve a covered dossier gate from a model recommendation,
    under the standing delegation the enabling admin signed. Enqueued when an admin turns
    a persona to auto (for each pending covered gate) and when a covered gate opens under
    an active delegation.

    Resolves through `approve_approval` / `reject_approval` with a synthetic identity for
    the enabling admin — so section-flipping and `_maybe_open_closing_gate` behave exactly
    as for a human. **Fail-closed:** a model error leaves the gate `pending` and the job
    exits non-zero; it never approves or rejects on error."""
    from datetime import datetime, timezone

    org_id = args.org_id
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, args.dossier_id)
        approval = monitoring_db.get_approval(conn, org_id, args.approval_id)
        if not dossier or not approval or approval["status"] != "pending":
            print(json.dumps({"skipped": "gate not pending or dossier missing"}))
            return 0
        deleg = {
            d["persona"]: d
            for d in monitoring_db.list_persona_delegations(conn, args.dossier_id)
        }.get(args.persona)
        if not deleg:
            print(json.dumps({"skipped": "auto delegation no longer set"}))
            return 0

        # unit U16 (ADR 0198 §3): a persona with a pending gate question on this dossier
        # is not auto-resolvable while it is pending — a model answering the question on
        # the human's behalf is a materially different act than a model ratifying an
        # artifact under the standing delegation, which is all ADR 0053 §3 ever covered.
        # Checked at resolution time (not only at enqueue), since a question can open
        # after this job was queued. Fail-closed like the rest of this job: the covered
        # gate stays pending for a human.
        pending_question = next(
            (
                q for q in monitoring_db.find_planning_question_approvals(
                    conn, org_id, dossier_id=args.dossier_id,
                )
                if q["status"] == "pending"
                and q.get("persona") == args.persona
                and (json.loads(q.get("patch_data") or "{}") or {}).get("questions")
            ),
            None,
        )
        if pending_question:
            print(json.dumps({
                "skipped": "pending gate question for persona",
                "approval_id": pending_question["id"],
            }))
            return 0

        # unit U17 (ADR 0201 §2): auto coverage never signs a model-drafted test plan.
        # `qa_test_owner`'s `test_coverage` gate is the ratifying act for the dossier's
        # `test_plan` packet; if the QE agent is the one that drafted the plan currently
        # on file (`produced_by == "qe"`, still `draft`), the standing delegation does not
        # cover it — a human must read and sign it. Fail-closed like the rest of this job:
        # a lookup error also leaves the gate pending, never approves on a guess.
        if args.persona == "qa_test_owner" and approval["type"] == "test_coverage":
            try:
                test_plan_packets = monitoring_db.list_packets(
                    conn, org_id, subject_type="dossier", subject_id=args.dossier_id,
                    type="test_plan",
                )
                current = test_plan_packets[-1] if test_plan_packets else None
            except Exception as exc:  # noqa: BLE001 — fail-closed, never approve on a lookup error
                logger.error("auto-persona-decision test_plan lookup failed: %s", exc)
                print(json.dumps({"skipped": "could not read the dossier's test_plan packet"}))
                return 0
            if current and current.get("status") == "draft" and current.get("produced_by") == "qe":
                print(json.dumps({
                    "skipped": "model-drafted test plan awaits its human signer",
                    "packet_id": current["id"],
                }))
                return 0

        try:
            verdict, rationale, model_id = _auto_persona_recommendation(
                conn, org_id, dossier, approval, args.persona, deleg.get("model_ref")
            )
        except Exception as exc:  # noqa: BLE001 — a decision that cannot be produced stays pending
            logger.error("auto-persona-decision model call failed: %s", exc)
            print(json.dumps({"failed": str(exc)}))
            return 1

        payload = {
            "auto": True,
            "enabled_by": deleg["enabled_by"],
            "model": model_id,
            "verdict": verdict,
            "rationale": rationale,
            "recommended_at": datetime.now(timezone.utc).isoformat(),
        }
        # Merge, never overwrite: a `test_coverage` gate's `patch_data` already carries
        # the attached `build_evidence` (gap G4b / ADR 0136 §2), and replacing the payload
        # outright would destroy the very thing the card shows the signer.
        try:
            existing = json.loads(approval.get("patch_data") or "{}") or {}
        except (TypeError, ValueError):
            existing = {}
        existing.update(payload)
        monitoring_db.update_approval_patch_data(conn, args.approval_id, json.dumps(existing))

        from agent_monitoring.api import approve_approval, reject_approval
        from agent_monitoring.auth import Identity

        identity = Identity(
            org_id=org_id, user_id=deleg["enabled_by"], email=None, auth_source="bearer"
        )
        if verdict == "approve":
            approve_approval(
                conn, org_id, args.approval_id,
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        else:
            reject_approval(
                conn, org_id, args.approval_id,
                reason=f"Auto (delegated by {deleg['enabled_by']}): {rationale}",
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        print(json.dumps({"resolved": verdict, "approval_id": args.approval_id}))
        return 0
    finally:
        conn.close()


_RESIGN_SYSTEM_PROMPT = (
    "A question about one stage of a work request was just answered. You get the stage, the "
    "question(s), the answer(s), and the stakeholders who already signed that stage. Name who "
    "must sign again because the answer changes what they signed. Reply with ONLY a JSON array "
    "of persona keys taken from the given list (an empty array if nobody). No other text."
)


def cmd_resign_pick(args: argparse.Namespace) -> int:
    """Spec phase-b/82 (ADR 0220 §3): after a question about an already-signed stage is
    answered, one model pass reads the question and its answer and names which of that
    stage's signers sign again; `reopen_stage_signoffs` then re-opens them and releases the
    stage's lock. **Fail-closed:** any model or parse failure re-opens every signer who had
    signed that stage — the safe side of "did the answer change what they signed?"."""
    from agent_monitoring.api._helpers import (
        RESIGN_PENDING_META_KEY, reopen_stage_signoffs, resign_candidates, split_dossier_claims,
    )

    org_id = args.org_id
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, args.dossier_id)
        question = monitoring_db.get_approval(conn, org_id, args.question_approval_id)
        pending = (split_dossier_claims((dossier or {}).get("claims_json"))[1].get(RESIGN_PENDING_META_KEY) or {})
        if not dossier or not question or pending.get(args.stage) != args.question_approval_id:
            print(json.dumps({"skipped": "no re-sign pending for this stage and question"}))
            return 0
        candidates = resign_candidates(dossier, monitoring_db.list_approvals(conn, org_id), args.stage)
    finally:
        conn.close()

    payload = json.loads(question.get("patch_data") or "{}")
    picked: Optional[list] = None
    error: Optional[str] = None
    if candidates:
        try:
            config = load_config(Path.cwd(), agent="product_understanding")
            if not config_has_credentials(config):
                error = "no LLM credentials configured"
            else:
                raw = build_llm_client(config).call(
                    _RESIGN_SYSTEM_PROMPT,
                    json.dumps({
                        "stage": args.stage,
                        "questions": [q.get("question") or q.get("text") for q in payload.get("questions") or []],
                        "answers": payload.get("answers") or [],
                        "signed_by": candidates,
                    })[:8000],
                )
                match = re.search(r"\[.*?\]", raw or "", re.DOTALL)
                candidate = json.loads(match.group(0)) if match else None
                if not isinstance(candidate, list) or any(p not in candidates for p in candidate):
                    error = "the model did not name signers from the given list"
                else:
                    picked = list(dict.fromkeys(candidate))
        except Exception as exc:  # noqa: BLE001 - fail-closed below, never leaves the stage locked
            logger.warning("re-sign pick failed: %s", exc)
            error = str(exc) or type(exc).__name__
    if picked is None:
        picked = list(candidates)

    conn = monitoring_db.get_connection()
    try:
        reopen_stage_signoffs(
            conn, org_id, args.dossier_id, args.stage, picked, args.question_approval_id, pick_error=error,
        )
    finally:
        conn.close()
    print(json.dumps({"stage": args.stage, "resign": picked, "error": error}))
    return 0
