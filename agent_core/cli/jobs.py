"""agent-cli eval / enqueue / reindex-push / jobs / schedules / worker / serve / doctor."""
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


def cmd_eval(args: argparse.Namespace) -> int:
    """Replay fixture diffs through Change Impact Analysis and diff against saved-good output."""
    from agent_core.eval_harness import format_results, run_eval

    cases_dir = Path(args.cases_dir)
    repo_root = Path(".").resolve()
    llm_client = build_llm_client(load_config(repo_root, agent="change_impact"))

    results = run_eval(cases_dir, llm_client)
    if not results:
        print(f"No eval cases found under {cases_dir}")
        return 0

    print(format_results(results))
    return 0 if all(r.passed for r in results) else 1


def cmd_enqueue(args: argparse.Namespace) -> int:
    """Submit a job to the Orchestrator v1 queue (agent_core/orchestrator.py) — doesn't
    require `agent-cli serve` (or `agent-cli worker`) to be running yet to *submit*; the
    job just sits 'queued' in agent_monitoring's store until a worker picks it up."""
    from agent_core.orchestrator import enqueue_job

    job_id = enqueue_job(
        action=args.action,
        argv=args.argv,
        org_id=args.tenant_id,
        priority=args.priority,
        timeout_seconds=args.timeout_seconds,
    )
    print(f"Enqueued job {job_id} (action={args.action}, tenant_id={args.tenant_id})")
    print("Run `agent-cli worker` (headless) or `agent-cli serve` (also runs a worker pool) to execute it.")
    return 0


def cmd_reindex_push(args: argparse.Namespace) -> int:
    """Worker command for the GitHub push webhook's reindex fan-out (unit R3 / ADR 0059).

    `GitHubWebhookHandler._handle_push` enqueues exactly one `reindex-push` job carrying
    only `--repo-full-name`, under the `_webhook` sentinel org, so the request path does
    no `repo_connections` DB work. This command does that work: match the pushed repo's
    remote URL against every connected `repo_connections` row, stamp `last_push_seen_at`,
    and enqueue the same per-connection `onboard-repo` reindex job
    `agent_monitoring/api.py::_enqueue_reindex_job` creates. A push for an unconnected
    repo is not an error — exit 0 with nothing enqueued."""
    repo_full_name = args.repo_full_name
    candidates = [
        f"https://github.com/{repo_full_name}",
        f"https://github.com/{repo_full_name}.git",
        f"git@github.com:{repo_full_name}.git",
    ]
    from agent_monitoring.api import enqueue_reindex_job

    conn = monitoring_db.get_connection()
    try:
        matches = monitoring_db.find_repo_connections_by_remote_url(conn, candidates)
        reindexed = []
        awaited_local = []
        for connection in matches:
            org_id = connection["org_id"]
            connection_id = connection["id"]
            monitoring_db.record_repo_connection_push_seen(conn, org_id, connection_id)
            # unit X3 / ADR 0070 §4: `enqueue_reindex_job` gates on `execution_mode` —
            # a `local` connection has no hosted worker, so it records that a reindex is
            # awaited from the runtime and returns None (tasks/03 Before-you-start #3).
            job_id = enqueue_reindex_job(conn, org_id, connection, "github-webhook")
            if job_id is None:
                awaited_local.append({"org_id": org_id, "repo_connection_id": connection_id})
            else:
                reindexed.append({"org_id": org_id, "repo_connection_id": connection_id, "job_id": job_id})
    finally:
        conn.close()

    if not reindexed and not awaited_local:
        print(f"nothing to reindex: {repo_full_name} matches no repo_connections")
        return 0
    print(json.dumps({"reindexed": reindexed, "awaiting_runtime": awaited_local}, indent=2))
    return 0


