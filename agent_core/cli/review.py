"""agent-cli review — offline PR review from a GitHub PR link."""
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


def cmd_review(args: argparse.Namespace) -> int:
    """Offline PR Review from a GitHub PR link."""
    pr_ref = parse_pr_url(args.pr_url)
    repo_root = resolve_local_repo_path(pr_ref, Path(args.repo_path) if args.repo_path else None)

    if not repo_root:
        print(
            "Warning: No local clone found for constitution/map. "
            "Run `agent-cli onboard-repo --repo-url ...` first, or pass --repo-path.",
            file=sys.stderr,
        )
        repo_root = Path(args.repo_path or ".").resolve()

    diff, modified_files, pr_metadata = fetch_pr_diff(pr_ref, repo_path=repo_root)
    if not modified_files:
        print("No modified files found in PR. Nothing to review.")
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "pr": pr_metadata},
    )

    config = load_config(repo_root)

    if args.dry_run:
        print("=== DRY RUN — PR REVIEW ===")
        print(f"PR: {pr_ref.url}")
        print(f"Repo path: {repo_root}")
        print(f"Modified files: {modified_files}")
        pu_agent = ProductUnderstandingAgent(build_llm_client(config))
        pu_agent.execute(context)
        print(f"Related files: {context.product_understanding.related_files if context.product_understanding else []}")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running PR Review Agent (offline)...")
    run_record = start_run_record(
        tenant_id="local",
        repo=pr_ref.full_name,
        pr_number=pr_ref.number,
        action="review",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        review_agent = PRReviewAgent(build_llm_client(load_config(repo_root, agent="pr_review")))
        review_agent.execute(context)

        report = context.metadata.get("pr_review_report") or "No PR review report generated."
        print("\n=== PR REVIEW REPORT ===\n")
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
