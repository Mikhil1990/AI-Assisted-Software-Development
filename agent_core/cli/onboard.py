"""agent-cli onboard-repo (+ the hidden _onboard-materialize sandbox worker), and the best-effort baseline / interview / doc-mirror steps it drives."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError, build_folder_report_with_totals, discover_doc_mirror_files
from agent_core import git_credentials
from agent_core.repo_docs import READ_RULES, run_repo_docs_step, ticked_paths
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, resolve_sandbox_config
from agent_core.hosted_client import resolve_api_url
from agent_monitoring import db as monitoring_db

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
from agent_core.cli.reporting import _flush_doc_mirror_spool


# How often the hosted parent re-reads the sandboxed child's progress file.
_PROGRESS_POLL_SECONDS = 2.0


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
    `repo_connections.onboarding_state` as it happens, directly on the hosted worker
    (DB access — ADR 0149: our servers always do the reading, there is no other runtime).
    `--repo-path` skips the clone entirely against an existing checkout. Plain standalone
    CLI use (no org/connection) skips persistence and behaves as before.
    """
    onboarder = RepoOnboarder()
    org_id = args.org_id
    connection_id = args.connection_id
    repo_path = getattr(args, "repo_path", None)
    repo_url = getattr(args, "repo_url", None)
    overall = {"status": "running", "steps": {}}

    if not (repo_url or repo_path):
        print("onboard: one of --repo-url or --repo-path is required", file=sys.stderr)
        return 2

    def persist() -> None:
        if not (org_id and connection_id):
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
    # The hosted worker (DB access) resolves a stored credential and the repo profile
    # from the DB (ADR 0149: our servers always do the reading).
    if org_id and connection_id:
        conn = monitoring_db.get_connection()
        try:
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            repo_profile = connection.get("repo_profile") if connection else None
            # unit X3 / ADR 0070 §1-§3: the hosted clone resolves a per-provider credential
            # (GitHub App token, or a SecretResolver PAT) and injects it via GIT_ASKPASS.
            if connection:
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
            # span is sandboxed. Only applies to a URL clone — `--repo-path` has no clone
            # step to sandbox.
            use_sandbox = bool(connection) and bool(repo_url) and not repo_path
        finally:
            conn.close()
        persist()

    # Unit G4 / ADR 0135 §2: onboarding no longer derives baseline sections 01/03/12.
    # They are the **product's** description, not this clone's, and are now derived once
    # from stored inputs after the onboard completes (see the end of this function) —
    # deriving them per repository is what made the product-scoped input digest unable to
    # ever match, redrafting all three sections on every onboard or re-index.
    report_docs_mirror = None
    if org_id and connection_id:
        # Unit D7 / ADR 0075: discover the repo's documentation file set from the
        # already-materialized clone and report it to the hosted mirror. Best-effort —
        # standalone CLI use (no org/connection) skips it, same as the persistence skip
        # above. This step stays exactly where it was: it is what puts each repository's
        # README into the mirror the product-scoped derivation then reads.
        def report_docs_mirror(clone_dir: Path, codebase_map: dict) -> dict:
            return _discover_and_report_docs_mirror(clone_dir, connection_id, org_id)

    # Unit U3 / ADR 0141 §2-§3, VD12: which of the four occasions this run is. Explicit
    # for a push (`webhook`, threaded from `enqueue_reindex_job`'s job args) or a
    # Settings "Re-read" (`reread`) — both read-only, never reaching the interview
    # (Review Note 4). Omitted, it is derived from this connection's own history plus
    # whether the product has ever been understood once (tasks/04 Step 3's new-repo
    # detection): no prior success for this connection and the product has never been
    # understood -> `first_read`; no prior success and the product *has* been understood
    # once already -> `new_repo` (a repository connected after the fact); this
    # connection already succeeded once before -> `reread`.
    trigger = getattr(args, "trigger", None)

    # Unit D6 / ADR 0071 + ADR 0077, rewired by unit U3 (tasks/04, VD12): after the map
    # is built, run the per-repo interview pass against the org's single product profile
    # (org ≡ tenant, ADR 0067) — but only for `first_read`/`new_repo`; `webhook`/`reread`
    # leave `run_interview` `None`. Best-effort — a resolution or LLM failure is reported
    # as the `interview` step's state, never a failed onboard (`_finish` wraps this call).
    run_interview = None
    product_profile_id = None
    if org_id and connection_id:
        product_profile_id = _resolve_org_product_profile_id(org_id)
        if trigger is None:
            if connection and connection.get("last_reindexed_at"):
                trigger = "reread"
            else:
                product_row = None
                if product_profile_id:
                    conn = monitoring_db.get_connection()
                    try:
                        product_row = monitoring_db.get_product_profile(conn, org_id, product_profile_id)
                    finally:
                        conn.close()
                trigger = "new_repo" if (product_row or {}).get("last_understood_at") else "first_read"
        if product_profile_id and trigger in ("first_read", "new_repo"):
            def run_interview(clone_dir: Path, codebase_map: dict) -> dict:
                return run_understanding(
                    org_id, product_profile_id, "repo",
                    repo_id=connection_id, clone_dir=clone_dir, map_data=codebase_map,
                )

    # Unit D9 (tasks/03, ADR 0096 §3): draft the repo profile once, guarded here on the
    # stored profile being empty — this single guard is what ADR 0096 §5's free-editing
    # guarantee depends on, since `RepoOnboarder` calls the callback unconditionally
    # whenever one is given.
    draft_repo_profile = None
    if org_id and connection_id and not repo_profile and product_profile_id:
        def draft_repo_profile(clone_dir: Path, codebase_map: dict) -> dict:
            return _draft_and_store_repo_profile(
                clone_dir, codebase_map, org_id, connection_id, connection, product_profile_id
            )

    # Unit D9 (tasks/05/06, ADR 0096 §7 / ADR 0098 §4/§5): the contradiction check and
    # the growth check, both "at mirror time" against the connection's *current* stored
    # repo profile. `prior_onboarding_state` is captured **before** `overall` overwrites
    # it, so the de-dup check below can compare against the last run's recorded
    # `repo_profile_version` rather than always firing.
    check_repo_profile = None
    if org_id and connection_id:
        try:
            prior_onboarding_state = json.loads((connection or {}).get("onboarding_state") or "{}")
        except (TypeError, ValueError):
            prior_onboarding_state = {}

        def check_repo_profile(clone_dir: Path, codebase_map: dict, notify) -> None:
            _check_repo_profile_quality(clone_dir, org_id, connection_id, prior_onboarding_state, notify)

    # Unit U41 (ADR 0233 §4, spec phase-b/84 VD8/VD10): the repo docs step, hosted path only.
    # Every trigger runs the link check; a first read or a new repo also writes the
    # code-written pages, as does the click's re-read of a repo with no pages yet (VD12
    # amendment 2026-10-01). A push or a Settings re-read never rewrites a page body.
    write_repo_docs = None
    if org_id and connection_id:
        def write_repo_docs(clone_dir: Path, codebase_map: dict, notify) -> None:
            run_repo_docs_step(
                org_id, connection_id, clone_dir, codebase_map, notify,
                write_pages=trigger in ("first_read", "new_repo")
                or bool(getattr(args, "write_all_repo_docs", False)),
                rewrite_stale=bool(getattr(args, "rewrite_stale_repo_docs", False)),
                also_pages=tuple(getattr(args, "extra_repo_docs_pages", ()) or ()),
                prior=(prior_onboarding_state.get("steps") or {}).get("repo_docs") or {},  # spec 91 VD4.4/VD4.8
                offer_all=bool(getattr(args, "offer_all_repo_docs", False)),  # spec 91 VD10: Start fresh re-offers every mark
            )

    # unit D18 (ADR 0112 §8, spec phase-d/27 `tasks/04`): resolve this tenant's compiled
    # agent skills so `materialize` can write them into the tree. **One fetch per run.**
    # Three fallback paths, all handled by passing `None` / an empty dict: no tenant, no
    # network, or an empty/partial result — `materialize_compiled_skills` then uses the
    # nine shipped files per agent (Review Note 7). Best-effort; never fails an onboard.
    compiled_skills = None
    if org_id:
        try:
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
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
                draft_repo_profile=draft_repo_profile,
                check_repo_profile=check_repo_profile,
                write_repo_docs=write_repo_docs,
            )
        else:
            result = onboarder.run(
                repo_url=repo_url,
                repo_path=repo_path,
                scan_root=args.scan_root,
                repo_profile=repo_profile,
                on_progress=on_progress,
                report_docs_mirror=report_docs_mirror,
                run_interview=run_interview,
                draft_repo_profile=draft_repo_profile,
                check_repo_profile=check_repo_profile,
                write_repo_docs=write_repo_docs,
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
    product_sections_error = ""
    if org_id and connection_id:
        from agent_monitoring.api._helpers import _resolve_org_product_id, repos_readiness

        conn = monitoring_db.get_connection()
        try:
            monitoring_db.record_repo_connection_reindexed(conn, org_id, connection_id)
            # unit G4 / ADR 0135 §2, extended to §11 by unit G4b / ADR 0136 §1: **the**
            # trigger point for a lone onboard and for a re-index (a re-index is this
            # command with `--reindex`, enqueued by `enqueue_reindex_job`). Unit U3
            # (ADR 0141 §3, VD12) narrows *when* it continues: `webhook`/`reread` stop
            # here (Review Note 4) — the read + `onboarding_state` write is everything
            # they do. `first_read` only continues once it makes VD2's `all_read` true
            # for the first time; `new_repo` always runs the fit pass + derivation.
            product_id = _resolve_org_product_id(conn, org_id)
            understand_moment = None
            if trigger == "new_repo":
                understand_moment = "new_repo"
            elif trigger == "first_read" and repos_readiness(conn, org_id)["all_read"]:
                understand_moment = "cross_repo"
        finally:
            conn.close()

        if understand_moment is not None:
            # After `persist()` and after the mirror step, deliberately: the pass(es)
            # and the derivation they feed read this repository's freshly mirrored
            # README out of the database, and a missing LLM credential must not
            # retroactively fail an onboard that did succeed. It is still a loud
            # failure, never best-effort (Review Note 4) — the command exits 1 with the
            # error printed.
            try:
                run_understanding(
                    org_id, product_id, understand_moment,
                    repo_id=connection_id if understand_moment == "new_repo" else None,
                )
            except Exception as exc:  # noqa: BLE001 - reported below, after the result JSON
                product_sections_error = str(exc)
            else:
                # Unit U42 (ADR 0236 §3, spec phase-b/85 VD6 note 2026-09-30): mark the code
                # claims of the brain *this run just drafted* — only here, where a draft happened
                # (`cross_repo`/`new_repo`; the per-repo `"repo"` pass drafts nothing, and
                # `reread`/`webhook` never set `understand_moment`). A failure is the
                # `brain_claims` step's error, printed after the result JSON; exit 1 (VD7).
                from agent_core.brain_claims import check_brain_claims

                conn = monitoring_db.get_connection()
                try:
                    ran = check_brain_claims(conn, org_id, product_id)
                    on_progress("brain_claims", "done", {
                        **{s: r["outcome"] for s, r in ran.items()},
                        "returned_signatures": sum(r.get("returned_signatures", 0) for r in ran.values()),
                    })
                except Exception as exc:  # noqa: BLE001 - reported below, after the result JSON
                    on_progress("brain_claims", "error", {"error": str(exc)})
                finally:
                    conn.close()
    print(json.dumps(
        {k: v for k, v in result.items() if k != "codebase_map"},
        indent=2,
    ))
    repo_docs_step = overall["steps"].get("repo_docs") or {}
    repo_docs_error = repo_docs_step.get("error", "") if repo_docs_step.get("status") == "error" else ""
    if repo_docs_error:
        print(f"error: repo docs not written: {repo_docs_error}", file=sys.stderr)
    if repo_docs_step.get("skip_check_failed"):  # spec 91 VD4.3: not an error — every file was read
        print(f"warning: {repo_docs_step['skip_check_failed']}", file=sys.stderr)
    brain_claims_step = overall["steps"].get("brain_claims") or {}
    brain_claims_error = brain_claims_step.get("error", "") if brain_claims_step.get("status") == "error" else ""
    if brain_claims_error:
        print(f"error: brain claims not checked: {brain_claims_error}", file=sys.stderr)
    if product_sections_error:
        print(
            f"error: product baseline sections (arc42 01/03/12 and 11) not derived: {product_sections_error}",
            file=sys.stderr,
        )
        return 1
    return 1 if (repo_docs_error or brain_claims_error) else 0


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
    returns `None` — never spooled, since nothing in the container would flush it. Since
    unit R21 (ADR 0191), "hosted worker" is detected by the explicit
    `AGENT_PLATFORM_HOSTED_WORKER` marker, not credential absence — the worker's env now
    always carries some `AGENT_PLATFORM_PAT` value (the internal, packet-admission-scoped
    credential), which cannot authenticate this route."""
    have_creds = bool(api_url and pat) and os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") != "1"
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


def _resolve_org_product_profile_id(org_id: str) -> Optional[str]:
    """The `product_profile_id` a live onboarding interview answers against (unit D6,
    ADR 0077 — one profile per org), get-or-created directly against the hosted DB.
    Best-effort: any failure returns `None` and the interview step is simply skipped
    this run."""
    try:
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


def _repo_evidence(
    clone_dir: Path, map_data: dict, connection_id: str, remote_url: Optional[str], part_paths: List[str]
) -> dict:
    """`run_repo_pass`'s `repo_evidence` shape (unit U3 tasks/03), assembled from the
    just-materialized clone: `detect_answers`, the repository's **documentation** (the
    same walk `discover_doc_mirror_files` does for the D7 mirror — the mirror itself is
    written by a sibling callback that has not necessarily run yet), a small
    named-config-file presence check, and VD13's folder report.

    Until ADR 0158 this kept only files whose basename began `readme`, which is why the
    first pass asked the owner "the repository has no README, so we can't tell from the
    code alone: what does this do?" about a repository holding a 7,736-character product
    brief under `docs/`. It now applies the same fixed selection the product-scoped
    derivation uses (`product_import.select_doc_corpus`, ADR 0161), with the same
    `part_paths` the owner has ticked so the interview and the description can never be
    looking at different corpora (the one accepted asymmetry: this evaluates one
    repository in isolation, so only the per-repo cap applies, never the product-wide
    one — ADR 0161 §5).
    """
    from agent_core.agents.product_import import select_doc_corpus
    from agent_core.onboarding_interview import detect_answers

    detected = detect_answers(clone_dir, map_data)
    doc_files, _stats = discover_doc_mirror_files(clone_dir)
    docs, _omitted = select_doc_corpus(doc_files, part_paths)
    config_names = [
        name for name in (
            "pyproject.toml", "package.json", "Makefile", "Dockerfile",
            "docker-compose.yml", "requirements.txt", "go.mod", "Cargo.toml",
            "azure-pipelines.yml", ".gitlab-ci.yml",
        )
        if (clone_dir / name).exists()
    ]
    if (clone_dir / ".github" / "workflows").is_dir():
        config_names.append(".github/workflows")
    folders, folders_truncated, folders_total = build_folder_report_with_totals(clone_dir)
    return {
        "repo_connection_id": connection_id,
        "remote_url": remote_url,
        "detected": detected,
        "docs": docs,
        "config_file_names": config_names,
        "folders": folders,
        "folders_truncated": folders_truncated,
        "folders_total": folders_total,
    }


def _product_evidence(conn, org_id: str, product_id: str) -> dict:
    """`run_cross_repo_pass`'s `product_evidence` (and `run_fit_pass`'s
    `product_knowledge`) shape — reshaped from `_load_product_inputs` (unit G4, ADR 0135
    §1), the same product-scoped loader the 01/03/12 derivation reads, so the interview
    and the derivation never see two different pictures of the product."""
    from agent_core.agents.product_import import _load_product_inputs

    inputs = _load_product_inputs(conn, org_id, product_id)
    drafted_sections = {}
    for section in ("01", "03", "12"):
        row = monitoring_db.get_baseline_section(conn, org_id, product_id, section)
        if row and row.get("text"):
            drafted_sections[section] = row["text"]
    return {
        "repos": [
            {
                "repo_connection_id": c["repo_connection_id"],
                "remote_url": c["remote_url"],
                "docs": c["doc_files"],
                "omitted_docs": c["omitted_doc_paths"],
            }
            for c in inputs["connections"]
        ],
        "blocks": inputs["roster"]["blocks"],
        "seams": inputs["roster"]["seams"],
        "drafted_sections": drafted_sections,
    }


def run_understanding(
    org_id: str,
    product_id: str,
    moment: str,
    *,
    repo_id: Optional[str] = None,
    clone_dir: Optional[Path] = None,
    map_data: Optional[dict] = None,
) -> dict:
    """The one place tasks/03's interview passes get run, stored, and — for `cross_repo`
    and `new_repo` — turned into a derived product description (unit U3, ADR 0140 §2,
    ADR 0141 §3, VD12). DB-direct hosted-worker path only, matching the sibling
    derivation this replaces (the customer runtime has no `product_questions` table to
    write to — out of this session's scope, Before-you-start).

    `moment` is one of ADR 0140 §2's three: `"repo"` (this connection's first read —
    `run_repo_pass`, stores proposals/questions, **no** derivation and **no**
    `last_understood_at` stamp — VD12's "all_read for the first time"/new-repo detection
    both key off `last_understood_at`, which a bare repo pass must therefore leave
    alone); `"cross_repo"` (every declared repo has been read, or an admin's on-demand
    re-run — `run_cross_repo_pass`, then the derivation of §05 **and** 01/03/12/11 in
    that order, then the stamp); `"new_repo"` (a
    repository connected after the product was already understood once — `run_fit_pass`
    alone; `moment="repo"` already ran for this connection's own evidence during
    onboarding, so this is the fit pass on top of it, then the derivation, then the
    stamp — matching tasks/04 Step 3/VD12's "repo pass -> fits-the-product pass ->
    derivation").

    The LLM credential hard-fail moved here from the deleted per-clone baseline step
    (ADR 0135 §2 consequences) — raises, never best-effort, for `cross_repo`/`new_repo`
    (Review Note 4); the caller's own try/except is what turns that into the command's
    loud, non-zero exit. A `moment="repo"` failure is instead swallowed by
    `RepoOnboarder._finish`'s existing best-effort wrapper around `run_interview`."""
    from agent_core.agents.product_import import (
        _maybe_derive_section_05,
        derive_product_sections_from_inputs,
        sync_roster_from_parts,
    )
    from agent_core.onboarding_interview import load_interview_prompt, run_repo_pass, run_cross_repo_pass, run_fit_pass
    from agent_core.ontology import load_ontology
    from agent_core.ontology.loader import UNKNOWN_ANSWER
    from agent_monitoring.api._helpers import ingest_profile_answer

    if moment not in ("repo", "cross_repo", "new_repo"):
        raise ValueError(f"run_understanding: unknown moment {moment!r}")

    config = load_config(Path.cwd(), agent="onboarding_interview")
    if not config_has_credentials(config):
        raise RuntimeError(
            "LLM API key not found in environment or config files — understanding your "
            "product (unit U3) requires a model"
        )
    llm_client = build_llm_client(config)

    conn = monitoring_db.get_connection()
    try:
        profile = monitoring_db.get_product_profile(conn, org_id, product_id)
        ontology = load_ontology(profile["ontology_version"]) if profile else load_ontology()
        existing_answers = {
            a["field_key"]: json.loads(a["value_json"]) if a["value_json"] is not None else None
            for a in monitoring_db.get_profile_answers(conn, org_id, product_id)
        }
        # Every status, not just `open` (`{{ASKED_SO_FAR}}`): an answered or withdrawn
        # question is exactly the one a re-run must not ask again. A fact-bearing answer
        # is already covered by `existing_answers`; a free-form one lives only here.
        asked_questions = monitoring_db.list_product_questions(conn, org_id, product_id)

        # ADR 0167: a field the owner marked "I don't know" is offered to the cross-repo
        # and fit passes again (the docs may answer it now). Its proposal becomes an open
        # question, never an `auto` row: the store would drop the write over a human row
        # (ADR 0157 §1), and a confirmed answer is a person's click.
        idk_keys = set()
        pass_answers = existing_answers
        if moment in ("cross_repo", "new_repo"):
            idk_keys = {k for k, v in existing_answers.items() if v == UNKNOWN_ANSWER}
            pass_answers = {k: v for k, v in existing_answers.items() if k not in idk_keys}
        seen_questions = {q["question"] for q in asked_questions}
        open_fact_keys = {q["fact_key"] for q in asked_questions if q["status"] == "open" and q.get("fact_key")}

        def _proposal_to_question(p: dict, corpus_paths: list) -> Optional[dict]:
            field = ontology.field(p["fact_key"])
            value = p.get("value")
            if field.type in ("parts", "secret_ref") or not isinstance(value, str) or not value.strip():
                logger.debug("idk proposal %s dropped: type or value", p["fact_key"])
                return None
            if field.enum_values and (value not in field.enum_values or value == "other"):
                logger.debug("idk proposal %s dropped: %r not a usable enum value", p["fact_key"], value)
                return None
            evidence = p.get("evidence") or ""
            if not any(path and path in evidence for path in corpus_paths):
                logger.debug("idk proposal %s dropped: evidence cites no corpus document", p["fact_key"])
                return None
            question = f"We read {field.label} as \u201c{value}\u201d. Is that right?"
            if question in seen_questions or p["fact_key"] in open_fact_keys:
                logger.debug("idk proposal %s dropped: already asked or open", p["fact_key"])
                return None
            seen_questions.add(question)
            open_fact_keys.add(p["fact_key"])
            return {
                "moment": moment, "question": question, "options": [value],
                "fact_key": p["fact_key"], "evidence": evidence, "source_repo_ids": [],
                "prompt_version": load_interview_prompt()[2],
            }

        def _store(result, corpus_paths: Optional[list] = None) -> None:
            questions = list(result.questions)
            for p in result.proposals:
                if p["fact_key"] in idk_keys:
                    try:
                        card = _proposal_to_question(p, corpus_paths or [])
                    except Exception as exc:
                        logger.warning("idk proposal %s not converted: %s", p.get("fact_key"), exc)
                        card = None
                    if card:
                        questions.append(card)
                    continue
                ingest_profile_answer(
                    conn, org_id, product_profile_id=product_id,
                    field_key=p["fact_key"], value=p["value"], produced_by="auto", updated_by=None,
                )
            if questions:
                monitoring_db.create_product_questions(conn, org_id, product_id, questions=questions)

        def _corpus_paths(product_evidence: dict) -> list:
            return [d["path"] for r in product_evidence["repos"] for d in r["docs"] if d.get("path")]

        if moment == "repo":
            from agent_core.agents.product_import import _part_paths_by_url

            connection = monitoring_db.get_repo_connection(conn, org_id, repo_id) or {}
            connection_remote_url = connection.get("remote_url")
            part_paths = _part_paths_by_url(conn, org_id, product_id).get(connection_remote_url or "", [])
            evidence = _repo_evidence(clone_dir, map_data or {}, repo_id, connection_remote_url, part_paths)
            result = run_repo_pass(
                llm_client, ontology, evidence,
                existing_answers=existing_answers, asked_questions=asked_questions,
            )
            _store(result)
            return result.stats

        if moment == "cross_repo":
            # Project the parts answer into blocks/realizations *before* the evidence is
            # assembled, so an on-demand re-run reads this run's roster rather than the
            # one the previous run left behind. (On a product's very first cross-repo
            # pass the roster is still pre-pass — the `parts` answer this pass may be the
            # one to propose — and the second `sync` below is what catches that.)
            sync_roster_from_parts(conn, org_id, product_id)
            product_evidence = _product_evidence(conn, org_id, product_id)
            result = run_cross_repo_pass(
                llm_client, ontology, product_evidence,
                existing_answers=pass_answers, asked_questions=asked_questions,
            )
            _store(result, _corpus_paths(product_evidence))
            # The parts tree becomes blocks and realizations *before* the description is
            # drafted (ADR 0159), so §05 and 01/03/12 read the roster this same run rather
            # than the next one. No model call, no migration — everything it needs is the
            # parts answer and the connections (`sync_roster_from_parts`).
            roster = sync_roster_from_parts(conn, org_id, product_id)
            # §05 is drafted from the roster, and 01/03/12 embed §05's projection — so it
            # goes first. Best-effort exactly as on the import path (`_maybe_derive_section_05`
            # swallows a credential or transport failure); 01/03/12's own failure is the
            # hard one. Without this the understand-product path left §05 undrafted
            # forever: its only other callers are the ordered import and the seam-change
            # route.
            _maybe_derive_section_05(conn, org_id, product_id)
            derive_product_sections_from_inputs(conn, org_id, product_id, llm_client=llm_client)
            monitoring_db.set_product_last_understood_at(conn, org_id, product_id)
            return {**result.stats, "roster": roster}

        # moment == "new_repo": the repo pass already ran (mid-onboarding, via
        # `run_interview`); this is the fit pass alone, on top of it. `clone_dir` is gone
        # by the time this runs (post-persist, after `shutil.rmtree`), so the new
        # repository's own evidence comes from what is already stored: the D7 mirror
        # (already populated — `report_docs_mirror` ran before this point in `_finish`)
        # and VD13's folder report, persisted on the connection's `onboarding_state`.
        repo_row = monitoring_db.get_repo_connection(conn, org_id, repo_id) if repo_id else None
        state = json.loads((repo_row or {}).get("onboarding_state") or "{}")
        folders = ((state.get("steps") or {}).get("map_built") or {}).get("folders") or []
        sync_roster_from_parts(conn, org_id, product_id)  # as in `cross_repo`: evidence reads this run's roster
        product_evidence = _product_evidence(conn, org_id, product_id)
        new_repo_evidence = {
            "repo_connection_id": repo_id,
            "remote_url": (repo_row or {}).get("remote_url"),
            "detected": {},
            "docs": next(
                (r["docs"] for r in product_evidence["repos"] if r["repo_connection_id"] == repo_id), []
            ),
            "config_file_names": [],
            "folders": folders,
        }
        result = run_fit_pass(
            llm_client, ontology, new_repo_evidence, product_evidence,
            existing_answers=pass_answers, asked_questions=asked_questions,
        )
        _store(result, _corpus_paths(product_evidence))
        sync_roster_from_parts(conn, org_id, product_id)  # ADR 0159, as in `cross_repo`
        _maybe_derive_section_05(conn, org_id, product_id)  # §05 before 01/03/12, as in `cross_repo`
        derive_product_sections_from_inputs(conn, org_id, product_id, llm_client=llm_client)
        monitoring_db.set_product_last_understood_at(conn, org_id, product_id)
        return result.stats
    finally:
        conn.close()


def _reread_repos_needing_docs(org_id: str, fresh: bool = False) -> List[str]:
    """The click's first half (ADR 0233 §4, VD12): re-read every connection with a `stale`
    repo-docs page through the ordinary read, rewriting only those pages; and (VD12 amendment
    2026-10-01) every connection read once but holding no pages at all — a repo connected before
    repo docs existed — writing all its pages, as a first read does. A repo whose pages are all
    current is not read (Review Note 8). Returns one line per repo that could not be read;
    its pages stay as they were and its `repo_docs` step says why. `fresh` (spec phase-b/91 VD10,
    Start fresh): every connection that has been read is full-written again with every skip mark
    re-offered, whatever its pages say."""
    from agent_core.git_credentials import repo_full_name_from_url

    conn = monitoring_db.get_connection()
    try:
        to_read = []
        for c in monitoring_db.list_repo_connections(conn, org_id):
            pages = monitoring_db.list_repo_docs_pages(conn, org_id, c["id"])
            try:
                step = (json.loads(c.get("onboarding_state") or "{}").get("steps") or {}).get("repo_docs") or {}
            except (TypeError, ValueError):
                step = {}
            # spec 91 VD4.8: pages written before the full read, or under other ticked paths, are written again
            outdated = bool(c.get("last_reindexed_at")) and (
                (step.get("read_rules") or 0) < READ_RULES
                or sorted(step.get("ticked_paths") or []) != ticked_paths(conn, org_id, c.get("remote_url")))
            if fresh and c.get("last_reindexed_at"):
                to_read.append((c, True))
            elif outdated or (not pages and c.get("last_reindexed_at")):
                to_read.append((c, True))
            elif any(p["status"] == "stale" for p in pages):
                to_read.append((c, False))
    finally:
        conn.close()
    failures: List[str] = []
    for c, write_all in to_read:
        exit_code = cmd_onboard_repo(argparse.Namespace(
            repo_url=c["remote_url"], scan_root=c.get("scan_root") or "src", org_id=org_id,
            connection_id=c["id"], trigger="reread", reindex=True, rewrite_stale_repo_docs=True,
            write_all_repo_docs=write_all, offer_all_repo_docs=fresh,
        ))
        if exit_code == 0:
            continue
        reason = record_reread_failure(org_id, c["id"], exit_code)
        failures.append(f"{repo_full_name_from_url(c['remote_url']) or c['id']} ({reason})")
    return failures


def record_reread_failure(org_id: str, connection_id: str, exit_code: int) -> str:
    """Mark a connection's `repo_docs` step `error` after a re-read that exited non-zero and
    return the reason. Its pages stay as they were. Shared by the click and `close-update`."""
    conn = monitoring_db.get_connection()
    try:
        row = monitoring_db.get_repo_connection(conn, org_id, connection_id) or {}
        try:
            state = json.loads(row.get("onboarding_state") or "{}")
        except ValueError:
            state = {}
        step = (state.get("steps") or {}).get("repo_docs") or {}
        reason = (state.get("error") or step.get("error") or f"exit {exit_code}").split("\n\n")[0]
        state.setdefault("steps", {})["repo_docs"] = {"status": "error", "error": f"couldn't re-read: {reason}"}
        monitoring_db.update_repo_connection_onboarding_state(conn, org_id, connection_id, json.dumps(state))
        return reason
    finally:
        conn.close()


def cmd_understand_product(args: argparse.Namespace) -> int:
    """`agent-cli understand-product --org-id --product-id` (unit U3, ADR 0141 §3,
    VD12): the cross-repo pass + derivation, on demand. Backs the Product page's
    admin-only "Re-run understanding" button, enqueued by `POST
    /api/products/{id}/understand` (`org_id` travels in the job args because the
    product's own row carries no org back-pointer a CLI-only caller can use).
    Unit U41 (ADR 0233 §4, VD12): first re-reads any repo whose repo docs are out of date, or
    that has none yet (VD12 amendment 2026-10-01);
    a repo that cannot be read never stops the others or the cross-repo pass, and the
    command exits 1 naming it."""
    if getattr(args, "fresh", False):
        # spec phase-b/91 VD10: Start fresh — empty the roster first (sections, sign-offs, claim
        # checks, the parts answer, the doc mirror and close pages are not touched), then read again.
        conn = monitoring_db.get_connection()
        try:
            cleared = monitoring_db.clear_product_roster(conn, args.org_id, args.product_id)
        finally:
            conn.close()
        print(json.dumps({"start_fresh": {"cleared": cleared}}))
    unread = _reread_repos_needing_docs(args.org_id, fresh=bool(getattr(args, "fresh", False)))
    try:
        stats = run_understanding(args.org_id, args.product_id, "cross_repo")
    except Exception as exc:
        print(f"error: product understanding not derived: {exc}", file=sys.stderr)
        return 1
    # spec phase-b/91 VD5/VD6: what the roster did — folded parts and the seams written from routes
    roster = (stats or {}).get("roster") or {}
    print(json.dumps({"product_id": args.product_id, "moment": "cross_repo", "roster": {
        k: roster[k] for k in ("blocks_written", "realizations_written", "folded", "seams_written",
                               "seam_consumers_written", "seams_skipped", "seam_conflicts") if k in roster}}, indent=2))
    # Unit U42 (ADR 0236 §3, spec phase-b/85 VD6/VD7): mark the redrafted brain's code claims.
    # After the success line above, so a check failure never hides a good redraft.
    claims_error = ""
    try:
        from agent_core.brain_claims import check_brain_claims

        conn = monitoring_db.get_connection()
        try:
            check_brain_claims(conn, args.org_id, args.product_id)
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - reported below, exit 1
        claims_error = str(exc)
    if claims_error:
        print(f"error: brain claims not checked: {claims_error}", file=sys.stderr)
    if unread:
        print("error: couldn't re-read: " + "; ".join(unread), file=sys.stderr)
    return 1 if (unread or claims_error) else 0


def _discover_and_report_docs_mirror(
    clone_dir: Path, repo_connection_id: str, org_id: Optional[str] = None
) -> dict:
    """Onboarding's documentation-mirror step (unit D7, ADR 0075), and since unit G4 the
    only per-clone step that feeds the product description: it needs no LLM credentials,
    and a transport failure spools rather than failing the onboard.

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
    # ADR 0191 (unit R21): a hosted job's env now always carries some AGENT_PLATFORM_PAT
    # value (the internal, packet-admission-scoped credential), which cannot authenticate
    # this route — "hosted worker" is the explicit marker, not credential absence.
    have_creds = bool(api_url and pat) and os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") != "1"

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


def _draft_and_store_repo_profile(
    clone_dir: Path,
    codebase_map: dict,
    org_id: str,
    connection_id: str,
    connection: Optional[dict],
    product_profile_id: str,
) -> dict:
    """Onboarding's repo-profile drafting step (unit D9, `tasks/03`, ADR 0096 §3) — the
    `run_interview`/`run_understanding` sibling, but **best-effort**: no LLM
    credentials configured, or no product-profile answers yet, skips this step rather
    than failing the onboard (`RepoOnboarder._finish` treats it the same way, matching
    the interview and doc-mirror steps). The caller only wires this in when the
    connection's stored `repo_profile` is already known to be empty (Step 7's "drafted
    once" guard); this function does not re-check that.

    Seeds section 1 from the `parts` ontology answer (unit U3, ADR 0140 §1 — the
    `repositories` answer ADR 0095 §2/§3 originally named, migrated forward by `0055`;
    matched by this connection's `remote_url` against each part's `repo_url`, falling
    back to the product-level `build_command`/`test_command` answer, which v3 no longer
    writes — the product-level fallback is now always empty, unchanged behavior for a
    v3-only profile), subtracts against the just-discovered doc mirror, and stores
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

    parts_answer = answers.get("parts")
    repositories_answer = [
        {
            "url": item.get("repo_url"),
            "role": item.get("role"),
            "build_command": item.get("build_command"),
            "test_command": item.get("test_command"),
        }
        for item in (parts_answer or [])
        if isinstance(item, dict) and item.get("repo_url")
    ]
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