def cmd_jobs(args: argparse.Namespace) -> int:
    """List/inspect/pause/resume/cancel jobs in the Orchestrator v1 queue."""
    conn = monitoring_db.get_connection()
    try:
        if args.jobs_action == "list":
            jobs = monitoring_db.list_jobs(conn, args.tenant_id, status=args.status)
            if not jobs:
                print("No jobs match.")
                return 0
            for job in jobs:
                print(
                    f"{job['job_id']}  {job['status']:<16} {job['action']:<10} "
                    f"tenant={job['tenant_id']:<12} submitted={job['submitted_at']}"
                )
            return 0

        job_id = args.job_id
        if args.jobs_action == "show":
            job = monitoring_db.get_job(conn, args.tenant_id, job_id)
            if not job:
                print(f"Job {job_id} not found.", file=sys.stderr)
                return 1
            print(json.dumps(job, indent=2))
            return 0
        if args.jobs_action == "pause":
            ok = monitoring_db.pause_job(conn, args.tenant_id, job_id)
        elif args.jobs_action == "resume":
            ok = monitoring_db.resume_job(conn, args.tenant_id, job_id)
        elif args.jobs_action == "cancel":
            result = monitoring_db.cancel_job(conn, args.tenant_id, job_id)
            if result is None:
                print(f"Job {job_id} not found.", file=sys.stderr)
                return 1
            print(f"Job {job_id} -> {result}")
            return 0
        else:
            print(f"Unknown jobs subcommand: {args.jobs_action}", file=sys.stderr)
            return 1

        if not ok:
            print(f"Job {job_id} could not be {args.jobs_action}d (wrong state — see `agent-cli jobs show {job_id}`).", file=sys.stderr)
            return 1
        print(f"Job {job_id} {args.jobs_action}d.")
        return 0
    finally:
        conn.close()


