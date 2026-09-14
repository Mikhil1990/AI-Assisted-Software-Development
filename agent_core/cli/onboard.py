"""agent-cli onboard-repo (+ the hidden _onboard-materialize sandbox worker), and the best-effort baseline / interview / doc-mirror steps it drives."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError
from agent_core import git_credentials
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, resolve_sandbox_config
from agent_core.hosted_client import resolve_api_url
from agent_monitoring import db as monitoring_db

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
from agent_core.cli.reporting import (
    _flush_doc_mirror_spool,
    derive_and_report_baseline_section,
)


# How often the hosted parent re-reads the sandboxed child's progress file.
_PROGRESS_POLL_SECONDS = 2.0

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

    repo_profile = None
    if args.repo_profile_file:
        profile_path = Path(args.repo_profile_file)
        if profile_path.is_file():
            repo_profile = profile_path.read_text(encoding="utf-8")

    try:
        materialized = onboarder.materialize(
            clone_dir=Path(args.clone_dir),
            scan_root=args.scan_root,
            repo_url=args.repo_url,
            repo_profile=repo_profile,
            on_progress=on_progress,
            credential=credential,
            is_reindex=getattr(args, "reindex", False),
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
            "repo_profile_dir": materialized.get("repo_profile_dir"),
        }),
        encoding="utf-8",
    )
    return 0


def _run_materialize_sandboxed(
    repo_url: str,
    scan_root: str,
    repo_profile: Optional[str],
    credential: Optional[Tuple[str, str]],
    on_progress,
    is_reindex: bool = False,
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
    progress_file = work_dir / "progress.jsonl"
    result_file = work_dir / "result.json"

    cmd = [
        sys.executable, "-m", "agent_core.cli", "_onboard-materialize",
        "--repo-url", repo_url,
        "--scan-root", scan_root,
        "--clone-dir", str(clone_dir),
        "--progress-file", str(progress_file),
        "--result-file", str(result_file),
    ]
    if is_reindex:
        cmd.append("--reindex")
    extra_env = {"GIT_TERMINAL_PROMPT": "0"}
    if repo_profile:
        profile_file = work_dir / "repo-profile.md"
        profile_file.write_text(repo_profile, encoding="utf-8")
        cmd += ["--repo-profile-file", str(profile_file)]
    if credential is not None:
        username, secret = credential
        extra_env["AGENT_PLATFORM_ONBOARD_GIT_SECRET"] = secret
        cmd += [
            "--credential-username", username,
            "--credential-env-var", "AGENT_PLATFORM_ONBOARD_GIT_SECRET",
        ]

    # Relay the child's progress lines into `on_progress` **while it runs**, not after it
    # exits — otherwise the checklist is frozen for the whole clone/index, and a container
    # restart mid-run loses every step. Only complete lines are relayed; the final drain
    # after the child exits picks up whatever the last poll missed.
    relayed = 0
    relay_lock = threading.Lock()

    def relay_new_progress() -> None:
        nonlocal relayed
        with relay_lock:
            try:
                complete = progress_file.read_text(encoding="utf-8").splitlines(keepends=True)
            except FileNotFoundError:
                return
            complete = [ln for ln in complete if ln.endswith("\n")]
            for line in complete[relayed:]:
                relayed += 1
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                try:
                    on_progress(rec["step"], rec["status"], rec["detail"])
                except Exception as exc:  # noqa: BLE001 - a failed save must not kill the relay
                    logger.warning("onboarding progress relay: %s", exc)

    stop_relay = threading.Event()

    def follow_progress() -> None:
        while not stop_relay.wait(_PROGRESS_POLL_SECONDS):
            relay_new_progress()

    follower = threading.Thread(target=follow_progress, name="onboard-progress", daemon=True)
    follower.start()
    sandbox_conf = resolve_sandbox_config(Path.cwd())
    try:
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
    finally:
        stop_relay.set()
        follower.join()
    relay_new_progress()

    secrets_for_redaction = (credential[1],) if credential else ()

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
        "repo_profile_dir": result.get("repo_profile_dir"),
        "work_dir": work_dir,
    }


def cmd_onboard_repo(args: argparse.Namespace) -> int:
    """Ephemeral repo onboarding: plain clone, ambient-store index (dropped after), no durable copy (phase-d/06 D1; ADR 0111).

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

    api_url = resolve_api_url()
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
            branch = (overall["steps"].get("repo_reachable") or {}).get("default_branch")
            if isinstance(branch, str) and branch:  # phase-b/40 VD3
                monitoring_db.set_repo_connection_default_branch_if_empty(conn, org_id, connection_id, branch)
        finally:
            conn.close()

    def on_progress(step: str, status: str, detail: dict) -> None:
        overall["steps"][step] = {"status": status, **detail}
        persist()

    repo_profile = None
    connection = None
    credential = None
    missing_credential_hint = None
    use_sandbox = False
    # Only the hosted worker (DB access, no PAT env) resolves a stored credential / the
    # repo profile from the DB. The customer runtime has the checkout in hand and
    # uses ambient git credentials (ADR 0070 §4).
    if org_id and connection_id and not report_over_http:
        conn = monitoring_db.get_connection()
        try:
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            if connection is None:
                # phase-b/38 `tasks/04` (VD6): no PAT and no local row for this connection
                # means a customer runtime reporting to nothing. The hosted worker finds its
                # row here and stays quiet. Announced, not refused — the run continues.
                print(
                    "\n" + "!" * 78 + "\n"
                    "WARNING: AGENT_PLATFORM_PAT is not set, so this onboarding will NOT be\n"
                    f"reported to your dashboard (org {org_id}, connection {connection_id}).\n"
                    "The dashboard will show nothing for this repository. Mint a token in\n"
                    "Settings, then: export AGENT_PLATFORM_PAT=<your-token> and run again.\n"
                    + "!" * 78 + "\n",
                    flush=True,
                )
            repo_profile = connection.get("repo_profile") if connection else None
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
            return _derive_onboarding_baseline_sections(clone_dir, codebase_map, connection_id, org_id)

        # Unit D7 / ADR 0075: discover the repo's documentation file set from the same
        # already-materialized clone and report it to the hosted mirror. Best-effort —
        # standalone CLI use (no org/connection) skips it, same as the baseline step.
        def report_docs_mirror(clone_dir: Path, codebase_map: dict) -> dict:
            return _discover_and_report_docs_mirror(clone_dir, connection_id, org_id)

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

    # Unit D9 (tasks/03, ADR 0096 §3): draft the repo profile once, guarded here on the
    # stored profile being empty — this single guard is what ADR 0096 §5's free-editing
    # guarantee depends on, since `RepoOnboarder` calls the callback unconditionally
    # whenever one is given. DB-direct hosted-worker path only, matching the existing
    # `repo_profile`-fetch gate above (`not report_over_http`) — the customer-runtime
    # path already skips reading/writing the profile at all today.
    draft_repo_profile = None
    if org_id and connection_id and not report_over_http and not repo_profile and product_profile_id:
        def draft_repo_profile(clone_dir: Path, codebase_map: dict) -> dict:
            return _draft_and_store_repo_profile(
                clone_dir, codebase_map, org_id, connection_id, connection, product_profile_id
            )

    # Unit D9 (tasks/05/06, ADR 0096 §7 / ADR 0098 §4/§5): the contradiction check and
    # the growth check, both "at mirror time" against the connection's *current* stored
    # repo profile — DB-direct hosted-worker path only, matching every other DB-reading
    # step above. `prior_onboarding_state` is captured **before** `overall` overwrites
    # it, so the de-dup check below can compare against the last run's recorded
    # `repo_profile_version` rather than always firing.
    check_repo_profile = None
    if org_id and connection_id and not report_over_http:
        try:
            prior_onboarding_state = json.loads((connection or {}).get("onboarding_state") or "{}")
        except (TypeError, ValueError):
            prior_onboarding_state = {}

        def check_repo_profile(clone_dir: Path, codebase_map: dict, notify) -> None:
            _check_repo_profile_quality(clone_dir, org_id, connection_id, prior_onboarding_state, notify)

    # unit D18 (ADR 0112 §8, spec phase-d/27 `tasks/04`): resolve this tenant's compiled
    # agent skills so `materialize` can write them into the tree. **One fetch per run.**
    # Three fallback paths, all handled by passing `None` / an empty dict: no tenant, no
    # network, or an empty/partial result — `materialize_compiled_skills` then uses the
    # nine shipped files per agent (Review Note 7). Best-effort; never fails an onboard.
    compiled_skills = None
    if org_id:
        try:
            if report_over_http:
                from agent_core.hosted_client import HostedClientError, get_compiled_skills

                try:
                    compiled_skills = get_compiled_skills(api_url=api_url, pat=pat)
                except HostedClientError as exc:
                    logger.warning("compiled-skill fetch failed (%s); using shipped fallback", exc)
            else:
                conn = monitoring_db.get_connection()
                try:
                    compiled_skills = {
                        str(p["scope"]).split("agent:", 1)[1]: p["body_md"]
                        for p in monitoring_db.list_wiki_pages(conn, org_id, origin="compiled")
                        if str(p["scope"]).startswith("agent:")
                    }
                finally:
                    conn.close()
        except Exception as exc:  # noqa: BLE001 - never blocks an onboard
            logger.warning("compiled-skill resolution skipped: %s", exc)

    work_dir = None
    try:
        if use_sandbox:
            materialized = _run_materialize_sandboxed(
                repo_url, args.scan_root, repo_profile, credential, on_progress,
                is_reindex=getattr(args, "reindex", False),
            )
            work_dir = materialized["work_dir"]
            result = onboarder._finish(
                materialized,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
                draft_repo_profile=draft_repo_profile,
                check_repo_profile=check_repo_profile,
            )
        else:
            result = onboarder.run(
                repo_url=repo_url,
                repo_path=repo_path,
                scan_root=args.scan_root,
                repo_profile=repo_profile,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
                draft_repo_profile=draft_repo_profile,
                check_repo_profile=check_repo_profile,
                credential=credential,
                compiled_skills=compiled_skills,
                is_reindex=getattr(args, "reindex", False),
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


def cmd_import_product(args: argparse.Namespace) -> int:
    """agent-cli import-product — the ordered, conflict-stopping first import that
    populates the product roster from the `repositories` ontology answer (unit D8, ADR
    0095 §2, spec phase-d/17 `tasks/04`). Sequences the existing `RepoOnboarder.run`
    unchanged, once per repository; a conflict halts and prints options for a human,
    resumable with `--resolutions` on a later invocation. Hosted-worker (DB-direct) use
    only — the customer-runtime / HTTP+PAT path is `POST /api/products/{id}/import`."""
    from agent_core.agents.product_import import run_product_import
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    org_id = args.org_id
    order = [u.strip() for u in args.order.split(",") if u.strip()] if args.order else None
    resolutions = json.loads(args.resolutions) if args.resolutions else None

    conn = monitoring_db.get_connection()
    try:
        org = monitoring_db.get_org(conn, org_id)
        product = monitoring_db.get_or_create_org_product_profile(
            conn, org_id, name=(org or {}).get("name") or "Product",
            ontology_version=CURRENT_ONTOLOGY_VERSION,
        )
        try:
            result = run_product_import(
                conn, org_id, product["id"], order=order, resolutions=resolutions,
            )
        except LookupError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    finally:
        conn.close()

    print(json.dumps(result, indent=2, default=str))
    return 1 if result.get("conflicts") else 0


def _is_forbidden(exc: Exception) -> bool:
    """A `HostedClientError` for an HTTP 403 — its message starts with the status code."""
    return str(exc).startswith("403 ")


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
            if not _is_forbidden(exc):
                error = str(exc)
                break
            print(f"spooled profile answer {body.get('field_key')} dropped: {exc}", file=sys.stderr)
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, PROFILE_ANSWER_SPOOL_PATH)
    return flushed, len(remainder), error


