# Spec Plan: Orchestrator — Job Queue, Locking, Retry

**Status:** `built` · complete queue with locking and retry. The "nothing submits to it automatically" gap is **closed** — the ADO ticketing webhook, `SchedulerLoop`'s cron and the GitHub PR webhook all enqueue

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v2+ — ✅ fully built 2026-08-17
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md), [08-postgres-backend](../08-postgres-backend/spec-plan.md)
**Blocks:** [phase-4/03-scheduled-audit-runner](../../phase-4/03-scheduled-audit-runner/spec-plan.md)

---

## Problem

Three separate reliability gaps, one module:

1. **A real race.** `agent-cli serve`'s approval-resume path can run `apply_and_propose_patch()`
   from an HTTP handler at the same moment a CLI invocation runs the same function against the
   same checkout. Both do `git checkout -b` on one working tree. Racing them corrupts it.
2. **Zero retries on the default engine.** `ClaudeAgentSDKClient` — the default for every
   `agent-cli` command since the SDK switch — had no retry logic at all, so one transient
   subprocess hiccup failed an entire run.
3. **No queue.** Everything ran synchronously, so nothing could be scheduled, rate-limited,
   or capped per tenant.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Per-repo advisory lock | ✅ Built | `RepoLock` — atomic `os.mkdir()` inside `<repo>/.git`, so no `fcntl`/`msvcrt` platform branching |
| 2 | Lock wired into the single shared git-mutating choke point | ✅ Built | `apply_and_propose_patch()` — covers Code Correction, Feature Build, and approval-resume |
| 3 | Lock timeout returns a result, not an exception | ✅ Built | 5-minute wait → `CodeCorrectionResult(status="apply_failed")`; callers' contract unchanged |
| 4 | Generic exponential-backoff retry helper | ✅ Built | `retry_with_backoff()` — factored out of `UnifiedLLMClient`'s shape rather than duplicated |
| 5 | Retry wired into the default engine | ✅ Built | `ClaudeAgentSDKClient.call()`; new `AgentSDKConfig.max_retries`/`retry_delay` (3 / 2.0s) mirror `LLMConfig` |
| 6 | Job queue on the existing store | ✅ Built | `jobs` table via the same backend router — no Redis, no Celery, no cron dependency |
| 7 | Job lifecycle states | ✅ Built | `queued`→`running`→`succeeded`/`failed`/`timed_out`/`cancelled`, plus `paused` |
| 8 | Global concurrency limit | ✅ Built | `max_workers` |
| 9 | Per-tenant cap | ✅ Built | `max_per_tenant`; eligibility reads live `running` counts from the table, not an in-memory counter that desyncs across restarts |
| 10 | Per-job wall-clock timeout | ✅ Built | SIGTERM→SIGKILL escalation, shared `_terminate_process()` with cancellation |
| 11 | Pause / resume / cancel | ✅ Built | Cancel kills an actually-running subprocess within one poll interval |
| 12 | Runs in `serve` or standalone | ✅ Built | FastAPI lifespan, or headless `agent-cli worker` |
| 13 | Submission surfaces | ✅ Built | `agent-cli enqueue` (args passed through verbatim to avoid a second flag-mapping layer that would drift from argparse), `agent-cli jobs {list,show,pause,resume,cancel}`, `/api/jobs*` |
| 14 | Verified with real processes | ✅ Built | Concurrent multi-tenant execution, per-tenant capping, timeout kill, cancellation of a real PID — not just DB status transitions |
| 15 | **Anything that automatically submits** | ❌ Not built | Webhooks still run synchronously per request; no scheduler exists. The queue is complete and independently usable — the submitter is the gap |

---

## Functional Behavior

```
enqueue (CLI or API) → jobs table
JobWorkerPool polls
  → claim_next_job()  — eligible if under max_workers AND under max_per_tenant
  → run `agent-cli <action> <argv...>` as a subprocess
  → timeout → SIGTERM → SIGKILL
  → cancel_requested → same kill path, within one poll_interval
```

Args are passed through verbatim rather than reconstructed from a flag map — a second mapping
layer would drift from `agent_core/cli.py`'s actual argparse definitions.

---

## Contracts

- The lock is acquired inside the shared apply function, so no caller can forget it.
- Retry defaults mirror the legacy engine's, so switching engines doesn't change failure
  behavior.
- Per-tenant eligibility is computed from persisted state, so a pool restart cannot
  over-admit.

---

## Risks & Open Questions

- The queue has no producer. Until something submits, this is infrastructure with one manual
  entry point.
- Jobs shell out to `agent-cli`, so the queue's contract is a command line — versionless.
- `RepoLock` guards one checkout; nothing prevents two pools pointed at the same repo from
  different machines.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | A table and a poller — no queue technology introduced |
| **Simplicity** | One lock at one choke point; one retry helper for both engines |
| **Execution Enforcement** | Verified against real subprocesses, not mocked state transitions |

---

## Success Criteria

- [x] Concurrent apply attempts serialize instead of corrupting the tree
- [x] A transient SDK failure retries instead of failing the run
- [x] Per-tenant caps hold across a pool restart
- [x] Cancel kills a real running subprocess
- [ ] Something submits jobs automatically

---

## Review Notes

Two invariants: per-tenant eligibility must keep reading live counts from the table (an
in-memory optimization here would be a real bug), and nothing may call
`apply_and_propose_patch()` outside the lock.
