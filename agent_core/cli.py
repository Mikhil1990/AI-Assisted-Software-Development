#!/usr/bin/env python3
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

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("agent_core.cli")

# `agent-cli plan --ticket-key ...` appends this marker to the task file it writes so a
# later `agent-cli build --task-file ...` can carry the ticket key/url through to the PR
# without a second manual flag (phase-2/03 task 03, Verified Decision D6).
TICKET_MARKER_PREFIX = "<!-- agent-platform:ticket "
_TICKET_MARKER_RE = re.compile(r"<!-- agent-platform:ticket key=(?P<key>\S*) url=(?P<url>\S*) -->")


def _extract_ticket_marker(task_file_content: str) -> Tuple[str, str]:
    """Pull the (ticket_key, ticket_url) `agent-cli plan` embedded in a task file, if
    any. Returns ("", "") when the task file wasn't produced from a ticket-triggered
    plan run."""
    match = _TICKET_MARKER_RE.search(task_file_content)
    if not match:
        return "", ""
    return match.group("key"), match.group("url")


def _patch_approval_sink(run_id: str):
    """Build the callback CodeCorrectionAgent uses to persist a pre-apply approval item
    when --require-patch-approval is set."""

    def sink(patch_data: dict) -> str:
        from agent_monitoring.notifications import notify_approval_created

        conn = monitoring_db.get_connection()
        try:
            approval_id = monitoring_db.create_patch_approval(conn, run_id, json.dumps(patch_data))
        finally:
            conn.close()
        notify_approval_created("code_correction_patch", run_id, detail=f"Approval ID: {approval_id}")
        return approval_id

    return sink


def _resolve_initiated_by(args: argparse.Namespace, repo_root: Path) -> str:
    """The actor who started this run. `--initiated-by` (set by the job orchestrator from
    `jobs.initiated_by`, itself captured once at `POST /api/jobs`) wins verbatim when
    present — a direct CLI invocation with no orchestrator behind it never had that flag
    set, so it resolves the local git identity itself (D1), falling back to the literal
    "unknown". This must never look up "the current user" mid-run for any other reason —
    that would give a different answer on a resumed run and couple this module to the
    hosted platform (spec-plan.md's boundary-capture invariant)."""
    given = getattr(args, "initiated_by", None)
    if given:
        return given
    code, out, _err = run_command(["git", "config", "user.email"], cwd=repo_root)
    email = out.strip() if code == 0 else ""
    return email or "unknown"


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def _write_report(report: str, output_path: Path, repo_root: Path) -> None:
    if not output_path.is_absolute():
        output_path = repo_root / output_path
    output_path.write_text(report, encoding="utf-8")
    print(f"\nReport successfully saved to {output_path}")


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


ONBOARDING_STATE_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "onboarding-state.jsonl"


