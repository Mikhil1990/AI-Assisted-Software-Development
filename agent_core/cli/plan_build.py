"""agent-cli plan / build — Feature Planning and Feature Build."""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from agent_core.context.context_bus import ContextBus
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.feature_planning import (
    FeaturePlanningAgent,
    RepoDocsPickError,
    attach_ai_choices,
    resolve_carried_decisions,
    resolve_decision_claims,
)
from agent_core.agents.feature_build import FeatureBuildAgent
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)


def spec_approval_summary(feature_request: str) -> str:
    """First non-empty line of the request, capped — the one-line summary carried on both
    the `feature_spec` packet and the `feature_spec_build` approval (unit D11)."""
    return feature_request.strip().splitlines()[0][:200] if feature_request.strip() else ""


def _generate_map_fail_open(clone_dir: Path) -> None:
    """Regenerate codebase-map.json into an ephemeral per-run clone so Product
    Understanding's blast-radius score isn't graph-blind (mirrors dossier.py's
    open-dossier path, agent_core/cli/dossier.py:100). Unlike that path, a
    generation failure here doesn't fail the run: Level 2/Plan already fail open
    to a graph-blind score when no map exists at all (product_understanding.py),
    so this can only improve the score, never regress a run that works today."""
    from agent_core.agents.onboarding import RepoOnboarder

    try:
        RepoOnboarder()._generate_map(clone_dir, "src")
    except Exception as exc:
        logger.warning(
            "codebase-map.json generation failed for per-run clone %s: %s", clone_dir, exc
        )


def _load_planning_inputs(
    args: argparse.Namespace,
    *,
    org_id: Optional[str],
    connection_id: Optional[str],
    dossier_id: Optional[str],
    repo_root: Path,
    phase: str,
    action: str,
    answers_file_text: Optional[str] = None,
    learnings_file_text: Optional[str] = None,
):
    """ADR 0238 (spec phase-b/87 VD1, VD8): every planning run reads its inputs once, from
    the runtime-context bundle, before Product Understanding and before any LLM call.
    Returns `(slots, manifest, code_files, bundle)`, or `None` after failing the run loudly — the
    run record finishes `failed` with the reason, stderr says it, and on the DB-direct path
    the dossier meta records `run_inputs_error`. There is no "plan without it" fallback."""
    from datetime import datetime, timezone

    from agent_core.cli.run_inputs import (
        RunInputsError,
        load_run_inputs,
        platform_pat,
        render_run_inputs,
    )

    db_direct = platform_pat() is None
    loaded = None
    if connection_id:
        try:
            loaded = load_run_inputs(org_id, connection_id, dossier_id, repo_root, phase=phase)
        except RunInputsError as exc:
            reason = (
                "Could not read this request's context (brief, answers, learnings, repo docs, "
                f"profile): {exc}. Nothing was drafted."
            )
            run_record = start_run_record(
                tenant_id=org_id or "local", repo=repo_root.name, pr_number=0, action=action,
                initiated_by=_resolve_initiated_by(args, repo_root),
            )
            finish_run_record(
                run_record.run_id, status="failed",
                context=ContextBus(metadata={"repo_root": str(repo_root)}), error=reason,
            )
            print(reason, file=sys.stderr)
            if db_direct and dossier_id:
                _set_run_inputs_error(org_id, dossier_id, {
                    "phase": phase, "reason": reason, "at": datetime.now(timezone.utc).isoformat(),
                })
            return None
        if db_direct and dossier_id:
            _set_run_inputs_error(org_id, dossier_id, None, clear_phase=phase)

    slots, manifest = render_run_inputs(
        loaded.bundle if loaded else None,
        phase=phase,
        source=loaded.source if loaded else None,
        answers_file_text=answers_file_text,
        learnings_file_text=learnings_file_text,
        code_files=(getattr(args, "files", None) or (loaded.code_files if loaded else [])),
    )
    return slots, manifest, (loaded.code_files if loaded else []), (loaded.bundle if loaded else None)


def _set_run_inputs_error(org_id: Optional[str], dossier_id: str, error: Optional[dict], *, clear_phase: Optional[str] = None) -> None:
    """VD8: record (or, after a later successful load of the same phase, clear) why a run
    could not read its inputs, read back by `GET /api/dossiers/{id}` as `run_inputs_error`."""
    from agent_monitoring.api._helpers import merge_dossier_meta, split_dossier_claims

    conn = monitoring_db.get_connection()
    try:
        if clear_phase is not None:
            dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
            current = split_dossier_claims((dossier or {}).get("claims_json"))[1].get("run_inputs_error")
            if not current or current.get("phase") != clear_phase:
                return
        merge_dossier_meta(conn, org_id, dossier_id, {"run_inputs_error": error})
    except Exception:  # noqa: BLE001 - the run's own outcome is already decided; never mask it
        logger.warning("could not record run_inputs_error on dossier %s", dossier_id, exc_info=True)
    finally:
        conn.close()


def _apply_planning_inputs(context: ContextBus, slots: dict, manifest: dict) -> None:
    """Hand the loader's slots and manifest to Feature Planning. The bundle's answers and
    learnings also become the text a decision citation resolves against (unit U13) when no
    argv file already set it."""
    context.metadata["run_inputs_slots"] = slots
    context.metadata["context_manifest"] = manifest
    if slots.get("CLARIFYING_ANSWERS") and not context.metadata.get("clarifying_answers"):
        context.metadata["clarifying_answers"] = slots["CLARIFYING_ANSWERS"]
    if slots.get("DOSSIER_LEARNINGS") and not context.metadata.get("dossier_learnings"):
        context.metadata["dossier_learnings"] = slots["DOSSIER_LEARNINGS"]


def _prepare_repo_docs_choice(
    context: ContextBus, slots: dict, manifest: dict, bundle: Optional[dict], *,
    org_id: Optional[str], dossier_id: Optional[str], connection_id: Optional[str],
) -> None:
    """Spec phase-b/96 (ADR 0261): start from the request's saved choice of repo-docs pages
    (VD10 — then no pick call) or from the rule (VD3), fill the slot with it, and leave the
    choice on `context.metadata["repo_docs_choice"]` for Feature Planning's pick and fetch.
    The choice is read and saved only on the DB-direct path with a request (VD9). No table
    of contents means no choice at all (VD11)."""
    from agent_core.cli.run_inputs import apply_repo_docs_choice, platform_pat, repo_docs_toc_pages, rule_choice

    pages = repo_docs_toc_pages(bundle)
    if not pages:
        return
    save = platform_pat() is None and bool(org_id and dossier_id and connection_id)
    saved = None
    if save:
        conn = monitoring_db.get_connection()
        try:
            saved = monitoring_db.get_repo_docs_choice(conn, org_id, dossier_id, connection_id)
        finally:
            conn.close()
    rule = rule_choice(bundle)
    if saved:
        # VD10: a saved page that no longer exists is dropped and listed as gone.
        chosen = [[c["key"], c["reason"]] for c in saved["chosen"] if c["key"] in pages]
        gone = [c["key"] for c in saved["chosen"] if c["key"] not in pages]
    else:
        chosen, gone = [list(kr) for kr in rule], []
    have = {key for key, _ in chosen}
    choice = {
        "org_id": org_id, "dossier_id": dossier_id, "repo_connection_id": connection_id,
        "save": save, "saved": saved is not None,
        "toc_keys": list(pages), "fixed_keys": [key for key, reason in rule if reason == "fixed"],
        "chosen": chosen, "skipped": [key for key in pages if key not in have], "gone": gone,
        "ignored_asks": [], "pick_calls": 0, "plan_calls": 0,
    }
    apply_repo_docs_choice(slots, manifest, bundle, [tuple(kr) for kr in chosen], choice["skipped"], gone)
    context.metadata["repo_docs_choice"] = choice


