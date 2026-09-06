"""agent-cli pipeline-audit / pipeline-rerun-proposal / pipeline-author / sre-digest (Track C units R8, R9, R10)."""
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
from agent_core.cli.infra import CLOUD_PROPOSAL_SPOOL_PATH, _cloud_proposal_creds


def _pipeline_ctx(args: argparse.Namespace, repo_root: Path):
    from agent_core.integrations.pipeline_query import PipelineQueryContext

    system = args.system
    tenant_env = None
    if system == "aws":
        tenant_env = _tenant_env_for_cloud("aws", args)
    return PipelineQueryContext(
        repo_root=str(repo_root),
        repo_slug=getattr(args, "repo_slug", None) or _git_repo_slug(repo_root),
        github_token=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"),
        ado_org_url=getattr(args, "ado_org_url", None) or os.environ.get("ADO_ORG_URL"),
        ado_project=getattr(args, "ado_project", None) or os.environ.get("ADO_PROJECT"),
        tenant_env=tenant_env,
        region=getattr(args, "region", None),
    )


def cmd_pipeline_audit(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]`
    (spec phase-b/23 unit R8). Read-only: lists the CI system's pipelines and their recent
    runs, has `DevOpsAgent` narrate them (answering `--question` from the structured read
    only), and — unless `--dry-run` — persists the digest via
    `create_audit_report(kind="pipeline")` (VD4). Triggers nothing."""
    from agent_core.agents.devops import DevOpsAgent
    from agent_core.integrations import pipeline_query

    repo_root = Path(args.repo_path).resolve()
    ctx = _pipeline_ctx(args, repo_root)
    try:
        pipelines = pipeline_query.list_pipelines(args.system, ctx)
        runs: list = []
        for p in pipelines:
            runs.extend(pipeline_query.recent_runs(args.system, p.id, ctx))
    except (ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    pipelines_j = [
        {"id": p.id, "name": p.name, "system": p.system, "source_ref": p.source_ref}
        for p in pipelines
    ]
    runs_j = [
        {
            "id": r.id,
            "pipeline_id": r.pipeline_id,
            "status": r.status,
            "conclusion": r.conclusion,
            "started_at": r.started_at,
            "head_sha": r.head_sha,
            "url": r.url,
        }
        for r in runs
    ]
    context = ContextBus(
        pipelines=pipelines_j,
        pipeline_runs=runs_j,
        pipeline_question=args.question,
        metadata={"repo_root": str(repo_root), "system": args.system},
    )
    findings = {"system": args.system, "pipelines": pipelines_j, "runs": runs_j}

    config = load_config(repo_root, agent="devops")
    narrative = None
    if config_has_credentials(config):
        try:
            DevOpsAgent(build_llm_client(config)).execute(context)
            narrative = context.audit_narrative
        except Exception as exc:
            logger.warning("LLM narration failed; persisting pipeline-only report: %s", exc)
    else:
        logger.warning("LLM API key not found; persisting pipeline-only report (no narration).")

    report_text = narrative or "(no narrative — LLM pass unavailable; pipeline findings only)"
    if args.dry_run:
        print("=== DRY RUN — PIPELINE AUDIT ===")
        print(f"System: {args.system}   Pipelines: {len(pipelines_j)}   Runs: {len(runs_j)}")
        for r in runs_j:
            print(f"  - run {r['id']} ({r['pipeline_id']}): {r['status']}/{r['conclusion']}")
        print("\n" + report_text)
        return 0

    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="pipeline-audit",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind="pipeline",
                findings_json=json.dumps(findings),
                fingerprint="",
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    print("\n=== PIPELINE AUDIT REPORT ===\n")
    print(report_text)
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0


def _locate_run(system: str, run_id: str, ctx, pipeline_id: Optional[str]):
    """Find `run_id` via the frozen read interface only (`list_pipelines` / `recent_runs`).
    Returns a `PipelineRun` — the real one if the read finds it, else a minimal stand-in
    built from the id so the proposal still renders (degrade, don't fail)."""
    from agent_core.integrations import pipeline_query
    from agent_core.integrations.pipeline_query import PipelineRun

    pipeline_ids = [pipeline_id] if pipeline_id else [p.id for p in pipeline_query.list_pipelines(system, ctx)]
    for pid in pipeline_ids:
        for r in pipeline_query.recent_runs(system, pid, ctx):
            if str(r.id) == str(run_id):
                return r
    return PipelineRun(id=str(run_id), pipeline_id=str(pipeline_id or ""), status="unknown")


def _require_deployment_view(packet_id: Optional[str]):
    """DevOps consumes the `deployment_view` Infrastructure produces before ANY
    `ChangeProposal` it posts may open a `cloud_change` approval (unit D13, ADR 0103 §6,
    VD11) — every DevOps command that reaches `hosted_client.post_cloud_proposal` shares
    this one call, `cmd_infra_propose` included. Returns `None` on success, or the
    diagnostic string to print to stderr before returning non-zero."""
    from agent_core.packet_admission import (
        PacketAdmissionError,
        REFUSAL_MISSING,
        format_refusal,
        require_admitted_packet,
    )

    if not packet_id:
        return format_refusal(
            PacketAdmissionError(
                reason=REFUSAL_MISSING,
                expected_type="deployment_view",
                detail=(
                    "this command requires --packet-id naming a signed "
                    "'deployment_view' packet before it may post a cloud_change "
                    "proposal (unit D13, ADR 0103 §6, VD11). There is no override flag."
                ),
            )
        )
    try:
        require_admitted_packet(packet_id, expected_type="deployment_view")
    except PacketAdmissionError as err:
        return format_refusal(err)
    return None


def cmd_pipeline_rerun_proposal(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-rerun-proposal --system <s> --run <id> --packet-id <id>
    [--pipeline <id>] [--dry-run]` (spec phase-b/23 unit R8 VD3; **BREAKING**
    `--packet-id`, unit D13, ADR 0103 §6, VD11). Reads the run (read-only), asks
    `DevOpsAgent.propose_rerun` for a `ChangeProposal` whose `commands[]` is the literal
    re-run invocation *for a human*, prints the Markdown, and — unless `--dry-run` — posts
    it to open the SRE/Ops gate, admitting a signed `deployment_view` packet first (no
    override flag). The platform never triggers the re-run. There is no
    `--trigger`/`--now` flag (adding one needs a new ADR)."""
    from agent_core.agents.devops import DevOpsAgent

    refusal = _require_deployment_view(getattr(args, "packet_id", None))
    if refusal is not None:
        print(refusal, file=sys.stderr)
        return 1

    repo_root = Path(args.repo_path).resolve()
    ctx = _pipeline_ctx(args, repo_root)
    try:
        run = _locate_run(args.system, args.run, ctx, getattr(args, "pipeline", None))
    except (ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    config = load_config(repo_root, agent="devops")
    try:
        proposal = DevOpsAgent(build_llm_client(config)).propose_rerun(run, args.system)
        proposal.validate()
    except Exception as exc:
        print(f"Error: could not produce a re-run proposal: {exc}", file=sys.stderr)
        return 1

    print(proposal.to_markdown())
    if args.dry_run:
        print("\n(dry run — nothing posted)")
        return 0

    api_url, pat = _cloud_proposal_creds()
    body = {
        "repo": repo_root.name,
        "action": "pipeline-rerun-proposal",
        "summary": proposal.summary,
        "proposal": proposal.to_dict(),
        "pr_url": None,
    }
    if not api_url or not pat:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print("\n(hosted API not configured — proposal spooled)")
        return 0
    from agent_core.hosted_client import HostedClientError, post_cloud_proposal

    try:
        proposal_id = post_cloud_proposal(body, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print(f"\n(hosted API unreachable: {exc} — proposal spooled)")
        return 0
    print(f"\nProposal {proposal_id} opened — assigned to the org's SRE/Ops approver.")
    return 0


def cmd_pipeline_author(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-author --system {github,azure,aws} --packet-id <id>
    [--repo-path .] [--section-07 <path>] [--open-pr] [--dry-run]` (spec phase-b/24 unit
    R9; **BREAKING** `--packet-id`, unit D13, ADR 0103 §6, VD11). Authors a pipeline
    definition grounded in the repo's real build (VD2), emits it as a
    `ChangeProposal.iac_patch` and — with `--open-pr` — a **draft** PR, then admits a
    signed `deployment_view` packet and opens the SRE/Ops gate. Authoring only: there is
    no flag that reaches the CI system (VD3), and no override for the packet check."""
    from agent_core.agents.devops import DevOpsAgent
    from agent_core.integrations import pipeline_query
    from agent_core.integrations.github_pr import open_draft_pr

    refusal = _require_deployment_view(getattr(args, "packet_id", None))
    if refusal is not None:
        print(refusal, file=sys.stderr)
        return 1

    repo_root = Path(args.repo_path).resolve()
    ctx = _pipeline_ctx(args, repo_root)
    try:
        existing = pipeline_query.list_pipelines(args.system, ctx)
        if existing:
            print(f"Note: {len(existing)} {args.system} pipeline(s) already exist — authoring an "
                  "additional one.", file=sys.stderr)
    except (ValueError, ImportError) as exc:
        logger.info("Could not check for existing pipelines (%s); authoring from the repo alone.", exc)

    section_07 = None
    if getattr(args, "section_07", None):
        sec_path = Path(args.section_07)
        if not sec_path.is_absolute():
            sec_path = repo_root / sec_path
        if sec_path.is_file():
            section_07 = sec_path.read_text(encoding="utf-8")

    config = load_config(repo_root, agent="devops")
    try:
        proposal = DevOpsAgent(build_llm_client(config)).author_pipeline(
            repo_root, args.system, section_07
        )
        proposal.validate()
    except Exception as exc:
        print(f"Error: could not author a pipeline: {exc}", file=sys.stderr)
        return 1

    print(proposal.to_markdown())
    print("\n--- authored file (" + (proposal.iac_patch or "").splitlines()[0] + " …) ---")

    pr_result = None
    if getattr(args, "open_pr", False) and not args.dry_run:
        # the authored file path is the summary's backticked token
        m = re.search(r"`([^`]+)`", proposal.summary)
        rel = m.group(1) if m else ".github/workflows/ci.yml"
        pr_result = open_draft_pr(
            repo_root,
            file_edits={rel: (proposal.iac_patch or "")},
            title=f"Track C: {proposal.summary}",
            body=proposal.to_markdown(),
            branch_prefix="cloud-ops-pipeline",
        )

    if args.dry_run:
        print("\n(dry run — nothing posted, no PR opened)")
        return 0

    api_url, pat = _cloud_proposal_creds()
    body = {
        "repo": repo_root.name,
        "action": "pipeline-author",
        "summary": proposal.summary,
        "proposal": proposal.to_dict(),
        "pr_url": (pr_result or {}).get("pr_url"),
    }
    if not api_url or not pat:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print("\n(hosted API not configured — proposal spooled)")
        return 0
    from agent_core.hosted_client import HostedClientError, post_cloud_proposal

    try:
        proposal_id = post_cloud_proposal(body, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print(f"\n(hosted API unreachable: {exc} — proposal spooled)")
        return 0
    print(f"\nProposal {proposal_id} opened — assigned to the org's SRE/Ops approver.")
    return 0


def cmd_sre_digest(args: argparse.Namespace) -> int:
    """`agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}]
    [--repo-path .] [--dry-run]` (spec phase-b/25 unit R10). Assembles the read-only
    reliability signal bundle (`sre_digest.collect_signals`), has `SREAgent` narrate a
    reliability-posture digest, and — unless `--dry-run` — persists it via
    `create_audit_report(kind="reliability")`. The SRE agent is a problem-finder: **no
    gate, no proposal, no command** (VD1). A missing signal source is recorded, not fatal
    (VD3)."""
    from agent_core.agents.sre import SREAgent
    from agent_core.sre_digest import collect_signals

    repo_root = Path(args.repo_path).resolve()
    tenant_env = _tenant_env_for_cloud(args.cloud, args) if getattr(args, "cloud", None) else None
    pipeline_ctx = None
    if getattr(args, "system", None):
        from agent_core.integrations.pipeline_query import PipelineQueryContext

        pipeline_ctx = PipelineQueryContext(
            repo_root=str(repo_root),
            repo_slug=_git_repo_slug(repo_root),
            github_token=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"),
            ado_org_url=os.environ.get("ADO_ORG_URL"),
            ado_project=os.environ.get("ADO_PROJECT"),
            tenant_env=_tenant_env_for_cloud("aws", args) if args.system == "aws" else None,
        )

    bundle = collect_signals(
        repo_root, tenant_env=tenant_env, ci_system=getattr(args, "system", None),
        pipeline_ctx=pipeline_ctx,
    )
    context = ContextBus(
        sre_signal_bundle=bundle.to_dict(),
        metadata={"repo_root": str(repo_root)},
    )

    config = load_config(repo_root, agent="sre")
    narrative = None
    if config_has_credentials(config):
        try:
            SREAgent(build_llm_client(config)).execute(context)
            narrative = context.audit_narrative
        except Exception as exc:
            logger.warning("LLM narration failed; persisting signal-only digest: %s", exc)
    else:
        logger.warning("LLM API key not found; persisting signal-only digest (no narration).")

    absent = bundle.absent_sources()
    report_text = narrative or (
        "(no narrative — LLM pass unavailable; signal bundle only)\n\n"
        + json.dumps(bundle.to_dict(), indent=2, default=str)
    )
    if args.dry_run:
        print("=== DRY RUN — SRE RELIABILITY DIGEST ===")
        if absent:
            print("Signal sources absent: " + ", ".join(absent))
        print("\n" + report_text)
        return 0

    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="sre-digest",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind="reliability",
                findings_json=json.dumps(bundle.to_dict(), default=str),
                fingerprint="",
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    print("\n=== SRE RELIABILITY DIGEST ===\n")
    if absent:
        print("Signal sources absent: " + ", ".join(absent) + "\n")
    print(report_text)
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0
