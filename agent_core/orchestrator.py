"""Orchestrator v1 — job queue, concurrency limits, retry/backoff, and a lifecycle
manager (start/pause/terminate/timeout), built against the wedge's actual shape rather
than an imagined multi-tenant scheduler.

Where each piece actually earns its keep:
- `retry_with_backoff()` / `ClaudeAgentSDKClient.call()` wiring: the default LLM engine
  had zero retry logic — one transient subprocess/network hiccup failed an entire run.
- `RepoLock`: `agent_monitoring/api.py`'s approval-resume path
  (`POST /api/approvals/{id}/approve` for a `code_correction_patch` item) runs
  `apply_and_propose_patch()` inside an HTTP request handler, and a separate `agent-cli
  correct`/`build` CLI invocation can run the exact same function against the exact same
  checkout at the same time — both do `git checkout -b <branch>` on the shared working
  tree. That's a real correctness bug, not a hypothetical one.
- `JobWorkerPool`: a background dispatcher (in `agent-cli serve`'s process — the only
  long-running process this wedge has) that runs queued `agent-cli` invocations as
  subprocesses, enforcing a global concurrency limit and a per-tenant cap (so one noisy
  tenant can't starve everyone else's runs), a hard wall-clock timeout/budget per job
  (kills the subprocess on expiry), and start/pause/resume/cancel lifecycle control. Jobs
  live in `agent_monitoring`'s existing SQLite/Postgres store (a `jobs` table, same
  backend-router pattern as `runs`/`approvals`) rather than a new queue technology — no
  Redis/Celery/cron dependency for a tool whose only durable process is `agent-cli serve`.
"""

import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def _extract_run_id_marker(stdout_text: str) -> Optional[str]:
    """Recover the run_id a job's subprocess produced from its captured output.

    `agent_monitoring/instrumentation.py::start_run_record` prints
    `AGENT_PLATFORM_RUN_ID:<id>` to stderr (merged into this captured stdout, see
    `_run_job`'s `subprocess.Popen(..., stderr=subprocess.STDOUT)`) — the only link
    between a queued job and the run its subprocess creates, since the two are
    otherwise independent rows written by independent processes. Takes the last match:
    a subprocess that starts more than one run record (e.g. onboarding) should link the
    job to the run it actually completed against, not the first one it happened to open."""
    matches = re.findall(r"AGENT_PLATFORM_RUN_ID:(\S+)", stdout_text)
    return matches[-1] if matches else None


def retry_with_backoff(
    fn: Callable[[], T],
    max_attempts: int = 3,
    base_delay: float = 2.0,
    exceptions: tuple = (Exception,),
    description: str = "operation",
) -> T:
    """Run `fn()`, retrying with exponential backoff on any of `exceptions`. Mirrors
    `agent_core/models/client.py::UnifiedLLMClient._call_with_retry`'s backoff shape
    (same doubling delay) so retry behavior is consistent across both LLM engines,
    without forcing a shared base class on two clients that otherwise have very
    different call mechanics (HTTP request vs. subprocess query)."""
    delay = base_delay
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except exceptions as exc:
            if attempt >= max_attempts:
                raise
            logger.warning(
                "%s failed (attempt %d/%d): %s — retrying in %.1fs...",
                description, attempt, max_attempts, exc, delay,
            )
            time.sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")  # loop always returns or raises


class RepoLockTimeout(RuntimeError):
    """Raised when a repo lock can't be acquired within the given timeout — another
    agent run is currently mutating this same repo checkout."""


class RepoLock:
    """Advisory, cross-platform per-repo lock serializing git-mutating operations
    (checkout/apply/commit/push) against the same working tree.

    Implementation: an atomic `os.mkdir()` inside `<repo_root>/.git` as the lock —
    `mkdir` is atomic on every platform Python targets (no `fcntl`/`msvcrt` platform
    branching needed), and living under `.git/` keeps it out of the tracked working
    tree and colocated with the repo it guards rather than a separate global lock
    directory that would serialize unrelated repos against each other.
    """

    def __init__(self, repo_root: Path, timeout_seconds: float = 300.0, poll_interval: float = 0.5):
        self.repo_root = Path(repo_root)
        self.lock_dir = self.repo_root / ".git" / "agent-platform.lock"
        self.timeout_seconds = timeout_seconds
        self.poll_interval = poll_interval
        self._acquired = False

    def acquire(self) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            try:
                os.mkdir(self.lock_dir)
                self._acquired = True
                return
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise RepoLockTimeout(
                        f"Could not acquire repo lock for {self.repo_root} within "
                        f"{self.timeout_seconds}s — another agent run appears to be "
                        f"mutating this repo (stale lock? remove {self.lock_dir} manually "
                        "if you're sure no run is actually in progress)."
                    )
                time.sleep(self.poll_interval)

    def release(self) -> None:
        if self._acquired:
            shutil.rmtree(self.lock_dir, ignore_errors=True)
            self._acquired = False

    def __enter__(self) -> "RepoLock":
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()


