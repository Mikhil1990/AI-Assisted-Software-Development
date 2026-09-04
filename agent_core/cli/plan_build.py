"""agent-cli plan / build — Feature Planning and Feature Build."""
import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.context.context_bus import ContextBus, FeatureSpecBuildApproval, PolicyGuardrailCandidate
from agent_core.models.providers import create_config_from_dict
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.code_correction import CodeCorrectionAgent, apply_and_propose_patch
from agent_core.agents.feature_planning import FeaturePlanningAgent
from agent_core.agents.feature_build import FeatureBuildAgent
from agent_core.agents.pr_review import PRReviewAgent
from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError
from agent_core.agents.audit import ArchitectureAuditAgent
from agent_core.agents.infra_audit import InfraDigestAgent
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.audit import run_deterministic_pass
from agent_core.infra_audit import (
    discover_bicep_files,
    run_live_drift_check,
    run_live_inventory,
    run_template_parsing,
)
from agent_core.models.tenant import (
    AwsEnvironment,
    AzureEnvironment,
    GcpEnvironment,
    TenantEnvironment,
)
from agent_core.context.codebase_map import CodebaseMap
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_local_repo_path,
)
from agent_core.git_context import format_no_diff_help, resolve_impact_diff
from agent_core import git_credentials
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, resolve_sandbox_config, truncate_diff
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


def cmd_plan(args: argparse.Namespace) -> int:
    """Feature Planning: turn a plain-language feature request into a Spec Plan + Task
    File, or a short list of clarifying questions if the request is underspecified."""
    repo_root = Path(args.repo_path).resolve()

    if getattr(args, "from_ticket", False):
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

    logger.info("Running Feature Planning Agent...")
    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="plan",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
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
                print(f"- {q}")
            finish_run_record(run_record.run_id, status="pending_clarification", context=context)
            return 0

        output_dir = Path(args.output_dir)
        if not output_dir.is_absolute():
            output_dir = repo_root / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        spec_path = output_dir / "spec.md"
        task_path = output_dir / "task.md"

        task_file_text = result.task_file
        if args.ticket_key:
            # Carries the ticket through to `agent-cli build --task-file ...` without a
            # second flag a human would have to remember to pass — build extracts this
            # marker straight back out of the task file it already reads (Verified
            # Decision D6, phase-2/03 task 03 step 4).
            task_file_text += (
                f"\n\n{TICKET_MARKER_PREFIX}key={args.ticket_key} "
                f"url={args.ticket_url or ''} -->\n"
            )
        spec_path.write_text(result.spec_plan, encoding="utf-8")
        task_path.write_text(task_file_text, encoding="utf-8")

        print("\n=== SPEC PLAN ===\n")
        print(result.spec_plan)
        print("\n=== TASK FILE ===\n")
        print(result.task_file)
        print(f"\nWritten to {spec_path} and {task_path}")

        if args.ticket_key and args.ticket_url and args.ticket_provider:
            # Non-fatal by design (task 03 step 3) — the spec artifact above already
            # exists whether or not the write-back comment lands.
            if args.ticket_provider == "ado":
                try:
                    from agent_core.integrations import ado_boards
                    from agent_core.models.ticket import Ticket

                    ticket = Ticket(
                        id=args.ticket_key, key=args.ticket_key, title="",
                        url=args.ticket_url, provider="ado",
                    )
                    ado_boards.post_spec(ticket, result.spec_plan, thin=args.ticket_thin)
                    print(f"Spec written back as a comment on {args.ticket_key}.")
                except Exception as exc:
                    logger.warning("Ticket write-back to %s failed (spec artifact still saved): %s", args.ticket_key, exc)
                    print(f"Warning: could not write the spec back to {args.ticket_key}: {exc}", file=sys.stderr)
            else:
                logger.warning("No write-back client for ticket provider '%s'; skipping.", args.ticket_provider)

        # phase-2/04: a PM approves the generated spec before Feature Build ever runs.
        # `feature_spec_build` approval created unconditionally on a successful plan,
        # mirroring cmd_build's unconditional `feature_build_pr` creation below. Named
        # `feature_spec_build`, not `feature_spec` — that string is already
        # _open_dossier_scope_and_spec_gates' PM ratification gate on dossier section 03
        # (ADR 0022); same persona, different mechanism, would silently misroute if reused.
        # build_argv_extra excludes --task-file deliberately — task.md on disk can't be
        # trusted to still hold this exact content by approval time; the approve handler
        # (Task 02) writes task_file_text fresh instead.
        spec_approval = FeatureSpecBuildApproval(
            spec_markdown=result.spec_plan,
            task_file_content=task_file_text,
            repo_root=str(repo_root),
            request_summary=feature_request.strip().splitlines()[0][:200] if feature_request.strip() else "",
            build_argv_extra=["--repo-path", str(repo_root)],
        )
        from agent_monitoring.notifications import notify_approval_created

        conn = monitoring_db.get_connection()
        try:
            approval_id = monitoring_db.create_feature_spec_build_approval(
                conn, run_record.run_id, spec_approval.model_dump_json()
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


def cmd_build(args: argparse.Namespace) -> int:
    """Feature Build: implement an approved Task File as code + tests, self-check the
    diff via Change Impact Analysis, and open a draft PR if the sandbox tests pass."""
    repo_root = Path(args.repo_path).resolve()
    task_file_content = Path(args.task_file).read_text(encoding="utf-8")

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

        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_approval(conn, run_record.run_id, "feature_build_pr", result.pr_url)
        finally:
            conn.close()
        notify_approval_created("feature_build_pr", run_record.run_id, pr_url=result.pr_url)

    return exit_code
