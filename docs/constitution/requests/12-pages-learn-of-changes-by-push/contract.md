# Contract — request 12

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-12 · **Statements covered:** #1–#6 (all dispositioned in statements.md)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | Real push (Tier 2), client first: the stream, its event contract and the three pages come first on an interim server source; then a database change record replaces that source. Same client contract both ways. | #4; evidence KNOWN (job subprocesses write the DB) | Tier 1 only — misses any change that leaves a status unchanged; Tier 2 with no staged client — nothing working until the migration lands | ADR 0265 |
| C2 | One table `change_log` (`seq`, `org_id`, `kind`, `key`, `changed_at`), written by AFTER INSERT/UPDATE/DELETE triggers on both backends in one migration (`0074`). `seq` is the version. | #5; evidence KNOWN (no change key, no write choke point, ~318 call sites) | A Python wrapper on `get_connection` — cannot tell which row changed and misses any writer that opens its own connection; an `updated_at` column per table — misses deletes and child tables | ADR 0266 |
| C3 | Kinds and keys: `request` (key = dossier id where the row carries it; key empty for `approvals` and `recommendations`, which link to a request only through a server rule), `repo` (key = repo connection id), `job` (key = job id). | evidence KNOWN (table links) | Mapping approvals to a request inside the trigger — duplicates `dossier_gate_approvals` in SQL, two dialects | ADR 0266 |
| C4 | One new route `GET /api/changes/stream`, scoped by the caller's org, one shared loop per org, tick 1 s. Frame: `event: change`, data `{kind, key, version}` only; the page re-reads through its existing route. `event: reset` when `Last-Event-ID` is older than the oldest kept row. | evidence KNOWN (activity key does not fit; ADR 0067) | New event types on `/api/activity/stream` — its loop is keyed by five filters, not by org | ADR 0265 |
| C5 | One `EventSource` per tab for changes, shared by every page. While it is open the page does not poll; on error it falls back to `usePoll` and shows "Reconnecting…" (ADR 0264). | ADR 0264; `useActivityFeed` pattern | A slow safety poll while live — doubles reads for no signal | VD |
| C6 | In scope: request page, repo checklist (one poller, the doubled one removed), Product understanding job (the swallowed-error `setInterval` removed). Waiting-for-org, run strips and the activity feed stay as they are. | evidence SCENARIO TODAY | Waiting-for-org on push — there is no org yet | VD |
| C7 | The design must hold for any number of web instances; it does, because every instance reads the same table. The live count is not verified (owner, Azure). | evidence UNKNOWN | An in-process bus — breaks at two instances and never sees subprocess writes | ADR 0266 |
| C8 | Keep-alive stays 10 s; the 230 s App Service idle limit is written into `07-deployment-view.md`. No new env var, no new dependency. | evidence KNOWN/UNKNOWN; ADR 0264 | — | VD |
| C9 | `change_log` keeps 1 hour. The stream loop deletes older rows once a minute. A reconnect older than the oldest row gets one `reset` and re-reads. | — | Keeping rows forever — unbounded growth on SMB | VD |
| C10 | No new tests; related existing tests run once at the end. Proof is scratch SQLite, an `agent-cli` subprocess write, a real `uvicorn` and Playwright. | #6; K7 | — | VD |
| C11 | Mode B runs as two sessions: A = tasks 01–03 (no migration; the pages work on the interim source), B = tasks 04–05 (migration `0074`). | CLAUDE.md §2 (a migration plus its fan-out is the heavy half) | One session — the migration would ship unverified | VD |

## Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/99 tasks/01 | the server can tell an open page what changed | A1 | `curl -N` on `/api/changes/stream` with a session cookie shows `retry: 3000`, a `: keep-alive` within 11 s, and one `event: change` with `{"kind":"repo",…}` within 2 s of a checklist write | curl on a local `uvicorn`, scratch SQLite |
| tasks/02 | one live channel per tab | A2 | Two pages subscribed in one tab open exactly 1 `EventSource` to `/api/changes/stream` | Playwright network log |
| tasks/03 | "the checklist updates without me waiting on a timer"; "see a teammate's decision appear" | A3 | With the stream open: 0 requests to the checklist route or `/api/dossiers/{id}` in a 10 s idle window; a change appears ≤ 2 s after its write | Playwright on a local stack |
| tasks/03 | the stream cut | A4 | Stream blocked: the page keeps its data, shows "Reconnecting…", polls; unblocked: polling stops | Playwright route block |
| tasks/04 | push from every writer | A5 | An `agent-cli` subprocess write to `repo_connections` gives exactly one `change_log` row and one `event: change` | scratch SQLite + `curl -N` |
| tasks/04 | nothing missed | A6 | A write that leaves `status` unchanged (a dossier note) still emits `event: change` for that request | scratch SQLite + `curl -N` |
| tasks/05 | the docs say what is true | A7 | `grep -n "no pub/sub" docs/constitution/product/map/05-surface-map.md agent_monitoring/api/_app.py` prints nothing | grep |
| tasks/05 | the scenario | A8 | Walk (1)–(3) on app.vyomgrid.com after the owner's deploy | owner demo |

## Out of scope

- The four held-open model buttons (ADR 0264 §3). The cloud check's unbounded total wait is a separate candidate unit.
- Waiting-for-org and run strips on push; a Postgres `LISTEN/NOTIFY` accelerator — candidate units.
- Any change to `agent_core/orchestrator.py` — subprocess writes are seen through the database.