def _terminate_process(proc: "subprocess.Popen") -> None:
    """SIGTERM, escalating to SIGKILL if the process doesn't exit within 10s — used for
    both timeout and cancellation, since both need the same "stop this now" behavior."""
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            logger.error("Process %s did not exit even after SIGKILL", proc.pid)


class JobWorkerPool:
    """Background dispatcher for the `jobs` table (agent_monitoring/db.py) — polls for
    eligible queued jobs, runs each as an `agent-cli <action> <argv...>` subprocess, and
    enforces concurrency limits, a per-job timeout/budget, and cancellation.

    Runs inside `agent-cli serve`'s process (the only long-running process this wedge
    has) via `start()`/`stop()` on the FastAPI app's lifespan. A standalone `agent-cli
    worker` command also runs this loop directly for headless use without the HTTP API.
    """

    def __init__(
        self,
        max_workers: int = 2,
        max_per_tenant: int = 1,
        poll_interval: float = 1.0,
        agent_cli_command: str = "agent-cli",
        db_path: Optional[Path] = None,
    ):
        self.max_workers = max_workers
        self.max_per_tenant = max_per_tenant
        self.poll_interval = poll_interval
        self.agent_cli_command = agent_cli_command
        self.db_path = db_path
        self._stop_event = threading.Event()
        self._dispatch_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._dispatch_thread and self._dispatch_thread.is_alive():
            return
        self._fail_orphaned_jobs()
        self._stop_event.clear()
        self._dispatch_thread = threading.Thread(
            target=self._dispatch_loop, daemon=True, name="agent-platform-job-dispatcher"
        )
        self._dispatch_thread.start()
        logger.info(
            "Job worker pool started (max_workers=%d, max_per_tenant=%d)",
            self.max_workers, self.max_per_tenant,
        )

    def stop(self) -> None:
        self._stop_event.set()
        if self._dispatch_thread:
            self._dispatch_thread.join(timeout=5)

    def run_forever(self) -> None:
        """Blocking variant of start() — used by `agent-cli worker` (headless, no HTTP
        API) instead of a fire-and-forget background thread."""
        self._fail_orphaned_jobs()
        self._stop_event.clear()
        self._dispatch_loop()

    def _fail_orphaned_jobs(self) -> None:
        """Jobs a previous process left `running` would otherwise stay that way forever
        and keep counting against `max_per_tenant`, until that org's queue stops moving."""
        from agent_monitoring import db as monitoring_db

        conn = monitoring_db.get_connection(self.db_path)
        try:
            count = monitoring_db.fail_orphaned_jobs(conn)
        finally:
            conn.close()
        if count:
            logger.warning("Marked %d job(s) left running by a previous worker as failed", count)

    def _dispatch_loop(self) -> None:
        from agent_monitoring import db as monitoring_db

        while not self._stop_event.is_set():
            conn = monitoring_db.get_connection(self.db_path)
            try:
                job = monitoring_db.claim_next_job(conn, self.max_workers, self.max_per_tenant)
            finally:
                conn.close()

            if job:
                threading.Thread(
                    target=self._run_job, args=(job,), daemon=True,
                    name=f"agent-platform-job-{job['job_id'][:8]}",
                ).start()
            else:
                self._stop_event.wait(self.poll_interval)

    def _run_job(self, job: dict) -> None:
        from agent_monitoring import db as monitoring_db

        job_id = job["job_id"]
        job_org_id = job["tenant_id"]
        args = json.loads(job["args_json"])
        argv = args.get("argv", [])
        initiated_by = job.get("initiated_by")
        extra = ["--initiated-by", initiated_by] if initiated_by else []
        cmd = shlex.split(self.agent_cli_command) + [job["action"]] + extra + argv
        # The argv can carry a customer's request text (`plan --request …` on a replay), and
        # INFO here reaches App Insights (ADR 0260 §7): the action at INFO, the argv at DEBUG.
        logger.info("Job %s starting: %s", job_id, job["action"])
        logger.debug("Job %s argv: %s", job_id, " ".join(cmd))

        conn = monitoring_db.get_connection(self.db_path)
        try:
            try:
                # ADR 0153 §4: every job this pool launches runs on our servers, against a
                # customer's repo — the one marker `open_draft_pr` checks to refuse a
                # hosted PR. Never set on a developer's own `agent-cli` invocation.
                job_env = {**os.environ, "AGENT_PLATFORM_HOSTED_WORKER": "1"}
                # ADR 0191 §4 (unit R21): inject this org's platform-minted internal
                # admission credential at the same seam, per job, at dispatch — never a
                # human's PAT. One code path on failure: log it, record the reason on the
                # job row (advisory only — `complete_job` overwrites `error` on
                # completion), and start the job without the variable. A job whose action
                # never calls `require_admitted_packet` is unaffected; a gated one refuses
                # with the full ADR 0191 §6 diagnosis instead of crashing here.
                try:
                    from agent_monitoring import auth as monitoring_auth

                    job_env["AGENT_PLATFORM_PAT"] = monitoring_auth.resolve_internal_credential(
                        conn, job_org_id
                    )
                except Exception as exc:  # noqa: BLE001 — dispatch must not crash on this
                    reason = f"internal admission credential could not be resolved: {exc}"
                    logger.warning("Job %s (org %s): %s", job_id, job_org_id, reason)
                    conn.execute("UPDATE jobs SET error = ? WHERE job_id = ?", (reason, job_id))
                    conn.commit()
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=job_env
                )
            except Exception as exc:
                error = f"Failed to start subprocess: {exc}"
                monitoring_db.complete_job(conn, job_id, status="failed", error=error)
                _fail_queued_onboarding_state(conn, job, error)
                return

            monitoring_db.set_job_pid(conn, job_id, proc.pid)

            # Read stdout on a separate thread, as it fills, rather than waiting for
            # proc.communicate() at the end — the run_id marker (printed early, at
            # start_run_record time) needs to reach jobs.run_id while the job is still
            # 'running', not only once it completes, or the merged activity feed
            # (phase-d/05) shows the in-flight job and its already-created run as two
            # disconnected rows for the entire time the subprocess is executing. A
            # second connection because SQLite connections aren't safe to share across
            # threads with the main polling loop's `conn`.
            stdout_lines: List[str] = []
            run_id_holder: dict = {"value": None}

            def _read_stdout() -> None:
                assert proc.stdout is not None
                reader_conn = monitoring_db.get_connection(self.db_path)
                try:
                    for line in proc.stdout:
                        stdout_lines.append(line)
                        # ADR 0260 §7: the per-call model line is the one thing in a job's
                        # output worth keeping on success, so it reaches this process's log.
                        if "llm_call provider=" in line:
                            logger.info("Job %s %s", job_id[:8], line.rstrip())
                        if run_id_holder["value"] is None:
                            found = _extract_run_id_marker(line)
                            if found:
                                run_id_holder["value"] = found
                                monitoring_db.set_job_run_id(reader_conn, job_id, found)
                finally:
                    reader_conn.close()

            reader_thread = threading.Thread(
                target=_read_stdout, daemon=True, name=f"agent-platform-job-{job_id[:8]}-stdout"
            )
            reader_thread.start()

            timeout_seconds = job.get("timeout_seconds") or 1800
            deadline = time.monotonic() + timeout_seconds
            status: Optional[str] = None
            error: Optional[str] = None

            while proc.poll() is None:
                current = monitoring_db.get_job(conn, job_org_id, job_id)
                if current and current["status"] == "cancel_requested":
                    _terminate_process(proc)
                    status = "cancelled"
                    break
                if time.monotonic() >= deadline:
                    _terminate_process(proc)
                    status = "timed_out"
                    error = f"Job exceeded timeout_seconds={timeout_seconds}"
                    break
                time.sleep(self.poll_interval)

            reader_thread.join(timeout=15)
            stdout_text = "".join(stdout_lines)

            if status is None:
                status = "succeeded" if proc.returncode == 0 else "failed"
                if status == "failed" and not error:
                    error = stdout_text[-4000:] or f"exit code {proc.returncode}"

            monitoring_db.complete_job(conn, job_id, status=status, error=error, run_id=run_id_holder["value"])
            if status == "failed":
                _fail_queued_onboarding_state(conn, job, error)
            logger.info("Job %s finished: %s", job_id, status)
        finally:
            conn.close()


