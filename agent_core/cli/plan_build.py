"""agent-cli plan / build — Feature Planning and Feature Build."""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

from agent_core.context.context_bus import ContextBus, FeatureSpecBuildApproval
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.feature_planning import FeaturePlanningAgent
from agent_core.agents.feature_build import FeatureBuildAgent
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)


def _ticket_to_request_text(ticket) -> str:
    """Normalize a fetched `Ticket` into the plain-language request string Feature
    Planning consumes. Lifted verbatim from `AdoBoardsWebhookHandler` when the ADO
    ticket fetch moved worker-side (unit R3 / ADR 0059) — the D5 thin low-confidence
    prefix travels with it."""
    request_text = f"{ticket.title}\n\n{ticket.body}".strip()
    if ticket.acceptance_criteria:
        request_text += "\n\nAcceptance Criteria:\n" + "\n".join(
            f"- {item}" for item in ticket.acceptance_criteria
        )
    if ticket.is_thin:
        request_text = (
            "[low-confidence: ticket has little description and no acceptance "
            "criteria — plan from what is available]\n\n" + request_text
        )
    return request_text


def _create_ticket_feature_intent(
    conn, tenant_id, *, ticket, provider, feature_request, subject_type, subject_id
) -> dict:
    """Mint the `draft` `feature_intent` the ADO ticket ingress PRODUCES (unit D13,
    ADR 0103 §3, VD6/VD7).

    `producer='customer_upload'` — the document is the customer's, authored in their
    tracker outside our loop; recording it as `agent` would be a provenance lie
    (ADR 0099). `produced_by` is `"<provider>:<work-item-key>"`. It is **never
    auto-signed** (ADR 0035) — the feature reads yellow until a Business Stakeholder
    signs. `Ticket.is_thin` (deterministic, already computed) is written as the
    shape-review verdict, tagged with its source so it is never mistaken for ADR 0099
    §5's bounded LLM pass — a thin ticket then fires the existing
    `shape_review_thin_or_missing` yellow condition with no new yellow logic.
    """
    payload = {
        "summary": (ticket.title or spec_approval_summary(feature_request) or ticket.key),
        "shape_review": {
            "verdict": "thin" if ticket.is_thin else "usable",
            "source": "Ticket.is_thin (deterministic — NOT the ADR 0099 §5 bounded LLM pass)",
        },
    }
    if ticket.acceptance_criteria:
        payload["success_criteria"] = list(ticket.acceptance_criteria)
    return monitoring_db.create_packet(
        conn,
        tenant_id,
        type="feature_intent",
        producer="customer_upload",
        produced_by=f"{provider}:{ticket.key}",
        subject_type=subject_type,
        subject_id=subject_id,
        payload_json=payload,
        status="draft",
    )


def _derive_test_cases_from_patch(patch: str) -> list:
    """The `cases` list the `test_plan` registry shape requires (unit D13, ADR 0103 §4,
    VD9), derived from the test functions the build's diff **actually adds** — not a
    restatement of the task file. Language-agnostic best effort: added `def test_*`,
    `it(...)` / `test(...)` / `describe(...)`, and `[Fact]`/`[Test]`-style methods.
    Always non-empty — if nothing matched, one case pointing at the diff, so the packet
    still carries a reviewable shape."""
    added = "\n".join(
        line[1:]
        for line in patch.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )
    names: list = []
    for m in re.finditer(r"def\s+(test_\w+)", added):
        names.append(m.group(1))
    for m in re.finditer(r"\b(?:it|test|describe)\(\s*[\"'`]([^\"'`]+)", added):
        names.append(m.group(1))
    for m in re.finditer(r"(?:public|void|func|fn)\s+([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", added):
        names.append(m.group(1))
    seen = [n for n in dict.fromkeys(names) if n]
    if not seen:
        return [
            {
                "name": "tests included in the implementation diff",
                "description": (
                    "Feature Build wrote the tests inline in the patch; the draft PR "
                    "diff is the authoritative list."
                ),
                "source": "feature_build self-check (diff had no recognisable test-name pattern)",
            }
        ]
    return [
        {
            "name": n,
            "description": f"Exercised by `{n}`, added in this build's diff.",
            "source": "feature_build self-check — derived from the diff",
        }
        for n in seen
    ]


def spec_approval_summary(feature_request: str) -> str:
    """First non-empty line of the request, capped — the one-line summary carried on both
    the `feature_spec` packet and the `feature_spec_build` approval (unit D11)."""
    return feature_request.strip().splitlines()[0][:200] if feature_request.strip() else ""


