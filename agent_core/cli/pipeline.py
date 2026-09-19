"""agent-cli pipeline-audit / pipeline-rerun-proposal / pipeline-author / sre-digest (Track C units R8, R9, R10)."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

from agent_core.context.context_bus import ContextBus
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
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


def _read_pipeline_findings(system: str, ctx, default_branch: Optional[str] = None) -> dict:
    """The structured pipeline read `pipeline-audit` stores as `kind="pipeline"` findings:
    `{"system", "pipelines": [...], "runs": [...]}`. Each pipeline carries `trigger` — the
    LLM-free proposal from its definition (unit R20, VD2), `None` where the definition shows
    nothing or cannot be read; each run carries `branch` (VD6). Raises what the list reads
    raise; a definition read that fails only leaves that pipeline's `trigger` as `None`."""
    from agent_core.integrations import pipeline_query
    from agent_core.pipeline_triggers import propose_trigger

    pipelines = pipeline_query.list_pipelines(system, ctx)
    runs: list = []
    for p in pipelines:
        runs.extend(pipeline_query.recent_runs(system, p.id, ctx))

    pipelines_j = []
    for p in pipelines:
        try:
            trigger = propose_trigger(system, pipeline_query.pipeline_definition(system, p, ctx), default_branch)
        except (ValueError, ImportError) as exc:
            logger.warning("pipeline %s: definition not readable, no trigger proposed: %s", p.id, exc)
            trigger = None
        pipelines_j.append(
            {"id": p.id, "name": p.name, "system": p.system, "source_ref": p.source_ref, "trigger": trigger}
        )
    runs_j = [
        {
            "id": r.id,
            "pipeline_id": r.pipeline_id,
            "status": r.status,
            "conclusion": r.conclusion,
            "started_at": r.started_at,
            "head_sha": r.head_sha,
            "url": r.url,
            "branch": r.branch,
        }
        for r in runs
    ]
    return {"system": system, "pipelines": pipelines_j, "runs": runs_j}


def _narrate_pipelines(repo_root: Path, findings: dict, question: Optional[str]):
    """`DevOpsAgent`'s narrative over `findings` — `(context, narrative)`, narrative `None`
    when no LLM is configured or the pass fails (the findings stand alone)."""
    from agent_core.agents.devops import DevOpsAgent

    context = ContextBus(
        pipelines=findings["pipelines"],
        pipeline_runs=findings["runs"],
        pipeline_question=question,
        metadata={"repo_root": str(repo_root), "system": findings["system"]},
    )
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
    return context, narrative