def _fail_queued_onboarding_state(conn, job: dict, error: Optional[str]) -> None:
    """phase-b/40 VD2: an `onboard-repo` job that failed before the onboard wrote its own
    state would leave the checklist at `queued` forever. Only a checklist still `queued`
    for *this* job is rewritten; one the job already moved to running/succeeded/failed is
    left alone. The error is git-redacted — the checklist renders it straight to the UI."""
    from agent_core.git_redaction import redact_git_output
    from agent_monitoring import db as monitoring_db

    if job.get("action") != "onboard-repo":
        return
    try:
        argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        connection_id = argv[argv.index("--connection-id") + 1]
    except (ValueError, IndexError):
        return
    org_id = job["tenant_id"]
    repo = monitoring_db.get_repo_connection(conn, org_id, connection_id)
    try:
        state = json.loads((repo or {}).get("onboarding_state") or "")
    except ValueError:
        return
    if not isinstance(state, dict) or state.get("status") != "queued" or state.get("job_id") != job["job_id"]:
        return
    state.update({
        "status": "failed",
        "error": redact_git_output(error or "The onboarding job failed before it started.")[-500:],
    })
    monitoring_db.update_repo_connection_onboarding_state(conn, org_id, connection_id, json.dumps(state))


class DigestScheduler:
    """Background dispatcher for digest-frequency notification email (Phase D spec 08,
    task 02; [ADR 0023](../docs/decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)).
    Structurally identical to `JobWorkerPool` above — a daemon thread with a
    `threading.Event`-gated sleep loop, started/stopped from the same `agent-cli serve`
    FastAPI lifespan — deliberately not shared as a base class with `JobWorkerPool` since
    the two trigger on different things (queue availability vs. wall-clock interval), not
    a new service, process, or scheduling dependency.
    """

    def __init__(self, interval_seconds: float = 3600.0, db_path: Optional[Path] = None):
        self.interval_seconds = interval_seconds
        self.db_path = db_path
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="agent-platform-digest-scheduler"
        )
        self._thread.start()
        logger.info("Digest scheduler started (interval_seconds=%.0f)", self.interval_seconds)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        from agent_monitoring import db as monitoring_db
        from agent_monitoring.notifications import run_digest_pass

        while not self._stop_event.is_set():
            conn = monitoring_db.get_connection(self.db_path)
            try:
                run_digest_pass(conn)
            except Exception:
                logger.exception("Digest pass failed")
            finally:
                conn.close()
            self._stop_event.wait(self.interval_seconds)