def _save_repo_docs_choice(context: ContextBus, bundle: Optional[dict]) -> None:
    """VD9/VD10: after the plan (questions or spec), the final choice is saved for the request
    and repo through the table's one upsert — never through dossier meta (Review Note 10)."""
    choice = context.metadata.get("repo_docs_choice")
    if not choice or not choice["save"]:
        return
    from agent_core.cli.run_inputs import repo_docs_toc_pages

    pages = repo_docs_toc_pages(bundle)
    conn = monitoring_db.get_connection()
    try:
        monitoring_db.save_repo_docs_choice(
            conn, choice["org_id"], choice["dossier_id"], choice["repo_connection_id"],
            [{"key": key, "reason": reason, "version": pages[key]["version"]} for key, reason in choice["chosen"]],
            choice["skipped"],
        )
    finally:
        conn.close()


def cmd_plan(args: argparse.Namespace) -> int:
    """Feature Planning: turn a plain-language feature request into a Spec Plan + Task
    File, or a short list of clarifying questions if the request is underspecified.

    Unit R19 tasks/05 (VD11): given `--repo-connection-id` and no explicit
    `--repo-path`, this runs against the connection's own per-run clone — never `/app`
    — through the one shared `per_run_checkout` helper (ADR 0149 §1, ADR 0015 never
    at-rest). A bare `--repo-path` invocation (local/CI use) is unchanged."""
    # ADR 0259 §3: the evidence step's deadline counts from here (the clone is inside the job's limit)
    args.run_started = time.monotonic()
    connection_id = getattr(args, "repo_connection_id", None)
    if connection_id and not args.repo_path:
        from agent_core.cli._clone import per_run_checkout

        with per_run_checkout(args.org_id, connection_id) as clone_dir:
            _generate_map_fail_open(clone_dir)
            return _cmd_plan_against(args, clone_dir)
    return _cmd_plan_against(args, Path(args.repo_path or ".").resolve())


def _cmd_plan_against(args: argparse.Namespace, repo_root: Path) -> int:
    repo_root = repo_root.resolve()
    packet_id = getattr(args, "packet_id", None)
    dossier_id = getattr(args, "dossier_id", None)

    # unit U34 (ADR 0217 §3, spec phase-b/77 VD1/VD4/VD5): read before the request-source
    # guard below — a Design-phase run's content comes from the signed Analysis packet
    # (admitted further down), not from a request source, so it is exempt from that guard.
    planning_phase = getattr(args, "phase", "full")

    if args.request_file:
        request_path = Path(args.request_file)
        if not request_path.is_absolute():
            request_path = repo_root / request_path
        if not request_path.is_file():
            print(f"Error: --request-file not found: {request_path}", file=sys.stderr)
            return 1
        feature_request = request_path.read_text(encoding="utf-8")
    elif args.request:
        feature_request = args.request
    elif planning_phase == "design":
        # VD5: the server enqueues Design-phase runs with only --analysis-packet-id — the
        # signed Analysis packet supplies the content (via analysis_handover_text below and
        # the packet's own payload_json.summary), so no request source is required here.
        feature_request = ""
    else:
        print("Error: one of --request, --request-file is required", file=sys.stderr)
        return 1

    # Unit D12 tasks/02 (ADR 0102 §2): a recycle re-runs Feature Planning with the
    # reviewer's reason folded into the request text — the base (pre-fold) text is what
    # gets stashed as this run's own `_recycle_argv` a few lines below, so a *second*
    # recycle does not compound the previous reason into the stored replay text.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    base_feature_request = feature_request
    # unit R19 tasks/05 (VD11): a job-queue invocation stashes the repo *connection*,
    # not a path into the ephemeral clone that per_run_checkout is about to delete — a
    # replay/recycle reads this argv later and must clone fresh, never reuse a dead
    # temp dir or a path that only ever existed on a developer's machine.
    connection_id = getattr(args, "repo_connection_id", None)
    if connection_id:
        plan_recycle_argv = [
            "--repo-connection-id", connection_id, "--org-id", args.org_id,
            "--request", base_feature_request, "--output-dir", str(args.output_dir),
        ]
    else:
        plan_recycle_argv = ["--repo-path", str(repo_root), "--request", base_feature_request, "--output-dir", str(args.output_dir)]
    if packet_id:
        plan_recycle_argv += ["--packet-id", packet_id]
    if dossier_id:
        plan_recycle_argv += ["--dossier-id", dossier_id]
    # unit U34 (ADR 0217 §3): a recycle replays the same phase — without these a recycled
    # Design run replays as 'full' with the empty request above and dies at the guard.
    if planning_phase != "full":
        plan_recycle_argv += ["--phase", planning_phase]
    if getattr(args, "analysis_packet_id", None):
        plan_recycle_argv += ["--analysis-packet-id", args.analysis_packet_id]
    # The recycle-reason fold moves to just before `ContextBus` is built (below the
    # Design-phase content fix) so it wraps the run's *actual* content — for `full`/
    # `analysis` that is unchanged (`feature_request` was already final here); for
    # `design` it used to wrap the empty placeholder set above, which is what the fold
    # itself would still see if left in this spot.

    # unit U34 (ADR 0217 §3, spec phase-b/77 VD1/VD4): a Design-phase run's gate is the
    # signed Analysis 'feature_spec' packet it supersedes — the 'feature_intent' gate below
    # was already satisfied by the Analysis run that produced it. 'full'/'analysis' keep
    # today's 'feature_intent' gate unchanged.
    analysis_packet = None

    # unit D13 (ADR 0103, VD5): every run is admission-checked exactly as `cmd_build` is —
    # before any LLM client is built and before any run record is started. (ADR 0103 §3's
    # ticket-ingress exemption went with the ticket chain, ADR 0226.)
    from agent_core.packet_admission import (
        PacketAdmissionError,
        REFUSAL_MISSING,
        format_refusal,
        require_admitted_packet,
    )

    if planning_phase == "design":
        analysis_packet_id = getattr(args, "analysis_packet_id", None)
        if not analysis_packet_id:
            print(
                format_refusal(
                    PacketAdmissionError(
                        reason=REFUSAL_MISSING,
                        expected_type="feature_spec",
                        detail=(
                            "agent-cli plan --phase design requires --analysis-packet-id "
                            "naming the signed 'feature_spec' packet from the Analysis "
                            "run this Design run supersedes (unit U34, VD4)."
                        ),
                    )
                ),
                file=sys.stderr,
            )
            return 1
        try:
            admitted = require_admitted_packet(
                analysis_packet_id, expected_type="feature_spec",
                org_id=getattr(args, "org_id", None),
            )
        except PacketAdmissionError as err:
            print(format_refusal(err), file=sys.stderr)
            return 1
        analysis_packet = admitted.packet
        # The `elif planning_phase == "design": feature_request = ""` placeholder above
        # was never replaced with real content — `FeaturePlanningAgent.execute` raises
        # ValueError on a falsy `feature_request` (feature_planning.py:690-691), so every
        # Design-phase run reached this point only to die one call later. The signed
        # Analysis packet's own summary is the content this comment already promised.
        analysis_payload = analysis_packet.get("payload_json") or {}
        feature_request = analysis_payload.get("summary") or "(the Analysis handover carried no summary)"
    elif not packet_id:
        print(
            format_refusal(
                PacketAdmissionError(
                    reason=REFUSAL_MISSING,
                    expected_type="feature_intent",
                    detail=(
                        "agent-cli plan requires --packet-id naming a signed "
                        "'feature_intent' packet on its human-invoked path (VD5). "
                        "There is no override flag."
                    ),
                )
            ),
            file=sys.stderr,
        )
        return 1
    else:
        try:
            require_admitted_packet(packet_id, expected_type="feature_intent")
        except PacketAdmissionError as err:
            print(format_refusal(err), file=sys.stderr)
            return 1
    if dossier_id:
        from agent_core.cli.native import _admit_ratified_set

        rc = _admit_ratified_set(dossier_id)
        if rc != 0:
            return rc

    config = load_config(repo_root)
    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    if recycle_reason:
        feature_request = (
            "[Recycled — Feature Planning is regenerating this spec from a reviewer's "
            f"reason]\nReason: {recycle_reason}\n\n{feature_request}"
        )

    answers_file_text = (
        Path(args.clarifying_answers).read_text(encoding="utf-8") if args.clarifying_answers else None
    )
    learnings_file_text = (
        Path(args.dossier_learnings).read_text(encoding="utf-8")
        if getattr(args, "dossier_learnings", None) else None
    )
    inputs = _load_planning_inputs(
        args, org_id=getattr(args, "org_id", None), connection_id=connection_id,
        dossier_id=dossier_id, repo_root=repo_root, phase=planning_phase, action="plan",
        answers_file_text=answers_file_text, learnings_file_text=learnings_file_text,
    )
    if inputs is None:
        return 1
    slots, manifest, code_files, bundle = inputs

    context = ContextBus(
        modified_files=args.files or code_files,
        feature_request=feature_request,
        metadata={"repo_root": str(repo_root)},
    )
    if answers_file_text is not None:
        context.metadata["clarifying_answers"] = answers_file_text
    if learnings_file_text is not None:
        context.metadata["dossier_learnings"] = learnings_file_text
    _apply_planning_inputs(context, slots, manifest)
    _prepare_repo_docs_choice(
        context, slots, manifest, bundle,
        org_id=getattr(args, "org_id", None), dossier_id=dossier_id, connection_id=connection_id,
    )

    logger.info("Running Product Understanding Agent...")
    ProductUnderstandingAgent().execute(context)
    if context.product_understanding:
        context.metadata.setdefault("produced_by", {})["product_understanding"] = "product_understanding"

    # G1.1 (ADR 0122 §5): `impact`, `correct`, `native`, `eval_harness` and `dossier` all
    # run Incident Learning; the planning and build paths did not, so the identical code
    # got incident citations through one entry point and none through another. The agent is
    # deterministic and takes no client, so this resolves no model and adds no seam. No
    # `incidents/` directory means an empty list, never an error.
    logger.info("Running Incident Learning Agent...")
    IncidentLearningAgent().execute(context)
    if context.past_incidents:
        context.metadata.setdefault("produced_by", {})["past_incidents"] = "incident_learning"

    logger.info("Running Feature Planning Agent...")
    run_record = start_run_record(
        tenant_id=getattr(args, "org_id", None) or "local",
        repo=repo_root.name,
        pr_number=0,
        action="plan",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )

    subject_type = "dossier" if dossier_id else "run"
    subject_id = dossier_id or run_record.run_id

    return _run_feature_planning(
        args, context, run_record, repo_root, feature_request,
        subject_type=subject_type, subject_id=subject_id,
        recycle_of=recycle_of, recycle_producer_action="plan", recycle_producer_argv=plan_recycle_argv,
        supersedes_packet_id=getattr(args, "supersedes_packet_id", None),
        stage="plan",
        planning_phase=planning_phase,
        analysis_packet=analysis_packet,
        bundle=bundle,
    )


