"""agent-cli correct — the closed correction loop on a local checkout."""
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


def cmd_correct(args: argparse.Namespace) -> int:
    """Run the closed loop (Product Understanding -> Incident Learning -> Change Impact ->
    Code Correction) on a local checkout, proposing a safeguard PR when a past incident
    is implicated."""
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

    if not context.past_incidents:
        print("No past incidents implicated by this diff; nothing to correct.")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Change Impact Analysis Agent...")
    run_record = start_run_record(
        tenant_id="local",
        repo=diff_meta.get("repo") or repo_root.name,
        pr_number=diff_meta.get("number", 0),
        action="correct",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        cia_client = build_llm_client(load_config(repo_root, agent="change_impact"))
        cia_agent = ChangeImpactAnalysisAgent(cia_client, detection_mode=getattr(args, "detection_mode", None))
        cia_agent.execute(context)
        if context.change_impact_report:
            context.metadata.setdefault("produced_by", {})["change_impact_report"] = "change_impact"

        print("\n=== CHANGE IMPACT REPORT ===\n")
        print(context.change_impact_report or "No report generated.")

        require_patch_approval = getattr(args, "require_patch_approval", False)
        blast_radius_gate = getattr(args, "require_patch_approval_if_blast_radius_exceeds", None)
        score = context.product_understanding.blast_radius_score if context.product_understanding else None
        if blast_radius_gate is not None and score is not None and score.blast_radius > blast_radius_gate:
            if not require_patch_approval:
                logger.info(
                    "Blast radius %d exceeds --require-patch-approval-if-blast-radius-exceeds %d; "
                    "forcing --require-patch-approval on for this run.",
                    score.blast_radius, blast_radius_gate,
                )
            require_patch_approval = True
        logger.info("Running Code Correction Agent...")
        correction_client = build_llm_client(load_config(repo_root, agent="code_correction"))
        correction_agent = CodeCorrectionAgent(
            correction_client,
            test_command=args.test_command,
            dry_run=args.dry_run,
            require_patch_approval=require_patch_approval,
            approval_sink=_patch_approval_sink(run_record.run_id) if require_patch_approval else None,
        )
        correction_agent.execute(context)
        if context.code_correction:
            context.metadata.setdefault("produced_by", {})["code_correction"] = "correct"

        result = context.code_correction
        print("\n=== CODE CORRECTION ===\n")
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
        if result.test_output:
            print("\n--- Test output (tail) ---\n")
            print(result.test_output)
        if result.pr_url:
            print(f"\nPR opened: {result.pr_url}")
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    exit_code = 0 if result.status in (
        "dry_run", "proposed", "skipped_no_incident", "no_patch_proposed", "pending_patch_approval"
    ) else 1
    if result.status == "pending_patch_approval":
        # Run is marked pending, not succeeded/failed yet — agent_monitoring/api.py's
        # approve/reject flow for the code_correction_patch item updates the run's final
        # status (succeeded/failed/rejected) once a human resolves the approval.
        finish_run_record(run_record.run_id, status="pending_approval", context=context)
        return exit_code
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
            monitoring_db.create_approval(
                conn, run_record.run_id, "code_correction_pr", result.pr_url, persona="tech_lead"
            )
        finally:
            conn.close()
        notify_approval_created("code_correction_pr", run_record.run_id, pr_url=result.pr_url)

    return exit_code