def enqueue_job(
    action: str,
    argv: List[str],
    org_id: str = "local",
    priority: int = 0,
    timeout_seconds: int = 1800,
    db_path: Optional[Path] = None,
    initiated_by: Optional[str] = None,
) -> str:
    """Submit a job to the queue — doesn't require `agent-cli serve` (or any worker) to
    be running to *submit*; the job just sits `queued` until a JobWorkerPool picks it up.
    `argv` is the exact CLI args that would follow `agent-cli <action>` from a terminal
    (e.g. `["--local", "--repo-path", "/path/to/repo"]` for `agent-cli impact --local
    --repo-path /path/to/repo`) — passed through verbatim rather than re-derived from a
    second flag-mapping layer that would drift from agent_core/cli/_main.py's actual argparse
    definitions. `org_id` defaults to "local" — a caller-level convenience, not the
    banned unscoped default: agent_monitoring.db.create_job's own org_id has no default
    and every call below supplies one explicitly."""
    from agent_monitoring import db as monitoring_db

    conn = monitoring_db.get_connection(db_path)
    try:
        return monitoring_db.create_job(
            conn,
            org_id,
            action=action,
            args_json=json.dumps({"argv": argv}),
            priority=priority,
            timeout_seconds=timeout_seconds,
            initiated_by=initiated_by,
        )
    finally:
        conn.close()
