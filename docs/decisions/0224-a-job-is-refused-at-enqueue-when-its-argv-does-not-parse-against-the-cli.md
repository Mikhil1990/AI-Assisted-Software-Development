# 0224. A job is refused at enqueue when its argv does not parse against the CLI

**Status:** Accepted — owner ruling 2026-09-28 (code-lane session, two decisions: where the check
lives, and fail-loud on refusal).
**Date:** 2026-09-28
**Extends:** [ADR 0007](0007-storage-backend-router.md) (the `agent_monitoring/db.py` router is the one
store facade both backends sit behind).

## Context

On 2026-09-28 a signed §12 enqueued `plan --phase design --analysis-packet-id … ` with no `--request`,
and `_cmd_plan_against` (`agent_core/cli/plan_build.py`) rejected it on every run — a job **born dead**
that only failed ~8s later, silently, in the queue. That instance is fixed (the guard exempts the
design phase). This ADR is about the class: nothing checked a job's argv against the real `agent-cli`
parser before its row was written.

Job rows are written from ~23 places: 13 sites calling `db.create_job(conn, …)` directly in
`agent_monitoring/api/_app.py` and `_helpers.py`; ~9 through `agent_core.orchestrator.enqueue_job`
(the `_helpers` approval paths, the schedule `run-now` route, `agent-cli enqueue`, the scheduler);
and the hosted webhook egress `_webhook_queue.enqueue_webhook_job` → `hosted_client.post_job` →
`POST /api/jobs`. **Every one of them ends at `db.create_job`.**

## Decision

1. **The check lives in the `agent_monitoring/db.py` facade's `create_job`** — the one function every
   job row passes through, above both backends. It dry-parses the exact command the worker will run
   (`agent-cli <action> [--initiated-by X] <argv>`, the shape `JobWorkerPool._run_job` builds; the
   action *is* the subcommand name, no mapping table) and refuses the row before it exists.
   - **Rejected: consolidate the 13 direct sites onto `enqueue_job` first.** Each of those sites
     writes on a connection its request already holds, several dedupe against queued jobs on that
     same connection, and all pass `initiated_by`; `enqueue_job` opens its own connection and takes
     no `initiated_by`. The move would change transactional and attribution behaviour — not a
     refactor — and buys nothing the facade doesn't already give.
   - **Rejected: validate only at `POST /api/jobs`.** Misses every in-process enqueue — most of them.
   - The hosted `post_job` egress needs no separate hosted-worker check: it lands on `POST /api/jobs`
     → `db.create_job` on the receiving side.
2. **`agent_core/cli/_main.py` splits `build_parser()` out of `main()`** — the parser is constructed
   in exactly one place. `validate_job_argv(action, argv, initiated_by)` parses against a private,
   once-built copy whose parsers raise instead of printing and `sys.exit`-ing (per instance — no
   process-wide stderr redirect in the threaded server), and raises `InvalidJobArgv` carrying
   argparse's own message.
3. **Refusal is loud.** `db.create_job` logs `job refused at enqueue: invalid argv for …` (distinct from
   any other enqueue failure) and re-raises. `POST /api/jobs` turns it into **`422`**. An in-request
   site lets it surface as the request's error; the sites already wrapped best-effort (the
   `compile-skills` and `write-session-digest` enqueues) keep their log-and-continue.
4. **New module edge:** `agent_monitoring.db` → `agent_core.cli._main` (`validate_job_argv`,
   `InvalidJobArgv`), **lazy, inside `create_job` only**, so importing the store never imports the CLI.

## What this does not catch — stated plainly

It catches what argparse is configured to reject: an unknown action, an unknown or renamed flag, a
bad `choices=` value, an argparse-declared `required=True` or mutual-exclusion violation.

**It would not have caught the §12 bug.** `--request` / `--request-file` / `--from-ticket` are a
*non-required* mutually-exclusive group in argparse; the requirement is a hand-written `if/elif/else`
inside `_cmd_plan_against`. Any precondition a command checks in its own body is invisible to a
dry parse. That residual class is the follow-up **"argparse-level validators for hand-written CLI
preconditions"** in [`docs/status/backlog.md`](../status/backlog.md) — a separate, larger design
conversation, not built here.

## Consequences

- A job whose argv would exit 2 in the worker now never gets a row; the caller sees why, at once.
- A CLI flag rename that forgets a server enqueue site now fails at that site's first call instead of
  quietly in the queue.
- Parser construction is paid once per process (`lru_cache`), not per enqueue.
- Any caller — including a test — that writes a job row with a placeholder argv through
  `db.create_job` now raises; stub `create_job` / `enqueue_job` instead, as the existing tests do.
