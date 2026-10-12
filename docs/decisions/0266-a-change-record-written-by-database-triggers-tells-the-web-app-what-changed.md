# 0266. A change record written by database triggers tells the web app what changed

**Status:** Accepted
**Date:** 2026-10-12
**Stream:** `frontend-ux`
**Request:** [12-pages-learn-of-changes-by-push](../constitution/requests/12-pages-learn-of-changes-by-push/request.md) (statements #1, #4, #5)
**Seams:** K1 (`agent_monitoring/db.py` and both backends, lockstep per [ADR 0007](0007-storage-backend-router.md)); N9 (a new store-level table read as a change feed)

## Problem

The owner first saw pull→push as one `/tech-change` (#1). The review showed it is not
([evidence](../constitution/requests/12-pages-learn-of-changes-by-push/evidence.md)):

- Job subprocesses write the database themselves (`orchestrator.py:273`). The checklist is
  written there. The web process never sees those writes.
- There is no write choke point: `db.py` only picks a backend, and about 318 call sites commit on
  their own connections.
- No table the pages show has an `updated_at` or a version. Production is SQLite on SMB, not WAL,
  with no change signal; Postgres is not used in production.

So the server cannot know a row changed except by reading it again, and a status diff misses
every change that leaves a status the same.

## Decision

1. **One table, `change_log`**: `seq` (integer, auto-increment, primary key), `org_id` (text),
   `kind` (`request` | `repo` | `job`), `key` (text, may be empty), `changed_at` (text, UTC ISO).
   Index on `(org_id, seq)`. `seq` is the version [ADR 0265](0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md) sends.
2. **The database writes it.** AFTER INSERT, UPDATE and DELETE triggers insert one row in the same
   transaction as the change, so a write from any process, any connection and any instance is
   recorded. No Python write path changes, and `agent_core/orchestrator.py` does not change.
3. **What each trigger writes.**

   | Table | `kind` | `key` |
   |---|---|---|
   | `dossiers` | request | `id` |
   | `dossier_learnings`, `dossier_notes`, `feature_scores`, `sessions`, `dossier_persona_delegations` | request | `dossier_id` |
   | `packets` where `subject_type = 'dossier'` | request | `subject_id` |
   | `approvals`, `recommendations` | request | empty — the link to a request is a server rule (`dossier_gate_approvals`), not a column |
   | `repo_connections` | repo | `id` |
   | `jobs` | job | `job_id` |

   `org_id` comes from the row's `tenant_id` or `org_id`; `dossier_persona_delegations` looks it
   up from `dossiers`. On DELETE the trigger reads `OLD`.
4. **Both backends, one migration.** SQLite triggers and Postgres trigger functions are written in
   the same migration, branched on the dialect (the `0014` pattern). No other migration in that
   session.
5. **Retention 1 hour.** The stream loop deletes rows older than 1 hour once a minute. A client
   behind the oldest row gets `event: reset` (ADR 0265 §3).
6. **The stream reads it.** Each org loop reads `SELECT … FROM change_log WHERE org_id = ? AND seq
   > ?` once per tick. This replaces ADR 0265 §7's interim source.

## Rejected

- **A wrapper on `get_connection`.** It cannot tell which row changed, and a writer that opens its
  own connection skips it.
- **An `updated_at` or version column per table.** Misses deletes and child tables; needs every
  table touched and every writer changed.
- **An in-process bus.** Never sees subprocess writes; breaks with a second instance.
- **Postgres `LISTEN/NOTIFY`.** Production is SQLite. Kept as a candidate accelerator.
- **SQLite `update_hook` / `data_version`.** Per connection, and the writer is another process.

## Consequences

- Every write to the listed tables costs one more insert in its transaction.
- The design holds for any number of web instances, because each reads the same table. The live
  instance count is not verified; the owner checks it in Azure.
- A new table added to what a page shows needs its trigger in a later migration; the spec's Review
  Notes name that.
- Map rows change: the data-contract row for `change_log`, the module edge, and map/05.
- Spec [phase-b/99](../constitution/specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) tasks/04.
