# Task 01 — The org change stream on the interim source

**Spec:** [phase-b/99](../spec-plan.md) · VD2, VD3, VD4 · session A · no migration · server only

## ⚠️ Before you start

- Read the spec's Verified Decisions and Review Notes 4, 6 and 8 now.
- Read before editing: `agent_monitoring/api/_app.py:4060`–`:4300` (`_ActivityStreamLoop`, `_get_activity_loop`,
  the `/api/activity/stream` route). Copy its lifecycle, buffer and framing; do not edit that class.
- Store reads used, all existing: `list_repo_connections`, `list_jobs`, `list_approvals`, `list_open_dossiers`.
  No new store function in this task.
- No new test (K7). No commit (K8). No change to `agent_core/orchestrator.py`.

## Steps

1. Add `_ChangeStreamLoop` inside `create_app`, next to `_ActivityStreamLoop`: one per `org_id`, tick 1 s,
   100-frame ring buffer, subscriber set, start on first subscriber, cancel on last.
2. Each tick, in one `asyncio.to_thread` call, open one connection and run the four reads of VD4 for the
   org. Hash each `(kind, key)`; compare with the last tick; for each change append a frame
   `{kind, key, version}` with `version` = the loop's counter. An approval change gives `kind "request"`,
   `key ""` (one frame per tick at most). The first tick only records hashes and emits nothing.
3. Add `_get_change_loop(org_id)` and the route `GET /api/changes/stream`: identity from `get_identity`;
   `Last-Event-ID` inside the buffer → replay; outside → one `event: reset`; first frame `retry: 3000`;
   `: keep-alive` every 10 s; `StreamingResponse` with `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
4. Append the implementation-log entry (stream `frontend-ux`).

## Evaluation Criteria

Run on a local stack: scratch SQLite in the session scratchpad, a real `uvicorn` (`agent-cli serve` or the
local-dev recipe), signed in, one repo connection and one open dossier seeded.

1. `curl -sN -H "Cookie: <session>" localhost:<port>/api/changes/stream` prints `retry: 3000` first and a
   `: keep-alive` line within 11 s.
2. A scratch script calling `db.update_repo_connection_onboarding_state(...)` for the seeded connection gives,
   within 2 s, exactly one frame `event: change` whose data parses to `{"kind": "repo", "key": "<id>", "version": N}`.
3. A scratch `db.complete_job(conn, <job id>, "completed")` (`db_sqlite.py:1331`) gives one `kind "job"` frame;
   resolving an approval gives one `kind "request"`, `key ""` frame.
4. A second org's write gives no frame on the first org's stream (Review Note 6).
5. Reconnect with `-H "Last-Event-ID: N"` (inside the buffer) replays only frames after `N`; with `Last-Event-ID: 999999`
   prints `event: reset`.
6. `grep -n "to_thread" agent_monitoring/api/_app.py` shows the new loop's read inside `asyncio.to_thread`;
   no `conn.execute` in the new code runs on the event loop.
7. `grep -c "_ActivityStreamLoop" agent_monitoring/api/_app.py` is unchanged from before the task.
