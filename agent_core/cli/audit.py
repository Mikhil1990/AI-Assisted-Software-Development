"""agent-cli audit — Compliance & Architecture Audit (Phase 4 spec 01)."""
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


def _format_audit_delta(findings: List[dict], previous: object) -> str:
    """Delta view (Task 02 step 6): lead with new/resolved findings against the previous
    `audit_reports` row of the same kind, not a full listing every time."""
    current_files = {f["file"] for f in findings}
    if previous is None:
        return f"\n=== DELTA ===\n\nNo previous report of this kind — {len(current_files)} finding(s), all new."
    previous_files = {f["file"] for f in json.loads(previous["findings_json"])}
    new_files = sorted(current_files - previous_files)
    resolved_files = sorted(previous_files - current_files)
    if not new_files and not resolved_files:
        return "\n=== DELTA ===\n\nNo change since the previous report of this kind."
    lines = ["\n=== DELTA ==="]
    lines.append(f"\nNew findings ({len(new_files)}):")
    lines.extend(f"  - {f}" for f in new_files) if new_files else lines.append("  (none)")
    lines.append(f"\nResolved findings ({len(resolved_files)}):")
    lines.extend(f"  - {f}" for f in resolved_files) if resolved_files else lines.append("  (none)")
    return "\n".join(lines)


def cmd_audit(args: argparse.Namespace) -> int:
    """Run the Compliance & Architecture Audit (Phase 4 spec 01): Task 01's deterministic
    keystone/layering-concentration pass, then Task 02's LLM narration over the capped
    candidates, persisted with a delta view against the previous report of the same kind.
    Standalone `agent-cli` action (Verified Decision 6) — no scheduler dependency."""
    repo_root = Path(args.repo_path).resolve()
    map_path = repo_root / "codebase-map.json"
    if not map_path.is_file():
        print(f"Error: {map_path} not found. Generate the codebase map first.", file=sys.stderr)
        return 1

    codebase_map = CodebaseMap(map_path)
    deterministic = run_deterministic_pass(codebase_map)
    findings = [{"file": f.file, "degree": f.degree} for f in deterministic.findings]
    kind = args.kind

    if args.dry_run:
        print("=== DRY RUN — ARCHITECTURE AUDIT ===")
        print(f"Fingerprint: {deterministic.fingerprint}")
        print(f"Findings ({len(findings)}):")
        for f in findings:
            print(f"  - {f['file']} (degree {f['degree']})")
        return 0

    config = load_config(repo_root, agent="audit")
    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Architecture Audit Agent...")
    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="audit",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    context = ContextBus(
        audit_findings=findings,
        metadata={"repo_root": str(repo_root)},
    )
    narrative = None
    try:
        try:
            audit_client = build_llm_client(config)
            audit_agent = ArchitectureAuditAgent(audit_client)
            audit_agent.execute(context)
            narrative = context.audit_narrative
        except Exception as exc:
            # Per Task 02 step 5: narrative is nullable — a failed LLM pass degrades the
            # report, it does not lose it. The deterministic findings still get persisted.
            logger.warning(f"LLM narration failed; persisting deterministic-only report: {exc}")

        conn = monitoring_db.get_connection()
        try:
            previous = monitoring_db.get_latest_audit_report(conn, kind=kind)
            monitoring_db.create_audit_report(
                conn,
                kind=kind,
                findings_json=json.dumps(findings),
                fingerprint=deterministic.fingerprint,
                run_id=run_record.run_id,
                narrative=narrative,
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    report = narrative or "(no narrative — LLM pass unavailable; deterministic findings only)"
    print("\n=== ARCHITECTURE AUDIT REPORT ===\n")
    print(report)
    print(_format_audit_delta(findings, previous))

    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)

    return 0