def _run_feature_planning(
    args: argparse.Namespace,
    context: ContextBus,
    run_record,
    repo_root: Path,
    feature_request: str,
    *,
    subject_type: str,
    subject_id: str,
    repo_connection_ids: Optional[List[str]] = None,
    recycle_of: Optional[str] = None,
    recycle_producer_action: Optional[str] = None,
    recycle_producer_argv: Optional[List[str]] = None,
    supersedes_packet_id: Optional[str] = None,
    handoff_packet_id: Optional[str] = None,
    stage: str = "plan",
    planning_phase: str = "full",
    analysis_packet: Optional[dict] = None,
    bundle: Optional[dict] = None,
) -> int:
    """Run Feature Planning against an already-built `ContextBus` and an open run record,
    write `spec.md` / `task.md`, and submit the drafted plan through the one shared
    `plan_submissions.submit_plan` helper (unit R19 tasks/07, VD13), which mints the
    `draft` `feature_spec` packet and opens the `feature_spec_build` gate. Shared by
    `cmd_plan` (the human path) and `cmd_level_2` (per-repo planning against a
    `repo_handoff`) so there is one planning flow, not two (spec phase-d/22 `tasks/04`
    step 2 — no new agent, no new LLM path).

    `repo_connection_ids`, when given, is stamped on the `feature_spec` packet so the
    per-repo build admits it through `tasks/03`'s unchanged path (`tasks/04` step 3).

    `recycle_producer_action`/`recycle_producer_argv` (unit D12 tasks/02, ADR 0102 §2) are
    always stashed onto the packet this call produces — the exact `agent-cli <action>
    <argv>` that would re-invoke this same planning, so a *later* recycle of the packet
    this call is about to write can replay it. `recycle_of`, given only when this call
    *is itself* a machine-triggered recycle re-run, and `supersedes_packet_id`, given only
    when a developer is manually resubmitting a plan sent back by the Tech Lead (unit R19
    tasks/07, ADR 0152 §6, `--supersedes-packet-id`), both name the packet being
    regenerated — the new packet supersedes it instead of being created fresh. The two
    never arrive together; either becomes `submit_plan`'s single `supersedes_packet_id`.

    `handoff_packet_id` (unit U15, ADR 0195 §1), given only by `cmd_level_2`, is carried on
    `submission_body` so the feature-brief append names which repo hand-off this per-repo
    plan came from — display text only, nothing reads it back.

    `stage` (unit U16, ADR 0197 §2) names the producing stage — `"plan"` from `cmd_plan`,
    `"level-2"` from `cmd_level_2` — written onto any clarifying-question payload this
    call submits, so `GATE_QUESTION_ROUTING` validates against the row that actually
    produced the question.

    `planning_phase` (unit U34, ADR 0217 §3, spec phase-b/77 VD1) is `"full"` (default,
    today's single-run behaviour, byte-identical), `"analysis"` (requirements/acceptance
    criteria only, no `feature_spec_build` gate opened), or `"design"` (drafts only the
    Spec Plan/Task File against the admitted `analysis_packet`, superseding it and opening
    `feature_spec_build` as today). `cmd_level_2` always passes `"full"`. `analysis_packet`
    is the admitted, signed Analysis `feature_spec` packet dict — required (by the caller)
    when `planning_phase == "design"`, unused otherwise."""
    ticket_key = getattr(args, "ticket_key", None)
    ticket_url = getattr(args, "ticket_url", None)

    # Unit R19 tasks/07 (ADR 0152 §3/§4, VD15): a developer's machine (AGENT_PLATFORM_PAT
    # set, and this process is not itself the hosted worker, ADR 0153 §4's marker) submits
    # the drafted plan to the app over HTTP instead of writing the local database — the
    # drafting-persona check runs here, before any LLM client is constructed, so a
    # non-owner never spends a model call. A hosted worker or a bare local/CI invocation
    # (no PAT — nothing to submit to) still writes `monitoring_db` directly, through the
    # same `submit_plan` helper (identity=None, an automatic trigger, ADR 0151 §3) so
    # there is exactly one place either shape writes (Review Note — no second copy).
    from agent_core.cli.run_inputs import platform_pat

    pat = platform_pat()
    dossier_id_for_check = subject_id if subject_type == "dossier" else None
    if pat:
        from agent_core import hosted_client

        try:
            hosted_client.check_plan_submission(
                {"dossier_id": dossier_id_for_check} if dossier_id_for_check else {},
                api_url=hosted_client.resolve_api_url(), pat=pat,
            )
        except hosted_client.HostedClientError as exc:
            finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
            print(f"Error: cannot draft this plan — {exc}", file=sys.stderr)
            return 1

    def _submit(submission_body: dict) -> Optional[dict]:
        """The one place either shape writes (unit R19 tasks/07, VD13) — over HTTP for a
        developer's machine, DB-direct (system identity) for a hosted/local run.

        unit U34 (ADR 0217 §3, spec phase-b/77 VD3): `submission_body["analysis_only"]`,
        when set, rides the HTTP body as a `PlanSubmissionRequest` field for the
        client-dispatched Analysis run; the DB-direct branch passes the same flag as
        `submit_plan`'s own keyword instead, since it calls the function in-process."""
        if pat:
            from agent_core import hosted_client

            return hosted_client.post_plan_submission(
                submission_body, api_url=hosted_client.resolve_api_url(), pat=pat,
            )
        from agent_monitoring.plan_submissions import submit_plan

        conn = monitoring_db.get_connection()
        try:
            return submit_plan(
                conn, run_record.tenant_id, None, submission_body, run_id=run_record.run_id,
                analysis_only=bool(submission_body.get("analysis_only")),
            )
        finally:
            conn.close()

    try:
        planning_config = load_config(repo_root, agent="feature_planning")
        # spec phase-b/96 VD6 (ADR 0122): the pick call is a copy of this config at low effort
        # and an 8000-token ceiling — a smaller ceiling lets a reasoning model return nothing.
        pick_update = {"reasoning_effort": "low", "max_tokens": 8000}
        pick_config = planning_config.model_copy(
            update={k: v for k, v in pick_update.items() if k in type(planning_config).model_fields}
        )
        planning_agent = FeaturePlanningAgent(build_llm_client(planning_config), pick_client=build_llm_client(pick_config))
        apply_choice = None
        if context.metadata.get("repo_docs_choice"):
            from functools import partial

            from agent_core.cli.run_inputs import apply_repo_docs_choice

            apply_choice = partial(
                apply_repo_docs_choice, context.metadata["run_inputs_slots"], context.metadata["context_manifest"], bundle,
            )
        design_started = time.monotonic()
        try:
            planning_agent.execute(
                context,
                phase=planning_phase,
                analysis_handover_text=(
                    _analysis_handover_text(analysis_packet) if planning_phase == "design" else None
                ),
                apply_choice=apply_choice,
            )
        except RepoDocsPickError as exc:
            # VD6: the same failure path an unreadable bundle takes (`_load_planning_inputs`).
            from datetime import datetime, timezone

            finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
            print(str(exc), file=sys.stderr)
            choice = context.metadata["repo_docs_choice"]
            if choice["save"]:
                _set_run_inputs_error(choice["org_id"], choice["dossier_id"], {
                    "phase": planning_phase, "reason": str(exc), "at": datetime.now(timezone.utc).isoformat(),
                })
            return 1
        design_seconds = time.monotonic() - design_started
        _save_repo_docs_choice(context, bundle)
        if context.feature_plan:
            context.metadata.setdefault("produced_by", {})["feature_plan"] = "plan"

        result = context.feature_plan
        if not result:
            finish_run_record(run_record.run_id, status="failed", context=context, error="No result produced.")
            print("No result produced.")
            return 1

        if result.status == "needs_clarification":
            print("\n=== CLARIFYING QUESTIONS ===\n")
            for q in result.questions:
                print(f"- {q['question']}")
            # Unit D16 (ADR 0108 §7, VD9): the gate is dossier-scoped only — a headless or
            # CI `plan` (no --dossier-id, subject_type == "run") keeps this branch exactly
            # as it was, byte-for-byte (Review Note 2).
            if subject_type == "dossier" and recycle_producer_action and recycle_producer_argv:
                try:
                    _submit({
                        "dossier_id": subject_id,
                        "questions": result.questions,
                        "replay_action": recycle_producer_action,
                        "replay_argv": recycle_producer_argv,
                        "stage": stage,
                    })
                except Exception as exc:  # noqa: BLE001 - hosted_client.HostedClientError, or a submit_plan error
                    finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
                    print(f"Error: could not submit the clarifying questions — {exc}", file=sys.stderr)
                    return 1
            finish_run_record(run_record.run_id, status="pending_clarification", context=context)
            return 0

        # unit U34 (ADR 0217 §3, spec phase-b/77 VD3): an Analysis-phase run has no
        # Spec Plan/Task File yet — `result.spec_plan`/`result.task_file` are empty (the
        # Analysis format has neither heading), so writing/printing them would only be
        # misleading. Skip the local artifact and console output for this phase only.
        is_analysis_phase = planning_phase == "analysis"

        if planning_phase == "design":
            result.spec_plan = _with_required_checks(
                result.spec_plan, (context.metadata.get("run_inputs_slots") or {}).get("GATE_CONDITIONS_ROWS"),
            )

        task_file_text = result.task_file
        if not is_analysis_phase:
            output_dir = Path(args.output_dir)
            if not output_dir.is_absolute():
                output_dir = repo_root / output_dir
            output_dir.mkdir(parents=True, exist_ok=True)
            spec_path = output_dir / "spec.md"
            task_path = output_dir / "task.md"

            if ticket_key:
                # Carries the ticket through to `agent-cli build --task-file ...` without a
                # second flag a human would have to remember to pass — build extracts this
                # marker straight back out of the task file it already reads (Verified
                # Decision D6, phase-2/03 task 03 step 4).
                task_file_text += (
                    f"\n\n{TICKET_MARKER_PREFIX}key={ticket_key} "
                    f"url={ticket_url or ''} -->\n"
                )
            spec_path.write_text(result.spec_plan, encoding="utf-8")
            task_path.write_text(task_file_text, encoding="utf-8")

            print("\n=== SPEC PLAN ===\n")
            print(result.spec_plan)
            print("\n=== TASK FILE ===\n")
            print(result.task_file)
            print(f"\nWritten to {spec_path} and {task_path}")
        else:
            print("\n=== ACCEPTANCE CRITERIA ===\n")
            for c in result.acceptance_criteria:
                print(f"- {c}")

        # phase-2/04, amended by ADR 0151 §1 / ADR 0152 §3/§4: submitted through the one
        # shared helper (`_submit`, unit R19 tasks/07, VD13) — a plan drafted here and one
        # submitted from the app create the exact same `feature_spec` packet /
        # `feature_spec_build` approval shape, never two copies (ADR 0149 §3). Marking it
        # ready in the app queues nothing and writes no task file — the build runs in the
        # developer's own Claude Code (`_approve_feature_spec_build_approval`).
        #
        # unit U34 (ADR 0217 §3, spec phase-b/77 VD2/VD4): 'design' does not re-derive or
        # re-emit the requirements the Analysis phase already produced and a person
        # already signed — those fields are carried forward verbatim from the admitted
        # `analysis_packet`, never from this run's own (Design-only) LLM result.
        analysis_payload = (analysis_packet or {}).get("payload_json") or {} if planning_phase == "design" else {}
        if planning_phase == "design":
            feature_spec_payload = {
                "summary": analysis_payload.get("summary", spec_approval_summary(feature_request)),
                "acceptance_criteria": analysis_payload.get("acceptance_criteria", []),
                "spec_markdown": result.spec_plan,
            }
        else:
            feature_spec_payload = {
                "summary": spec_approval_summary(feature_request),
                "acceptance_criteria": result.acceptance_criteria if planning_phase == "analysis" else [],
            }
            if not is_analysis_phase:
                feature_spec_payload["spec_markdown"] = result.spec_plan
        # unit A7 (ADR 0114 §1/§2, VD4, VD7): optional payload keys, omitted (never
        # ""/[]) when the agent (or, for 'design', the admitted Analysis packet) produced
        # nothing.
        _optional_carry = analysis_payload if planning_phase == "design" else {
            "plain_summary": result.plain_summary,
            "alternatives_considered": result.alternatives,
            "risks": result.risks,
            "terms": result.terms,
            "constraints": result.constraints,
            "ux_intent": result.ux_intent,
        }
        for key in ("plain_summary", "alternatives_considered", "risks", "terms", "constraints", "ux_intent"):
            if _optional_carry.get(key):
                feature_spec_payload[key] = _optional_carry[key]
        if planning_phase == "design" and result.design_risks:
            # ADR 0247 (P5): Design's own risks, a separate field; the carried Analysis `risks` are untouched.
            feature_spec_payload["design_risks"] = result.design_risks
        if planning_phase == "design":
            # unit U34 (ADR 0217 §3): the Design LLM is never asked to re-emit the ledger, so a
            # carried-forward row is resolved by matching its question text against the recorded
            # answers — never by the model's own words — instead of `resolve_decision_claims`'s
            # citation match (2026-09-28 fix: a row a mid-Design `planning_question` round answered
            # previously stayed open forever, copied verbatim from the Analysis payload every replay).
            verified_rows, still_open_rows = resolve_carried_decisions(
                analysis_payload.get("decisions_required") or [],
                context.metadata.get("clarifying_answers") or "",
            )
            if still_open_rows:
                feature_spec_payload["decisions_required"] = still_open_rows
            combined_verified = list(analysis_payload.get("decisions_verified") or []) + verified_rows
            if combined_verified:
                feature_spec_payload["decisions_verified"] = attach_ai_choices(combined_verified, result.ai_choices)
        else:
            # unit U13 (ADR 0190 §1/§2): the decision ledger, omitted when empty. Closed rows are
            # resolved from the recorded answers the model cited — its own words never become an
            # answer, and a citation that resolves to nothing stays an open row (Review Note 3).
            verified_rows, unresolved_rows = resolve_decision_claims(
                result.decisions_closed_claims,
                context.metadata.get("clarifying_answers") or "",
                context.metadata.get("dossier_learnings") or "",
            )
            open_rows = list(result.decisions_required) + unresolved_rows
            if open_rows:
                feature_spec_payload["decisions_required"] = open_rows
            if verified_rows:
                feature_spec_payload["decisions_verified"] = attach_ai_choices(verified_rows, result.ai_choices)

        if planning_phase == "design":
            # ADR 0252 §1 (spec phase-b/92 VD1–VD5, VD7, VD10): after a Format B reply (this line is
            # past the clarifying-questions return), a separate step quotes the brain and repo-docs
            # statements the design touches. The Design call above is untouched; the step never
            # raises, so a failure is a `failed` page and the plan is still submitted (ADR 0039).
            from agent_core.cli.run_inputs import _row
            from agent_core.evidence_page import build_sources, draft_evidence_page

            evidence_started = time.monotonic()
            evidence = draft_evidence_page(
                planning_agent.llm_client, result.spec_plan, result.task_file, bundle or {},
                run_started=getattr(args, "run_started", None),
            )
            evidence_seconds = time.monotonic() - evidence_started
            feature_spec_payload["evidence"] = evidence
            source_chars = sum(len(src.text) for src in build_sources(bundle or {}))
            row = _row("evidence", "evidence page", count=len(evidence["items"]),
                       chars_kept=source_chars, chars_total=source_chars, reason=evidence.get("error"))
            row["calls"] = evidence["calls"]
            if context.metadata.get("context_manifest"):
                context.metadata["context_manifest"].setdefault("inputs", []).append(row)
            print(f"design: {design_seconds:.0f} s")
            print(
                f"evidence: {evidence['status']}, {len(evidence['items'])} items, "
                f"{evidence['calls']} calls, {evidence_seconds:.0f} s"
                + (f" — {evidence['error']}" if evidence["status"] in ("failed", "partial") else "")
            )

        submission_body: Dict = {"feature_spec": feature_spec_payload}
        if not is_analysis_phase:
            submission_body["task_file"] = task_file_text
        if subject_type == "dossier":
            submission_body["dossier_id"] = subject_id
        else:
            # `submit_plan._subject` reads the subject off the BODY, so a run-subject
            # submission has to carry its run id or `packets.subject_id` goes NULL — the
            # headless and CI shapes (`map/03`: the packet is
            # `subject_type='run'`, or `'dossier'` under `--dossier-id`). `submit_plan`'s
            # own `run_id=` parameter is the approval's, not the subject's.
            submission_body["run_id"] = subject_id
        if repo_connection_ids:
            submission_body["repo_connection_id"] = repo_connection_ids[0]
        if handoff_packet_id:
            submission_body["handoff_packet_id"] = handoff_packet_id
        if recycle_producer_action and recycle_producer_argv:
            # Unit D12 tasks/02: stashed on every feature_spec packet, recycle or not, so
            # a *future* recycle of this one has something to replay.
            submission_body["replay_action"] = recycle_producer_action
            submission_body["replay_argv"] = recycle_producer_argv
        if planning_phase == "design":
            # unit U34 (VD4): the Design submission always supersedes the Analysis packet
            # it was admitted against — the existing supersede mechanic (Tech-Lead-resubmit),
            # no new code path.
            submission_body["supersedes_packet_id"] = analysis_packet["id"]
        elif recycle_of or supersedes_packet_id:
            submission_body["supersedes_packet_id"] = recycle_of or supersedes_packet_id
        if is_analysis_phase:
            submission_body["analysis_only"] = True
        # ADR 0238 (spec phase-b/87 VD7): what this run read, on the packet it produces —
        # never on a clarifying-questions body (that run stores no packet). The manifest
        # carries the bundle's `context_version` itself (contract row N2: the payload gains
        # `context_manifest` only).
        if context.metadata.get("context_manifest"):
            submission_body["context_manifest"] = context.metadata["context_manifest"]

        try:
            submit_result = _submit(submission_body)
        except Exception as exc:  # noqa: BLE001 - hosted_client.HostedClientError, or a submit_plan error
            finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
            print(f"Error: could not submit the plan: {exc}", file=sys.stderr)
            if pat and not is_analysis_phase:
                # ADR 0152 §3: a failed submit is an error, never spooled — the drafted
                # task file stays on disk for the developer to retry the submit from.
                # (An Analysis-phase run writes no local task file to keep — VD3.)
                print(f"The drafted task file is kept at {task_path}", file=sys.stderr)
            return 1
        # A plan submission that produces no packet must never look like a success (the
        # 2026-09-25 PocketGrid incident: a wrong tenant_id let `submit_plan` write the
        # draft `feature_spec` and its gate under the wrong org silently — no exception, a
        # green "succeeded" job, and nothing the requesting org could ever see or admit).
        if not submit_result or not (submit_result.get("packet_id") or submit_result.get("questions")):
            error = "the plan was drafted but no feature_spec packet or clarifying question was recorded"
            finish_run_record(run_record.run_id, status="failed", context=context, error=error)
            print(f"Error: {error}", file=sys.stderr)
            return 1
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    finish_run_record(run_record.run_id, status="succeeded", context=context)
    return 0