def _post_or_spool_profile_answer(
    body: dict,
    *,
    api_url: Optional[str],
    pat: Optional[str],
    flush_error: str = "",
    org_id: Optional[str] = None,
) -> Optional[dict]:
    """Fail-open POST of one profile answer to `POST /api/profile/answers` (unit D6,
    sibling of `_post_or_spool_baseline`). Returns the server's
    `{field_key, version, status}` on success, else `None` after spooling.

    With no PAT and an `org_id` (the hosted worker), the answer is stored directly through
    the route's own `ingest_profile_answer` (ADR 0131); a rejected answer is logged and
    returns `None` — never spooled, since nothing in the container would flush it."""
    have_creds = bool(api_url and pat)
    if not have_creds and org_id:
        from agent_monitoring.api._helpers import ingest_profile_answer

        conn = monitoring_db.get_connection()
        try:
            row = ingest_profile_answer(
                conn,
                org_id,
                product_profile_id=body["product_profile_id"],
                field_key=body["field_key"],
                value=body.get("value"),
                produced_by=body.get("produced_by"),
                unknown=bool(body.get("unknown")),
            )
            return {"field_key": row["field_key"], "version": row["version"], "status": row["status"]}
        except Exception as exc:  # noqa: BLE001 - one bad answer must not end the interview
            logger.warning("profile answer %s not saved: %s", body.get("field_key"), exc)
            return None
        finally:
            conn.close()
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_profile_answer

        try:
            return post_profile_answer(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            if _is_forbidden(exc):
                # phase-b/40 Review Note 6: an admin-only answer refused for this PAT's
                # person — a retry would be refused forever, so it is not spooled.
                print(f"profile answer {body.get('field_key')} not saved: {exc}", file=sys.stderr)
                return None
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_PAT not set"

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
        from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

        conn = monitoring_db.get_connection()
        try:
            org = monitoring_db.get_org(conn, org_id)
            profile = monitoring_db.get_or_create_org_product_profile(
                conn,
                org_id,
                name=(org or {}).get("name") or "Product",
                ontology_version=CURRENT_ONTOLOGY_VERSION,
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
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION, load_ontology

    config = load_config(clone_dir, agent="onboarding_interview")
    if not config_has_credentials(config):
        return {"skipped": True, "reason": "no LLM credentials configured"}
    llm_client = build_llm_client(config)

    api_url = resolve_api_url()
    pat = os.environ.get("AGENT_PLATFORM_PAT")

    # The interview asks whatever this *profile* is actually pinned to — never forced
    # to the current authored version (unit D8, ADR 0095 §4: "no backfill, no forced
    # re-interview"). Falls back to CURRENT_ONTOLOGY_VERSION only when the profile's own
    # version can't be read (a fresh profile, or a resolution failure).
    ontology_version = CURRENT_ONTOLOGY_VERSION
    existing_answers: dict = {}
    if api_url and pat:
        try:
            from agent_core.hosted_client import get_profile

            profile_data = get_profile(
                api_url=api_url, pat=pat, org_id=org_id, product_profile_id=product_profile_id
            )
            existing_answers = {a["field_key"]: a.get("value_json") for a in profile_data.get("answers", [])}
            ontology_version = profile_data.get("profile", {}).get("ontology_version", ontology_version)
        except Exception:  # noqa: BLE001 - resumability best-effort, never blocks a fresh run
            existing_answers = {}
    else:
        conn = monitoring_db.get_connection()
        try:
            profile = monitoring_db.get_product_profile(conn, org_id, product_profile_id)
            if profile:
                ontology_version = profile["ontology_version"]
            existing_answers = {
                a["field_key"]: json.loads(a["value_json"]) if a["value_json"] is not None else None
                for a in monitoring_db.get_profile_answers(conn, org_id, product_profile_id)
            }
        finally:
            conn.close()

    ontology = load_ontology(ontology_version)

    detected = detect_answers(clone_dir, codebase_map)

    flush_error = ""
    if api_url and pat:
        _f, _p, flush_error = _flush_profile_answer_spool(api_url, pat)

    not_saved: list = []

    def report_answer(field_key: str, value, produced_by: str) -> None:
        body = {
            "product_profile_id": product_profile_id,
            "field_key": field_key,
            "value": value,
            "produced_by": produced_by,
        }
        if _post_or_spool_profile_answer(
            body, api_url=api_url, pat=pat, flush_error=flush_error, org_id=org_id
        ) is None:
            not_saved.append(field_key)

    started = time.monotonic()
    interview = OnboardingInterview(llm_client, ontology)
    stats = interview.run(existing_answers=existing_answers, detected=detected, report_answer=report_answer)
    stats["wall_clock_seconds"] = round(time.monotonic() - started, 3)
    stats["skipped"] = False
    if not_saved:
        stats["not_saved"] = not_saved
    return stats


def _discover_and_report_docs_mirror(
    clone_dir: Path, repo_connection_id: str, org_id: Optional[str] = None
) -> dict:
    """Onboarding's documentation-mirror step (unit D7, ADR 0075) — the
    `_derive_onboarding_baseline_sections` sibling, but **best-effort**: it needs no LLM
    credentials, and a transport failure spools rather than failing the onboard.

    Walks the recognized documentation roots of the just-materialized clone
    (`onboarding.discover_doc_mirror_files`) and reports the *complete* current file set
    through the same fail-open ingest + spool discipline `agent-cli report-docs-mirror`
    uses (the backend reconciles to exactly this list — ADR 0075 Decision 3). With no PAT
    and an `org_id` (the hosted worker) it reconciles in-process through the route's own
    `ingest_doc_mirror_files` instead (ADR 0131); a failure there raises."""
    from agent_core.agents.onboarding import discover_doc_mirror_files

    files, stats = discover_doc_mirror_files(clone_dir)
    body = {"repo_connection_id": repo_connection_id, "files": files}

    api_url = resolve_api_url()
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    if not have_creds and org_id:
        from agent_monitoring.api._helpers import ingest_doc_mirror_files

        conn = monitoring_db.get_connection()
        try:
            rows = ingest_doc_mirror_files(
                conn, org_id, repo_connection_id=repo_connection_id, files=files
            )
        finally:
            conn.close()
        return {**stats, "reported": True, "spooled": False, "stored": len(rows)}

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
        reason = "AGENT_PLATFORM_PAT not set"

    if not reported:
        _append_spool(body, DOC_MIRROR_SPOOL_PATH)

    out = {**stats, "reported": reported, "spooled": not reported}
    if reason:
        out["reason"] = reason
    return out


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
    clone_dir: Path, codebase_map: dict, repo_connection_id: str, org_id: Optional[str] = None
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

    from agent_core.agents.onboarding import resolve_repo_profile_dir

    # Unit D9 (tasks/06, ADR 0097 §3): retargeted from the old per-repo rules starter —
    # by this point in `_finish`, materialize has already written the repo profile.
    product_rules_text = _read_first_file(
        clone_dir, [str((resolve_repo_profile_dir(clone_dir) / "AGENTS.md").relative_to(clone_dir))]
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
            org_id=org_id,
        )
        if outcome.get("skipped"):
            sections[section] = "skipped"
        elif outcome.get("spooled"):
            sections[section] = "spooled"
        else:
            sections[section] = f"v{outcome.get('version')}"
    spooled = [k for k, v in sections.items() if v == "spooled"]
    return {"sections": sections, **({"spooled": spooled} if spooled else {})}


def _draft_and_store_repo_profile(
    clone_dir: Path,
    codebase_map: dict,
    org_id: str,
    connection_id: str,
    connection: Optional[dict],
    product_profile_id: str,
) -> dict:
    """Onboarding's repo-profile drafting step (unit D9, `tasks/03`, ADR 0096 §3) — the
    `run_and_report_onboarding_interview` sibling, but **best-effort**: no LLM
    credentials configured, or no product-profile answers yet, skips this step rather
    than failing the onboard (`RepoOnboarder._finish` treats it the same way, matching
    the interview and doc-mirror steps). The caller only wires this in when the
    connection's stored `repo_profile` is already known to be empty (Step 7's "drafted
    once" guard); this function does not re-check that.

    Seeds section 1 from the `repositories` ontology answer (ADR 0095 §2/§3, matched by
    this connection's `remote_url`, falling back to the product-level `build_command`/
    `test_command` answer), subtracts against the just-discovered doc mirror, and stores
    the result via `set_repo_connection_repo_profile` — it does **not** touch the
    working tree (materialization is the existing path, next run onward)."""
    from agent_core.agents.onboarding import discover_doc_mirror_files
    from agent_core.repo_profile_deriver import draft_repo_profile, resolve_seeded_commands

    config = load_config(clone_dir, agent="repo_profile_deriver")
    if not config_has_credentials(config):
        return {"skipped": True, "reason": "no LLM credentials configured"}
    llm_client = build_llm_client(config)

    conn = monitoring_db.get_connection()
    try:
        answers = {a["field_key"]: json.loads(a["value_json"]) for a in monitoring_db.get_profile_answers(
            conn, org_id, product_profile_id
        )}
    finally:
        conn.close()

    repositories_answer = answers.get("repositories")
    product_level = {
        "build_command": answers.get("build_command"),
        "test_command": answers.get("test_command"),
    }
    repo_url = (connection or {}).get("remote_url")
    seeded_commands = resolve_seeded_commands(repositories_answer, product_level, repo_url)

    mirror_files, mirror_stats = discover_doc_mirror_files(clone_dir)

    document = draft_repo_profile(
        llm_client,
        seeded_commands=seeded_commands,
        codebase_map=codebase_map,
        mirror_files=mirror_files,
    )

    conn = monitoring_db.get_connection()
    try:
        monitoring_db.set_repo_connection_repo_profile(conn, org_id, connection_id, document)
    finally:
        conn.close()

    return {
        "skipped": False,
        "seeded_commands": seeded_commands,
        "mirror_files_considered": mirror_stats.get("files", 0),
        "lines": len(document.splitlines()),
    }


def _check_repo_profile_quality(
    clone_dir: Path,
    org_id: str,
    connection_id: str,
    prior_onboarding_state: dict,
    notify,
) -> None:
    """Unit D9, `tasks/05`/`tasks/06` (ADR 0096 §7, ADR 0098 §4/§5) — the contradiction
    check and the growth check, run together at mirror time against the connection's
    *current* stored repo profile (which may be a customer edit, not the original
    draft). Both are notes on the run (`notify`), never an `approvals` row, and both are
    de-duplicated on `repo_profile_version`: a note already recorded in
    `prior_onboarding_state` for the connection's current version is not repeated."""
    from agent_core.agents.onboarding import discover_doc_mirror_files
    from agent_core.repo_profile_deriver import (
        check_profile_growth,
        extract_profile_commands,
        find_command_contradictions,
    )

    conn = monitoring_db.get_connection()
    try:
        data = monitoring_db.get_repo_connection_repo_profile(conn, org_id, connection_id)
    finally:
        conn.close()
    body = data.get("repo_profile") or ""
    version = data.get("repo_profile_version")
    if not body:
        return

    prior_steps = (prior_onboarding_state or {}).get("steps") or {}

    growth = check_profile_growth(body)
    prior_growth_version = (prior_steps.get("repo_profile_growth") or {}).get("repo_profile_version")
    if growth and prior_growth_version != version:
        notify("repo_profile_growth", "warning", {**growth, "repo_profile_version": version})

    mirror_files, _mirror_stats = discover_doc_mirror_files(clone_dir)
    mirror_text = "\n".join(
        f.get("text", "")
        for f in mirror_files
        if Path(f.get("path", "")).name.lower().startswith(("agents", "claude"))
    )
    if not mirror_text:
        return
    contradictions = find_command_contradictions(extract_profile_commands(body), mirror_text)
    prior_contradiction_version = (
        prior_steps.get("repo_profile_contradiction") or {}
    ).get("repo_profile_version")
    if contradictions and prior_contradiction_version != version:
        notify(
            "repo_profile_contradiction",
            "warning",
            {"contradictions": contradictions, "repo_profile_version": version},
        )