def _flush_onboarding_state_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled onboarding-state snapshot oldest-first (sibling of
    `_flush_spool`). Each record is `{"org_id", "repo_id", "onboarding_state"}`; the
    endpoint is idempotent (last write wins), so replaying all is safe."""
    from agent_core.hosted_client import HostedClientError, post_onboarding_state

    lines = _spool_lines(ONBOARDING_STATE_SPOOL_PATH)
    if not lines:
        return 0, 0, ""
    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1
            continue
        try:
            post_onboarding_state(
                body["org_id"], body["repo_id"], body["onboarding_state"], api_url=api_url, pat=pat
            )
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1
    remainder = lines[flushed:]
    _write_spool(remainder, ONBOARDING_STATE_SPOOL_PATH)
    return flushed, len(remainder), error


def cmd_onboard_materialize_worker(args: argparse.Namespace) -> int:
    """Internal — not part of the documented `agent-cli` surface. Runs
    `RepoOnboarder.materialize` (clone + map + docs-bridge, unit X3 / ADR 0070 §5) as the
    **subprocess** `_run_materialize_sandboxed` invokes inside `agent_core/sandbox.py` for
    a `hosted` onboard. The sandboxed env has no `DATABASE_URL`, so progress is appended to
    `--progress-file` (one JSON line per `on_progress` call) instead of written to
    `onboarding_state` directly; the unsandboxed parent replays it. The credential secret
    (if any) is read from the env var named by `--credential-env-var`, never from argv."""
    onboarder = RepoOnboarder()
    progress_path = Path(args.progress_file)
    result_path = Path(args.result_file)

    def on_progress(step: str, status: str, detail: dict) -> None:
        with progress_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"step": step, "status": status, "detail": detail}) + "\n")

    credential = None
    secret_for_redaction = ()
    if args.credential_env_var:
        secret = os.environ.get(args.credential_env_var)
        if secret and args.credential_username:
            credential = (args.credential_username, secret)
            secret_for_redaction = (secret,)

    product_rules_override = None
    if args.product_rules_file:
        rules_path = Path(args.product_rules_file)
        if rules_path.is_file():
            product_rules_override = rules_path.read_text(encoding="utf-8")

    try:
        materialized = onboarder.materialize(
            clone_dir=Path(args.clone_dir),
            home_override=Path(args.home_override),
            scan_root=args.scan_root,
            repo_url=args.repo_url,
            product_rules_override=product_rules_override,
            on_progress=on_progress,
            credential=credential,
        )
    except Exception as exc:
        result_path.write_text(
            json.dumps({"status": "failed", "error": redact_git_output(str(exc), secret_for_redaction)}),
            encoding="utf-8",
        )
        return 1

    result_path.write_text(
        json.dumps({
            "status": "succeeded",
            "map_detail": materialized["map_detail"],
            "docs_detail": materialized["docs_detail"],
        }),
        encoding="utf-8",
    )
    return 0


def _run_materialize_sandboxed(
    repo_url: str,
    scan_root: str,
    product_rules_override: Optional[str],
    credential: Optional[Tuple[str, str]],
    on_progress,
) -> dict:
    """Run `RepoOnboarder.materialize` inside `agent_core/sandbox.py` for a `hosted`
    onboard (unit X3 / ADR 0070 §5) — a **new caller** of the sandbox, not a loosening of
    it (`K10` does not apply): the subprocess gets `_sandboxed_env()` (no `ANTHROPIC_*`,
    `GITHUB_APP_*`, `DATABASE_URL`, …), rlimits, and a timeout, exactly like a Code
    Correction / Feature Build test run. The clone step needs egress the sandbox's
    `DEFAULT_NETWORK="none"` would block, so it is given its **own** explicit network
    policy at this call site — `resolve_sandbox_config`'s and `sandbox.py`'s defaults are
    untouched (Review Note 3). Progress is relayed from the child's `--progress-file` into
    `on_progress` here; the result (map/docs details, or an error) comes from
    `--result-file`. Raises `RepoOnboarderError` on any failure. The caller owns deleting
    the returned `work_dir`."""
    from agent_core import sandbox

    work_dir = Path(tempfile.mkdtemp(prefix="onboard-sandbox-"))
    clone_dir = work_dir / "clone"
    home_override = work_dir / "home"
    progress_file = work_dir / "progress.jsonl"
    result_file = work_dir / "result.json"

    cmd = [
        sys.executable, "-m", "agent_core.cli", "_onboard-materialize",
        "--repo-url", repo_url,
        "--scan-root", scan_root,
        "--clone-dir", str(clone_dir),
        "--home-override", str(home_override),
        "--progress-file", str(progress_file),
        "--result-file", str(result_file),
    ]
    extra_env = {"GIT_TERMINAL_PROMPT": "0"}
    if product_rules_override:
        rules_file = work_dir / "product-rules-override.md"
        rules_file.write_text(product_rules_override, encoding="utf-8")
        cmd += ["--product-rules-file", str(rules_file)]
    if credential is not None:
        username, secret = credential
        extra_env["AGENT_PLATFORM_ONBOARD_GIT_SECRET"] = secret
        cmd += [
            "--credential-username", username,
            "--credential-env-var", "AGENT_PLATFORM_ONBOARD_GIT_SECRET",
        ]

    sandbox_conf = resolve_sandbox_config(Path.cwd())
    exit_code, stdout, stderr = sandbox.run_test_command(
        cmd,
        repo_root=work_dir,
        docker_image=sandbox_conf["docker_image"],
        timeout_seconds=sandbox_conf["timeout_seconds"],
        memory=sandbox_conf["memory"],
        cpus=sandbox_conf["cpus"],
        network="bridge",  # the clone needs egress; sandbox_conf's/DEFAULT_NETWORK's "none" is untouched
        extra_env=extra_env,
    )

    secrets_for_redaction = (credential[1],) if credential else ()
    for line in _spool_lines(progress_file):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        on_progress(rec["step"], rec["status"], rec["detail"])

    if exit_code != 0 and not result_file.is_file():
        err = redact_git_output((stderr or stdout or f"sandboxed onboarding exited {exit_code}")[-4000:], secrets_for_redaction)
        shutil.rmtree(work_dir, ignore_errors=True)
        raise RepoOnboarderError(err)

    if not result_file.is_file():
        shutil.rmtree(work_dir, ignore_errors=True)
        raise RepoOnboarderError("sandboxed onboarding produced no result file")

    result = json.loads(result_file.read_text(encoding="utf-8"))
    if result.get("status") != "succeeded":
        shutil.rmtree(work_dir, ignore_errors=True)
        raise RepoOnboarderError(result.get("error") or "sandboxed onboarding failed")

    map_path = clone_dir / "codebase-map.json"
    if not map_path.is_file():
        shutil.rmtree(work_dir, ignore_errors=True)
        raise RepoOnboarderError("sandboxed onboarding reported success but codebase-map.json is missing")
    map_data = json.loads(map_path.read_text(encoding="utf-8"))

    return {
        "repo_url": repo_url,
        "scan_root": scan_root,
        "local_checkout": False,
        "clone_dir": clone_dir,
        "map_data": map_data,
        "map_detail": result["map_detail"],
        "docs_detail": result["docs_detail"],
        "work_dir": work_dir,
    }


def cmd_onboard_repo(args: argparse.Namespace) -> int:
    """Ephemeral repo onboarding: plain clone, isolated-storage index, no durable copy (phase-d/06 D1/D2).

    Distinct from Phase 0's `scripts/bootstrap_repo.py` dev sandbox — this never forks,
    never injects a synthetic breaking change, and holds nothing past the run.

    When `--org-id`/`--connection-id` are set, each step's outcome is persisted to
    `repo_connections.onboarding_state` as it happens — **directly** on the hosted worker
    (DB access, no PAT env), or **over HTTP** to `POST …/onboarding-state` when
    `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` are set (the customer's own runtime,
    which has no DB access — unit X3 / ADR 0070 §4). Fail-open to
    `~/.agent-platform/spool/onboarding-state.jsonl`; the next run (or `--flush-only`)
    delivers it. `--repo-path` skips the clone entirely against an existing checkout.
    Plain standalone CLI use (no org/connection) skips persistence and behaves as before.
    """
    onboarder = RepoOnboarder()
    org_id = args.org_id
    connection_id = args.connection_id
    repo_path = getattr(args, "repo_path", None)
    repo_url = getattr(args, "repo_url", None)
    overall = {"status": "running", "steps": {}}

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    report_over_http = bool(api_url and pat)  # the customer runtime: HTTP, not DB

    if report_over_http:
        flushed, pending, _err = _flush_onboarding_state_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled onboarding-state report(s); {pending} still pending")
    if getattr(args, "flush_only", False):
        return 0

    if not (repo_url or repo_path):
        print("onboard: one of --repo-url or --repo-path is required", file=sys.stderr)
        return 2

    def persist() -> None:
        if not (org_id and connection_id):
            return
        if report_over_http:
            from agent_core.hosted_client import HostedClientError, post_onboarding_state

            try:
                post_onboarding_state(
                    org_id, connection_id, dict(overall), api_url=api_url, pat=pat
                )
            except HostedClientError:
                _append_spool(
                    {"org_id": org_id, "repo_id": connection_id, "onboarding_state": dict(overall)},
                    path=ONBOARDING_STATE_SPOOL_PATH,
                )
            return
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.update_repo_connection_onboarding_state(
                conn, org_id, connection_id, json.dumps(overall)
            )
        finally:
            conn.close()

    def on_progress(step: str, status: str, detail: dict) -> None:
        overall["steps"][step] = {"status": status, **detail}
        persist()

    product_rules_override = None
    connection = None
    credential = None
    missing_credential_hint = None
    use_sandbox = False
    # Only the hosted worker (DB access, no PAT env) resolves a stored credential / the
    # product-rules override from the DB. The customer runtime has the checkout in hand and
    # uses ambient git credentials (ADR 0070 §4).
    if org_id and connection_id and not report_over_http:
        conn = monitoring_db.get_connection()
        try:
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            product_rules_override = connection.get("product_rules_override") if connection else None
            # unit X3 / ADR 0070 §1-§3: the hosted clone resolves a per-provider credential
            # (GitHub App token, or a SecretResolver PAT) and injects it via GIT_ASKPASS.
            if connection and connection.get("execution_mode") != "local":
                try:
                    credential = git_credentials.resolve_git_credential(
                        connection.get("provider") or "generic", org_id, connection, conn
                    )
                except git_credentials.GitCredentialError as exc:
                    overall["status"] = "failed"
                    overall["error"] = str(exc)
                    persist()
                    print(f"error: {exc}", file=sys.stderr)
                    return 1
                if credential is None:
                    missing_credential_hint = git_credentials.missing_credential_message(
                        connection.get("provider") or "generic", org_id, connection, conn
                    )
            # unit X3 / ADR 0070 §5, tasks/03 Step 8: the hosted clone/index/docs-bridge
            # span is sandboxed. Only applies to a URL clone on a `hosted` connection —
            # `--repo-path` has no clone step to sandbox, and `local` never reaches here
            # (Step 3's gate never enqueues a job for it).
            use_sandbox = bool(connection) and connection.get("execution_mode") != "local" and bool(repo_url) and not repo_path
        finally:
            conn.close()
        persist()

    # Unit D1 / ADR 0048 step 6a: the org-scoped invocation derives baseline
    # sections 01/03/12; standalone CLI use (no org/connection to scope a baseline to)
    # skips it, same as the persistence skip above.
    derive_baseline = None
    report_docs_mirror = None
    if org_id and connection_id:
        def derive_baseline(clone_dir: Path, codebase_map: dict) -> dict:
            return _derive_onboarding_baseline_sections(clone_dir, codebase_map, connection_id)

        # Unit D7 / ADR 0075: discover the repo's documentation file set from the same
        # already-materialized clone and report it to the hosted mirror. Best-effort —
        # standalone CLI use (no org/connection) skips it, same as the baseline step.
        def report_docs_mirror(clone_dir: Path, codebase_map: dict) -> dict:
            return _discover_and_report_docs_mirror(clone_dir, connection_id)

    # Unit D6 / ADR 0071 + ADR 0077: after the map is built, run the onboarding
    # interview against the org's single product profile (org ≡ tenant, ADR 0067).
    # Best-effort, exactly like `derive_baseline` — a resolution or LLM failure is
    # reported as the `interview` step's state, never a failed onboard. Standalone CLI
    # use (no org/connection) skips it.
    run_interview = None
    if org_id and connection_id:
        product_profile_id = _resolve_org_product_profile_id(
            org_id, api_url, pat, report_over_http
        )
        if product_profile_id:
            def run_interview(clone_dir: Path, codebase_map: dict) -> dict:
                return run_and_report_onboarding_interview(
                    clone_dir, codebase_map, org_id, product_profile_id
                )

    work_dir = None
    try:
        if use_sandbox:
            materialized = _run_materialize_sandboxed(
                repo_url, args.scan_root, product_rules_override, credential, on_progress
            )
            work_dir = materialized["work_dir"]
            result = onboarder._finish(
                materialized,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
            )
        else:
            result = onboarder.run(
                repo_url=repo_url,
                repo_path=repo_path,
                scan_root=args.scan_root,
                product_rules_override=product_rules_override,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
                credential=credential,
            )
    except Exception as exc:
        secrets = [credential[1]] if credential else ()
        redacted = redact_git_output(str(exc), secrets)
        if missing_credential_hint and "clone" in redacted.lower():
            redacted = f"{redacted}\n\nHint: {missing_credential_hint}"
        overall["status"] = "failed"
        overall["error"] = redacted
        persist()
        print(f"error: {redacted}", file=sys.stderr)
        return 1
    finally:
        if work_dir is not None:
            shutil.rmtree(work_dir, ignore_errors=True)
    overall["status"] = "succeeded"
    persist()
    if org_id and connection_id and not report_over_http:
        # The customer runtime has no DB; `POST …/onboarding-state` stamps
        # `last_reindexed_at` on a `succeeded` report instead (unit X3).
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.record_repo_connection_reindexed(conn, org_id, connection_id)
        finally:
            conn.close()
    print(json.dumps(
        {k: v for k, v in result.items() if k != "codebase_map"},
        indent=2,
    ))
    return 0


def _derive_dossier_baseline_section(
    section: str,
    doc: dict,
    *,
    clone_dir: Path,
    repo_connection_id: str,
    produced_by: str,
    structural_paths: Optional[list] = None,
) -> None:
    """Best-effort baseline derivation for a dossier/PR section (unit D1 `tasks/02` step
    6b, ADR 0048). `cmd_open_dossier` has already hard-failed without a model, so
    credentials are present; a drafting or transport failure here is logged, not fatal
    to opening the dossier — the input-gated fail-open spool is the retry mechanism."""
    try:
        llm_client = build_llm_client(load_config(clone_dir, agent="baseline_deriver"))
        derive_and_report_baseline_section(
            section,
            doc,
            llm_client=llm_client,
            repo_connection_id=repo_connection_id,
            produced_by=produced_by,
            structural_paths=structural_paths,
        )
    except Exception as exc:  # noqa: BLE001 - baseline derivation must not break dossier open
        logger.warning(
            "Baseline section %s derivation skipped during dossier open: %s", section, exc
        )


def cmd_open_dossier(args: argparse.Namespace) -> int:
    """Open a Feature Dossier (phase-d/06 task 02, D5/ADR 0022): ephemeral-clone the repo
    (D1/D2 — no durable server copy, regenerated fresh each time, matching
    `RepoOnboarder`), run Product Understanding always, and — only when a PR is given —
    Incident Learning + Change Impact Analysis against its diff, exactly the sequence
    `cmd_impact` already runs (Before-you-start #6: reuse the agents' entry points,
    don't reimplement them). Section 10 (Feature Build test-run evidence) is never
    re-run: Feature Build's own entry point (`agent-cli build`) requires an approved
    Task File and is invoked by the normal six-agent loop elsewhere; this only looks up
    a prior successful `build` run for the same PR. A repo with no PR yet still opens,
    with sections 11/10 left in a real "waiting for a PR" partial state (Before-you-
    start #7) rather than erroring.
    """
    org_id = args.org_id
    dossier_id = args.dossier_id
    pr_url = args.pr_url

    def get_state() -> dict:
        conn = monitoring_db.get_connection()
        try:
            return json.loads(monitoring_db.get_dossier(conn, org_id, dossier_id)["sections_json"])
        finally:
            conn.close()

    def persist_state(state: dict) -> None:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.update_dossier_sections(conn, org_id, dossier_id, state)
        finally:
            conn.close()

    state = get_state()
    onboarder = RepoOnboarder()
    clone_dir = Path(tempfile.mkdtemp(prefix="dossier-clone-"))
    home_override = Path(tempfile.mkdtemp(prefix="dossier-home-"))
    try:
        try:
            onboarder._clone(args.repo_url, clone_dir)
            onboarder._generate_map(clone_dir, args.scan_root, home_override)
        except Exception as exc:
            state = {k: "error" for k in state}
            persist_state(state)
            print(f"error: {redact_git_output(str(exc))}", file=sys.stderr)
            return 1

        modified_files: List[str] = []
        diff = ""
        pr_number = 0
        repo_label = args.repo_url
        if pr_url:
            pr_ref = parse_pr_url(pr_url)
            diff, modified_files, _pr_metadata = fetch_pr_diff(pr_ref, repo_path=clone_dir)
            diff = truncate_diff(diff)
            pr_number = pr_ref.number
            repo_label = pr_ref.full_name

        context = ContextBus(
            git_diff=diff,
            modified_files=modified_files,
            metadata={"repo_root": str(clone_dir)},
        )

        # Product Understanding is deterministic (no LLM call) — safe to run even with
        # zero modified files, drafting sections 01/03/12 against the repo as a whole.
        ProductUnderstandingAgent().execute(context)
        state["01"] = "pending_review"
        state["03"] = "pending_review"
        state["12"] = "pending_review"
        persist_state(state)

        run_record = start_run_record(
            tenant_id=org_id,
            repo=repo_label,
            pr_number=pr_number,
            action="open-dossier",
            initiated_by=_resolve_initiated_by(args, clone_dir),
        )
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.set_dossier_primary_run_id(conn, org_id, dossier_id, run_record.run_id)
            # Spec 09 task 03 (D8 / ADR 0049): link this run to the dossier's bound
            # session so its digest is drawn from the run's ContextBus. A v1 session
            # spans one or two runs; a missing session (dossier opened before task 03)
            # is a no-op.
            _session = monitoring_db.get_session_by_dossier_id(conn, org_id, dossier_id)
            if _session:
                monitoring_db.add_run_to_session(conn, _session["id"], run_record.run_id)
        finally:
            conn.close()

        if not modified_files:
            state["11"] = "waiting_for_pr"
            state["10"] = "waiting_for_pr"
            persist_state(state)
            finish_run_record(
                run_record.run_id, status="succeeded", context=context,
                report="No PR given: sections 01/03/12 drafted against the repo as a whole; 11/10 waiting for a PR.",
            )
            _open_dossier_scope_and_spec_gates(org_id, run_record.run_id)
            print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
            return 0

        IncidentLearningAgent().execute(context)

        config = load_config(clone_dir)
        if not config_has_credentials(config):
            state["11"] = "error"
            persist_state(state)
            finish_run_record(run_record.run_id, status="failed", context=context, error="LLM API key not found")
            print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
            return 1

        cia_agent = ChangeImpactAnalysisAgent(build_llm_client(load_config(clone_dir, agent="change_impact")))
        cia_agent.execute(context)
        state["11"] = "pending_review"
        persist_state(state)

        # Unit D1 (tasks/02 step 6b): capture section 11 into the Product Architecture
        # Baseline from the Change Impact + Incident Learning output this run already
        # produced — assembled into a deterministic input document, then the input-gated
        # BaselineDeriver. Lands `observed`. Not a re-invocation of either agent.
        from agent_core.baseline_deriver import assemble_input_document, structural_artifacts

        conn = monitoring_db.get_connection()
        try:
            _dossier_row = monitoring_db.get_dossier(conn, org_id, dossier_id)
        finally:
            conn.close()
        repo_connection_id = _dossier_row["repo_connection_id"] if _dossier_row else None

        if repo_connection_id:
            _blast = (
                context.product_understanding.blast_radius_score
                if context.product_understanding
                else None
            )
            _kw_11 = dict(
                change_impact={
                    "report": context.change_impact_report or "",
                    "blast_radius_score": _blast.model_dump() if _blast else {},
                },
                incident_records=[r.model_dump() for r in context.past_incidents],
            )
            doc_11 = assemble_input_document("11", **_kw_11)
            _derive_dossier_baseline_section(
                "11",
                doc_11,
                clone_dir=clone_dir,
                repo_connection_id=repo_connection_id,
                produced_by="baseline-deriver:change-impact+incident-learning",
                structural_paths=structural_artifacts("11", **_kw_11),
            )

        # Section 10's evidence: an existing, successful Feature Build run against this
        # same PR — never re-invoked here (Before-you-start #6). Best-effort match on
        # (org, action='build', pr_number): `runs.repo` isn't a consistent identifier
        # across call sites (cmd_build stores just the clone dirname), so pr_number is
        # the only reliable join key available without a schema change.
        conn = monitoring_db.get_connection()
        try:
            build_runs = [
                r for r in monitoring_db.list_runs(conn, org_id, status="succeeded", limit=200)
                if r.get("action") == "build" and r.get("pr_number") == pr_number
            ]
        finally:
            conn.close()
        state["10"] = "pending_review" if build_runs else "waiting_for_build"
        persist_state(state)

        # Unit D1 (tasks/02 step 6b): section 10 from the matched Feature Build run's
        # test-run evidence — never re-invoking Feature Build (Before-you-start #6).
        if repo_connection_id and build_runs:
            _ev = build_runs[0]
            _kw_10 = dict(
                feature_build_evidence={
                    "run_id": _ev.get("run_id"),
                    "status": _ev.get("status"),
                    "report": _ev.get("report") or "",
                    "pr_number": _ev.get("pr_number"),
                },
            )
            doc_10 = assemble_input_document("10", **_kw_10)
            _derive_dossier_baseline_section(
                "10",
                doc_10,
                clone_dir=clone_dir,
                repo_connection_id=repo_connection_id,
                produced_by="baseline-deriver:feature-build",
                structural_paths=structural_artifacts("10", **_kw_10),
            )

        report = context.change_impact_report or "No change impact report generated."
        finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)

        _open_dossier_scope_and_spec_gates(org_id, run_record.run_id)
        if build_runs:
            conn = monitoring_db.get_connection()
            try:
                dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_record.run_id)
                claims = json.loads(dossier["claims_json"] or "{}") if dossier else {}
                tc_id = monitoring_db.create_approval(
                    conn, run_record.run_id, "test_coverage", pr_url,
                    persona="qa_test_owner", assigned_to=claims.get("qa_test_owner"),
                )
                _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "qa_test_owner", tc_id)
            finally:
                conn.close()

        print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
        return 0
    finally:
        shutil.rmtree(clone_dir, ignore_errors=True)
        shutil.rmtree(home_override, ignore_errors=True)


def _open_dossier_scope_and_spec_gates(org_id: str, run_id: str) -> None:
    """The two gates always opened once Product Understanding has drafted 01/03
    (Before-you-start #3): `feature_scope` (Business Stakeholder ratifies 01 at open —
    D5's "bookending") and `feature_spec` (Product Manager ratifies 01 & 03).

    `assigned_to` (phase-b/14) is resolved from any persona already claimed on the
    dossier; normally nothing is claimed yet at open, so both start NULL and are
    backfilled by `POST /api/dossiers/{id}/claim` (Review Note 3)."""
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_id)
        claims = json.loads(dossier["claims_json"] or "{}") if dossier else {}
        scope_id = monitoring_db.create_approval(
            conn, run_id, "feature_scope", None,
            persona="business_stakeholder", assigned_to=claims.get("business_stakeholder"),
        )
        spec_id = monitoring_db.create_approval(
            conn, run_id, "feature_spec", None,
            persona="product_manager", assigned_to=claims.get("product_manager"),
        )
        _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "business_stakeholder", scope_id)
        _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "product_manager", spec_id)
    finally:
        conn.close()


def _dossier_claims(conn, org_id: str, run_id: str) -> dict:
    """The `{persona: user_id}` claim map for the dossier owning `run_id`, or `{}`."""
    dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_id)
    if not dossier:
        return {}
    return json.loads(dossier["claims_json"] or "{}")


def _enqueue_auto_decision_if_delegated(conn, org_id: str, dossier: Optional[dict], persona: str, approval_id: str) -> None:
    """unit S6 task 02 trigger 2: after a dossier gate's `create_approval`, if that
    persona is on auto for the dossier, enqueue one `auto-persona-decision` job. Shares
    the shape of `agent_monitoring.api._enqueue_auto_persona_decision` — a covered gate
    that opens under an active delegation is resolved from a model recommendation, not
    left waiting for a human who is not coming (ADR 0053 §4)."""
    if not dossier:
        return
    delegated = {d["persona"] for d in monitoring_db.list_persona_delegations(conn, dossier["id"])}
    if persona not in delegated:
        return
    monitoring_db.create_job(
        conn, org_id, action="auto-persona-decision",
        args_json=json.dumps({"argv": [
            "--dossier-id", dossier["id"], "--persona", persona,
            "--org-id", org_id, "--approval-id", approval_id,
        ]}),
        initiated_by="auto-delegation",
    )


# --- unit S6: admin-enabled auto persona coverage (ADR 0053 §4) --------------

_AUTO_PERSONA_GATE_SECTIONS = {
    "feature_scope": ("01",),
    "feature_spec": ("01", "03"),
    "test_coverage": ("10",),
}

_AUTO_PERSONA_MANDATE = {
    "business_stakeholder": (
        "the Business Stakeholder — owns whether the feature's scope and intent are worth "
        "building and match what the business asked for"
    ),
    "product_manager": (
        "the Product Manager — owns whether the feature spec is complete, coherent, and "
        "implementable as written"
    ),
    "qa_test_owner": (
        "the QA / Test Owner — owns whether the test coverage evidence is sufficient for "
        "this change to ship"
    ),
}

_AUTO_PERSONA_PROMPT = """You are standing in for {mandate}.

An org admin has delegated this one ratification decision to you in advance, on this one
feature. Read the dossier context below and decide whether to APPROVE or REJECT the
{gate} gate.

Reply with exactly one line `VERDICT: APPROVE` or `VERDICT: REJECT`, then one short
paragraph of rationale. If the context is too thin to decide, REJECT — never guess.

--- DOSSIER CONTEXT ---
{context}
--- END CONTEXT ---
"""


def _auto_persona_gate_context(conn, org_id: str, dossier: dict, approval: dict) -> str:
    sections = _AUTO_PERSONA_GATE_SECTIONS.get(approval["type"], ())
    parts: List[str] = []
    for arc42 in sections:
        row = monitoring_db.get_baseline_section(
            conn, org_id, dossier["repo_connection_id"], arc42
        )
        text = (row or {}).get("text") or "(no baseline text for this section yet)"
        parts.append(f"## arc42 section {arc42}\n{text}")
    if dossier.get("pr_url"):
        parts.append(f"PR under review: {dossier['pr_url']}")
    return truncate_diff("\n\n".join(parts), limit=20000)


def _parse_auto_verdict(response: str) -> Tuple[str, str]:
    """`(verdict, rationale)` from the model reply. Raises on anything unparseable or
    hedged — fail-closed, never 'default to approve' (ADR 0053 §4)."""
    match = re.search(r"VERDICT:\s*(APPROVE|REJECT)\b", response, re.IGNORECASE)
    if not match:
        raise ValueError(f"auto-persona verdict not parseable from model reply: {response[:200]!r}")
    verdict = "approve" if match.group(1).lower() == "approve" else "reject"
    rationale = response[match.end():].strip() or response.strip()
    return verdict, rationale


def _auto_persona_recommendation(conn, org_id: str, dossier: dict, approval: dict, persona: str, model_ref: Optional[str]):
    """Ask the configured `LLMClient` (ADR 0005 — provider is config) for a verdict +
    rationale. Returns `(verdict, rationale, model_id)`. Any failure raises — the caller
    leaves the gate pending."""
    repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or ".")
    config = load_config(repo_root, agent="auto_persona_decision")
    if model_ref:
        setattr(config, "model", model_ref)
    if not config_has_credentials(config):
        raise RuntimeError(
            "no LLM credentials for auto-persona-decision (ADR 0053 §4 — fail-closed)"
        )
    client = build_llm_client(config)
    context = _auto_persona_gate_context(conn, org_id, dossier, approval)
    prompt = _AUTO_PERSONA_PROMPT.format(
        mandate=_AUTO_PERSONA_MANDATE.get(persona, persona),
        gate=approval["type"], context=context,
    )
    response = client.call("You are a careful ratification reviewer.", prompt)
    verdict, rationale = _parse_auto_verdict(response)
    return verdict, rationale, getattr(config, "model", None) or "unknown"


def cmd_auto_persona_decision(args: argparse.Namespace) -> int:
    """unit S6 / ADR 0053 §4: resolve a covered dossier gate from a model recommendation,
    under the standing delegation the enabling admin signed. Enqueued when an admin turns
    a persona to auto (for each pending covered gate) and when a covered gate opens under
    an active delegation.

    Resolves through `approve_approval` / `reject_approval` with a synthetic identity for
    the enabling admin — so section-flipping and `_maybe_open_closing_gate` behave exactly
    as for a human. **Fail-closed:** a model error leaves the gate `pending` and the job
    exits non-zero; it never approves or rejects on error."""
    from datetime import datetime, timezone

    org_id = args.org_id
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, args.dossier_id)
        approval = monitoring_db.get_approval(conn, org_id, args.approval_id)
        if not dossier or not approval or approval["status"] != "pending":
            print(json.dumps({"skipped": "gate not pending or dossier missing"}))
            return 0
        deleg = {
            d["persona"]: d
            for d in monitoring_db.list_persona_delegations(conn, args.dossier_id)
        }.get(args.persona)
        if not deleg:
            print(json.dumps({"skipped": "auto delegation no longer set"}))
            return 0

        try:
            verdict, rationale, model_id = _auto_persona_recommendation(
                conn, org_id, dossier, approval, args.persona, deleg.get("model_ref")
            )
        except Exception as exc:  # noqa: BLE001 — a decision that cannot be produced stays pending
            logger.error("auto-persona-decision model call failed: %s", exc)
            print(json.dumps({"failed": str(exc)}))
            return 1

        payload = {
            "auto": True,
            "enabled_by": deleg["enabled_by"],
            "model": model_id,
            "verdict": verdict,
            "rationale": rationale,
            "recommended_at": datetime.now(timezone.utc).isoformat(),
        }
        monitoring_db.update_approval_patch_data(conn, args.approval_id, json.dumps(payload))

        from agent_monitoring.api import approve_approval, reject_approval
        from agent_monitoring.auth import Identity

        identity = Identity(
            org_id=org_id, user_id=deleg["enabled_by"], email=None, auth_source="bearer"
        )
        if verdict == "approve":
            approve_approval(
                conn, org_id, args.approval_id,
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        else:
            reject_approval(
                conn, org_id, args.approval_id,
                reason=f"Auto (delegated by {deleg['enabled_by']}): {rationale}",
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        print(json.dumps({"resolved": verdict, "approval_id": args.approval_id}))
        return 0
    finally:
        conn.close()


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


def _tenant_env_for_cloud(cloud: str, args: argparse.Namespace) -> TenantEnvironment:
    """Build a `TenantEnvironment` for a `--cloud` inventory read. Credentials still resolve
    only through `SecretResolver` + `TenantEnvironment` inside the adapter (spec phase-b/21
    VD3) — this only carries the binding (subscription/region/project)."""
    region = getattr(args, "region", None)
    if cloud == "azure":
        return TenantEnvironment(
            tenant_id="local",
            cloud_provider="azure",
            azure=AzureEnvironment(
                subscription_id=args.subscription_id,
                resource_group=args.resource_group,
                key_vault_uri=args.key_vault_uri,
                region=region,
            ),
        )
    if cloud == "aws":
        return TenantEnvironment(
            tenant_id="local", cloud_provider="aws", aws=AwsEnvironment(region=region)
        )
    return TenantEnvironment(
        tenant_id="local", cloud_provider="gcp", gcp=GcpEnvironment(region=region)
    )


def _cmd_infra_audit_inventory(args: argparse.Namespace, repo_root: Path, kind: str) -> int:
    """`agent-cli infra-audit --cloud <c> [--question <t>] [--live]` (spec phase-b/21 unit
    R6): a read-only live inventory of the cloud, plus an `InfrastructureAgent` narration
    that answers `--question` grounded only in the structured read. Read-only — the platform
    issues one `list` call and nothing that can mutate a resource. The digest lands in
    Activity via `create_audit_report(kind="infra")` (VD5), not the Inbox."""
    cloud = args.cloud or "azure"
    tenant_env = _tenant_env_for_cloud(cloud, args)

    try:
        inventory_report = run_live_inventory(tenant_env)
    except (ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    inventory = [
        {"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
        for r in inventory_report.resources
    ]

    drift_payload = None
    if args.live and cloud == "azure" and discover_bicep_files(repo_root):
        drift_report = run_live_drift_check(repo_root, tenant_env)
        drift_payload = {
            "missing": [
                {"symbolic_name": d.symbolic_name, "resource_type": d.resource_type, "file": d.file}
                for d in drift_report.missing
            ],
            "undeclared": [
                {"symbolic_name": d.symbolic_name, "resource_type": d.resource_type}
                for d in drift_report.undeclared
            ],
        }

    context = ContextBus(
        infra_inventory=inventory,
        infra_drift=drift_payload,
        infra_question=args.question,
        metadata={"repo_root": str(repo_root), "cloud": cloud},
    )
    findings = {"cloud": cloud, "inventory": inventory, "drift": drift_payload}

    config = load_config(repo_root, agent="infrastructure")
    narrative = None
    if config_has_credentials(config):
        try:
            InfrastructureAgent(build_llm_client(config)).execute(context)
            narrative = context.audit_narrative
        except Exception as exc:  # degrade, don't lose — same pattern as cmd_audit
            logger.warning(f"LLM narration failed; persisting inventory-only report: {exc}")
    else:
        logger.warning("LLM API key not found; persisting inventory-only report (no narration).")

    if args.dry_run:
        print("=== DRY RUN — INFRA AUDIT (inventory) ===")
        print(f"Cloud: {cloud}   Fingerprint: {inventory_report.fingerprint}")
        print(f"Live resources ({len(inventory)}):")
        for r in inventory:
            print(f"  - {r['symbolic_name']} ({r['resource_type']})")
        if narrative:
            print("\n" + narrative)
        return 0

    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="infra-audit",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind=kind,
                findings_json=json.dumps(findings),
                fingerprint=inventory_report.fingerprint,
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    if getattr(args, "report_baseline", False):
        _report_infra_audit_baseline(args, findings=findings, narrative=narrative)

    report_text = narrative or "(no narrative — LLM pass unavailable; inventory findings only)"
    print("\n=== INFRA AUDIT REPORT (inventory) ===\n")
    print(report_text)
    print(f"\nLive resources ({len(inventory)}) on {cloud}")
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0


def _report_infra_audit_baseline(args: argparse.Namespace, *, findings: dict, narrative: Optional[str]) -> None:
    """`agent-cli infra-audit --report-baseline` (unit D4, VD1/VD2/VD7): post the existing
    §07 narrative to `report-baseline` directly — no second LLM pass, no `BaselineDeriver`
    prompt. `input_digest` is computed by hand from `findings` (never `narrative`, which
    differs in wording every run) so an unchanged cloud doesn't churn §07's version. A
    failed/absent LLM pass (`narrative` falsy) no-ops with a warning rather than posting an
    empty section."""
    if not narrative:
        logger.warning(
            "--report-baseline: no narrative produced (no LLM credentials configured, or "
            "narration failed) — skipping the §07 post"
        )
        return
    repo_connection_id = getattr(args, "repo_connection_id", None)
    if not repo_connection_id:
        print(
            "--report-baseline: --repo-connection-id is required to post section 07",
            file=sys.stderr,
        )
        return

    import hashlib

    from agent_core.baseline_deriver import canonical_json

    input_digest = "sha256:" + hashlib.sha256(canonical_json(findings).encode("utf-8")).hexdigest()
    body = {
        "repo_connection_id": repo_connection_id,
        "arc42_section": "07",
        "text": narrative,
        "produced_by": "track-c:infrastructure",
        "input_digest": input_digest,
    }
    result = _post_or_spool_baseline(
        body,
        api_url=os.environ.get("AGENT_PLATFORM_API_URL"),
        pat=os.environ.get("AGENT_PLATFORM_PAT"),
    )
    if result is not None:
        print(
            f"baseline section {result.get('arc42_section')} "
            f"v{result.get('version')} ({result.get('status')})"
        )


CLOUD_PROPOSAL_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "cloud-proposals.jsonl"


def _cloud_proposal_creds() -> Tuple[Optional[str], Optional[str]]:
    return (
        os.environ.get("AGENT_PLATFORM_API_URL"),
        os.environ.get("AGENT_PLATFORM_PAT"),
    )


def cmd_infra_propose(args: argparse.Namespace) -> int:
    """`agent-cli infra-propose --cloud <c> --change "<intent>" [--repo-path .] [--open-pr]
    [--dry-run]` (spec phase-b/22 unit R7).

    Reads the live inventory (read-only), asks `InfrastructureAgent.propose_change` for a
    `ChangeProposal` (VD1), checks whether the target resource is IaC-declared (VD3), and —
    unless `--dry-run` — posts it to the hosted API, which opens one `cloud_change`
    approval assigned to the org's SRE/Ops slot (ADR 0063). **The platform never runs a
    `commands[]` entry** (ADR 0057): it prints the Markdown block and stops."""
    from agent_core.cloud_ops.iac import find_declaring_template
    from agent_core.integrations.github_pr import open_draft_pr

    repo_root = Path(args.repo_path).resolve()
    cloud = args.cloud
    intent = args.change

    inventory: list = []
    try:
        tenant_env = _tenant_env_for_cloud(cloud, args)
        inventory_report = run_live_inventory(tenant_env)
        inventory = [
            {"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
            for r in inventory_report.resources
        ]
    except (ValueError, ImportError) as exc:
        logger.warning("No live inventory (%s); proposing from the intent alone.", exc)

    template = find_declaring_template(repo_root, intent)
    context = ContextBus(
        infra_inventory=inventory,
        infra_change_intent=intent,
        infra_iac_declared=template is not None,
        metadata={"repo_root": str(repo_root), "cloud": cloud},
    )

    config = load_config(repo_root, agent="infrastructure")
    try:
        proposal = InfrastructureAgent(build_llm_client(config)).propose_change(context)
    except Exception as exc:
        print(f"Error: could not produce a proposal: {exc}", file=sys.stderr)
        return 1

    # VD3: IaC-declared → iac_patch + (with --open-pr) a draft PR; click-ops → commands only.
    pr_result = None
    if template is not None:
        import dataclasses

        rel = template.relative_to(repo_root)
        note = (
            f"# --- proposed edit to {rel} (unit R7, ADR 0061 §3) ---\n"
            f"# {proposal.summary}\n"
        )
        proposal = dataclasses.replace(proposal, iac_patch=proposal.iac_patch or note)
        if args.open_pr and not args.dry_run:
            pr_result = open_draft_pr(
                repo_root,
                file_edits={str(rel): template.read_text(encoding="utf-8") + "\n" + note},
                title=f"Track C proposal: {proposal.summary}",
                body=proposal.to_markdown(),
                branch_prefix="cloud-ops-infra",
            )

    print(proposal.to_markdown())

    if args.dry_run:
        print("\n(dry run — nothing posted, no PR opened)")
        return 0

    api_url, pat = _cloud_proposal_creds()
    body = {
        "repo": repo_root.name,
        "action": "infra-propose",
        "summary": proposal.summary,
        "proposal": proposal.to_dict(),
        "pr_url": (pr_result or {}).get("pr_url"),
    }
    if not api_url or not pat:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print("\n(hosted API not configured — proposal spooled; run infra-propose again once configured)")
        return 0
    from agent_core.hosted_client import HostedClientError, post_cloud_proposal

    try:
        proposal_id = post_cloud_proposal(body, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print(f"\n(hosted API unreachable: {exc} — proposal spooled)")
        return 0
    print(f"\nProposal {proposal_id} opened — assigned to the org's SRE/Ops approver.")
    print(f"Run the commands above in your terminal, then: agent-cli infra-verify --proposal {proposal_id}")
    return 0


def cmd_infra_verify(args: argparse.Namespace) -> int:
    """`agent-cli infra-verify --proposal <id>` (spec phase-b/22 tasks/02). Pulls the
    proposal from the hosted API, runs its **read-only** `expected_check` entries through
    the R6 adapters, and posts the `CheckResult` back onto the gate. Run this *after* a
    human has applied the `commands[]`. Never runs a `commands[]` entry."""
    from agent_core.cloud_ops.proposal import ChangeProposal
    from agent_core.cloud_ops.verify import run_expected_checks
    from agent_core.hosted_client import (
        HostedClientError,
        get_cloud_proposal,
        post_cloud_verification,
    )

    api_url, pat = _cloud_proposal_creds()
    if not api_url or not pat:
        print("Error: AGENT_PLATFORM_API_URL and AGENT_PLATFORM_PAT must be set.", file=sys.stderr)
        return 1
    try:
        approval = get_cloud_proposal(args.proposal, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    payload = json.loads(approval.get("patch_data") or "{}")
    proposal = ChangeProposal.from_dict(payload.get("proposal") or {})
    result = run_expected_checks(proposal, tenant_env=None)
    print(result.to_markdown())
    try:
        post_cloud_verification(
            args.proposal, result.to_dict(), api_url=api_url, pat=pat
        )
    except HostedClientError as exc:
        print(f"\n(could not post verification to the gate: {exc})", file=sys.stderr)
        return 1
    return 0 if result.ok else 2


# --- Track C: DevOps agent — pipeline read + re-run proposal (spec phase-b/23 unit R8) ---


def _git_repo_slug(repo_root: Path) -> Optional[str]:
    """`owner/repo` parsed from `remote.origin.url`, or None."""
    code, out, _ = run_command(["git", "config", "--get", "remote.origin.url"], cwd=repo_root)
    if code != 0 or not out.strip():
        return None
    url = out.strip().removesuffix(".git")
    m = re.search(r"[:/]([^/:]+/[^/:]+)$", url)
    return m.group(1) if m else None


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


def cmd_pipeline_rerun_proposal(args: argparse.Namespace) -> int:
    """`agent-cli pipeline-rerun-proposal --system <s> --run <id> [--pipeline <id>]
    [--dry-run]` (spec phase-b/23 unit R8 VD3). Reads the run (read-only), asks
    `DevOpsAgent.propose_rerun` for a `ChangeProposal` whose `commands[]` is the literal
    re-run invocation *for a human*, prints the Markdown, and — unless `--dry-run` — posts
    it to open the SRE/Ops gate. The platform never triggers the re-run. There is no
    `--trigger`/`--now` flag (adding one needs a new ADR)."""
    from agent_core.agents.devops import DevOpsAgent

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
    """`agent-cli pipeline-author --system {github,azure,aws} [--repo-path .]
    [--section-07 <path>] [--open-pr] [--dry-run]` (spec phase-b/24 unit R9). Authors a
    pipeline definition grounded in the repo's real build (VD2), emits it as a
    `ChangeProposal.iac_patch` and — with `--open-pr` — a **draft** PR, then opens the
    SRE/Ops gate. Authoring only: there is no flag that reaches the CI system (VD3)."""
    from agent_core.agents.devops import DevOpsAgent
    from agent_core.integrations import pipeline_query
    from agent_core.integrations.github_pr import open_draft_pr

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


def cmd_infra_audit(args: argparse.Namespace) -> int:
    """Run the Infra & Messaging Digest. Without --live (Phase 4 spec 02, Task 01): discover
    and parse Bicep templates into a normalized declared-resource set, no cloud SDK import, no
    cloud credentials required — unchanged from before Task 02. With --live (Task 02): also
    query live Azure resources (Verified Decision 4), diff for presence/absence drift only
    (Verified Decision 5), and narrate via the LLM — crosses the credential boundary, needs
    Azure read credentials configured."""
    repo_root = Path(args.repo_path).resolve()
    kind = "infra"

    if getattr(args, "cloud", None) or getattr(args, "question", None):
        return _cmd_infra_audit_inventory(args, repo_root, kind)

    if not args.live:
        report = run_template_parsing(repo_root)
        findings = [
            {
                "file": r.file,
                "symbolic_name": r.symbolic_name,
                "resource_type": r.resource_type,
                "api_version": r.api_version,
            }
            for r in report.resources
        ]
        fingerprint = report.fingerprint

        if args.dry_run:
            print("=== DRY RUN — INFRA AUDIT ===")
            print(f"Fingerprint: {fingerprint}")
            print(f"Declared resources ({len(findings)}):")
            for f in findings:
                print(f"  - {f['file']}: {f['symbolic_name']} ({f['resource_type']}@{f['api_version']})")
            return 0

        logger.info("Running Infra Audit (template-only)...")
        run_record = start_run_record(
            tenant_id="local",
            repo=repo_root.name,
            pr_number=0,
            action="infra-audit",
            initiated_by=_resolve_initiated_by(args, repo_root),
        )
        context = ContextBus(audit_findings=findings, metadata={"repo_root": str(repo_root)})
        try:
            conn = monitoring_db.get_connection()
            try:
                monitoring_db.create_audit_report(
                    conn,
                    kind=kind,
                    findings_json=json.dumps(findings),
                    fingerprint=fingerprint,
                    run_id=run_record.run_id,
                    narrative=None,
                    repo_connection_id=getattr(args, "repo_connection_id", None),
                )
            finally:
                conn.close()
        except Exception as exc:
            finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
            raise

        report_text = "(no narrative — template-only slice; pass --live for drift narration)"
        print("\n=== INFRA AUDIT REPORT (template-only) ===\n")
        print(f"Declared resources ({len(findings)}):")
        for f in findings:
            print(f"  - {f['file']}: {f['symbolic_name']} ({f['resource_type']}@{f['api_version']})")

        finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
        return 0

    # --live: crosses the credential boundary (Task 02).
    if not args.subscription_id or not args.resource_group:
        print("Error: --live requires --subscription-id and --resource-group.", file=sys.stderr)
        return 1

    tenant_env = TenantEnvironment(
        tenant_id="local",
        cloud_provider="azure",
        azure=AzureEnvironment(
            subscription_id=args.subscription_id,
            resource_group=args.resource_group,
            key_vault_uri=args.key_vault_uri,
        ),
    )

    if args.dry_run:
        drift_report = run_live_drift_check(repo_root, tenant_env)
        print("=== DRY RUN — INFRA AUDIT (live) ===")
        print(f"Fingerprint: {drift_report.fingerprint}")
        print(f"Missing ({len(drift_report.missing)}):")
        for d in drift_report.missing:
            print(f"  - {d.symbolic_name} ({d.resource_type}) declared in {d.file}")
        print(f"Undeclared ({len(drift_report.undeclared)}):")
        for d in drift_report.undeclared:
            print(f"  - {d.symbolic_name} ({d.resource_type})")
        return 0

    logger.info("Running Infra Audit (live drift)...")
    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="infra-audit-live",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    drift_report = run_live_drift_check(repo_root, tenant_env)
    findings = [
        {
            "drift_kind": d.drift_kind,
            "resource_type": d.resource_type,
            "symbolic_name": d.symbolic_name,
            "file": d.file,
        }
        for d in [*drift_report.missing, *drift_report.undeclared]
    ]
    context = ContextBus(audit_findings=findings, metadata={"repo_root": str(repo_root)})
    narrative = None
    try:
        config = load_config(repo_root, agent="infra_audit")
        if config_has_credentials(config):
            try:
                digest_client = build_llm_client(config)
                digest_agent = InfraDigestAgent(digest_client)
                digest_agent.execute(context)
                narrative = context.audit_narrative
            except Exception as exc:
                # Same degrade-not-lose pattern as cmd_audit: a failed LLM pass still
                # persists the deterministic drift.
                logger.warning(f"LLM narration failed; persisting drift-only report: {exc}")
        else:
            logger.warning("LLM API key not found; persisting drift-only report (no narration).")

        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind=kind,
                findings_json=json.dumps(findings),
                fingerprint=drift_report.fingerprint,
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    report_text = narrative or "(no narrative — LLM pass unavailable; drift findings only)"
    print("\n=== INFRA AUDIT REPORT (live drift) ===\n")
    print(report_text)
    print(f"\nMissing ({len(drift_report.missing)}), Undeclared ({len(drift_report.undeclared)})")

    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0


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

    rules_file = repo_root / "constitution" / "product" / "product-rules.md"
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


SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "runs.jsonl"
# Sibling spool for `agent-cli report-baseline` (unit D1, ADR 0047) — same directory and
# same fail-open discipline as the runs spool, a separate file so the two flushers stay
# independent (each posts to its own endpoint).
BASELINE_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "baseline.jsonl"
# Sibling spool for the onboarding interview (unit D6, ADR 0071, tasks/02) — same
# fail-open discipline, its own file, no second spool mechanism.
PROFILE_ANSWER_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "profile-answers.jsonl"
# Sibling spool for `agent-cli report-docs-mirror` (unit D7, ADR 0075) — same discipline,
# its own file so the three flushers stay independent.
DOC_MIRROR_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "docs-mirror.jsonl"
_SPOOL_MAX_LINES = 500
_SPOOL_MAX_BYTES = 5 * 1024 * 1024


def _spool_lines(path: Path = SPOOL_PATH) -> List[str]:
    if not path.is_file():
        return []
    return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _write_spool(lines: List[str], path: Path = SPOOL_PATH) -> None:
    """Replace the spool file atomically with exactly `lines` (one JSON object per line)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
    os.replace(tmp, path)


def _append_spool(body: dict, path: Path = SPOOL_PATH) -> int:
    """Append one record; if the spool exceeds the cap, drop the oldest lines to fit.
    Returns the number of records dropped."""
    lines = _spool_lines(path)
    lines.append(json.dumps(body))
    dropped = 0
    while len(lines) > 1 and (
        len(lines) > _SPOOL_MAX_LINES
        or sum(len(ln) + 1 for ln in lines) > _SPOOL_MAX_BYTES
    ):
        lines.pop(0)
        dropped += 1
    _write_spool(lines, path)
    return dropped


def _flush_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled record oldest-first. Stop at the first failure, keeping that
    record and all after it. Rewrite the spool with exactly the un-sent remainder.
    Returns (flushed, still_pending, error_or_empty)."""
    from agent_core.hosted_client import HostedClientError, post_run

    lines = _spool_lines()
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_run(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder)
    return flushed, len(remainder), error


def cmd_report_run(args: argparse.Namespace) -> int:
    """Report an already-completed native-skill run to the hosted backend (phase-b/13,
    ADR 0044). Fail-open: the ONLY non-zero exit is a usage error (argparse). A rejected
    PAT, an unreachable host, a 5xx, a timeout — all append the record to
    ~/.agent-platform/spool/runs.jsonl and exit 0. Reads AGENT_PLATFORM_API_URL and
    AGENT_PLATFORM_PAT from the environment; both unset ⇒ spool silently (the developer
    has not opted in). Every invocation flushes the spool oldest-first before posting."""
    from datetime import datetime, timezone

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled run(s); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    missing = [
        name
        for name, val in (("--action", args.action), ("--status", args.status), ("--started-at", args.started_at))
        if not val
    ]
    if missing:
        report_run_parser_error = f"report-run: the following arguments are required: {', '.join(missing)}"
        print(report_run_parser_error, file=sys.stderr)
        return 2

    repo = args.repo or Path(args.repo_path).resolve().name
    body: dict = {
        "action": args.action,
        "repo": repo,
        "pr_number": args.pr,
        "status": args.status,
        "started_at": args.started_at,
        "completed_at": args.completed_at or datetime.now(timezone.utc).isoformat(),
    }
    if args.report_file:
        body["report"] = Path(args.report_file).read_text(encoding="utf-8")
    if args.error:
        body["error"] = args.error
    if args.context_file:
        body["context_snapshot"] = json.loads(Path(args.context_file).read_text(encoding="utf-8"))

    run_id = None
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_run

        try:
            run_id = post_run(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    if run_id is not None:
        # Mirrors instrumentation.RUN_ID_MARKER_PREFIX so the skill can cite the run.
        print(f"AGENT_PLATFORM_RUN_ID:{run_id}")
        return 0

    dropped = _append_spool(body)
    if pat:
        msg = (
            f"run not reported ({reason}); spooled to ~/.agent-platform/spool/runs.jsonl, "
            "will retry on the next agent-cli report-run"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return 0


def _flush_baseline_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled baseline section oldest-first (sibling of `_flush_spool`).
    Stop at the first failure, keeping that record and all after it."""
    from agent_core.hosted_client import HostedClientError, post_baseline_section

    lines = _spool_lines(BASELINE_SPOOL_PATH)
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_baseline_section(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, BASELINE_SPOOL_PATH)
    return flushed, len(remainder), error


def cmd_report_baseline(args: argparse.Namespace) -> int:
    """Report one derived arc42 baseline section to the hosted backend (unit D1,
    ADR 0047 — sibling of `agent-cli report-run`). Fail-open: the ONLY non-zero exit is a
    usage error. A rejected PAT, an unreachable host, a 5xx, a timeout — all append the
    record to ~/.agent-platform/spool/baseline.jsonl and exit 0. Reads
    AGENT_PLATFORM_API_URL and AGENT_PLATFORM_PAT; both unset ⇒ spool silently. Every
    invocation flushes the spool oldest-first before posting."""
    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_baseline_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled section(s); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    text = args.text
    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8")

    missing = [
        name
        for name, val in (
            ("--repo-connection-id", args.repo_connection_id),
            ("--arc42-section", args.arc42_section),
            ("--text/--text-file", text),
        )
        if not val
    ]
    if missing:
        print(
            f"report-baseline: the following arguments are required: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 2

    body: dict = {
        "repo_connection_id": args.repo_connection_id,
        "arc42_section": args.arc42_section,
        "text": text,
    }
    if args.produced_by:
        body["produced_by"] = args.produced_by
    if getattr(args, "input_digest", None):
        body["input_digest"] = args.input_digest

    result = _post_or_spool_baseline(body, api_url=api_url, pat=pat, flush_error=flush_error)
    if result is not None:
        print(
            f"baseline section {result.get('arc42_section')} "
            f"v{result.get('version')} ({result.get('status')})"
        )
    return 0


def _post_or_spool_baseline(
    body: dict, *, api_url: Optional[str], pat: Optional[str], flush_error: str = ""
) -> Optional[dict]:
    """Fail-open POST of one baseline section to `POST /api/baseline/sections` (unit D1).

    Returns the server's `{arc42_section, version, status}` on success, else `None` after
    appending `body` to `~/.agent-platform/spool/baseline.jsonl` for the next flush. Never
    raises for a transport/auth/5xx failure — the spool is the retry mechanism (ADR 0044
    style). Shared by `agent-cli report-baseline` and `derive_and_report_baseline_section`.
    """
    have_creds = bool(api_url and pat)
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_baseline_section

        try:
            return post_baseline_section(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    dropped = _append_spool(body, BASELINE_SPOOL_PATH)
    if pat:
        msg = (
            f"baseline section not reported ({reason}); spooled to "
            "~/.agent-platform/spool/baseline.jsonl, will retry on the next "
            "agent-cli report-baseline"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return None


def _flush_profile_answer_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled profile answer oldest-first (unit D6, sibling of
    `_flush_baseline_spool`). Stop at the first failure, keeping that record and all
    after it."""
    from agent_core.hosted_client import HostedClientError, post_profile_answer

    lines = _spool_lines(PROFILE_ANSWER_SPOOL_PATH)
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1
            continue
        try:
            post_profile_answer(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, PROFILE_ANSWER_SPOOL_PATH)
    return flushed, len(remainder), error


def _post_or_spool_profile_answer(
    body: dict, *, api_url: Optional[str], pat: Optional[str], flush_error: str = ""
) -> Optional[dict]:
    """Fail-open POST of one profile answer to `POST /api/profile/answers` (unit D6,
    sibling of `_post_or_spool_baseline`). Returns the server's
    `{field_key, version, status}` on success, else `None` after spooling."""
    have_creds = bool(api_url and pat)
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_profile_answer

        try:
            return post_profile_answer(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    _append_spool(body, PROFILE_ANSWER_SPOOL_PATH)
    if pat:
        print(
            f"profile answer not reported ({reason}); spooled to "
            "~/.agent-platform/spool/profile-answers.jsonl",
            file=sys.stderr,
        )
    return None


def _resolve_org_product_profile_id(
    org_id: str, api_url: Optional[str], pat: Optional[str], report_over_http: bool
) -> Optional[str]:
    """The `product_profile_id` a live onboarding interview answers against (unit D6,
    ADR 0077 — one profile per org). The hosted worker (DB access) get-or-creates it
    directly; the customer runtime (no DB) get-or-creates it over HTTP. Best-effort:
    any failure returns `None` and the interview step is simply skipped this run."""
    try:
        if report_over_http:
            from agent_core.hosted_client import ensure_org_product_profile

            return ensure_org_product_profile(api_url=api_url, pat=pat, org_id=org_id)["id"]
        from agent_core.ontology import load_ontology

        conn = monitoring_db.get_connection()
        try:
            org = monitoring_db.get_org(conn, org_id)
            profile = monitoring_db.get_or_create_org_product_profile(
                conn,
                org_id,
                name=(org or {}).get("name") or "Product",
                ontology_version=load_ontology().version,
            )
            return profile["id"]
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - interview is best-effort (Review Note 7)
        logger.warning("onboarding interview: could not resolve product profile: %s", exc)
        return None


def run_and_report_onboarding_interview(
    clone_dir: Path, codebase_map: dict, org_id: str, product_profile_id: str
) -> dict:
    """Onboarding's interview step (unit D6, tasks/02 Step 6) — the `_derive_onboarding_
    baseline_sections` sibling. Unlike baseline derivation, this is **best-effort**: no
    LLM credentials configured means the interview is skipped, not a failed onboard
    (`RepoOnboarder._finish` also treats it as best-effort, Review Note 7).

    Loads the ontology + the profile's existing answers (resumability), runs the
    detection pass and the LLM turn loop, and reports each accepted answer through the
    same fail-open ingest + spool discipline `derive_and_report_baseline_section` uses.
    Returns the interview's instrumentation stats plus wall-clock (spec §Risks — required
    for the implementation log)."""
    import time

    from agent_core.onboarding_interview import OnboardingInterview, detect_answers
    from agent_core.ontology import load_ontology

    config = load_config(clone_dir, agent="onboarding_interview")
    if not config_has_credentials(config):
        return {"skipped": True, "reason": "no LLM credentials configured"}
    llm_client = build_llm_client(config)

    ontology = load_ontology()
    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")

    existing_answers: dict = {}
    if api_url and pat:
        try:
            from agent_core.hosted_client import get_profile

            profile_data = get_profile(
                api_url=api_url, pat=pat, org_id=org_id, product_profile_id=product_profile_id
            )
            existing_answers = {a["field_key"]: a.get("value_json") for a in profile_data.get("answers", [])}
        except Exception:  # noqa: BLE001 - resumability best-effort, never blocks a fresh run
            existing_answers = {}

    detected = detect_answers(clone_dir, codebase_map)

    flush_error = ""
    if api_url and pat:
        _f, _p, flush_error = _flush_profile_answer_spool(api_url, pat)

    def report_answer(field_key: str, value, produced_by: str) -> None:
        body = {
            "product_profile_id": product_profile_id,
            "field_key": field_key,
            "value": value,
            "produced_by": produced_by,
        }
        _post_or_spool_profile_answer(body, api_url=api_url, pat=pat, flush_error=flush_error)

    started = time.monotonic()
    interview = OnboardingInterview(llm_client, ontology)
    stats = interview.run(existing_answers=existing_answers, detected=detected, report_answer=report_answer)
    stats["wall_clock_seconds"] = round(time.monotonic() - started, 3)
    stats["skipped"] = False
    return stats


def _flush_doc_mirror_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled docs-mirror batch oldest-first (sibling of
    `_flush_baseline_spool`). Stop at the first failure, keeping that record and all
    after it."""
    from agent_core.hosted_client import HostedClientError, post_docs_mirror_files

    lines = _spool_lines(DOC_MIRROR_SPOOL_PATH)
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_docs_mirror_files(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, DOC_MIRROR_SPOOL_PATH)
    return flushed, len(remainder), error


def _discover_and_report_docs_mirror(clone_dir: Path, repo_connection_id: str) -> dict:
    """Onboarding's documentation-mirror step (unit D7, ADR 0075) — the
    `_derive_onboarding_baseline_sections` sibling, but **best-effort**: it needs no LLM
    credentials, and a transport failure spools rather than failing the onboard.

    Walks the recognized documentation roots of the just-materialized clone
    (`onboarding.discover_doc_mirror_files`) and reports the *complete* current file set
    through the same fail-open ingest + spool discipline `agent-cli report-docs-mirror`
    uses (the backend reconciles to exactly this list — ADR 0075 Decision 3)."""
    from agent_core.agents.onboarding import discover_doc_mirror_files

    files, stats = discover_doc_mirror_files(clone_dir)
    body = {"repo_connection_id": repo_connection_id, "files": files}

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        _f, _p, flush_error = _flush_doc_mirror_spool(api_url, pat)

    reported = False
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_docs_mirror_files

        try:
            post_docs_mirror_files(body, api_url=api_url, pat=pat)
            reported = True
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    if not reported:
        _append_spool(body, DOC_MIRROR_SPOOL_PATH)

    out = {**stats, "reported": reported, "spooled": not reported}
    if reason:
        out["reason"] = reason
    return out


def cmd_report_docs_mirror(args: argparse.Namespace) -> int:
    """Report the current documentation file set for one repo connection to the hosted
    backend (unit D7, ADR 0075 — sibling of `agent-cli report-baseline`). Fail-open: the
    ONLY non-zero exit is a usage error. A rejected PAT, an unreachable host, a 5xx, a
    timeout — all append the record to ~/.agent-platform/spool/docs-mirror.jsonl and exit
    0. Reads AGENT_PLATFORM_API_URL and AGENT_PLATFORM_PAT; both unset ⇒ spool silently.
    Every invocation flushes the spool oldest-first before posting.

    `--files-json` points at a file holding `[{"path": ..., "text": ...}, ...]` — the
    *complete* current file set for the connection (the backend reconciles to exactly
    this list, ADR 0075 Decision 3)."""
    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_doc_mirror_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled docs-mirror batch(es); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    missing = [
        name
        for name, val in (
            ("--repo-connection-id", args.repo_connection_id),
            ("--files-json", args.files_json),
        )
        if not val
    ]
    if missing:
        print(
            f"report-docs-mirror: the following arguments are required: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 2

    files = json.loads(Path(args.files_json).read_text(encoding="utf-8"))
    body: dict = {"repo_connection_id": args.repo_connection_id, "files": files}

    have_creds = bool(api_url and pat)
    reason = ""
    result = None
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_docs_mirror_files

        try:
            result = post_docs_mirror_files(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    if result is not None:
        print(f"docs-mirror reported: {len(result.get('files', []))} file(s)")
        return 0

    dropped = _append_spool(body, DOC_MIRROR_SPOOL_PATH)
    if pat:
        msg = (
            f"docs-mirror not reported ({reason}); spooled to "
            "~/.agent-platform/spool/docs-mirror.jsonl, will retry on the next "
            "agent-cli report-docs-mirror"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return 0


def _input_document_file_set(input_doc: dict) -> set:
    """Every repo-relative path already named in an assembled input document — the
    authoritative candidate list an `llm` `realized_by` entry must be a member of
    (spec phase-d/11 Review Note: the model selects a subset, it never introduces a
    path). Parses the `Name (path)` codebase-map-summary tokens plus any plain string
    that looks like a path."""
    found: set = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            for m in re.findall(r"\(([^()]+\.[A-Za-z0-9_]+)\)", v):
                found.add(m)
            if "/" in v and " " not in v and v.count(".") >= 1:
                found.add(v)

    walk(input_doc)
    return found


def derive_and_report_baseline_section(
    section: str,
    input_doc: dict,
    *,
    llm_client,
    repo_connection_id: str,
    produced_by: Optional[str] = None,
    structural_paths: Optional[list] = None,
) -> dict:
    """Input-gated draft-and-report of one arc42 baseline section (unit D1, ADR 0048).

    1. compute `input_digest` from `input_doc` + the section's `prompt_version`
    2. if the backend already holds that digest for this section → **skip** (no LLM call,
       no POST) and return `{"arc42_section", "input_digest", "skipped": True}`
    3. otherwise draft the prose with `BaselineDeriver(llm_client)` and report it through
       the same fail-open spool path `agent-cli report-baseline` uses

    A digest-GET transport failure is treated as "proceed to draft" (fail-open). Callers:
    `cmd_onboard_repo` (01/03/12) and `cmd_open_dossier` (11/10).
    """
    from agent_core.baseline_deriver import (
        BaselineDeriver,
        PRODUCED_BY,
        compute_input_digest,
        load_section_prompt,
        structural_artifacts,
    )
    from agent_core.hosted_client import HostedClientError, get_baseline_section_digest

    _sys, _user, prompt_version = load_section_prompt(section)
    digest = compute_input_digest(section, input_doc, prompt_version)

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")

    if api_url and pat:
        try:
            stored = get_baseline_section_digest(
                api_url=api_url, pat=pat,
                repo_connection_id=repo_connection_id, arc42_section=section,
            )
            if stored is not None and stored == digest:
                return {"arc42_section": section, "input_digest": digest, "skipped": True}
        except HostedClientError:
            pass  # fail-open: draft anyway

    derived = BaselineDeriver(llm_client).derive(section, input_doc)
    text = derived.text

    # Correspondence edges (spec phase-d/11, VD1/VD5): the deterministic structural spine
    # from the same input document + the LLM `realized_by` enrichment, filtered to the
    # paths the input document actually offered (the model narrows within candidates, it
    # never introduces a path). Best-effort — an edge failure must not stop the report.
    correspondence: list = []
    try:
        structural = sorted({p for p in (structural_paths or []) if p})
        candidates = set(structural) | _input_document_file_set(input_doc)
        correspondence = [{"artifact_path": p, "source": "structural"} for p in structural]
        emitted = set(structural)
        for p in derived.realized_by:
            if p in candidates and p not in emitted:
                emitted.add(p)
                correspondence.append({"artifact_path": p, "source": "llm"})
    except Exception as exc:  # noqa: BLE001 - edges are best-effort (phase-c/02 contract)
        logger.warning("correspondence edge assembly skipped for section %s: %s", section, exc)
        correspondence = []

    body = {
        "repo_connection_id": repo_connection_id,
        "arc42_section": section,
        "text": text,
        "produced_by": produced_by or PRODUCED_BY.get(section),
        "input_digest": digest,
        "correspondence": correspondence,
    }

    flushed_error = ""
    if api_url and pat:
        _f, _p, flushed_error = _flush_baseline_spool(api_url, pat)
    result = _post_or_spool_baseline(body, api_url=api_url, pat=pat, flush_error=flushed_error)
    if result is None:
        return {"arc42_section": section, "input_digest": digest, "spooled": True}
    return {**result, "input_digest": digest, "skipped": False}


def _read_first_file(root: Path, rel_paths: list) -> str:
    for rel in rel_paths:
        p = root / rel
        if p.is_file():
            try:
                return p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    return ""


def _derive_onboarding_baseline_sections(
    clone_dir: Path, codebase_map: dict, repo_connection_id: str
) -> dict:
    """Onboarding's baseline-derivation step (unit D1, `tasks/01` step 6a / ADR 0048 §4).

    Draws arc42 sections 01/03/12 through the input-gated `BaselineDeriver`. **Raises**
    when no LLM credentials are configured — onboarding is expected to run a real model,
    and a "successful" onboard with a silently empty baseline is the worse state
    (Verified Decision D11), matching `cmd_open_dossier`'s section-11 hard-fail.
    """
    from agent_core.baseline_deriver import assemble_input_document, structural_artifacts

    config = load_config(clone_dir, agent="baseline_deriver")
    if not config_has_credentials(config):
        raise RuntimeError(
            "LLM API key not found in environment or config files — onboarding requires a "
            "model to derive the baseline (ADR 0048 §4)"
        )
    llm_client = build_llm_client(config)

    product_rules_text = _read_first_file(
        clone_dir, ["constitution/product/product-rules.md"]
    )
    readme_text = _read_first_file(
        clone_dir, ["README.md", "README.rst", "README.txt", "README", "readme.md"]
    )

    # Product Understanding is deterministic (no LLM call); with no modified files it
    # drafts a whole-repo structured context. Best-effort — a failure here must not block
    # derivation, which leans mainly on product-rules / README / the codebase map.
    product_understanding = None
    try:
        pu_context = ContextBus(
            git_diff="", modified_files=[], metadata={"repo_root": str(clone_dir)}
        )
        ProductUnderstandingAgent().execute(pu_context)
        if pu_context.product_understanding is not None:
            product_understanding = pu_context.product_understanding.model_dump()
    except Exception as exc:  # noqa: BLE001 - best-effort structured input only
        logger.warning("Product Understanding skipped during baseline derivation: %s", exc)

    sections: dict = {}
    for section in ("01", "03", "12"):
        section_kwargs = dict(
            product_understanding=product_understanding,
            product_rules_text=product_rules_text,
            readme_text=readme_text,
            codebase_map=codebase_map,
        )
        doc = assemble_input_document(section, **section_kwargs)
        outcome = derive_and_report_baseline_section(
            section,
            doc,
            llm_client=llm_client,
            repo_connection_id=repo_connection_id,
            structural_paths=structural_artifacts(section, **section_kwargs),
        )
        if outcome.get("skipped"):
            sections[section] = "skipped"
        elif outcome.get("spooled"):
            sections[section] = "spooled"
        else:
            sections[section] = f"v{outcome.get('version')}"
    return {"sections": sections}


def cmd_propose_guardrail(args: argparse.Namespace) -> int:
    """Deterministic guardrail-approval step (no LLM call) — persists a candidate
    constitution rule authored elsewhere (natively, by a Claude Code incident-learning
    skill session reasoning about an RCA) as a `policy_guardrail` approval. Mirrors
    apply-patch: this agent never derives the rule itself, incident_learning.py stays
    deterministic (phase-3/01), and the RCA narrative that produced this rule is not a
    separate report artifact (phase-3/05 Task 01 Step 3 correction, 2026-08-24)."""
    repo_root = Path(args.repo_path).resolve()
    candidate = PolicyGuardrailCandidate(
        category=args.category,
        rule_text=args.rule_text,
        source_incident=args.source_incident,
        implicated_files=args.implicated_files or [],
        rationale=args.rationale or "",
        repo_root=str(repo_root),
        rules_path=args.rules_path,
    )

    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="propose-guardrail",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    conn = monitoring_db.get_connection()
    try:
        approval_id = monitoring_db.create_guardrail_approval(
            conn, run_record.run_id, candidate.model_dump_json()
        )
        from agent_monitoring.notifications import notify_approval_created

        notify_approval_created(
            "policy_guardrail",
            run_record.run_id,
            conn=conn,
            org_id=run_record.tenant_id,
            approval_id=approval_id,
        )
    finally:
        conn.close()

    finish_run_record(
        run_record.run_id,
        status="pending_approval",
        context=ContextBus(metadata={"repo_root": str(repo_root), "guardrail_candidate": candidate.model_dump()}),
    )
    print(json.dumps({"approval_id": approval_id, "run_id": run_record.run_id}, indent=2))
    return 0


def cmd_sync_docs(args: argparse.Namespace) -> int:
    """Sync Confluence/Notion pages into local markdown under constitution/docs/ — a
    one-time/on-demand pull, not a live query on every agent run. Matches the wedge's
    local-first architecture: ProductUnderstandingAgent already only reads local files
    (codebase-map.json, product-rules.md), and now also lists constitution/docs/*.md."""
    repo_root = Path(args.repo_path).resolve()
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = repo_root / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    written: List[Path] = []

    if args.source == "confluence":
        from agent_core.integrations.confluence import confluence_client_from_env, page_to_markdown_doc

        client = confluence_client_from_env()
        if not client:
            print(
                "Error: set CONFLUENCE_BASE_URL, CONFLUENCE_EMAIL, and CONFLUENCE_API_TOKEN.",
                file=sys.stderr,
            )
            return 1
        if args.page_id:
            pages = [client.get_page(pid) for pid in args.page_id]
        elif args.space_key:
            pages = [client.get_page(p["id"]) for p in client.list_space_pages(args.space_key, limit=args.limit)]
        else:
            print("Error: --page-id or --space-key is required for --source confluence", file=sys.stderr)
            return 1
        for page in pages:
            doc = page_to_markdown_doc(page, client.base_url)
            path = output_dir / f"confluence-{page.get('id')}.md"
            path.write_text(doc, encoding="utf-8")
            written.append(path)

    elif args.source == "notion":
        from agent_core.integrations.notion import blocks_to_markdown, notion_client_from_env, page_to_markdown_doc

        client = notion_client_from_env()
        if not client:
            print("Error: set NOTION_API_KEY.", file=sys.stderr)
            return 1
        if not args.page_id:
            print("Error: --page-id is required for --source notion", file=sys.stderr)
            return 1
        for page_id in args.page_id:
            page = client.get_page(page_id)
            body_md = blocks_to_markdown(client.get_block_children(page_id))
            doc = page_to_markdown_doc(page, body_md)
            path = output_dir / f"notion-{page_id}.md"
            path.write_text(doc, encoding="utf-8")
            written.append(path)

    else:
        print(f"Error: unknown --source {args.source!r} (expected confluence or notion)", file=sys.stderr)
        return 1

    for path in written:
        print(f"Wrote {path}")
    print(f"\nSynced {len(written)} doc(s) to {output_dir}")
    return 0


def cmd_index_docs(args: argparse.Namespace) -> int:
    """Build the Docs<->Code Bridge Index (Phase C): parse Markdown headings under
    constitution/, incidents/, docs/ into sections, resolve which codebase-map.json
    files each section discusses, and write the result to a small local SQLite bridge
    table. ProductUnderstandingAgent then uses it to filter synced_docs by relevance to
    the current diff instead of listing every synced doc unconditionally. No LLM call;
    re-run any time docs or codebase-map.json change (idempotent — replaces prior
    entries per doc, not additive)."""
    from agent_core.context import docs_bridge

    repo_root = Path(args.repo_path).resolve()
    db_path = Path(args.db_path) if args.db_path else None
    if db_path and not db_path.is_absolute():
        db_path = repo_root / db_path

    stats = docs_bridge.build_index(repo_root, db_path=db_path)
    resolved_path = docs_bridge.resolve_db_path(repo_root, db_path)
    print(
        f"Indexed {stats['docs_indexed']} doc(s), {stats['sections_indexed']} section(s), "
        f"{stats['mentions_indexed']} file mention(s) -> {resolved_path}"
    )
    return 0


def cmd_materialize_session_digests(args: argparse.Namespace) -> int:
    """Project closed sessions' digests (Phase D spec 09) onto
    `<repo>/session-digests/*.md` and re-index the bridge with that root included, so
    Product Understanding can retrieve them (D2/D5, Verified Decisions). Does not change
    `docs_bridge.DEFAULT_DOC_ROOTS` — the extra root is passed explicitly here only,
    per the task's own invariant that other `build_index()` callers stay unaffected."""
    from agent_core.context import docs_bridge

    repo_root = Path(args.repo_path).resolve()
    db_path = Path(args.db_path) if args.db_path else None
    if db_path and not db_path.is_absolute():
        db_path = repo_root / db_path

    conn = monitoring_db.get_connection()
    try:
        sessions = monitoring_db.list_org_sessions_with_digests(conn, args.org_id)
    finally:
        conn.close()

    written = docs_bridge.materialize_session_digests(repo_root, sessions)
    stats = docs_bridge.build_index(
        repo_root, doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + ("session-digests",), db_path=db_path
    )
    print(
        f"Materialized {written} session digest(s) -> {repo_root / 'session-digests'}; "
        f"indexed {stats['docs_indexed']} doc(s), {stats['sections_indexed']} section(s)"
    )
    return 0


def cmd_write_session_digest(args: argparse.Namespace) -> int:
    """Stage 2 of the two-stage session digest (Phase D spec 09 task 03, D9 / ADR 0049).
    Async job enqueued by the dossier-close path. Assembles a deterministic input
    document from the session's linked runs + bound dossier, computes its input digest,
    and **no-ops on a stored-digest match** — an unchanged re-run makes zero LLM calls.
    Otherwise it re-drafts the four narrative sections with an `LLMClient`, keeps the
    deterministic frontmatter, re-materialises, and stores the new input digest.

    Fail-open (unlike `cmd_onboard_repo`'s hard-fail): no LLM credentials, an LLM error,
    or an ingest failure all log and exit 0 — the Stage-1 deterministic digest stands. A
    dossier close must never be held hostage to this job."""
    from agent_core.agents import session_digest as sd
    from agent_core.context import docs_bridge

    org_id = args.org_id
    session_id = args.session_id
    repo_path = args.repo_path or os.environ.get("AGENT_REPO_ROOT")

    conn = monitoring_db.get_connection()
    try:
        session = monitoring_db.get_session(conn, org_id, session_id)
        if not session:
            print(f"session {session_id} not found for org {org_id}", file=sys.stderr)
            return 0
        runs = monitoring_db.list_session_runs(conn, session_id)
        context_jsons = [monitoring_db.get_context_snapshot(conn, r["run_id"]) for r in runs]
        dossier = (
            monitoring_db.get_dossier(conn, org_id, session["dossier_id"])
            if session.get("dossier_id") else None
        )
        closing_resolved_by = None
        if dossier and dossier.get("primary_run_id"):
            fs = [
                a for a in monitoring_db.list_approvals(conn, org_id)
                if a["run_id"] == dossier["primary_run_id"]
                and a["type"] == "feature_scope" and a["status"] == "approved"
            ]
            if fs:
                closing_resolved_by = fs[-1].get("resolved_by")

        input_document = sd.assemble_session_input_document(
            session, runs, context_jsons, dossier=dossier,
            closing_gate_resolved_by=closing_resolved_by,
        )
        _system, _user, prompt_version = sd.load_session_digest_prompt()
        computed = sd.compute_session_input_digest(input_document, prompt_version)

        if session.get("input_digest") == computed:
            print("write-session-digest: input unchanged; skipping (no LLM call)")
            return 0

        config = load_config(Path(repo_path) if repo_path else Path("."), agent="session_digest")
        if not config_has_credentials(config):
            print("write-session-digest: no LLM configured; keeping the deterministic digest")
            return 0

        try:
            draft = sd.SessionDigestDeriver(build_llm_client(config)).derive(input_document)
            new_markdown = sd.splice_llm_body(session["digest_markdown"], draft)
            monitoring_db.save_session_digest(
                conn, session_id, new_markdown,
                digest_path=session.get("digest_path"),
                expires_at=session.get("expires_at"),
            )
            monitoring_db.set_session_input_digest(conn, session_id, computed)
            sessions = monitoring_db.list_org_sessions_with_digests(conn, org_id)
        except Exception as exc:  # fail-open
            print(f"write-session-digest: draft/ingest failed ({exc}); Stage-1 digest stands", file=sys.stderr)
            return 0
    finally:
        conn.close()

    if repo_path:
        try:
            docs_bridge.materialize_session_digests(Path(repo_path).resolve(), sessions)
            docs_bridge.build_index(
                Path(repo_path).resolve(),
                doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + (docs_bridge.SESSION_DIGESTS_ROOT,),
            )
        except Exception as exc:  # fail-open
            print(f"write-session-digest: re-index failed ({exc}); digest saved, index stale", file=sys.stderr)
    print(f"write-session-digest: re-drafted digest for session {session_id}")
    return 0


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

    repo_path = Path(args.repo_path).resolve() if args.repo_path else None
    if repo_path is not None:
        onboarded = (repo_path / "codebase-map.json").is_file()
        checks.append((
            f"target repo onboarded ({repo_path})",
            onboarded,
            "codebase-map.json present" if onboarded else "no codebase-map.json — run `agent-cli onboard-repo --repo-url <url>` for this repo first",
        ))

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


_WEBHOOK_MANIFEST_NAME = "webhook-bundle.json"


def _locate_webhook_manifest(explicit: Optional[str]) -> Optional[Path]:
    """Deterministic manifest lookup: an explicit `--manifest`, else
    `cloud_deployment/webhook-bundle.json` relative to the repo root (source checkout)
    or the current directory. No network, no import side effects."""
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    candidates = [
        Path(__file__).resolve().parents[1] / "cloud_deployment" / _WEBHOOK_MANIFEST_NAME,
        Path.cwd() / "cloud_deployment" / _WEBHOOK_MANIFEST_NAME,
        Path.cwd() / _WEBHOOK_MANIFEST_NAME,
    ]
    return next((c for c in candidates if c.is_file()), None)


def _webhook_ref_line(manifest: dict, cloud_cfg: dict, ref_override: Optional[str]) -> str:
    """The `agent-platform @ git+…@<tag>` requirement line for one cloud's
    `requirements.txt` — `--ref` replaces the trailing `@<tag>`; `package_extra` adds the
    `[extra]` (`agent-platform[azure] @ …`)."""
    line = str(manifest.get("agent_platform_ref", "")).strip()
    if ref_override:
        line = re.sub(r"@[^@/]+$", "@" + ref_override, line)
    extra = cloud_cfg.get("package_extra")
    if extra and "[" not in line.split("@", 1)[0]:
        name, sep, rest = line.partition(" @ ")
        line = f"{name}[{extra}]{sep}{rest}" if sep else line
    return line


def _webhook_env_example(manifest: dict) -> str:
    groups: List[str] = []
    for entry in manifest.get("env", []):
        g = entry.get("group", "other")
        if g not in groups:
            groups.append(g)
    lines = [
        "# .env.example — webhook catcher (unit R1 / spec phase-b/19)",
        "# Names only. NEVER put an Azure / GCP / AWS credential, the GitHub App private",
        "# key, ADO_PAT, a DB credential or an LLM key here — those are the worker's (ADR 0060).",
        "",
    ]
    for g in groups:
        lines.append(f"# --- {g} ---")
        for entry in manifest.get("env", []):
            if entry.get("group", "other") == g:
                if not entry.get("required"):
                    lines.append(f"# {entry['name']} (optional)")
                lines.append(f"{entry['name']}=")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _webhook_deploy_md(cloud: str, cloud_cfg: dict, routes: list) -> str:
    route_list = "\n".join(f"- `POST {r['path']}` ({r['auth']})" for r in routes)
    common = (
        f"# Deploy — {cloud} webhook catcher\n\n"
        "Generated by `agent-cli package-webhook` (unit R1 / spec phase-b/19; ADR 0058 "
        "one-function-per-cloud + ADR 0060 catcher-only, queue and worker stay hosted).\n\n"
        "Routes on this one function:\n\n"
        f"{route_list}\n\n"
        "Set the values from `.env.example` as the function's application settings. The "
        "catcher holds **no** cloud credential — it enqueues one `POST /api/jobs` to "
        "`AGENT_PLATFORM_API_URL` with `AGENT_PLATFORM_PAT`.\n\n"
    )
    if cloud == "azure":
        return common + (
            "```bash\n"
            "func azure functionapp publish <APP_NAME> --python\n"
            "```\n\n"
            "`function_app.py` re-exports the v2 `FunctionApp` (`app`) that carries both "
            "routes; `requirements.txt` pins `azure-functions` + the `agent-platform[azure]` git ref.\n"
        )
    if cloud == "gcp":
        return common + (
            "```bash\n"
            "gcloud functions deploy webhook-catcher \\\n"
            "  --gen2 --runtime=python312 --region=us-central1 --trigger-http \\\n"
            "  --entry-point=main --source=.\n"
            "```\n\n"
            "One function; `main` dispatches `POST /ado-webhook` to the ADO handler and "
            "everything else to the GitHub handler (front it with a path map that carries "
            "both paths, or deploy the same source twice).\n"
        )
    return common + (
        "```bash\n"
        "./build.sh   # pip-installs the pinned ref into bundle/ and writes function.zip\n"
        "aws lambda create-function --function-name webhook-catcher \\\n"
        "  --runtime python3.12 --handler agent_serverless.adapters.aws_lambda.handler \\\n"
        "  --role <execution-role-arn> --zip-file fileb://function.zip\n"
        "aws lambda create-function-url-config --function-name webhook-catcher --auth-type NONE\n"
        "```\n\n"
        "`handler` dispatches on `rawPath` — `/ado-webhook` to the ADO handler, else GitHub.\n"
    )


def cmd_package_webhook(args: argparse.Namespace) -> int:
    """Emit a per-cloud deploy bundle for the inbound webhook catcher (unit R1 / spec
    phase-b/19 `tasks/02`, VD3). Deterministic: reads `cloud_deployment/webhook-bundle.json`,
    writes provider-native config into `--out`, exits 0. No LLM, no network, no agent logic."""
    manifest_path = _locate_webhook_manifest(args.manifest)
    if manifest_path is None:
        where = args.manifest or "cloud_deployment/webhook-bundle.json"
        print(f"package-webhook: manifest not found ({where})", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        print(f"package-webhook: {manifest_path}: {exc}", file=sys.stderr)
        return 2

    clouds = manifest.get("clouds")
    if not isinstance(clouds, dict) or args.cloud not in clouds:
        print(
            f"package-webhook: manifest has no clouds.{args.cloud} entry "
            f"(has: {', '.join(sorted(clouds)) if isinstance(clouds, dict) else 'none'})",
            file=sys.stderr,
        )
        return 2
    cloud_cfg = clouds[args.cloud]
    routes = manifest.get("routes", [])
    if not routes:
        print(f"package-webhook: {manifest_path}: no routes[] in manifest", file=sys.stderr)
        return 2

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    ref_line = _webhook_ref_line(manifest, cloud_cfg, args.ref)
    provider_sdk = cloud_cfg.get("provider_sdk")
    runtime = manifest.get("python_runtime", "3.12")

    reqs = ([provider_sdk] if provider_sdk else []) + [ref_line]
    (out / "requirements.txt").write_text("\n".join(reqs) + "\n", encoding="utf-8")
    (out / ".env.example").write_text(_webhook_env_example(manifest), encoding="utf-8")
    (out / "DEPLOY.md").write_text(_webhook_deploy_md(args.cloud, cloud_cfg, routes), encoding="utf-8")

    written = ["requirements.txt", ".env.example", "DEPLOY.md"]

    if args.cloud == "azure":
        (out / "host.json").write_text(
            json.dumps(
                {
                    "version": "2.0",
                    "extensionBundle": {
                        "id": "Microsoft.Azure.Functions.ExtensionBundle",
                        "version": "[4.*, 5.0.0)",
                    },
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        module = cloud_cfg["entrypoint"].split(":", 1)[0]
        (out / "function_app.py").write_text(
            f'"""Azure Functions v2 entry — re-exports the FunctionApp carrying every route\n'
            f'in the manifest ({", ".join(r["path"] for r in routes)}). Generated; do not edit."""\n'
            f"from {module} import app  # noqa: F401\n",
            encoding="utf-8",
        )
        (out / ".funcignore").write_text(".git*\n.venv\ntests\n.env\n*.md\n", encoding="utf-8")
        written += ["host.json", "function_app.py", ".funcignore"]

    elif args.cloud == "gcp":
        module = cloud_cfg["entrypoint"].split(":", 1)[0]
        callable_name = cloud_cfg["entrypoint"].split(":", 1)[1]
        (out / "main.py").write_text(
            f'"""GCP Cloud Functions entry — re-exports the manifest entrypoint. One function,\n'
            f'route dispatch inside `{callable_name}` ({", ".join(r["path"] for r in routes)}).\n'
            f'Generated; do not edit."""\n'
            f"from {module} import {callable_name}  # noqa: F401\n",
            encoding="utf-8",
        )
        written += ["main.py"]

    else:  # aws
        (out / "bundle").mkdir(exist_ok=True)
        (out / "bundle" / ".gitkeep").write_text("", encoding="utf-8")
        (out / "build.sh").write_text(
            "#!/usr/bin/env bash\n"
            "# Generated by agent-cli package-webhook. Builds function.zip for AWS Lambda.\n"
            "set -euo pipefail\n"
            'here="$(cd "$(dirname "$0")" && pwd)"\n'
            'rm -rf "$here/bundle" "$here/function.zip"\n'
            'mkdir -p "$here/bundle"\n'
            'pip install -r "$here/requirements.txt" -t "$here/bundle"\n'
            '(cd "$here/bundle" && zip -qr ../function.zip .)\n'
            'echo "wrote $here/function.zip"\n',
            encoding="utf-8",
        )
        (out / "build.sh").chmod(0o755)
        written += ["bundle/", "build.sh"]

    print(f"package-webhook: wrote {args.cloud} bundle to {out} (python {runtime})")
    for name in written:
        print(f"  {name}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Central Agent Platform CLI",
        epilog=(
            "Phase 0 entry points:\n"
            "  review  — offline PR review from a PR link\n"
            "  onboard-repo — onboard a connected org's repo from a GitHub URL\n"
            "  impact  — change impact on a local checkout (CI mode)\n"
            "  correct — propose a safeguard PR when a diff hits a past incident"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser("review", help="Offline PR review from a GitHub PR link")
    review_parser.add_argument("--pr-url", required=True, help="GitHub PR URL, e.g. https://github.com/org/repo/pull/42")
    review_parser.add_argument("--repo-path", help="Local clone path (for codebase-map.json and product-rules.md)")
    review_parser.add_argument("--output", default="pr-review-report.md", help="Output report file path")
    review_parser.add_argument("--dry-run", action="store_true", help="Fetch PR and build context only; no LLM call")
    review_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    review_parser.set_defaults(func=cmd_review)

    onboard_repo_parser = subparsers.add_parser(
        "onboard-repo",
        aliases=["onboard"],
        help="Onboard a repo: clone-or-local-checkout, isolated-storage index, no durable copy (phase-d/06, unit X3)",
    )
    onboard_repo_parser.add_argument("--repo-url", help="Repository URL, e.g. https://github.com/org/repo (one of --repo-url / --repo-path)")
    onboard_repo_parser.add_argument(
        "--repo-path", help="Path to an existing local checkout — skips the clone step entirely (unit X3 / ADR 0070 §4)"
    )
    onboard_repo_parser.add_argument(
        "--flush-only", action="store_true",
        help="Flush the ~/.agent-platform/spool/onboarding-state.jsonl spool and exit (needs AGENT_PLATFORM_API_URL + PAT)",
    )
    onboard_repo_parser.add_argument("--scan-root", default="src", help="Scan root inside the repository")
    onboard_repo_parser.add_argument(
        "--org-id", help="Org owning the repo connection (job-queue invocation only — persists per-step checklist state)"
    )
    onboard_repo_parser.add_argument(
        "--connection-id", help="repo_connections.id to persist checklist state onto (job-queue invocation only)"
    )
    onboard_repo_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    onboard_repo_parser.set_defaults(func=cmd_onboard_repo)

    # Internal — not a documented agent-cli surface (help=SUPPRESS). Invoked only by
    # `_run_materialize_sandboxed` as the command run inside `agent_core/sandbox.py` for a
    # `hosted` onboard (unit X3 / ADR 0070 §5, tasks/03 Step 8).
    onboard_materialize_worker_parser = subparsers.add_parser(
        "_onboard-materialize", help=argparse.SUPPRESS
    )
    onboard_materialize_worker_parser.add_argument("--repo-url", required=True)
    onboard_materialize_worker_parser.add_argument("--scan-root", default="src")
    onboard_materialize_worker_parser.add_argument("--clone-dir", required=True)
    onboard_materialize_worker_parser.add_argument("--home-override", required=True)
    onboard_materialize_worker_parser.add_argument("--progress-file", required=True)
    onboard_materialize_worker_parser.add_argument("--result-file", required=True)
    onboard_materialize_worker_parser.add_argument("--product-rules-file")
    onboard_materialize_worker_parser.add_argument(
        "--credential-username", help="Never a secret — the literal git username (e.g. x-access-token)"
    )
    onboard_materialize_worker_parser.add_argument(
        "--credential-env-var", help="Name of the env var holding the credential secret — never the secret itself"
    )
    onboard_materialize_worker_parser.set_defaults(func=cmd_onboard_materialize_worker)

    open_dossier_parser = subparsers.add_parser(
        "open-dossier",
        help="Open a Feature Dossier: sequence Product Understanding / Change Impact / Incident Learning against an ephemeral clone (phase-d/06 task 02)",
    )
    open_dossier_parser.add_argument("--repo-url", required=True, help="Repository URL, e.g. https://github.com/org/repo")
    open_dossier_parser.add_argument("--scan-root", default="src", help="Scan root inside the repository")
    open_dossier_parser.add_argument("--org-id", required=True, help="Org owning the dossier")
    open_dossier_parser.add_argument("--dossier-id", required=True, help="dossiers.id to persist section state onto")
    open_dossier_parser.add_argument("--pr-url", help="GitHub PR URL to evidence sections 11/10 against (optional)")
    open_dossier_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    open_dossier_parser.set_defaults(func=cmd_open_dossier)

    impact_parser = subparsers.add_parser("impact", help="Change impact analysis on a local checkout (CI mode)")
    impact_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    impact_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    impact_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    impact_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    impact_parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no LLM call)")
    impact_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    impact_parser.add_argument("--output", default="impact-report.md", help="Output report file path")
    impact_parser.add_argument(
        "--detection-mode",
        choices=["coverage", "precision"],
        help="Prefer Coverage (flag borderline cases) or Prefer Precision (only flag clear-evidence "
        "breaking changes). Omit for the default balanced behavior.",
    )
    impact_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    impact_parser.set_defaults(func=cmd_impact)

    impact_pr_parser = subparsers.add_parser(
        "impact-pr",
        help="Model B hosted-webhook Change Impact Analysis for one PR (job-queue subprocess, ADR 0026)",
    )
    impact_pr_parser.add_argument("--repo-full-name", required=True, help="owner/repo")
    impact_pr_parser.add_argument("--pr", type=int, required=True, metavar="NUMBER", help="PR number")
    impact_pr_parser.add_argument("--action", default="opened", help="GitHub PR action that triggered this run")
    impact_pr_parser.add_argument("--tenant-id", required=True, help="Model B tenant registry tenant_id")
    impact_pr_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    impact_pr_parser.set_defaults(func=cmd_impact_pr)

    impact_pr_publish_parser = subparsers.add_parser(
        "impact-pr-publish",
        help="Post the sticky PR comment after a human resolves a pr_review gate (worker-facing, unit R11 / ADR 0064)",
    )
    impact_pr_publish_parser.add_argument("--approval-id", required=True, help="The pr_review approvals row id")
    impact_pr_publish_parser.add_argument(
        "--decision", required=True, choices=["approve", "reject"], help="The human decision to reflect on the PR"
    )
    impact_pr_publish_parser.add_argument("--tenant-id", required=True, help="Model B tenant registry tenant_id")
    impact_pr_publish_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    impact_pr_publish_parser.set_defaults(func=cmd_impact_pr_publish)

    audit_parser = subparsers.add_parser(
        "audit", help="Compliance & Architecture Audit: deterministic keystone pass + LLM narration (Phase 4 spec 01)"
    )
    audit_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    audit_parser.add_argument("--kind", default="compliance", help="Audit kind, e.g. 'compliance' (default)")
    audit_parser.add_argument("--dry-run", action="store_true", help="Run the deterministic pass only (no LLM call, no persistence)")
    audit_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    audit_parser.set_defaults(func=cmd_audit)

    infra_audit_parser = subparsers.add_parser(
        "infra-audit",
        help="Infra & Messaging Digest, template-only slice: parse Bicep templates into declared resources (Phase 4 spec 02)",
    )
    infra_audit_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    infra_audit_parser.add_argument("--dry-run", action="store_true", help="Print findings only, no persistence")
    infra_audit_parser.add_argument(
        "--live",
        action="store_true",
        help="Also query live Azure resources and report presence/absence drift (Task 02; needs "
        "--subscription-id/--resource-group and Azure credentials — crosses the credential boundary)",
    )
    infra_audit_parser.add_argument("--subscription-id", help="Azure subscription id (required with --live)")
    infra_audit_parser.add_argument("--resource-group", help="Azure resource group (required with --live)")
    infra_audit_parser.add_argument(
        "--cloud",
        choices=["azure", "gcp", "aws"],
        help="Read a live resource inventory for this cloud and narrate it via the Infrastructure "
        "agent (spec phase-b/21 unit R6). Read-only. Combine with --question to ask about it.",
    )
    infra_audit_parser.add_argument(
        "--question",
        help="A question about the live infrastructure for the Infrastructure agent to answer, "
        "grounded only in the structured read (implies the --cloud inventory flow)",
    )
    infra_audit_parser.add_argument("--region", help="Cloud region for --cloud aws|gcp (optional)")
    infra_audit_parser.add_argument(
        "--key-vault-uri", help="Azure Key Vault URI to resolve azure-client-secret from (optional with --live)"
    )
    infra_audit_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    infra_audit_parser.add_argument(
        "--report-baseline",
        action="store_true",
        help="Also post the --cloud narrative as arc42 section 07 via report-baseline, gated by a "
        "deterministic input digest over the inventory/drift findings so re-running on an "
        "unchanged cloud doesn't bump the section's version (unit D4). Opt-in; requires --cloud "
        "and --repo-connection-id.",
    )
    infra_audit_parser.add_argument(
        "--repo-connection-id", help="Hosted repo connection id to attach audit reports / --report-baseline's §07 post to (optional)"
    )
    infra_audit_parser.set_defaults(func=cmd_infra_audit)

    infra_propose_parser = subparsers.add_parser(
        "infra-propose",
        help="Track C: propose a cloud config change as a reviewable ChangeProposal + SRE/Ops "
        "gate (spec phase-b/22 unit R7). Propose-only — the platform never runs a command.",
    )
    infra_propose_parser.add_argument(
        "--cloud", choices=["azure", "gcp", "aws"], required=True, help="Target cloud"
    )
    infra_propose_parser.add_argument(
        "--change", required=True, help="The config change intent, in plain text"
    )
    infra_propose_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    infra_propose_parser.add_argument(
        "--open-pr", action="store_true", help="If the target resource is IaC-declared, open a DRAFT PR with the template edit"
    )
    infra_propose_parser.add_argument(
        "--dry-run", action="store_true", help="Print the proposal only — no hosted call, no PR"
    )
    infra_propose_parser.add_argument("--subscription-id", help="Azure subscription id (optional pre-read binding)")
    infra_propose_parser.add_argument("--resource-group", help="Azure resource group (optional pre-read binding)")
    infra_propose_parser.add_argument("--region", help="Cloud region for aws|gcp (optional)")
    infra_propose_parser.add_argument("--key-vault-uri", help="Azure Key Vault URI (optional)")
    infra_propose_parser.set_defaults(func=cmd_infra_propose)

    infra_verify_parser = subparsers.add_parser(
        "infra-verify",
        help="Track C: run a proposal's read-only expected_check entries and post the result "
        "onto its gate (spec phase-b/22 tasks/02). Run AFTER a human applies the commands.",
    )
    infra_verify_parser.add_argument("--proposal", required=True, help="The proposal / approval id")
    infra_verify_parser.set_defaults(func=cmd_infra_verify)

    pipeline_audit_parser = subparsers.add_parser(
        "pipeline-audit",
        help="Track C: read an org's CI pipelines + recent runs and narrate them via the "
        "DevOps agent (spec phase-b/23 unit R8). Read-only — triggers nothing.",
    )
    pipeline_audit_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system to read"
    )
    pipeline_audit_parser.add_argument(
        "--question", help="A question about the pipelines for the DevOps agent to answer, "
        "grounded only in the structured read"
    )
    pipeline_audit_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_audit_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_audit_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_audit_parser.add_argument("--dry-run", action="store_true", help="Print only — no Activity report")
    pipeline_audit_parser.add_argument("--initiated-by", help="Actor who started this run (set by the job orchestrator)")
    pipeline_audit_parser.add_argument(
        "--repo-connection-id", help="Hosted repo connection id to attach this audit report to (optional)"
    )
    pipeline_audit_parser.set_defaults(func=cmd_pipeline_audit)

    pipeline_rerun_parser = subparsers.add_parser(
        "pipeline-rerun-proposal",
        help="Track C: propose (never trigger) a re-run of a failed pipeline run as a "
        "reviewable ChangeProposal + SRE/Ops gate (spec phase-b/23 unit R8).",
    )
    pipeline_rerun_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system"
    )
    pipeline_rerun_parser.add_argument("--run", required=True, help="The run id to propose a re-run for")
    pipeline_rerun_parser.add_argument("--pipeline", help="The run's pipeline/workflow id (speeds the read)")
    pipeline_rerun_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_rerun_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_rerun_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_rerun_parser.add_argument("--dry-run", action="store_true", help="Print the proposal only — no hosted call")
    pipeline_rerun_parser.set_defaults(func=cmd_pipeline_rerun_proposal)

    pipeline_author_parser = subparsers.add_parser(
        "pipeline-author",
        help="Track C: author a CI pipeline file for a repo that has none, grounded in the "
        "repo's real build, as a draft PR + SRE/Ops gate (spec phase-b/24 unit R9). "
        "Authoring only — never triggers a run.",
    )
    pipeline_author_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system to author for"
    )
    pipeline_author_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_author_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_author_parser.add_argument("--section-07", help="Path to a §07 Deployment View section to use as deploy-intent context")
    pipeline_author_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_author_parser.add_argument("--open-pr", action="store_true", help="Open a DRAFT PR with the authored pipeline file")
    pipeline_author_parser.add_argument("--dry-run", action="store_true", help="Print the proposal only — no hosted call, no PR")
    pipeline_author_parser.set_defaults(func=cmd_pipeline_author)

    sre_digest_parser = subparsers.add_parser(
        "sre-digest",
        help="Track C: assemble a read-only reliability-posture digest (cloud drift + "
        "pipeline health + architecture audit + incidents) via the SRE agent (spec "
        "phase-b/25 unit R10). Problem-finder — no gate, no proposal, no command.",
    )
    sre_digest_parser.add_argument("--cloud", choices=["azure", "gcp", "aws"], help="Cloud to read (optional)")
    sre_digest_parser.add_argument("--system", choices=["github", "azure", "aws"], help="CI system to read (optional)")
    sre_digest_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    sre_digest_parser.add_argument("--subscription-id", help="Azure subscription id (with --cloud azure)")
    sre_digest_parser.add_argument("--resource-group", help="Azure resource group (with --cloud azure)")
    sre_digest_parser.add_argument("--key-vault-uri", help="Azure Key Vault URI (optional)")
    sre_digest_parser.add_argument("--region", help="Cloud region for aws/gcp (optional)")
    sre_digest_parser.add_argument("--dry-run", action="store_true", help="Print only — no Activity report")
    sre_digest_parser.add_argument("--initiated-by", help="Actor who started this run (set by the job orchestrator)")
    sre_digest_parser.add_argument(
        "--repo-connection-id",
        help="Hosted repo connection id to attach this reliability digest to — read by unit D4's "
        "§11 release-sign-off attach lookup (optional)",
    )
    sre_digest_parser.set_defaults(func=cmd_sre_digest)

    correct_parser = subparsers.add_parser(
        "correct", help="Propose a safeguard PR when a diff is flagged against a past incident"
    )
    correct_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    correct_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    correct_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    correct_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    correct_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    correct_parser.add_argument(
        "--test-command",
        nargs="+",
        help="Sandbox test command to run on the proposed patch before opening a PR "
        "(required to open a PR; without it the patch is generated but not applied)",
    )
    correct_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and print the proposed patch only; no branch/apply/tests/PR",
    )
    correct_parser.add_argument(
        "--require-patch-approval",
        action="store_true",
        help="Pause for human approval before applying/testing the patch, not just before PR "
        "merge. Creates a pending 'code_correction_patch' item in the approval inbox "
        "(`agent-cli serve` / /approvals); apply/test/push/PR only runs after it's approved.",
    )
    correct_parser.add_argument(
        "--detection-mode",
        choices=["coverage", "precision"],
        help="Prefer Coverage (flag borderline cases) or Prefer Precision (only flag clear-evidence "
        "breaking changes). Omit for the default balanced behavior.",
    )
    correct_parser.add_argument(
        "--require-patch-approval-if-blast-radius-exceeds",
        type=int,
        metavar="N",
        help="Force --require-patch-approval on for this run if the deterministic blast-radius "
        "score (related-file count) exceeds N, even if --require-patch-approval wasn't passed.",
    )
    correct_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    correct_parser.set_defaults(func=cmd_correct)

    plan_parser = subparsers.add_parser(
        "plan", help="Feature Planning: turn a plain-language request into a spec + task file"
    )
    plan_request_group = plan_parser.add_mutually_exclusive_group(required=False)
    plan_request_group.add_argument("--request", help="Plain-language feature request, given inline")
    plan_request_group.add_argument(
        "--request-file",
        help="Path to a feature request document (e.g. a PBI/ticket export or a written-out "
        "spec draft) to read as the feature request instead of a short --request string",
    )
    plan_request_group.add_argument(
        "--from-ticket",
        action="store_true",
        help="Fetch the request text from the ticket named by --ticket-key/--ticket-provider "
        "(webhook worker path — the handler enqueues the reference, this command does the fetch; ADR 0059)",
    )
    plan_parser.add_argument("--ado-organization", help="ADO organization (with --from-ticket, when --ticket-key is a bare id)")
    plan_parser.add_argument("--ado-project", help="ADO project (with --from-ticket, when --ticket-key is a bare id)")
    plan_parser.add_argument(
        "--files", nargs="*", default=[], help="Repo-relative files likely related to this feature (optional, scopes PU context)"
    )
    plan_parser.add_argument(
        "--clarifying-answers", help="Path to a text file with answers to previously asked clarifying questions"
    )
    plan_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    plan_parser.add_argument(
        "--output-dir", default="feature-plans", help="Directory to write spec.md/task.md into (relative to --repo-path unless absolute)"
    )
    plan_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    plan_parser.add_argument(
        "--ticket-key", help="Ticket key/id this run originated from (ticketing intake, phase-2/03 D3/D6)"
    )
    plan_parser.add_argument(
        "--ticket-url", help="Ticket URL — required alongside --ticket-key to write the spec back as a comment"
    )
    plan_parser.add_argument(
        "--ticket-provider", choices=["jira", "ado", "linear"], help="Ticketing provider to write the spec back to"
    )
    plan_parser.add_argument(
        "--ticket-thin", action="store_true",
        help="This ticket was flagged thin (D5) — the write-back comment notes it so a PM knows to double-check",
    )
    plan_parser.set_defaults(func=cmd_plan)

    build_parser = subparsers.add_parser(
        "build", help="Feature Build: implement an approved task file as code+tests and open a draft PR"
    )
    build_parser.add_argument("--task-file", required=True, help="Path to an approved task file (e.g. feature-plans/task.md)")
    build_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    build_parser.add_argument(
        "--test-command", nargs="+", help="Sandbox test command to run on the implementation before opening a draft PR"
    )
    build_parser.add_argument(
        "--dry-run", action="store_true", help="Generate and print the proposed patch + self-check only; no branch/apply/tests/PR"
    )
    build_parser.add_argument(
        "--no-self-check", action="store_true", help="Skip the Change Impact self-check on the generated diff"
    )
    build_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    build_parser.set_defaults(func=cmd_build)

    plan_context_parser = subparsers.add_parser(
        "plan-context",
        help="Deterministic Product Understanding context for Feature Planning, as JSON (no LLM call)",
    )
    plan_context_parser.add_argument(
        "--files", nargs="*", default=[], help="Repo-relative files likely related to the feature (optional)"
    )
    plan_context_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    plan_context_parser.add_argument(
        "--output", help="Write JSON context to this file instead of stdout (relative to --repo-path unless absolute)"
    )
    plan_context_parser.set_defaults(func=cmd_plan_context)

    context_parser = subparsers.add_parser(
        "context",
        help="Deterministic diff + Product Understanding + Incident Learning context, as JSON (no LLM call)",
    )
    context_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    context_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    context_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    context_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    context_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    context_parser.add_argument(
        "--output", help="Write JSON context to this file instead of stdout (relative to --repo-path unless absolute)"
    )
    context_parser.set_defaults(func=cmd_context)

    apply_patch_parser = subparsers.add_parser(
        "apply-patch",
        help="Apply a patch on a new branch, run a test command, and open a PR if it passes (no LLM call)",
    )
    apply_patch_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    apply_patch_parser.add_argument("--patch-file", required=True, help="Path to a unified diff file to apply")
    apply_patch_parser.add_argument(
        "--test-command", nargs="+", required=True, help="Sandbox test command to run before opening a PR"
    )
    apply_patch_parser.add_argument(
        "--explanation-file", help="Path to a text file explaining the patch (used in the PR body)"
    )
    apply_patch_parser.add_argument(
        "--impact-report-file", help="Path to the Change Impact report text (used in the PR body)"
    )
    apply_patch_parser.add_argument(
        "--incident-titles", help="Comma/semicolon-separated titles of the past incident(s) this patch addresses"
    )
    apply_patch_parser.add_argument(
        "--branch-prefix", default="code-correction", help="Prefix for the generated branch name"
    )
    apply_patch_parser.add_argument(
        "--draft", action="store_true", help="Open the PR as a draft (feature-build uses this; code-correction does not)"
    )
    apply_patch_parser.add_argument("--pr-title", help="Override the PR title (default derives from --incident-titles)")
    apply_patch_parser.add_argument(
        "--commit-message", help="Override the commit message (default derives from --incident-titles)"
    )
    apply_patch_parser.set_defaults(func=cmd_apply_patch)

    report_run_parser = subparsers.add_parser(
        "report-run",
        help="Report an already-completed native-skill run to the hosted backend "
        "(phase-b/13; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_run_parser.add_argument(
        "--action",
        help="change-impact | code-correction | feature-build | incident-learning "
        "(required unless --flush-only)",
    )
    report_run_parser.add_argument(
        "--repo", help="Repo name (not a path/URL); defaults to the --repo-path directory name"
    )
    report_run_parser.add_argument(
        "--repo-path", default=".",
        help="Only used to default --repo to the checkout's directory name (no identity is resolved from it)",
    )
    report_run_parser.add_argument("--pr", type=int, default=0, help="PR number the run produced (0 if none)")
    report_run_parser.add_argument(
        "--status", choices=["succeeded", "failed", "pending_approval"],
        help="Terminal state only (required unless --flush-only)",
    )
    report_run_parser.add_argument(
        "--started-at",
        help="ISO 8601 timestamp captured when the skill began (required unless --flush-only)",
    )
    report_run_parser.add_argument("--completed-at", help="ISO 8601 timestamp (default: now, UTC)")
    report_run_parser.add_argument("--report-file", help="Path to the Markdown report the skill wrote")
    report_run_parser.add_argument("--error", help="Failure detail (present iff --status failed)")
    report_run_parser.add_argument(
        "--context-file",
        help="Path to the agent-cli context / plan-context JSON — sent as context_snapshot",
    )
    report_run_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_run_parser.set_defaults(func=cmd_report_run)

    report_baseline_parser = subparsers.add_parser(
        "report-baseline",
        help="Report one derived arc42 baseline section to the hosted backend "
        "(unit D1, ADR 0047; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_baseline_parser.add_argument(
        "--repo-connection-id", help="The hosted repo connection this baseline belongs to (required unless --flush-only)"
    )
    report_baseline_parser.add_argument(
        "--arc42-section", help='arc42 section number, e.g. "01" (required unless --flush-only)'
    )
    report_baseline_parser.add_argument("--text", help="The derived section prose (or use --text-file)")
    report_baseline_parser.add_argument("--text-file", help="Path to a file holding the derived section prose")
    report_baseline_parser.add_argument("--produced-by", help="Drafting agent(s), e.g. product-understanding")
    report_baseline_parser.add_argument(
        "--input-digest",
        help="sha256(canonical_json(input_document) + prompt_version) — the input-gate (ADR 0048); "
        "a stored-digest match makes the upsert a no-op",
    )
    report_baseline_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_baseline_parser.set_defaults(func=cmd_report_baseline)

    report_docs_mirror_parser = subparsers.add_parser(
        "report-docs-mirror",
        help="Report the current documentation file set for one repo connection to the hosted "
        "backend (unit D7, ADR 0075; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_docs_mirror_parser.add_argument(
        "--repo-connection-id", help="The hosted repo connection this mirror belongs to (required unless --flush-only)"
    )
    report_docs_mirror_parser.add_argument(
        "--files-json",
        help='Path to a JSON file: [{"path": ..., "text": ...}, ...] — the complete current '
        "file set (required unless --flush-only)",
    )
    report_docs_mirror_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_docs_mirror_parser.set_defaults(func=cmd_report_docs_mirror)

    propose_guardrail_parser = subparsers.add_parser(
        "propose-guardrail",
        help="Persist a candidate constitution rule (authored natively by the calling "
        "session) as a policy_guardrail approval (no LLM call)",
    )
    propose_guardrail_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    propose_guardrail_parser.add_argument(
        "--category", required=True, choices=["always_do", "ask_first", "never_do"], help="Rule category"
    )
    propose_guardrail_parser.add_argument("--rule-text", required=True, help="The rule text itself")
    propose_guardrail_parser.add_argument(
        "--source-incident", required=True, help="Path or identifier of the postmortem this rule came from"
    )
    propose_guardrail_parser.add_argument(
        "--implicated-files", nargs="*", default=[], help="Repo-relative files the incident implicated"
    )
    propose_guardrail_parser.add_argument("--rationale", help="Why this rule follows from the incident")
    propose_guardrail_parser.add_argument(
        "--rules-path",
        default="constitution/product/product-rules.md",
        help="Path (relative to --repo-path) of the rules file to append to on approval",
    )
    propose_guardrail_parser.set_defaults(func=cmd_propose_guardrail)

    sync_docs_parser = subparsers.add_parser(
        "sync-docs",
        help="Sync Confluence/Notion pages into local markdown (constitution/docs/) for Product Understanding to read",
    )
    sync_docs_parser.add_argument("--source", required=True, choices=["confluence", "notion"])
    sync_docs_parser.add_argument("--page-id", nargs="+", help="Page ID(s) to sync")
    sync_docs_parser.add_argument(
        "--space-key", help="Confluence space key to sync all pages from (confluence only, ignored for notion)"
    )
    sync_docs_parser.add_argument("--limit", type=int, default=50, help="Max pages when using --space-key")
    sync_docs_parser.add_argument("--repo-path", default=".", help="Repo root --output-dir is relative to")
    sync_docs_parser.add_argument(
        "--output-dir", default="constitution/docs", help="Where to write synced markdown files"
    )
    sync_docs_parser.set_defaults(func=cmd_sync_docs)

    index_docs_parser = subparsers.add_parser(
        "index-docs",
        help="Build the Docs<->Code Bridge Index (Phase C) linking doc sections to the files they discuss",
    )
    index_docs_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    index_docs_parser.add_argument(
        "--db-path", help="Path to the bridge SQLite file (default: <repo-path>/.agent-docs-bridge.db)"
    )
    index_docs_parser.set_defaults(func=cmd_index_docs)

    materialize_digests_parser = subparsers.add_parser(
        "materialize-session-digests",
        help="Project an org's closed-session digests (Phase D spec 09) onto session-digests/ and re-index the bridge",
    )
    materialize_digests_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    materialize_digests_parser.add_argument("--org-id", required=True, help="Org whose session digests to materialize")
    materialize_digests_parser.add_argument(
        "--db-path", help="Path to the bridge SQLite file (default: <repo-path>/.agent-docs-bridge.db)"
    )
    materialize_digests_parser.set_defaults(func=cmd_materialize_session_digests)

    write_session_digest_parser = subparsers.add_parser(
        "write-session-digest",
        help="Stage 2 of the session digest (Phase D spec 09 task 03): input-gated LLM re-draft for one closed session",
    )
    write_session_digest_parser.add_argument("--session-id", required=True, help="sessions.id to re-draft")
    write_session_digest_parser.add_argument("--org-id", required=True, help="Org owning the session")
    write_session_digest_parser.add_argument(
        "--repo-path", help="Repo root for re-indexing (default: $AGENT_REPO_ROOT)"
    )
    write_session_digest_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; unused here)"
    )
    write_session_digest_parser.set_defaults(func=cmd_write_session_digest)

    auto_persona_parser = subparsers.add_parser(
        "auto-persona-decision",
        help="unit S6: resolve a covered dossier gate from a model recommendation under an admin's standing auto delegation (ADR 0053)",
    )
    auto_persona_parser.add_argument("--dossier-id", required=True, help="Feature Dossier the gate belongs to")
    auto_persona_parser.add_argument(
        "--persona", required=True,
        choices=["business_stakeholder", "product_manager", "qa_test_owner"],
        help="The persona slot on auto",
    )
    auto_persona_parser.add_argument("--org-id", required=True, help="Org owning the dossier")
    auto_persona_parser.add_argument("--approval-id", required=True, help="The pending approvals row to resolve")
    auto_persona_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    auto_persona_parser.set_defaults(func=cmd_auto_persona_decision)

    eval_parser = subparsers.add_parser(
        "eval", help="Replay fixture diffs through Change Impact Analysis; diff vs. saved-good output"
    )
    eval_parser.add_argument(
        "--cases-dir", default="tests/fixtures/eval_cases", help="Directory of eval fixture cases"
    )
    eval_parser.set_defaults(func=cmd_eval)

    enqueue_parser = subparsers.add_parser(
        "enqueue",
        help="Submit a job to the Orchestrator v1 queue (Orchestrator v1: agent_core/orchestrator.py)",
    )
    enqueue_parser.add_argument("action", help="agent-cli subcommand to run, e.g. impact, correct, plan, build, review")
    enqueue_parser.add_argument(
        "argv",
        nargs=argparse.REMAINDER,
        help="Everything after ACTION is passed through verbatim to `agent-cli ACTION` when the job runs, "
        "e.g. `agent-cli enqueue impact --local --repo-path /path/to/repo`",
    )
    enqueue_parser.add_argument("--tenant-id", default="local", help="Tenant id for concurrency-limit grouping (default: local)")
    enqueue_parser.add_argument("--priority", type=int, default=0, help="Higher runs first among eligible queued jobs (default: 0)")
    enqueue_parser.add_argument("--timeout-seconds", type=int, default=1800, help="Hard wall-clock budget before the job is killed (default: 1800)")
    enqueue_parser.set_defaults(func=cmd_enqueue)

    reindex_push_parser = subparsers.add_parser(
        "reindex-push",
        help="Worker command: fan a GitHub push out to per-connection onboard-repo reindex jobs (unit R3 / ADR 0059)",
    )
    reindex_push_parser.add_argument("--repo-full-name", required=True, help="owner/repo of the pushed repository")
    reindex_push_parser.set_defaults(func=cmd_reindex_push)

    jobs_parser = subparsers.add_parser("jobs", help="List/inspect/pause/resume/cancel jobs in the Orchestrator v1 queue")
    jobs_subparsers = jobs_parser.add_subparsers(dest="jobs_action", required=True)

    jobs_list_parser = jobs_subparsers.add_parser("list", help="List jobs")
    jobs_list_parser.add_argument("--status", help="Filter by status (queued/running/paused/succeeded/failed/timed_out/cancelled)")
    jobs_list_parser.add_argument("--tenant-id", default="local", help="Tenant id to list jobs for (default: local)")

    jobs_show_parser = jobs_subparsers.add_parser("show", help="Show full job details as JSON")
    jobs_show_parser.add_argument("job_id")
    jobs_show_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_pause_parser = jobs_subparsers.add_parser("pause", help="Pause a still-queued job")
    jobs_pause_parser.add_argument("job_id")
    jobs_pause_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_resume_parser = jobs_subparsers.add_parser("resume", help="Resume a paused job")
    jobs_resume_parser.add_argument("job_id")
    jobs_resume_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_cancel_parser = jobs_subparsers.add_parser("cancel", help="Cancel a queued/paused job, or terminate a running one")
    jobs_cancel_parser.add_argument("job_id")
    jobs_cancel_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_parser.set_defaults(func=cmd_jobs)

    schedules_parser = subparsers.add_parser(
        "schedules", help="List/inspect/add/remove/enable/disable schedules for the Scheduled Audit Runner"
    )
    schedules_subparsers = schedules_parser.add_subparsers(dest="schedules_action", required=True)

    schedules_list_parser = schedules_subparsers.add_parser("list", help="List schedules")
    schedules_list_parser.add_argument("--tenant-id", default="local", help="Tenant id to list schedules for (default: local)")
    schedules_list_parser.add_argument("--enabled-only", action="store_true", help="Only show enabled schedules")

    schedules_show_parser = schedules_subparsers.add_parser("show", help="Show full schedule details as JSON")
    schedules_show_parser.add_argument("schedule_id")

    schedules_add_parser = schedules_subparsers.add_parser("add", help="Create a schedule")
    schedules_add_parser.add_argument("name", help="Human-readable schedule name")
    schedules_add_parser.add_argument("cron", help="Cron expression, e.g. '0 6 * * *'")
    schedules_add_parser.add_argument("action", help="agent-cli subcommand to run, e.g. impact, correct, plan, build, review")
    schedules_add_parser.add_argument(
        "argv",
        nargs=argparse.REMAINDER,
        help="Everything after ACTION is passed through verbatim to `agent-cli ACTION` when the schedule fires, "
        "e.g. `agent-cli schedules add nightly-impact '0 6 * * *' impact --local --repo-path /path/to/repo`",
    )
    schedules_add_parser.add_argument("--tenant-id", default="local", help="Tenant id for concurrency-limit grouping (default: local)")
    schedules_add_parser.add_argument("--overlap-policy", default="skip", choices=["skip", "queue", "cancel_previous"], help="Behavior when the previous run is still queued/running (default: skip)")
    schedules_add_parser.add_argument("--timeout-seconds", type=int, default=1800, help="Hard wall-clock budget before a fired job is killed (default: 1800)")
    schedules_add_parser.add_argument("--disabled", action="store_true", help="Create the schedule disabled")

    schedules_remove_parser = schedules_subparsers.add_parser("remove", help="Delete a schedule")
    schedules_remove_parser.add_argument("schedule_id")

    schedules_enable_parser = schedules_subparsers.add_parser("enable", help="Enable a schedule")
    schedules_enable_parser.add_argument("schedule_id")

    schedules_disable_parser = schedules_subparsers.add_parser("disable", help="Disable a schedule")
    schedules_disable_parser.add_argument("schedule_id")

    schedules_parser.set_defaults(func=cmd_schedules)

    worker_parser = subparsers.add_parser(
        "worker", help="Run the Orchestrator v1 job dispatcher headlessly (no HTTP API — see also `agent-cli serve`)"
    )
    worker_parser.add_argument("--max-workers", type=int, default=2, help="Global concurrency limit (default: 2)")
    worker_parser.add_argument("--max-per-tenant", type=int, default=1, help="Per-tenant concurrency cap (default: 1)")
    worker_parser.add_argument(
        "--agent-cli-command", default="agent-cli", help="Command used to invoke agent-cli for each job (default: agent-cli)"
    )
    worker_parser.add_argument(
        "--no-scheduler", action="store_true",
        help="Don't also start the Scheduled Audit Runner's SchedulerLoop (Phase 4 spec 03) alongside the job worker",
    )
    worker_parser.set_defaults(func=cmd_worker)

    serve_parser = subparsers.add_parser(
        "serve", help="Launch the local Agent Monitoring Platform UI/API (needs `uv sync --extra monitoring`)"
    )
    serve_parser.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000)")
    serve_parser.set_defaults(func=cmd_serve)

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Preflight-check a runtime install: report missing prerequisites (codebase-memory-mcp, AGENT_PLATFORM_* env, onboarded repo) — unit R2 / ADR 0052",
    )
    doctor_parser.add_argument(
        "--repo-path",
        help="Target repo to check for onboarding (codebase-map.json present); omit to skip that check",
    )
    doctor_parser.set_defaults(func=cmd_doctor)

    package_webhook_parser = subparsers.add_parser(
        "package-webhook",
        help="Emit a per-cloud deploy bundle for the inbound webhook catcher from "
        "cloud_deployment/webhook-bundle.json (unit R1 / spec phase-b/19; deterministic, no LLM/network)",
    )
    package_webhook_parser.add_argument(
        "--cloud", required=True, choices=["azure", "gcp", "aws"], help="Target cloud"
    )
    package_webhook_parser.add_argument("--out", required=True, help="Output directory for the bundle")
    package_webhook_parser.add_argument(
        "--ref", help="agent-platform release tag to pin (default: the manifest's agent_platform_ref)"
    )
    package_webhook_parser.add_argument(
        "--manifest", help="Path to webhook-bundle.json (default: located from the repo layout)"
    )
    package_webhook_parser.set_defaults(func=cmd_package_webhook)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
