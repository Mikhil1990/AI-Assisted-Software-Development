# Spec Plan: Pages learn of changes by push, not pull

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U55** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0265](../../../../decisions/0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md) (the org change stream, the frame, the fallback, the pages) ·
[0266](../../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md) (`change_log` written by triggers; K1/N9) ·
[0264](../../../../decisions/0264-a-refresh-that-fails-keeps-the-page-the-person-is-reading.md) (`usePoll`, "Reconnecting…") ·
[0028](../../../../decisions/0028-migrations-run-once-per-process-not-per-connection.md) (DB off the event loop) ·
[0007](../../../../decisions/0007-storage-backend-router.md) (both backends in lockstep) ·
[0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (org scope).
**Status:** `partial` · 2026-10-12 · unit U55 · decisions closed 2026-10-12 (read-back of request 12 #1–#10 ✓ 2026-10-12) · **both sessions built, uncommitted, migration 0074** (session A `tasks/01`–`03`; session B `tasks/04`–`05` — `change_log` + 33 triggers on both backends, the stream reads it, pruning, map/workflow/deployment docs) · no new test. Criteria verified on a local stack (scratch SQLite, real `uvicorn`, `curl`, Playwright); the migration and triggers also on a throwaway Postgres 16 with plain SQL (request 12 #10). **Open:** the owner's demo (A8, waits for a deploy the owner asks for). **Not verified:** Postgres under a running `serve` (SQL level only), SMB timing, more than one instance, the full `uv run pytest` (owner; baseline 691)
**Request:** [12-pages-learn-of-changes-by-push](../../../requests/12-pages-learn-of-changes-by-push/request.md)
**Stream:** `frontend-ux`.
**Evidence:** [request 12 evidence.md](../../../requests/12-pages-learn-of-changes-by-push/evidence.md) · **Contract:** [contract.md](../../../requests/12-pages-learn-of-changes-by-push/contract.md) C1–C11, A1–A8.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-org-change-stream.md) → [`tasks/02`](tasks/02-one-change-channel-per-tab.md) → [`tasks/03`](tasks/03-the-three-pages-move-to-the-stream.md) | none | `GET /api/changes/stream` on the interim source (VD4); one `EventSource` per tab; the request page, the checklist and the Product job update from the stream and poll only on error |
| **B** | [`tasks/04`](tasks/04-the-change-record-written-by-triggers.md) → [`tasks/05`](tasks/05-docs-map-and-deployment-note.md) | `0074` | `change_log` + triggers on both backends; the stream reads it; pruning; map, workflow and deployment docs |

Order is strict: A → B, and inside each group in file order. Each task file's Evaluation Criteria are
verified in full before the next starts. Session A leaves a working, shippable state on its own (Tier 1).
**Test baseline:** 691 (CLAUDE.md §8). No new test (VD10). Related tests at the end only.

---

## Problem

Three pages learn of changes by polling: the request page every 3 s (`Dossier.tsx:3313`), the repo
checklist every 2 s from two pollers (`product/onboarding.tsx:183`, `Product.tsx:319`), the Product job
every 2 s through a `setInterval` that swallows errors (`Product.tsx:335`). Every tab pays those reads, and
a change waits for the next tick. The only stream (`/api/activity/stream`) is keyed by activity filters and
diffs status only. Job subprocesses write the database themselves, there is no write choke point, and no
table has a change key ([evidence](../../../requests/12-pages-learn-of-changes-by-push/evidence.md)).

## Goal and non-goals

**Goal.** An open request page, repo checklist or Product job view updates within 2 s of a write by any
process, without polling while the stream is open, and falls back to ADR 0264's poll when it is not.

**Non-goals.** The four held-open model buttons. Waiting-for-org, run strips, the activity feed. Postgres
`LISTEN/NOTIFY`. Any change to `agent_core/orchestrator.py`. Any new env var or dependency. Data in the frame.

## Decisions Required Before Implementation

None open. Owner answers: scope (#4) → VD1; writer (#5) → ADR 0266; tests (#6) → VD10; two sessions (#7) → VD11.

## Verified Decisions

**VD1 — Real push, client first (#4).** Session A builds the stream, the client channel and the three
pages on an interim source; session B adds the change record and swaps the source. The frame never changes.

**VD2 — The route.** `GET /api/changes/stream`, `async`, org from `get_identity`. A module-level registry
inside `create_app` holds one `_ChangeStreamLoop` per `org_id`, started by the first subscriber and
cancelled when the last leaves — the same lifecycle as `_get_activity_loop` (`_app.py:4232`). Tick 1 s.
Every DB read through `asyncio.to_thread`.

**VD3 — The frame.** `event: change`, `id: <version>`, `data: {"kind": "request"|"repo"|"job", "key": "<id>"|"", "version": <int>}`.
One frame per changed `(kind, key)` per tick. First frame `retry: 3000`; `: keep-alive` every 10 s; headers
`Cache-Control: no-cache`, `X-Accel-Buffering: no`. A ring buffer of 100 frames serves `Last-Event-ID`
replay; an id outside it gets one `event: reset` (data `{}`).

**VD4 — The interim source (session A only).** Each tick the loop reads, for its org, through existing
store functions only: `list_repo_connections` (`id`, `onboarding_state`), `list_jobs` (`job_id`, `status`),
`list_approvals` (`id`, `status`, `decision`), and `list_open_dossiers` (`id`, `status`,
`sections_json`; `db_sqlite.py:2032`). It keeps a hash per `(kind, key)`; a changed hash emits a frame;
an approval change emits `request` with an empty key. `version` is the loop's own counter. No new store
function, no migration. Session B deletes this source whole.

**VD5 — The client channel.** `api.ts::subscribeToChanges(onFrame, onState)` holds one module-level,
ref-counted `EventSource` per tab, closed 5 s after the last subscriber — the shape of `subscribeToActivity`
(`api.ts:969`–`:1045`). `onState` reports `live` | `down`. One hook, `hooks/useLiveRead.ts`:
`useLiveRead(read, match, active, fallbackMs)` — calls `read()` when a frame matches (`match(kind, key)`;
an empty key matches every page of that kind) or on `reset`; while `live` it does not poll; while `down` it
runs `usePoll(read, active, fallbackMs)` unchanged.

**VD6 — Pages.** Request page: `match = kind "request" and (key === id or key === "")`, fallback 3000.
Checklist: `onboarding.tsx` owns the only reader, `match = kind "repo" and key === connection id`, fallback
2000; the `usePoll` at `Product.tsx:319` is removed. *(Amended 2026-10-12, session A, request 12 #8: `Product.tsx:319` is not removed — it feeds the five steps and the parts tree, and the checklist hook is mounted only on the Repositories tab. It moves to `useLiveRead` with `match = kind "repo" and key is one of the product's repo ids`, fallback 2000, active while any repo is queued or running.)* Product job: the `setInterval` at `Product.tsx:335` is
replaced by `useLiveRead` with `match = kind "job" and key === job id`, fallback 2000, and a read error
shows the page's existing error line instead of being swallowed.

**VD7 — Instances.** Built for any number of web instances; the live count is not verified (owner, Azure).

**VD8 — Keep-alive and idle limit.** 10 s keep-alive. `07-deployment-view.md` gains one sentence on App
Service's 230 s idle limit. No env var.

**VD9 — Retention.** Session B: the loop deletes `change_log` rows with `changed_at` older than 1 hour,
at most once a minute per process. A `Last-Event-ID` below the oldest kept `seq` gets `reset`.

**VD10 — Tests (#6).** No new tests. Related existing tests run once at the end of each session:
`grep -rl "<changed module>" tests` then `uv run pytest <those files>`; front end `npm run build` and
`npx vitest run src/pages/Dossier.test.tsx` (its 4 failures are pre-existing, phase-b/97 — report, do not fix).

**VD11 — Two sessions (C11).** A migration plus its store, route and SPA fan-out is the heavy half
(CLAUDE.md §2); one migration, in session B only.

**VD12 — A run session with no request writes no row** *(added 2026-10-12, session B, request 12 #9)*. The
`sessions` triggers fire only when `dossier_id IS NOT NULL`; ADR 0266 §3's key for `sessions` is the request id,
and such a session is shown on no request page.

## Existing System Fit

- Framing, lifecycle and buffer copy `_ActivityStreamLoop` (`_app.py:4095`) — do not change that class.
- `usePoll` (`hooks/usePoll.ts:10`) is reused unchanged as the fallback.
- Migration pattern: `0014_org_member_roles.py` (dialect branch).
- Map rows: `map/05-surface-map.md:166` (activity stream, "no pub/sub"), plus a new row for the route.

## Review Notes — regressions that pass a naive reading of the criteria

1. **Two pollers left.** Removing the poller in `onboarding.tsx` instead of `Product.tsx:319` passes "one
   poller" but leaves the checklist component without live reads. VD6 names which one goes. *(Amended 2026-10-12,
   request 12 #8: neither goes — both move to `useLiveRead`; deleting `Product.tsx:319` freezes the Overview steps.)*
2. **An empty key ignored.** An approval change has `key ""`. A page that matches only `key === id` never
   sees a teammate's decision — the scenario's second half fails while the repo half passes.
3. **Polling while live.** A hook that starts `usePoll` and also listens passes "updates within 2 s" while
   doubling the reads. A3 counts requests in an idle window.
4. **Blocking the event loop.** A `conn.execute` outside `asyncio.to_thread` works on a laptop and stalls
   every request on SMB (ADR 0028).
5. **One backend only.** SQLite triggers pass every local check; Postgres functions not written break
   ADR 0007 silently. Task 04 greps both.
6. **Org leak.** The loop key is `org_id` from identity, never a query parameter.
7. **Triggers in a later migration.** A table added to the request page later needs its trigger; task 05
   writes that in the map row.
8. **Interim source left behind.** Session B deletes VD4's hashing whole; a grep proves it.

## Files and map rows Mode B must edit

Session A: `agent_monitoring/api/_app.py`; `frontend/src/api.ts`; new `frontend/src/hooks/useLiveRead.ts`;
`frontend/src/pages/Dossier.tsx`, `pages/Product.tsx`, `pages/product/onboarding.tsx`.
Session B: new `agent_monitoring/migrations/versions/0074_change_log.py`; `_app.py` (source swap, prune);
`map/05-surface-map.md`, the data-contract and runtime-flow rows in `map/`, `docs/architecture/07-deployment-view.md`,
`docs/architecture/workflows/01-repo-and-product-brain.md` and `02-persona-work-cycle.md` where they name a poll.
Session B also adds two store functions, both backends in lockstep, re-exported by `db.py` as every other:
`list_changes_since(conn, org_id, seq)` and `prune_changes(conn, older_than_iso)`.

## Constitutional Alignment — contradiction check (2026-10-12)

- N17: this spec was written in a Mode A session; no code.
- K1/N9: ADR 0266 carries the seam and the new table. K7: VD10. K8/N18: no commit, no branch.
- ADR 0068 binds observability only; this loop reads the app's own database.
- ADR 0264 §1 amended by ADR 0265 §5, not contradicted.