def cmd_plan(args: argparse.Namespace) -> int:
    """Feature Planning: turn a plain-language feature request into a Spec Plan + Task
    File, or a short list of clarifying questions if the request is underspecified."""
    repo_root = Path(args.repo_path).resolve()
    from_ticket = getattr(args, "from_ticket", False)
    packet_id = getattr(args, "packet_id", None)
    dossier_id = getattr(args, "dossier_id", None)
    ticket_packet = None  # the ingress-produced `feature_intent`, created below (VD6)

    # unit D13 (ADR 0103 §3): the ingress *produces* a packet; a consumed one alongside
    # it would be two lookup paths (ADR 0101 §1). Usage error, before the ticket fetch.
    if from_ticket and packet_id:
        print(
            "Error: --from-ticket and --packet-id are mutually exclusive — the ticket "
            "ingress mints its own 'feature_intent' packet (ADR 0103 §3).",
            file=sys.stderr,
        )
        return 2

    if from_ticket:
        # Webhook worker path (ADR 0059): the ADO handler enqueued only the work-item
        # reference — the blocking `get_ticket` fetch happens here, out of the request
        # path. A fetch failure (404, auth, timeout) raises → this command exits non-zero
        # → the orchestrator records the job `failed` with captured stderr.
        if not args.ticket_key or args.ticket_provider != "ado":
            print("Error: --from-ticket requires --ticket-key and --ticket-provider ado", file=sys.stderr)
            return 1
        from agent_core.integrations.ado_boards import get_ticket

        ticket = get_ticket(
            args.ticket_key,
            organization=args.ado_organization,
            project=args.ado_project,
        )
        feature_request = _ticket_to_request_text(ticket)
        args.ticket_url = args.ticket_url or ticket.url
        args.ticket_thin = args.ticket_thin or ticket.is_thin
    elif args.request_file:
        request_path = Path(args.request_file)
        if not request_path.is_absolute():
            request_path = repo_root / request_path
        if not request_path.is_file():
            print(f"Error: --request-file not found: {request_path}", file=sys.stderr)
            return 1
        feature_request = request_path.read_text(encoding="utf-8")
    elif args.request:
        feature_request = args.request
    else:
        print("Error: one of --request, --request-file, --from-ticket is required", file=sys.stderr)
        return 1

    # Unit D12 tasks/02 (ADR 0102 §2): a recycle re-runs Feature Planning with the
    # reviewer's reason folded into the request text — the base (pre-fold) text is what
    # gets stashed as this run's own `_recycle_argv` a few lines below, so a *second*
    # recycle does not compound the previous reason into the stored replay text.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    base_feature_request = feature_request
    plan_recycle_argv = ["--repo-path", str(repo_root), "--request", base_feature_request, "--output-dir", str(args.output_dir)]
    if packet_id:
        plan_recycle_argv += ["--packet-id", packet_id]
    if dossier_id:
        plan_recycle_argv += ["--dossier-id", dossier_id]
    if recycle_reason:
        feature_request = (
            "[Recycled — Feature Planning is regenerating this spec from a reviewer's "
            f"reason]\nReason: {recycle_reason}\n\n{feature_request}"
        )

    # unit D13 (ADR 0103 §3, VD5): the human-invoked path is admission-checked exactly
    # as `cmd_build` is — before any LLM client is built and before any run record is
    # started. The ticket ingress path is exempt: it *produces* a packet (below), it does
    # not consume one (ADR 0103 §3 — an ingress is a producer; fail-closed governs
    # consumption). There is no flag that reaches the ingress branch.
    if not from_ticket:
        from agent_core.packet_admission import (
            PacketAdmissionError,
            REFUSAL_MISSING,
            format_refusal,
            require_admitted_packet,
        )

        if not packet_id:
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

    context = ContextBus(
        modified_files=args.files or [],
        feature_request=feature_request,
        metadata={"repo_root": str(repo_root)},
    )
    if args.clarifying_answers:
        context.metadata["clarifying_answers"] = Path(args.clarifying_answers).read_text(encoding="utf-8")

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
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="plan",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )

    subject_type = "dossier" if dossier_id else "run"
    subject_id = dossier_id or run_record.run_id

    if from_ticket:
        # unit D13 (ADR 0103 §3, VD6/VD7): the machine-triggered ingress PRODUCES a
        # `feature_intent` — it does not consume one. Nobody signs it here; the feature
        # reads yellow until a Business Stakeholder does. `require_admitted_packet` is
        # deliberately NOT called on this path (Review Note 1 — an admit-then-catch is a
        # bypass with a `try` around it). The boundary is still enforced, one step
        # downstream, at the already-fail-closed `feature_spec` gate in `cmd_build`.
        conn = monitoring_db.get_connection()
        try:
            ticket_packet = _create_ticket_feature_intent(
                conn,
                run_record.tenant_id,
                ticket=ticket,
                provider=args.ticket_provider,
                feature_request=feature_request,
                subject_type=subject_type,
                subject_id=subject_id,
            )
        finally:
            conn.close()
        logger.info(
            "ticket ingress produced draft feature_intent packet %s (producer=customer_upload) "
            "— the feature reads yellow until a Business Stakeholder signs it",
            ticket_packet["id"],
        )

    return _run_feature_planning(
        args, context, run_record, repo_root, feature_request,
        subject_type=subject_type, subject_id=subject_id,
        recycle_of=recycle_of, recycle_producer_action="plan", recycle_producer_argv=plan_recycle_argv,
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
) -> int:
    """Run Feature Planning against an already-built `ContextBus` and an open run record,
    write `spec.md` / `task.md`, mint the `draft` `feature_spec` packet and open the
    `feature_spec_build` gate. Shared by `cmd_plan` (the human / ticket path) and
    `cmd_level_2` (per-repo planning against a `repo_handoff`) so there is one planning
    flow, not two (spec phase-d/22 `tasks/04` step 2 — no new agent, no new LLM path).

    `repo_connection_ids`, when given, is stamped on the `feature_spec` packet so the
    per-repo build admits it through `tasks/03`'s unchanged path (`tasks/04` step 3).

    `recycle_producer_action`/`recycle_producer_argv` (unit D12 tasks/02, ADR 0102 §2) are
    always stashed onto the packet this call produces — the exact `agent-cli <action>
    <argv>` that would re-invoke this same planning, so a *later* recycle of the packet
    this call is about to write can replay it. `recycle_of`, given only when this call
    *is itself* a recycle re-run, points at the packet being regenerated: the new packet
    supersedes it (`db.supersede_packet`) instead of being created fresh."""
    ticket_key = getattr(args, "ticket_key", None)
    ticket_url = getattr(args, "ticket_url", None)
    ticket_provider = getattr(args, "ticket_provider", None)
    ticket_thin = getattr(args, "ticket_thin", False)
    try:
        planning_agent = FeaturePlanningAgent(build_llm_client(load_config(repo_root, agent="feature_planning")))
        planning_agent.execute(context)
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
                _open_planning_question_gates(
                    run_record, subject_id, result.questions,
                    replay_action=recycle_producer_action, replay_argv=recycle_producer_argv,
                )
            finish_run_record(run_record.run_id, status="pending_clarification", context=context)
            return 0

        output_dir = Path(args.output_dir)
        if not output_dir.is_absolute():
            output_dir = repo_root / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        spec_path = output_dir / "spec.md"
        task_path = output_dir / "task.md"

        task_file_text = result.task_file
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

        if ticket_key and ticket_url and ticket_provider:
            # Non-fatal by design (task 03 step 3) — the spec artifact above already
            # exists whether or not the write-back comment lands.
            if ticket_provider == "ado":
                try:
                    from agent_core.integrations import ado_boards
                    from agent_core.models.ticket import Ticket

                    ticket = Ticket(
                        id=ticket_key, key=ticket_key, title="",
                        url=ticket_url, provider="ado",
                    )
                    ado_boards.post_spec(ticket, result.spec_plan, thin=ticket_thin)
                    print(f"Spec written back as a comment on {ticket_key}.")
                except Exception as exc:
                    logger.warning("Ticket write-back to %s failed (spec artifact still saved): %s", ticket_key, exc)
                    print(f"Warning: could not write the spec back to {ticket_key}: {exc}", file=sys.stderr)
            else:
                logger.warning("No write-back client for ticket provider '%s'; skipping.", ticket_provider)

        # phase-2/04: a PM approves the generated spec before Feature Build ever runs.
        # `feature_spec_build` approval created unconditionally on a successful plan,
        # mirroring cmd_build's unconditional `feature_build_pr` creation below. Named
        # `feature_spec_build`, not `feature_spec` — that string is already
        # _open_dossier_scope_and_spec_gates' PM ratification gate on dossier section 03
        # (ADR 0022); same persona, different mechanism, would silently misroute if reused.
        # build_argv_extra excludes --task-file deliberately — task.md on disk can't be
        # trusted to still hold this exact content by approval time; the approve handler
        # (Task 02) writes task_file_text fresh instead.
        from agent_monitoring.notifications import notify_approval_created

        conn = monitoring_db.get_connection()
        try:
            # Unit D11 (ADR 0101): the typed `feature_spec` packet that will admit the
            # build. Created `draft` here; the PM's approval of the gate below is the
            # human signing act (`_approve_feature_spec_build_approval` calls
            # `sign_packet` and threads `--packet-id` into the enqueued build).
            # Unit D13 (ADR 0103 §2/VD4): `--dossier-id` ⇒ the packet is dossier-subjected
            # so yellow and the Required Inputs panel see it; absent ⇒ run-subjected,
            # exactly as D11 shipped.
            feature_spec_payload = {
                "summary": spec_approval_summary(feature_request),
                "acceptance_criteria": [],
                "spec_markdown": result.spec_plan,
            }
            # unit A7 (ADR 0114 §1/§2, VD4, VD7): optional payload keys, omitted (never
            # ""/[]) when the agent produced nothing — task 04 renders an absent key as
            # "none given". `summary` above is untouched (Review Note 3).
            if result.plain_summary:
                feature_spec_payload["plain_summary"] = result.plain_summary
            if result.alternatives:
                feature_spec_payload["alternatives_considered"] = result.alternatives
            if recycle_producer_action and recycle_producer_argv:
                # Unit D12 tasks/02: stashed on every feature_spec packet, recycle or
                # not, so a *future* recycle of this one has something to replay.
                feature_spec_payload["_recycle_action"] = recycle_producer_action
                feature_spec_payload["_recycle_argv"] = recycle_producer_argv
            if recycle_of:
                feature_spec_packet = monitoring_db.supersede_packet(
                    conn, run_record.tenant_id, recycle_of,
                    payload_json=feature_spec_payload, producer="agent", produced_by="feature_planning",
                )
            else:
                feature_spec_packet = monitoring_db.create_packet(
                    conn,
                    run_record.tenant_id,
                    type="feature_spec",
                    producer="agent",
                    produced_by="feature_planning",
                    subject_type=subject_type,
                    subject_id=subject_id,
                    payload_json=feature_spec_payload,
                    repo_connection_ids=repo_connection_ids,
                    status="draft",
                )
            spec_approval = FeatureSpecBuildApproval(
                spec_markdown=result.spec_plan,
                task_file_content=task_file_text,
                repo_root=str(repo_root),
                request_summary=spec_approval_summary(feature_request),
                build_argv_extra=["--repo-path", str(repo_root)],
                feature_spec_packet_id=feature_spec_packet["id"],
            )
            # unit A7 (VD4, VD7): same omit-when-empty convention as the packet payload
            # above — set only when the agent produced something, so `model_dump_json`'s
            # `exclude_none=True` below drops the key entirely rather than writing null.
            if result.plain_summary:
                spec_approval.plain_summary = result.plain_summary
            if result.alternatives:
                spec_approval.alternatives_considered = result.alternatives
            approval_id = monitoring_db.create_feature_spec_build_approval(
                conn, run_record.run_id, spec_approval.model_dump_json(exclude_none=True)
            )
            notify_approval_created(
                "feature_spec_build",
                run_record.run_id,
                conn=conn,
                org_id=run_record.tenant_id,
                approval_id=approval_id,
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    finish_run_record(run_record.run_id, status="succeeded", context=context)
    return 0


def _open_planning_question_gates(
    run_record,
    dossier_id: str,
    questions: List[dict],
    *,
    replay_action: str,
    replay_argv: List[str],
) -> None:
    """Unit D16 (ADR 0108 §1/§2, VD2/VD4/VD8/VD9). One `planning_question` approval per
    **distinct persona present** among `questions` — never one for all of them, never one
    per question (VD2). Assignment follows the same fallback `_maybe_open_closing_gate`
    already runs (VD4): the ratified persona's own claim; else an eligible
    `level_1_decision` signer's claim (`LEVEL_1_ELIGIBLE_PERSONAS`); else unassigned, for
    an org admin to resolve as tier-1b substitute. `approvals.persona` always records the
    *question's* target persona (which may be unset — Review Note 6), never the fallback
    signer. `replay_action`/`replay_argv` are stashed on `patch_data` verbatim (VD1/VD6) —
    `tasks/02` raises rather than reconstruct them if they go missing."""
    from agent_monitoring.api._helpers import (
        LEVEL_1_ELIGIBLE_PERSONAS,
        dossier_persona_claims,
        dossier_required_personas,
    )
    from agent_monitoring.notifications import notify_approval_created

    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, run_record.tenant_id, dossier_id)
        persona_claims = dossier_persona_claims(dossier)
        ratified = set(dossier_required_personas(dossier)["ratified"] or [])

        # VD8: the round is surfaced, never capped — one more than the highest round
        # already opened for this dossier (across every earlier run of this same gate).
        existing = monitoring_db.find_planning_question_approvals(
            conn, run_record.tenant_id, dossier_id=dossier_id
        )
        round_number = 1
        for approval in existing:
            prior_round = (json.loads(approval["patch_data"] or "{}") or {}).get("round") or 0
            round_number = max(round_number, prior_round + 1)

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
                # namespaced distinct from D12's `_recycle_action`/`_recycle_argv` and
                # S6's `auto` payload key (Review Note 8).
                "planning_replay_action": replay_action,
                "planning_replay_argv": list(replay_argv),
            }
            approval_id = monitoring_db.create_planning_question_approval(
                conn, run_record.run_id, json.dumps(payload),
                persona=persona, assigned_to=assigned_to,
            )
            notify_approval_created(
                "planning_question", run_record.run_id,
                conn=conn, org_id=run_record.tenant_id, approval_id=approval_id,
            )
    finally:
        conn.close()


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
    `agent-cli plan`, not a skill-only path (VD10)."""
    repo_root = Path(args.repo_path).resolve()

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

    packet = admitted.packet
    dossier_id = packet.get("subject_id")
    feature_request = _handoff_scope_text(packet)

    # Unit D12 tasks/02 (ADR 0102 §2): same recycle wiring as `cmd_plan` — the reviewer's
    # reason is folded into the request text seen by Feature Planning, and the argv
    # needed to replay this exact level-2 session is stashed on the packet it produces.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    level2_recycle_argv = [
        "--repo-path", str(repo_root),
        "--handoff-packet-id", args.handoff_packet_id,
        "--repo-connection-id", args.repo_connection_id,
    ]
    if recycle_reason:
        feature_request = (
            "[Recycled — Feature Planning is regenerating this per-repo spec from a "
            f"reviewer's reason]\nReason: {recycle_reason}\n\n{feature_request}"
        )

    config = load_config(repo_root)
    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    context = ContextBus(
        feature_request=feature_request,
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

    logger.info("Running Feature Planning Agent (level-2, scoped to the repo hand-off)...")
    run_record = start_run_record(
        tenant_id="local",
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
        require_admitted_packet(args.packet_id, expected_type="feature_spec")
    except PacketAdmissionError as err:
        print(format_refusal(err), file=sys.stderr)
        return 1

    # Unit D13 (ADR 0103 §2/VD4, Review Note 5): `--dossier-id` ⇒ the dossier's whole
    # ratified required set is admission-checked **in addition to** the unconditional
    # `feature_spec` check above — never *instead of* it, or the no-dossier path would
    # stop enforcing `feature_spec` and un-fix the bug ADR 0101 exists for.
    dossier_id = getattr(args, "dossier_id", None)
    qa_ratified = False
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
        # `test_plan` was deliberately NOT admitted above (it is the merge gate's input,
        # circular at Step 0 — VD8, Review Note 4). Remember whether it will be owed.
        ratified = doc.get("ratified_personas") or []
        qa_ratified = "qa_test_owner" in ratified
        ux_ratified = "ux_designer" in ratified
        ux_assignee = next(
            (e.get("assignee") for e in (doc.get("entries") or [])
             if e.get("owing_persona") == "ux_designer"),
            None,
        )

    task_file_content = Path(args.task_file).read_text(encoding="utf-8")

    # Unit D12 tasks/02 (ADR 0102 §2): a recycle re-runs Feature Build with the QA
    # reviewer's reason folded into the task file it works from — the reason must reach
    # the agent's actual input, not just a log line. `build_recycle_argv` is the exact
    # `agent-cli build ...` invocation that would replay this run; it is always stashed
    # onto the `test_plan` packet this run produces, recycle or not, so a *future*
    # recycle of that packet has something to replay.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    build_recycle_argv = ["--repo-path", str(repo_root), "--packet-id", args.packet_id, "--task-file", args.task_file]
    if dossier_id:
        build_recycle_argv += ["--dossier-id", dossier_id]
    if args.test_command:
        build_recycle_argv += ["--test-command", *args.test_command]
    if args.no_self_check:
        build_recycle_argv += ["--no-self-check"]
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
    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="build",
        initiated_by=_resolve_initiated_by(args, repo_root),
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

        # unit D13 (ADR 0103 §4, VD9): Feature Build's self-check DRAFTS a `test_plan`
        # from the tests the build actually wrote — `producer='agent'`, never signed
        # here. Only when `qa_test_owner` is ratified and this run produced a diff (the
        # check is not at Step 0 — Review Note 4). Skipped if a `test_plan` already
        # exists for the subject, so a sign-then-re-run does not stack drafts.
        if qa_ratified and result.patch:
            conn = monitoring_db.get_connection()
            try:
                test_plan_payload = {
                    "cases": _derive_test_cases_from_patch(result.patch),
                    "coverage_notes": (
                        "Drafted by Feature Build's self-check from the tests in "
                        "the diff (ADR 0103 §4, VD9). A human with the "
                        "qa_test_owner slot signs it — or replaces it — before "
                        "the merge gate opens."
                    ),
                    # Unit D12 tasks/02: stashed regardless of path, so a future recycle
                    # of this packet has something to replay.
                    "_recycle_action": "build",
                    "_recycle_argv": build_recycle_argv,
                }
                if recycle_of:
                    # A recycle always writes the superseding version, even if (in
                    # principle) another test_plan already exists for this subject — the
                    # skip-if-exists guard below is for the non-recycle path only.
                    monitoring_db.supersede_packet(
                        conn, run_record.tenant_id, recycle_of,
                        payload_json=test_plan_payload, producer="agent", produced_by="feature_build",
                    )
                elif not monitoring_db.list_packets(
                    conn, run_record.tenant_id, subject_type="dossier",
                    subject_id=dossier_id, type="test_plan",
                ):
                    monitoring_db.create_packet(
                        conn,
                        run_record.tenant_id,
                        type="test_plan",
                        producer="agent",
                        produced_by="feature_build",
                        subject_type="dossier",
                        subject_id=dossier_id,
                        payload_json=test_plan_payload,
                        status="draft",
                    )
            finally:
                conn.close()

        # unit D13 (ADR 0103 §4, VD8): the QA merge gate IS this `feature_build_pr`
        # approval. Immediately before it is created, and only when `qa_test_owner` is
        # ratified, a signed `test_plan` must admit — through the one validation
        # function, no new approval type, no new unconditional stop. Unadmitted ⇒
        # non-zero and NO approval; the already-open draft PR is named so a human sees
        # what waits on the signature.
        if qa_ratified:
            from agent_core.cli.native import _admit_ratified_set

            if _admit_ratified_set(dossier_id, only_types=("test_plan",)) != 0:
                print(
                    f"  NOTE: a draft PR already exists at {result.pr_url} — it is "
                    f"waiting on a signed 'test_plan'. No 'feature_build_pr' merge gate "
                    f"was created; sign the test_plan, then re-run.",
                    file=sys.stderr,
                )
                return 1

        # unit D17 (ADR 0109 §3/§4, VD5/VD6/VD9, spec Review Notes 4/5/6): the SECOND
        # conditional pre-merge-gate step, composed immediately AFTER D13's `test_plan`
        # admission above. Order is deliberate — `test_plan` first (it is the QA merge
        # gate's own input), `ui_review` second — and NEITHER lets `feature_build_pr` be
        # created while the other is unmet: a feature owing both stops for whichever is
        # unmet first, the `test_plan` stop clears on the re-run, and the `ui_review` stop
        # clears when the gate is approved (which is what creates `feature_build_pr` —
        # `_approve_ui_review`). Opens `ui_review` only when BOTH `ux_designer` is ratified
        # AND the produced diff is UI-touching by the frozen, deterministic rule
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
                    "    No 'feature_build_pr' merge gate was created. Next: approve the "
                    "ui_review gate — that is what opens the merge gate — or reject it and "
                    "the PR stays draft.",
                    file=sys.stderr,
                )
                return 1

        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_approval(conn, run_record.run_id, "feature_build_pr", result.pr_url)
        finally:
            conn.close()
        notify_approval_created("feature_build_pr", run_record.run_id, pr_url=result.pr_url)

    return exit_code
