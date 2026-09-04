"""agent-cli impact / impact-pr / impact-pr-publish."""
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


def cmd_impact(args: argparse.Namespace) -> int:
    """Run Change Impact Analysis on a local checkout (CI / legacy mode)."""
    repo_root = Path(args.repo_path).resolve()
    diff, modified_files, diff_meta = resolve_impact_diff(
        repo_root,
        base_branch=args.base,
        local_mode=args.local,
        head_branch=args.head,
        pr_number=args.pr,
    )

    if not modified_files:
        print(format_no_diff_help(diff_meta))
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "diff": diff_meta},
    )

    config = load_config(repo_root)

    logger.info("Running Product Understanding Agent...")
    pu_agent = ProductUnderstandingAgent(build_llm_client(load_config(repo_root, agent="product_understanding")))
    pu_agent.execute(context)
    if context.product_understanding:
        context.metadata.setdefault("produced_by", {})["product_understanding"] = "product_understanding"

    logger.info("Running Incident Learning Agent...")
    incident_agent = IncidentLearningAgent()
    incident_agent.execute(context)
    if context.past_incidents:
        context.metadata.setdefault("produced_by", {})["past_incidents"] = "incident_learning"

    if args.dry_run:
        print("=== DRY RUN — CHANGE IMPACT ===")
        print(f"Diff source: {diff_meta.get('diff_source', 'unknown')}")
        if diff_meta.get("fork_parent"):
            print(f"Fork parent: {diff_meta['fork_parent']}")
        print(f"Modified files: {context.modified_files}")
        if context.past_incidents:
            print(f"Past incidents cited: {[i.title for i in context.past_incidents]}")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Change Impact Analysis Agent...")
    run_record = start_run_record(
        tenant_id="local",
        repo=diff_meta.get("repo") or repo_root.name,
        pr_number=diff_meta.get("number", 0),
        action="impact",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        cia_client = build_llm_client(load_config(repo_root, agent="change_impact"))
        cia_agent = ChangeImpactAnalysisAgent(cia_client, detection_mode=getattr(args, "detection_mode", None))
        cia_agent.execute(context)
        if context.change_impact_report:
            context.metadata.setdefault("produced_by", {})["change_impact_report"] = "impact"

        report = context.change_impact_report or "No report generated."
        print("\n=== CHANGE IMPACT REPORT ===\n")
        print(report)

        try:
            _write_report(report, Path(args.output), repo_root)
        except Exception as e:
            print(f"Warning: Could not save report file: {e}", file=sys.stderr)
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)

    return 0


def cmd_impact_pr(args: argparse.Namespace) -> int:
    """Model B (hosted webhook) Change Impact Analysis for one PR — the job-queue
    subprocess `JobWorkerPool` dispatches for the `impact-pr` action that
    `GitHubWebhookHandler.handle_request` enqueues instead of running inline (ADR 0026).
    Re-derives the tenant from `--tenant-id` (already resolved once by the webhook
    handler before it enqueued) and runs the same steps 4-7 the inline pipeline used to
    run synchronously inside the webhook request."""
    from agent_core.pipeline import run_model_b_pr_pipeline
    from agent_core.tenant_registry import TenantRegistry
    from agent_monitoring.history import AgentHistoryEngine

    tenant_config = TenantRegistry().lookup_by_tenant_id(args.tenant_id)
    if not tenant_config:
        print(f"Error: no tenant found for tenant-id '{args.tenant_id}'", file=sys.stderr)
        return 1

    result = run_model_b_pr_pipeline(
        tenant_config,
        repo_full_name=args.repo_full_name,
        pr_number=args.pr,
        action=args.action,
        fireworks_api_key=os.environ.get("FIREWORKS_API_KEY", ""),
        github_app_id=os.environ.get("GITHUB_APP_ID", ""),
        github_app_private_key=os.environ.get("GITHUB_APP_PRIVATE_KEY", ""),
        history_engine=AgentHistoryEngine(),
    )

    # Unit R11 / ADR 0064: the pipeline stopped short of the PR — open the `pr_review`
    # gate here (cli.py already owns the monitoring-DB dependency for this flow).
    if result.get("status") == "queued_for_review":
        d = result["details"]
        pr_url = f"https://github.com/{d['repo_full_name']}/pull/{d['pr']}"
        payload = json.dumps(
            {
                "repo_full_name": d["repo_full_name"],
                "pr_number": d["pr"],
                "tenant_id": d["tenant_id"],
                "action": d["action"],
                "run_id": d["run_id"],
                "report": result["report"],
            }
        )
        conn = monitoring_db.get_connection()
        try:
            approval_id = monitoring_db.create_pr_review_approval(
                conn, d["run_id"], pr_url, payload
            )
        finally:
            conn.close()
        try:
            from agent_monitoring.notifications import notify_approval_created

            notify_approval_created("pr_review", d["run_id"], detail=f"Approval ID: {approval_id}")
        except Exception:
            pass
        result["details"]["approval_id"] = approval_id

    print(json.dumps(result))
    return 0 if result.get("status") in ("success", "ignored", "queued_for_review") else 1


def cmd_impact_pr_publish(args: argparse.Namespace) -> int:
    """Unit R11 / ADR 0064: post the one sticky PR comment once a human has resolved the
    `pr_review` gate. Enqueued as the `impact-pr-publish` action by
    `agent_monitoring/api.py`'s approve/reject handlers — never an operator command. The
    GitHub App token exchange happens here, in the worker, not the API request path
    (ADR 0059)."""
    from agent_core.pipeline import run_model_b_pr_publish
    from agent_core.tenant_registry import TenantRegistry

    conn = monitoring_db.get_connection()
    try:
        approval = monitoring_db.get_approval(conn, args.tenant_id, args.approval_id)
    finally:
        conn.close()
    if not approval:
        print(
            f"Error: no approval '{args.approval_id}' for tenant '{args.tenant_id}'",
            file=sys.stderr,
        )
        return 1
    if approval.get("type") != "pr_review":
        print(
            f"Error: approval '{args.approval_id}' is type '{approval.get('type')}', not pr_review",
            file=sys.stderr,
        )
        return 1

    try:
        payload = json.loads(approval.get("patch_data") or "{}")
    except json.JSONDecodeError as exc:
        print(f"Error: pr_review payload is not valid JSON: {exc}", file=sys.stderr)
        return 1

    tenant_config = TenantRegistry().lookup_by_tenant_id(args.tenant_id)
    if not tenant_config:
        print(f"Error: no tenant found for tenant-id '{args.tenant_id}'", file=sys.stderr)
        return 1

    result = run_model_b_pr_publish(
        tenant_config,
        repo_full_name=payload["repo_full_name"],
        pr_number=payload["pr_number"],
        decision=args.decision,
        report=payload.get("report", ""),
        reason=approval.get("reason"),
        github_app_id=os.environ.get("GITHUB_APP_ID", ""),
        github_app_private_key=os.environ.get("GITHUB_APP_PRIVATE_KEY", ""),
    )
    print(json.dumps(result))
    return 0