def _with_required_checks(spec_plan: str, rows: Optional[dict]) -> str:
    """ADR 0247 (D5): the security reviewer's constraints and the UX designer's intent are
    required checks in the spec. The prompt asks the model for a `### Required checks` list;
    when it left that heading out, the same lines are appended here verbatim, so the spec
    never ships without them whatever the model wrote."""
    constraints = (rows or {}).get("constraints") or []
    ux_intent = (rows or {}).get("ux_intent") or []
    if not (constraints or ux_intent) or re.search(r"(?im)^#{2,4}\s*required checks\b", spec_plan):
        return spec_plan
    lines = ["", "", "### Required checks"]
    lines += [f"- [ ] Security: {c.get('constraint')} (source: {c.get('source')})" for c in constraints]
    lines += [f"- [ ] UX: {u.get('intent')} (source: {u.get('source')})" for u in ux_intent]
    return spec_plan.rstrip() + "\n".join(lines) + "\n"


def _analysis_handover_text(packet: dict) -> str:
    """Turn an admitted, signed Analysis `feature_spec` packet into the settled-input
    context a Design-phase run is given — the requirements a Domain Expert already signed
    off on, so it reads them rather than re-deriving them (unit U34, ADR 0217 §3, spec
    phase-b/77 VD2, mirrors `_handoff_scope_text`'s shape for a different packet type)."""
    payload = packet.get("payload_json") or {}
    lines = [
        payload.get("summary") or "(the Analysis handover carried no summary)",
    ]
    if payload.get("plain_summary"):
        lines += ["", "## Plain-language summary", payload["plain_summary"]]
    criteria = payload.get("acceptance_criteria") or []
    if criteria:
        lines += ["", "## Acceptance Criteria"] + [f"- {c}" for c in criteria]
    alternatives = payload.get("alternatives_considered") or []
    if alternatives:
        lines += ["", "## Alternatives considered"] + [
            f"- {a.get('alternative')} — why not: {a.get('why_not')}" for a in alternatives
        ]
    risks = payload.get("risks") or []
    if risks:
        lines += ["", "## Risks"] + [
            f"- {r.get('risk')} — why: {r.get('why')} — source: {r.get('source')}" for r in risks
        ]
    terms = payload.get("terms") or []
    if terms:
        lines += ["", "## Terms"] + [
            f"- {t.get('term')} — meaning: {t.get('meaning')} — source: {t.get('source')}" for t in terms
        ]
    constraints = payload.get("constraints") or []
    if constraints:
        lines += ["", "## Constraints"] + [
            f"- {c.get('constraint')} — source: {c.get('source')}" for c in constraints
        ]
    ux_intent = payload.get("ux_intent") or []
    if ux_intent:
        lines += ["", "## UX intent"] + [
            f"- {u.get('intent')} — source: {u.get('source')}" for u in ux_intent
        ]
    decisions_required = payload.get("decisions_required") or []
    if decisions_required:
        lines += ["", "## Decisions required"] + [
            f"- [{d.get('owner_persona')}] {d.get('question')} — blocks: {d.get('why_blocks')}"
            for d in decisions_required
        ]
    decisions_verified = payload.get("decisions_verified") or []
    if decisions_verified:
        lines += ["", "## Decisions verified"] + [
            f"- {d.get('question')} — closed by: {d.get('origin_id')}" for d in decisions_verified
        ]
    return "\n".join(lines)


