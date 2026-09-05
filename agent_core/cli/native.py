"""agent-cli context / plan-context / apply-patch — the deterministic no-LLM steps the claude_plugin skills call."""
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


def cmd_context(args: argparse.Namespace) -> int:
    """Deterministic context gathering (diff + Product Understanding + Incident Learning) —
    no LLM call. Used by the claude_plugin change-impact/code-correction skills so the
    calling Claude Code session can do the actual Change Impact / Code Correction reasoning
    natively (this same conversation, no nested `claude` CLI subprocess) instead of shelling
    out to `agent-cli impact`/`agent-cli correct`, which spawn their own single-shot LLM call.
    """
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

    ProductUnderstandingAgent().execute(context)
    IncidentLearningAgent().execute(context)

    output = {
        "git_diff": context.git_diff,
        "modified_files": context.modified_files,
        "product_understanding": context.product_understanding.model_dump() if context.product_understanding else None,
        "past_incidents": [record.model_dump() for record in context.past_incidents],
        "incident_blind_spots": context.metadata.get("incident_blind_spots", []),
        "diff_meta": diff_meta,
    }
    text = json.dumps(output, indent=2)
    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = repo_root / output_path
        output_path.write_text(text, encoding="utf-8")
        print(f"Context written to {output_path}")
    else:
        print(text)
    return 0


def cmd_plan_context(args: argparse.Namespace) -> int:
    """Deterministic context gathering for Feature Planning (no LLM call) — Product
    Understanding context scoped to any files the caller already suspects are related
    (from earlier conversation, if any), plus the full product-rules.md so the planner
    still has something to ground on when no files are known yet. Used by the
    claude_plugin feature-planning skill so the calling Claude Code session can ask
    clarifying questions and write the Spec Plan/Task File itself instead of via an
    `agent-cli plan` subprocess call."""
    repo_root = Path(args.repo_path).resolve()
    context = ContextBus(modified_files=args.files or [], metadata={"repo_root": str(repo_root)})
    ProductUnderstandingAgent().execute(context)

    from agent_core.agents.onboarding import resolve_repo_profile_dir

    rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
    product_rules_full = rules_file.read_text(encoding="utf-8") if rules_file.is_file() else ""

    output = {
        "product_understanding": context.product_understanding.model_dump() if context.product_understanding else None,
        "product_rules_full": product_rules_full,
    }
    text = json.dumps(output, indent=2)
    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = repo_root / output_path
        output_path.write_text(text, encoding="utf-8")
        print(f"Context written to {output_path}")
    else:
        print(text)
    return 0


def cmd_apply_patch(args: argparse.Namespace) -> int:
    """Deterministic apply/test/push/PR step (no LLM call) — applies a patch produced
    elsewhere (e.g. natively by a Claude Code skill session) on a new branch, runs the
    sandbox test command, and opens a PR only if it passes. Wraps the same
    apply_and_propose_patch() the CodeCorrectionAgent itself uses. --draft/--pr-title/
    --commit-message let feature-build reuse this same step for its own draft PRs
    instead of forking the apply/test/push/PR logic."""
    repo_root = Path(args.repo_path).resolve()
    patch = Path(args.patch_file).read_text(encoding="utf-8")
    explanation = Path(args.explanation_file).read_text(encoding="utf-8") if args.explanation_file else ""
    change_impact_report = (
        Path(args.impact_report_file).read_text(encoding="utf-8") if args.impact_report_file else "(none)"
    )

    result = apply_and_propose_patch(
        repo_root=repo_root,
        patch=patch,
        explanation=explanation,
        test_command=args.test_command,
        incident_titles=args.incident_titles or "",
        draft=getattr(args, "draft", False),
        pr_title=getattr(args, "pr_title", None),
        commit_message=getattr(args, "commit_message", None),
        change_impact_report=change_impact_report,
        branch_prefix=args.branch_prefix,
    )

    print(json.dumps(result.model_dump(), indent=2))
    if result.detail:
        print(f"\n{result.detail}", file=sys.stderr if result.status != "proposed" else sys.stdout)
    return 0 if result.status == "proposed" else 1