def cmd_pipeline_audit(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]`
    (spec phase-b/23 unit R8). Read-only: lists the CI system's pipelines and their recent
    runs, has `DevOpsAgent` narrate them (answering `--question` from the structured read
    only), and — unless `--dry-run` — persists the digest via
    `create_audit_report(kind="pipeline")` (VD4). Triggers nothing."""
    repo_root = Path(args.repo_path).resolve()
    ctx = _pipeline_ctx(args, repo_root)
    try:
        findings = _read_pipeline_findings(args.system, ctx)
    except (ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    pipelines_j, runs_j = findings["pipelines"], findings["runs"]
    context, narrative = _narrate_pipelines(repo_root, findings, args.question)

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


NOT_MERGED_LINE = "no run found yet — the PR isn't merged yet"


def _run_state(run) -> str:
    """VD6's mapping: not finished → still running; finished → passed or failed."""
    if run.status != "completed":
        return "running"
    return "failed" if run.failed else "passed"


def _pipeline_status_line(pipeline: dict, runs: list, merge_sha: str, base_branch: Optional[str]) -> dict:
    """One result line for one pipeline. The merge commit's own run first; else the newest
    run on the PR's base branch (AWS runs carry no branch → newest overall), **always
    labelled as the pipeline's newest run, never this commit's** (Review Note 6)."""
    line = {"pipeline_id": pipeline["id"], "name": pipeline.get("name") or pipeline["id"],
            "system": pipeline["system"], "trigger": pipeline.get("trigger")}
    match = next((r for r in runs if merge_sha and r.head_sha == merge_sha), None)
    if match is not None:
        return {**line, "state": _run_state(match), "matched": "merge_commit", "run_id": match.id, "url": match.url,
                "label": "the run for this PR's merge commit"}
    on_branch = [r for r in runs if r.branch is None or r.branch == base_branch]
    if on_branch:
        newest = on_branch[0]
        return {**line, "state": _run_state(newest), "matched": "newest_on_branch", "run_id": newest.id,
                "url": newest.url, "label": "the pipeline's newest run — not necessarily this commit's"}
    return {**line, "state": "no_run", "matched": None, "run_id": None, "url": None, "label": "no run found yet"}


def cmd_pipeline_status(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-status --org-id <org> --run-id <build run>` — the Check deployment
    job (unit R20, spec phase-b/47 tasks/02, ADR 0173 §4). View only.

    Reads the build run's PR from GitHub read-only. **Not merged →** every applicable
    pipeline gets "no run found yet — the PR isn't merged yet" without any pipeline read (a
    success path, Review Note 5). **Merged →** each pipeline §07's confirmed findings mark as
    `merge_to_main`/`tag` is read for the run of the PR's `merge_commit_sha`, with the
    labelled newest-run fallback. The pipelines come from the stored findings, never §07's
    prose (Review Note 1). The result is stored as `audit_reports` kind=`pipeline_status`
    carrying the build run's `run_id` — the only row this writes (no run record, no job
    column, nothing posted, approved, re-run or triggered)."""
    from datetime import datetime, timezone

    from agent_core import git_credentials
    from agent_core.cli.infra import _hosted_pipeline_reads
    from agent_core.integrations import pipeline_query
    from agent_core.integrations.github_api import get_pull_request
    from agent_core.integrations.github_pr import parse_pr_url
    from agent_core.pipeline_triggers import DEPLOYING_TRIGGERS
    from agent_monitoring.api import _helpers

    org_id, run_id = args.org_id, args.run_id
    conn = monitoring_db.get_connection()
    try:
        run = monitoring_db.get_run(conn, org_id, run_id)
        if not _helpers.deploy_check_eligible(conn, org_id, run):
            print("Error: this run is not eligible for a deployment check (VD7).", file=sys.stderr)
            return 1
        pr = _helpers.build_run_pr(conn, org_id, run)
        pipelines = [
            p for p in _helpers.section_07_confirmed_pipelines(conn, org_id) or []
            if p.get("trigger") in DEPLOYING_TRIGGERS
        ]
        repos = sorted(monitoring_db.list_repo_connections(conn, org_id), key=lambda r: r["id"])
        grants = [g for g in monitoring_db.list_org_cloud_grants(conn, org_id) if g.get("status") == "active"]
        runtime_config = monitoring_db.get_org_runtime_config(conn, org_id)
        github_repos = [r for r in repos if (r.get("provider") or "github") == "github"]
        if pr["pr_url"]:
            ref = parse_pr_url(pr["pr_url"])
            slug = f"{ref.owner}/{ref.repo}"
        else:
            named = [r for r in github_repos
                     if (git_credentials.repo_full_name_from_url(r.get("remote_url")) or "").split("/")[-1] == run.get("repo")]
            candidates = named or (github_repos if len(github_repos) == 1 else [])
            if not candidates:
                print("Error: cannot tell which repository this run's PR is in.", file=sys.stderr)
                return 1
            slug = git_credentials.repo_full_name_from_url(candidates[0].get("remote_url"))
        connection = next(
            (r for r in github_repos if (git_credentials.repo_full_name_from_url(r.get("remote_url")) or "").lower() == slug.lower()),
            {"remote_url": f"https://github.com/{slug}"},
        )
        credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
    finally:
        conn.close()
    if credential is None:
        print(f"Error: no GitHub token for {slug} (the org's GitHub App installation).", file=sys.stderr)
        return 1

    owner, repo = slug.split("/", 1)
    pr_data = get_pull_request(credential[1], owner, repo, pr["pr_number"])
    merged = bool(pr_data.get("merged"))
    merge_sha = pr_data.get("merge_commit_sha") or ""
    base_branch = (pr_data.get("base") or {}).get("ref")

    lines = []
    if not merged:
        for p in pipelines:
            lines.append({"pipeline_id": p["id"], "name": p.get("name") or p["id"], "system": p["system"],
                          "trigger": p.get("trigger"), "state": "not_merged", "matched": None, "run_id": None,
                          "url": None, "label": NOT_MERGED_LINE})
    else:
        contexts = {(system, rc): ctx for system, rc, ctx, _b in _hosted_pipeline_reads(org_id, grants, repos, runtime_config)}
        for p in pipelines:
            ctx = contexts.get((p["system"], p.get("repo_connection_id")))
            runs = pipeline_query.recent_runs(p["system"], p["id"], ctx) if ctx is not None else []
            lines.append(_pipeline_status_line(p, runs, merge_sha, base_branch))

    checked_at = datetime.now(timezone.utc).isoformat()
    result = {"pr_number": pr["pr_number"], "pr_url": pr["pr_url"] or f"https://github.com/{slug}/pull/{pr['pr_number']}",
              "merged": merged, "merge_commit_sha": merge_sha or None, "checked_at": checked_at, "lines": lines}
    text = "\n".join(
        f"- {l['name']}: {l['state']} — {l['label']}" + (f" ({l['url']})" if l.get("url") else "") for l in lines
    ) or "(no merge- or tag-triggered pipeline in the signed §07 findings)"
    conn = monitoring_db.get_connection()
    try:
        monitoring_db.create_audit_report(
            conn, kind="pipeline_status", findings_json=json.dumps(result), fingerprint="",
            tenant_id=org_id, run_id=run_id, narrative=text,
        )
    finally:
        conn.close()
    print(text)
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