def _handoff_scope_text(packet: dict) -> str:
    """Turn an admitted `repo_handoff` packet into the scoped request Feature Planning
    plans against — this repo's `slice` and `seam_contracts`, not the whole feature
    description (spec phase-d/22 `tasks/04` step 2)."""
    payload = packet.get("payload_json") or {}
    lines = [
        payload.get("feature_description")
        or "(the level-1 hand-off carried no feature description)",
        "",
        "## Scope for THIS repo — from the level-1 hand-off; do not exceed it",
    ]
    blocks = (payload.get("slice") or {}).get("blocks") or []
    if blocks:
        lines.append("\nBlocks in this repo's slice:")
        for b in blocks:
            lines.append(
                f"- {b.get('block_key')}: {b.get('name')} — {b.get('purpose')}"
            )
            for p in b.get("paths") or []:
                lines.append(f"    path: {p}")
    seams = payload.get("seam_contracts") or []
    if seams:
        lines.append("\nSeam contracts to honour:")
        for s in seams:
            lines.append(
                f"- {s.get('seam_key')} ({s.get('contract_kind')}) "
                f"provider={s.get('provider_block_key')} stability={s.get('stability')}"
            )
    if payload.get("unknown_consumer_seams"):
        lines.append(
            "\nSeams with unknown consumers (human check): "
            + ", ".join(payload["unknown_consumer_seams"])
        )
    return "\n".join(lines)


