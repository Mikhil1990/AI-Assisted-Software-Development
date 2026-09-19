"""Scheduled Audit Runner (Phase 4 spec 03, task 02) — the shared cron/timer trigger
Case 6 (Compliance & Architecture Audit) and Case 7 (Infra & Messaging Digest) both
depend on. A schedule (`agent_monitoring/migrations/versions/0012_schedules.py`) is a
(cron, action, argv) triple; `SchedulerLoop` wakes on `poll_interval`, and for every
enabled schedule whose next cron slot (computed from `last_fired_at`, or `created_at` if
it has never fired) is at or before now, submits via `agent_core.orchestrator.enqueue_job`
— the same job queue every other job source uses. A tick never executes a job directly
(Verified Decision — see spec-plan.md and tasks/02-scheduler-loop.md): the only side
effect is a `jobs` row, so the queue's existing per-tenant/global concurrency caps still
apply to scheduled work exactly as they do to manually-submitted jobs.

Catch-up after downtime is skip-to-next-future-slot, not backfill (Verified Decision 2):
`last_fired_at` only records when a schedule last fired, and each tick recomputes the
next slot from that recorded value, so a schedule that missed slots while the process was
down simply resumes at its next future slot rather than firing once per missed slot.
"""

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from croniter import croniter

logger = logging.getLogger(__name__)


def next_fire_after_last(schedule: dict) -> datetime:
    """The next cron slot after a schedule's last recorded firing (or its creation, if it
    has never fired). Public — also used by `agent_monitoring/api.py`'s schedule routes
    (Task 04) to surface `next_fire_at` in the SPA, so the UI shows the same value this
    loop actually acts on rather than a client-side re-derivation that could drift."""
    base_str = schedule["last_fired_at"] or schedule["created_at"]
    base = datetime.fromisoformat(base_str)
    return croniter(schedule["cron"], base).get_next(datetime)


def run_scheduler_pass(conn, now: datetime, db_path: Optional[Path] = None) -> int:
    """One tick: enqueue a job for every enabled schedule whose next cron slot is due,
    applying its overlap policy against the job `last_job_id` points at. Returns the
    number of jobs enqueued. Called directly by tests (no real clock wait) and by
    `SchedulerLoop`'s periodic thread.

    Disabled 2026-09-20 (product decision): scheduled execution is off. No schedule —
    existing or added later via `agent-cli schedules add` or the API — may enqueue a
    job. Returns 0 unconditionally without reading the schedules table."""
    return 0
    from agent_core.orchestrator import enqueue_job
    from agent_monitoring import db as monitoring_db

    fired = 0
    for schedule in monitoring_db.due_schedules(conn, now.isoformat()):
        if next_fire_after_last(schedule) > now:
            continue

        tenant_id = schedule["tenant_id"]
        policy = schedule["overlap_policy"]
        last_job_id = schedule["last_job_id"]

        if last_job_id and policy != "queue":
            last_job = monitoring_db.get_job(conn, tenant_id, last_job_id)
            if last_job and last_job["status"] in ("queued", "running", "cancel_requested"):
                if policy == "skip":
                    continue
                if policy == "cancel_previous":
                    monitoring_db.cancel_job(conn, tenant_id, last_job_id)

        args = json.loads(schedule["args_json"])
        job_id = enqueue_job(
            schedule["action"],
            args.get("argv", []),
            tenant_id,
            timeout_seconds=schedule["timeout_seconds"],
            db_path=db_path,
        )
        monitoring_db.mark_schedule_fired(conn, schedule["schedule_id"], job_id, now.isoformat())
        fired += 1

    return fired


class SchedulerLoop:
    """Background dispatcher for `schedules` rows (ADR 0023's digest scheduler, done
    for the structurally identical `DigestScheduler`, is the precedent this mirrors) — a
    daemon thread with a `threading.Event`-gated sleep loop, started/stopped from the
    same `agent-cli serve` FastAPI lifespan that already starts/stops `JobWorkerPool` and
    `DigestScheduler`. Deliberately not shared as a base class with either: all three
    trigger on different things (queue availability, a fixed digest interval, and now
    per-schedule cron slots)."""

    def __init__(self, poll_interval: float = 60.0, db_path: Optional[Path] = None):
        self.poll_interval = poll_interval
        self.db_path = db_path
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        # Disabled 2026-09-20 (product decision) — run_scheduler_pass is a no-op, so the
        # polling thread is never started. stop() stays safe to call for existing callers.
        logger.info("Scheduler loop disabled — scheduled execution is off")
        return

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def run_forever(self) -> None:
        """Blocking variant of start() — used by `agent-cli worker` (headless, no HTTP
        API) instead of a fire-and-forget background thread."""
        # Disabled 2026-09-20 (product decision) — see start(); returns immediately.
        logger.info("Scheduler loop disabled — scheduled execution is off")
        return

    def _loop(self) -> None:
        from agent_monitoring import db as monitoring_db

        while not self._stop_event.is_set():
            conn = monitoring_db.get_connection(self.db_path)
            try:
                run_scheduler_pass(conn, datetime.now(timezone.utc), db_path=self.db_path)
            except Exception:
                logger.exception("Scheduler pass failed")
            finally:
                conn.close()
            self._stop_event.wait(self.poll_interval)