def cmd_schedules(args: argparse.Namespace) -> int:
    """List/inspect/add/remove/enable/disable schedules for the Scheduled Audit Runner
    (Phase 4 spec 03) — mirrors cmd_jobs's structure. `get_schedule`/`update_schedule`/
    `delete_schedule` aren't tenant-scoped at the query layer (unlike `get_job`), so
    `show`/`remove`/`enable`/`disable` take a bare schedule_id, same as this CLI already
    trusts a local operator with full DB access for other unscoped local admin actions."""
    conn = monitoring_db.get_connection()
    try:
        if args.schedules_action == "list":
            enabled = True if args.enabled_only else None
            schedules = monitoring_db.list_schedules(conn, tenant_id=args.tenant_id, enabled=enabled)
            if not schedules:
                print("No schedules match.")
                return 0
            for s in schedules:
                state = "enabled" if s["enabled"] else "disabled"
                print(
                    f"{s['schedule_id']}  {state:<8} {s['cron']:<14} {s['action']:<10} "
                    f"tenant={s['tenant_id']:<12} name={s['name']}"
                )
            return 0

        if args.schedules_action == "add":
            from croniter import croniter

            if not croniter.is_valid(args.cron):
                print(f"Invalid cron expression: {args.cron!r}", file=sys.stderr)
                return 1
            schedule_id = monitoring_db.create_schedule(
                conn,
                args.name,
                args.cron,
                args.action,
                json.dumps({"argv": args.argv}),
                tenant_id=args.tenant_id,
                overlap_policy=args.overlap_policy,
                timeout_seconds=args.timeout_seconds,
            )
            if args.disabled:
                monitoring_db.update_schedule(conn, schedule_id, enabled=False)
            print(f"Created schedule {schedule_id} (cron={args.cron!r}, action={args.action}, tenant_id={args.tenant_id})")
            return 0

        schedule_id = args.schedule_id
        schedule = monitoring_db.get_schedule(conn, schedule_id)
        if not schedule:
            print(f"Schedule {schedule_id} not found.", file=sys.stderr)
            return 1

        if args.schedules_action == "show":
            print(json.dumps(schedule, indent=2))
            return 0
        if args.schedules_action == "remove":
            monitoring_db.delete_schedule(conn, schedule_id)
            print(f"Schedule {schedule_id} removed.")
            return 0
        if args.schedules_action == "enable":
            monitoring_db.update_schedule(conn, schedule_id, enabled=True)
            print(f"Schedule {schedule_id} enabled.")
            return 0
        if args.schedules_action == "disable":
            monitoring_db.update_schedule(conn, schedule_id, enabled=False)
            print(f"Schedule {schedule_id} disabled.")
            return 0

        print(f"Unknown schedules subcommand: {args.schedules_action}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def cmd_worker(args: argparse.Namespace) -> int:
    """Run the Orchestrator v1 job dispatcher headlessly (no HTTP API) — polls
    agent_monitoring's `jobs` table and executes eligible ones as `agent-cli` subprocesses.
    `agent-cli serve` already runs this same pool inside its own process; use this
    command instead when you want the worker without the monitoring UI/API listening.
    Also starts the Scheduled Audit Runner's `SchedulerLoop` (Phase 4 spec 03) as a
    background thread alongside it, unless `--no-scheduler` is passed — `agent-cli serve`
    runs both the same way, via its FastAPI lifespan."""
    from agent_core.orchestrator import JobWorkerPool

    pool = JobWorkerPool(
        max_workers=args.max_workers,
        max_per_tenant=args.max_per_tenant,
        agent_cli_command=args.agent_cli_command,
    )

    scheduler_loop = None
    if not args.no_scheduler:
        from agent_core.scheduler import SchedulerLoop

        scheduler_loop = SchedulerLoop()
        scheduler_loop.start()

    print(f"Starting job worker pool (max_workers={args.max_workers}, max_per_tenant={args.max_per_tenant})... Ctrl-C to stop.")
    try:
        pool.run_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        if scheduler_loop:
            scheduler_loop.stop()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Launch the local Agent Monitoring Platform UI/API (run history, approval inbox)."""
    try:
        import uvicorn
    except ImportError:
        print(
            "Error: the monitoring UI needs extra dependencies. Install with:\n"
            "  uv sync --extra monitoring",
            file=sys.stderr,
        )
        return 1

    from agent_monitoring.api import SPA_DIST_DIR, create_app

    app = create_app()
    print(f"Serving Agent Monitoring Platform at http://127.0.0.1:{args.port}")
    if SPA_DIST_DIR.is_dir():
        print(f"React SPA (Phase B v1.5) also available at http://127.0.0.1:{args.port}/app")
    else:
        print(
            "React SPA not built yet — run `npm install && npm run build` in "
            "agent_monitoring/frontend/ to also serve it at /app (optional; the / UI below works either way)."
        )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Preflight check for a runtime install (unit R2 / ADR 0052): report which of the
    documented prerequisites are missing so an operator can fix them before invoking a
    skill. Checks only — no install, no network, no agent logic. Exits non-zero if any
    check fails."""
    checks: List[Tuple[str, bool, str]] = []

    mcp = shutil.which("codebase-memory-mcp")
    checks.append((
        "codebase-memory-mcp on PATH",
        mcp is not None,
        mcp or "not found — the codebase graph engine is required by `agent-cli onboard-repo` and the native context commands",
    ))

    api_url = os.environ.get("AGENT_PLATFORM_API_URL", "").strip()
    checks.append((
        "AGENT_PLATFORM_API_URL set",
        bool(api_url),
        api_url or "unset — native skill runs report here (ADR 0044); e.g. https://app.vyomgrid.com",
    ))

    pat = os.environ.get("AGENT_PLATFORM_PAT", "").strip()
    checks.append((
        "AGENT_PLATFORM_PAT set",
        bool(pat),
        (f"set ({len(pat)} chars)" if pat else "unset — mint a personal access token from the hosted app's Settings"),
    ))

    # Unit D11 (ADR 0101 §Consequences): a gated agent fails closed when the hosted app is
    # unreachable — an operator needs to be able to tell that is what happened.
    if api_url:
        from agent_core.hosted_client import probe_hosted

        reachable, authenticated, detail = probe_hosted(api_url=api_url, pat=pat or None)
        checks.append((
            "hosted app reachable + authenticated",
            reachable and authenticated,
            detail
            + (
                ""
                if reachable and authenticated
                else " — packet-gated agents (`agent-cli build`) fail closed until this is fixed (ADR 0101 §2)"
            ),
        ))

    repo_path = Path(args.repo_path).resolve() if args.repo_path else None
    if repo_path is not None:
        onboarded = (repo_path / "codebase-map.json").is_file()
        checks.append((
            f"target repo onboarded ({repo_path})",
            onboarded,
            "codebase-map.json present" if onboarded else "no codebase-map.json — run `agent-cli onboard-repo --repo-url <url>` for this repo first",
        ))

    # Unit D13 (ADR 0103 §7, spec phase-d/22 tasks/06): the completeness invariant — every
    # registered packet type's producer/consumer call site still resolves. A code-level
    # check, not a network one; it never contacts the hosted app.
    from agent_monitoring.packet_types import PACKET_TYPES, verify_packet_wiring

    try:
        wired_types = verify_packet_wiring()
        checks.append((
            "packet admission boundary fully wired",
            True,
            f"{len(wired_types)}/{len(PACKET_TYPES)} types resolve both a producer and a "
            f"consumer call site: {', '.join(wired_types)}",
        ))
    except RuntimeError as exc:
        checks.append(("packet admission boundary fully wired", False, str(exc)))

    width = max(len(name) for name, _, _ in checks)
    all_ok = True
    for name, ok, detail in checks:
        marker = "OK  " if ok else "FAIL"
        all_ok = all_ok and ok
        print(f"[{marker}] {name.ljust(width)}  {detail}")

    if not all_ok:
        print("\nOne or more prerequisites are missing — see claude_plugin/README.md § Prerequisites.", file=sys.stderr)
        return 1
    print("\nAll checked prerequisites are satisfied.")
    return 0