def cmd_level_2(args: argparse.Namespace) -> int:
    """The level-2 session as a command (spec phase-d/22 `tasks/04`, ADR 0103 §5,
    ADR 0031). Admits a signed `repo_handoff` **keyed on this repo's
    `repo_connection_id`** — a multi-repo feature refuses another repo's packet — then
    plans against that hand-off's slice and produces **that repo's own `feature_spec`**,
    so the per-repo build is admitted by `tasks/03`'s unchanged path. Not an overload of
    `agent-cli plan`, not a skill-only path (VD10).

    Unit R19 tasks/05 (VD11): with no `--repo-path`, this clones the hand-off's own
    repo connection through `per_run_checkout` — never `/app` — using the admitted
    packet's own `tenant_id` as the org (a job-queue invocation carries no `--org-id`)."""
    from agent_core.packet_admission import (
        PacketAdmissionError,
        format_refusal,
        require_admitted_packet,
    )

    try:
        admitted = require_admitted_packet(
            args.handoff_packet_id,
            expected_type="repo_handoff",
            repo_connection_id=args.repo_connection_id,
        )
    except PacketAdmissionError as err:
        print(format_refusal(err), file=sys.stderr)
        return 1

    if not args.repo_path:
        from agent_core.cli._clone import per_run_checkout

        with per_run_checkout(admitted.packet.get("tenant_id"), args.repo_connection_id) as clone_dir:
            _generate_map_fail_open(clone_dir)
            return _cmd_level_2_against(args, admitted, clone_dir)
    return _cmd_level_2_against(args, admitted, Path(args.repo_path).resolve())


def _cmd_level_2_against(args: argparse.Namespace, admitted, repo_root: Path) -> int:
    repo_root = repo_root.resolve()
    packet = admitted.packet
    dossier_id = packet.get("subject_id")
    feature_request = _handoff_scope_text(packet)

    # Unit D12 tasks/02 (ADR 0102 §2): same recycle wiring as `cmd_plan` — the reviewer's
    # reason is folded into the request text seen by Feature Planning, and the argv
    # needed to replay this exact level-2 session is stashed on the packet it produces.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    level2_recycle_argv = [
        "--handoff-packet-id", args.handoff_packet_id,
        "--repo-connection-id", args.repo_connection_id,
    ]
    if args.repo_path:
        # A bare local invocation stashes its own path (unchanged, pre-R19 shape);
        # a job-queue invocation stashes only the connection id, so a later replay
        # clones fresh through `per_run_checkout` rather than reusing a path that no
        # longer exists once this run's own ephemeral clone is deleted.
        level2_recycle_argv += ["--repo-path", str(repo_root)]
    if recycle_reason:
        feature_request = (
            "[Recycled — Feature Planning is regenerating this per-repo spec from a "
            f"reviewer's reason]\nReason: {recycle_reason}\n\n{feature_request}"
        )

    config = load_config(repo_root)
    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    # ADR 0238 (spec phase-b/87 VD1): the level-2 run is the Analysis phase; its request is
    # the hand-off's subject, its connection the one it was admitted against.
    inputs = _load_planning_inputs(
        args, org_id=packet.get("tenant_id"), connection_id=args.repo_connection_id,
        dossier_id=dossier_id, repo_root=repo_root, phase="analysis", action="level-2",
    )
    if inputs is None:
        return 1
    slots, manifest, code_files, bundle = inputs

    context = ContextBus(
        modified_files=code_files,
        feature_request=feature_request,
        metadata={"repo_root": str(repo_root)},
    )
    _apply_planning_inputs(context, slots, manifest)
    _prepare_repo_docs_choice(
        context, slots, manifest, bundle,
        org_id=packet.get("tenant_id"), dossier_id=dossier_id, connection_id=args.repo_connection_id,
    )
    logger.info("Running Product Understanding Agent...")
    ProductUnderstandingAgent().execute(context)
    if context.product_understanding:
        context.metadata.setdefault("produced_by", {})["product_understanding"] = "product_understanding"

    # G1.1 (ADR 0122 §5): `impact`, `correct`, `native`, `eval_harness` and `dossier` all
    # run Incident Learning; the planning and build paths did not, so the identical code
    # got incident citations through one entry point and none through another. The agent is
    # deterministic and takes no client, so this resolves no model and adds no seam. No
    # `incidents/` directory means an empty list, never an error.
    logger.info("Running Incident Learning Agent...")
    IncidentLearningAgent().execute(context)
    if context.past_incidents:
        context.metadata.setdefault("produced_by", {})["past_incidents"] = "incident_learning"

    logger.info("Running Feature Planning Agent (level-2, scoped to the repo hand-off)...")
    # A job-queue invocation carries no `--org-id` (unit R19 tasks/05, VD11) — the org is
    # the admitted hand-off's own tenant_id, the same value already used above for cloning.
    # "local" only when this is genuinely a bare local invocation with no packet org (should
    # not happen for a signed packet, kept as a defensive fallback, not the normal case).
    run_record = start_run_record(
        tenant_id=packet.get("tenant_id") or "local",
        repo=repo_root.name,
        pr_number=0,
        action="level-2",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    return _run_feature_planning(
        args, context, run_record, repo_root, feature_request,
        subject_type="dossier", subject_id=dossier_id,
        repo_connection_ids=[args.repo_connection_id],
        recycle_of=recycle_of, recycle_producer_action="level-2", recycle_producer_argv=level2_recycle_argv,
        handoff_packet_id=args.handoff_packet_id,
        stage="level-2",
        # unit U40 (ADR 0221 §2, spec phase-b/83 VD5): hosted planning runs the Analysis
        # phase (ADR 0217 §3) — the full run writes no acceptance criteria, so §12 could
        # never be signed. Ratifying §12 enqueues the Design run.
        planning_phase="analysis",
        bundle=bundle,
    )


def cmd_build(args: argparse.Namespace) -> int:
    """Feature Build: implement an approved Task File as code + tests, self-check the
    diff via Change Impact Analysis, and open a draft PR if the sandbox tests pass."""
    repo_root = Path(args.repo_path).resolve()

    # Unit D11 (ADR 0101): admission check, before anything is read or any run recorded.
    # Fail closed — a missing/unsigned/wrong/unreachable packet ends the command here,
    # non-zero, with no run record. No override flag exists (VD3).
    from agent_core.packet_admission import (
        PacketAdmissionError,
        format_refusal,
        require_admitted_packet,
    )

    try:
        admitted_spec = require_admitted_packet(args.packet_id, expected_type="feature_spec")
    except PacketAdmissionError as err:
        print(format_refusal(err), file=sys.stderr)
        return 1

    # unit U36 (ADR 0218 §5, VD6): Implementation refuses to start while a pending
    # `planning_question` about an earlier stage (intake/triage/analysis/design) is still
    # open — a question tagged verification/release_readiness never blocks it (Review
    # Notes: those stages have not started yet). Read through the same
    # `GET /api/dossiers/{id}/required-packets` channel `require_admitted_packet`'s
    # sibling admission check already opens — no second, hosted-only enforcement point.
    # `PacketAdmissionError`-shaped (fails closed, prints a REFUSED: diagnosis, exit 1,
    # no run record) without reusing that class's own six packet-specific reasons, which
    # this is not one of.
    if getattr(args, "dossier_id", None):
        from agent_core.cli.native import _load_required_set

        _doc, _refusal = _load_required_set(args.dossier_id)
        if _refusal is not None:
            print(_refusal, file=sys.stderr)
            return 1
        blocking_stages = (_doc or {}).get("blocking_target_stages") or []
        if blocking_stages:
            print(
                "REFUSED: Implementation cannot start — dossier "
                f"{args.dossier_id} has a pending clarifying question about "
                f"{', '.join(blocking_stages)}. Answer it before the build starts "
                "(ADR 0218 §5).",
                file=sys.stderr,
            )
            return 1

    # Unit D13 (ADR 0103 §2/VD4, Review Note 5): `--dossier-id` ⇒ the dossier's whole
    # ratified required set is admission-checked **in addition to** the unconditional
    # `feature_spec` check above — never *instead of* it, or the no-dossier path would
    # stop enforcing `feature_spec` and un-fix the bug ADR 0101 exists for.
    dossier_id = getattr(args, "dossier_id", None)
    # unit D17 (ADR 0109 §3/§4, VD8): the `ui_review` gate is doubly conditional — only
    # opened when `ux_designer` is ratified AND the produced diff is UI-touching. Both are
    # dossier-scoped: with no `--dossier-id`, `ux_ratified` stays False and no `ui_review`
    # is ever opened (Review Note 9). `ux_assignee` is the dossier's `ux_designer` slot
    # holder, read from the same required-packets doc (its `ux_intent` entry carries it).
    ux_ratified = False
    ux_assignee = None
    if dossier_id:
        from agent_core.cli.native import _admit_ratified_set, _load_required_set

        doc, refusal = _load_required_set(dossier_id)
        if refusal is not None:
            print(refusal, file=sys.stderr)
            return 1
        rc = _admit_ratified_set(dossier_id, doc=doc)
        if rc != 0:
            return rc
        # `test_plan` is deliberately NOT admitted above (VD8, Review Note 4): it is
        # Verification's input, drafted from this build's PR (ADR 0230 §7).
        ratified = doc.get("ratified_personas") or []
        ux_ratified = "ux_designer" in ratified
        # ADR 0225 §4: `persona_assignees` since `ux_intent` stopped being owed; the entry
        # lookup still serves a server older than that field.
        ux_assignee = (doc.get("persona_assignees") or {}).get("ux_designer") or next(
            (e.get("assignee") for e in (doc.get("entries") or [])
             if e.get("owing_persona") == "ux_designer"),
            None,
        )

    task_file_content = Path(args.task_file).read_text(encoding="utf-8")

    # spec phase-b/60 (ADR 0189 §3c): the request's learnings ride the admitted packet's payload;
    # they reach the build's actual input the same way a recycle reason does — as a section of the
    # task-file text. Context only: no admission logic, no gate, no failure branch.
    learnings = (admitted_spec.packet.get("payload_json") or {}).get("dossier_learnings")
    if learnings:
        task_file_content += "\n\n--- What this request's earlier decisions learned (unit U12) ---\n" + "\n".join(
            f"- {e.get('event')}: {e.get('text')}" for e in learnings
        ) + "\n"

    # Unit D12 tasks/02 (ADR 0102 §2): a recycle re-runs Feature Build with the QA
    # reviewer's reason folded into the task file it works from — the reason must reach
    # the agent's actual input, not just a log line. (Unit U18, ADR 0202 §3: the
    # `test_plan` recycle stash that used to point back at this command was removed with
    # the QE block itself — see the U18 implementation log for the open recycle-target
    # question this leaves.)
    recycle_reason = getattr(args, "recycle_reason", None)
    if recycle_reason:
        task_file_content = (
            task_file_content
            + "\n\n--- QA reviewer requested a regenerated test plan (unit D12 recycle) ---\n"
            + f"Reason: {recycle_reason}\n"
        )

    config = load_config(repo_root)
    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    context = ContextBus(
        task_file_content=task_file_content,
        metadata={"repo_root": str(repo_root)},
    )

    logger.info("Running Product Understanding Agent...")
    ProductUnderstandingAgent().execute(context)
    if context.product_understanding:
        context.metadata.setdefault("produced_by", {})["product_understanding"] = "product_understanding"

    # G1.1 (ADR 0122 §5): `impact`, `correct`, `native`, `eval_harness` and `dossier` all
    # run Incident Learning; the planning and build paths did not, so the identical code
    # got incident citations through one entry point and none through another. The agent is
    # deterministic and takes no client, so this resolves no model and adds no seam. No
    # `incidents/` directory means an empty list, never an error.
    logger.info("Running Incident Learning Agent...")
    IncidentLearningAgent().execute(context)
    if context.past_incidents:
        context.metadata.setdefault("produced_by", {})["past_incidents"] = "incident_learning"

    logger.info("Running Feature Build Agent...")
    # ADR 0216 Correction 2026-09-27 (owner ruling 2026-09-27): this used to be a bare
    # "local" — unlike `cmd_plan`/`cmd_level2` above, which both derive the real org from
    # their admitted packet's own `tenant_id`. That meant every `ui_review` approval this
    # command creates (via `_run_tenant_id`, below) was
    # silently stamped "local" for every org, not just the dev-local case, and the fix for
    # the `dossiers.pr_url` deadlock (below) would have inherited the same mismatch.
    run_record = start_run_record(
        tenant_id=admitted_spec.packet.get("tenant_id") or "local",
        repo=repo_root.name,
        pr_number=0,
        action="build",
        initiated_by=_resolve_initiated_by(args, repo_root),
        dossier_id=dossier_id,
    )
    ticket_key, ticket_url = _extract_ticket_marker(task_file_content)
    try:
        build_agent = FeatureBuildAgent(
            build_llm_client(load_config(repo_root, agent="feature_build")),
            test_command=args.test_command,
            dry_run=args.dry_run,
            self_check=not args.no_self_check,
            ticket_key=ticket_key or None,
            ticket_url=ticket_url or None,
            # ADR 0121: the self-check is a Change Impact call, so it runs on Change
            # Impact's class, not on this agent's code-generation client.
            self_check_client=build_llm_client(load_config(repo_root, agent="change_impact")),
        )
        build_agent.execute(context)
        if context.feature_build:
            context.metadata.setdefault("produced_by", {})["feature_build"] = "build"

        result = context.feature_build
        print("\n=== FEATURE BUILD ===\n")
        if not result:
            finish_run_record(run_record.run_id, status="failed", context=context, error="No result produced.")
            print("No result produced.")
            return 1

        print(f"Status: {result.status}")
        if result.detail:
            print(result.detail)
        if result.patch:
            print("\n--- Proposed patch ---\n")
            print(result.patch)
        if result.explanation:
            print("\n--- Explanation ---\n")
            print(result.explanation)
        if result.self_check_report:
            print("\n--- Self-check (Change Impact on own diff) ---\n")
            print(result.self_check_report)
        elif result.self_check_error:
            # G1.3 (ADR 0122 §4): say the check fell over. Printing nothing here reads as
            # "the self-check ran and was clean", which is the failure this field exists
            # to end.
            print(f"\n--- Self-check DID NOT RUN: {result.self_check_error} ---\n")
        if result.test_output:
            print("\n--- Test output (tail) ---\n")
            print(result.test_output)
        if result.pr_url:
            print(f"\nDraft PR opened: {result.pr_url}")
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    exit_code = 0 if result.status in ("dry_run", "proposed", "no_patch_proposed") else 1
    finish_run_record(
        run_record.run_id,
        status="succeeded" if exit_code == 0 else "failed",
        context=context,
        error=None if exit_code == 0 else result.detail,
    )
    if result.status == "proposed" and result.pr_url:
        from agent_monitoring.notifications import notify_approval_created

        # ADR 0216 Correction 2026-09-27 (owner ruling 2026-09-27, option a): write the
        # build's own PR back onto the dossier the moment it exists, before either
        # conditional gate below runs. Without this, `dossiers.pr_url` stays whatever it
        # was at `create_dossier` (usually empty for a non-PR-originated request), and
        # `section_artifact_ready`'s `implementation`/`verification` checks can never
        # pass — `ui_review`/`test_coverage` approve is refused forever
        # (`_require_nonempty_gate_artifact`), and the request can never close.
        #
        # Same call also flushes any question queued for the Implementation stage
        # (unit U36, ADR 0218 §3 Correction 2026-09-27): Implementation has no sequenced
        # signer (its only signer, `ux_designer`/`ui_review`, has `sequence_order=None`),
        # so `_open_next_sequence_step`'s flush never fires for `stage="implementation"` —
        # this is that stage's one real "gate opens" moment, so it is flushed here instead.
        if dossier_id:
            conn = monitoring_db.get_connection()
            try:
                from agent_monitoring.api._helpers import flush_pending_stage_questions, set_request_pr_links

                # ADR 0229 §1: appended to the request's links, never replacing one
                try:
                    set_request_pr_links(conn, run_record.tenant_id, dossier_id, add=result.pr_url, source="build")
                    # ADR 0230: the run carries its own PR number (the native way), so the
                    # deploy-check no longer needs a merge-gate row to find it.
                    from agent_core.integrations.github_pr import parse_pr_url

                    monitoring_db.set_run_pr_number(conn, run_record.run_id, parse_pr_url(result.pr_url).number)
                except ValueError:  # not a GitHub PR link: keep it as the single link, as before
                    monitoring_db.update_dossier_pr_url(conn, run_record.run_id, dossier_id, result.pr_url)

                flush_pending_stage_questions(conn, run_record.tenant_id, dossier_id, "implementation")
            finally:
                conn.close()

        # ADR 0230 §7 supersedes ADR 0103 §4: there is no merge gate to admit a signed
        # `test_plan` in front of. QA's guarantee lives in Verification, whose must-exist is
        # the test plan and whose gate is QA's `test_coverage` sign-off; the close cannot
        # open before it.
        #
        # unit D17 (ADR 0109 §3, VD5/VD6/VD9, spec Review Notes 4/5/6): the conditional
        # UX sign-off on the diff. Approving it passes Implementation (`_approve_ui_review`);
        # since ADR 0230 §1 it creates no merge gate. Opens `ui_review` only when BOTH
        # `ux_designer` is ratified AND the produced diff is UI-touching by the frozen, deterministic rule
        # (`agent_core.ui_touching` — no LLM, no scoring, no size threshold). Skipped
        # entirely on the headless path (`ux_ratified` is False without `--dossier-id`).
        if ux_ratified and result.patch:
            from agent_core.ui_touching import changed_paths_in_patch, path_is_ui_touching

            ui_paths = [
                p for p in changed_paths_in_patch(result.patch) if path_is_ui_touching(p)
            ]
            if ui_paths:
                # unit D17 Stage A (ADR 0110). The gate used to answer "does this look and
                # behave as intended?" with `matched_paths` alone — a list of file paths,
                # put in front of a persona who is non-technical by definition. This
                # derives the screens those paths affect and the wording the diff changes,
                # both pure functions of `result.patch` (ADR 0110 §1: capture is
                # runtime-side, never hosted).
                #
                # It ATTACHES beside `matched_paths` and never rewrites it (§2) — the
                # frozen rule's output stays the record of why this gate opened — and it
                # CANNOT block the gate (§3): `summarise_ui_change` catches its own
                # failures and reports `capture_failed` rather than raising, so a
                # derivation bug never stops a merge.
                from agent_core.ui_change_summary import summarise_ui_change

                ui_evidence = summarise_ui_change(result.patch, ui_paths)
                # unit U28 (ADR 0214 §1, spec phase-b/73 VD10): the same pointer discipline,
                # applied uniformly — but nothing regenerates this gate's own diff evidence
                # in place (a rebuild opens a new run and a new `ui_review` approval, never
                # rewrites this one), so this ref is self-referential and inert by
                # construction (owner ruling 2026-09-25, `_current_artifact_version`).
                import hashlib as _hashlib

                _ui_ref_version = _hashlib.sha256(
                    json.dumps({"matched_paths": ui_paths, "ui_evidence": ui_evidence}, sort_keys=True).encode("utf-8")
                ).hexdigest()
                conn = monitoring_db.get_connection()
                try:
                    monitoring_db.create_ui_review_approval(
                        conn,
                        run_record.run_id,
                        result.pr_url,
                        json.dumps(
                            {
                                "dossier_id": dossier_id,
                                "pr_url": result.pr_url,
                                "matched_paths": ui_paths,
                                "ui_evidence": ui_evidence,
                                "persona": "ux_designer",
                                "artifact_refs": [
                                    {"kind": "ui_review_evidence", "id": run_record.run_id, "version": _ui_ref_version}
                                ],
                            }
                        ),
                        persona="ux_designer",
                        assigned_to=ux_assignee,
                    )
                finally:
                    conn.close()
                notify_approval_created("ui_review", run_record.run_id, pr_url=result.pr_url)
                assignment = (
                    f"assigned to {ux_assignee}"
                    if ux_assignee
                    else "unassigned — an org admin may resolve it as a tier-1b "
                    "substitute (ADR 0045 §5)"
                )
                print(
                    "\n  A 'ui_review' gate was opened on the diff this build produced "
                    "(unit D17, ADR 0109 §4).\n"
                    f"    Draft PR (already open, stays draft): {result.pr_url}\n"
                    "    Why: the ratified persona set includes 'ux_designer' and these "
                    "changed paths are UI-touching:\n"
                    + "".join(f"      - {p}\n" for p in ui_paths)
                    # ADR 0110 Stage A — the same derived evidence the card leads with, so
                    # the CLI and the inbox tell the reviewer the same story.
                    + (
                        "    Screens affected: "
                        + ", ".join(str(g["screen"]) for g in ui_evidence.get("screens", []))
                        + "\n"
                        if not ui_evidence.get("capture_failed") and ui_evidence.get("screens")
                        else ""
                    )
                    + (
                        f"    Wording changes detected: {len(ui_evidence.get('text_changes') or [])}\n"
                        if not ui_evidence.get("capture_failed")
                        else "    (Could not summarise this change for the reviewer; the "
                        "gate still opened.)\n"
                    )
                    + f"    Owed by: the UX Designer ({assignment}).\n"
                    "    Next: the UX Designer approves the ui_review gate (that moves the "
                    "request on to Verification) or rejects it and the PR stays draft.",
                    file=sys.stderr,
                )
                return 1

        # ADR 0230 §1: no `feature_build_pr` merge gate — merging happens in GitHub.
        if dossier_id:
            conn = monitoring_db.get_connection()
            try:
                # spec phase-b/82 (ADR 0220 §4, VD1): the PR exists and no UI review is owed, so
                # Implementation has passed — open Verification's turn now, strictly after it.
                # (A UI-touching build returned above; `_approve_ui_review` opens it instead.)
                from agent_monitoring.api._helpers import _open_next_sequence_step

                _open_next_sequence_step(conn, run_record.tenant_id, dossier_id)
            finally:
                conn.close()

    return exit_code
