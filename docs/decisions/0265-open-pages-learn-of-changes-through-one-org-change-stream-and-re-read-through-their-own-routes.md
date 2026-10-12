# 0265. Open pages learn of changes through one org change stream and re-read through their own routes

**Status:** Accepted
**Date:** 2026-10-12
**Stream:** `frontend-ux`
**Request:** [12-pages-learn-of-changes-by-push](../constitution/requests/12-pages-learn-of-changes-by-push/request.md) (statements #3, #4)
**Amends:** [ADR 0264](0264-a-refresh-that-fails-keeps-the-page-the-person-is-reading.md) §1 — its poll stays, but only as the fallback while the stream is down.

## Problem

The request page re-reads itself every 3 s. The repo checklist is read every 2 s by two pollers
at once. The Product page reads its understanding job every 2 s and swallows errors. Every open
tab pays these reads, and a change still waits for the next tick. The one stream the app has
(`GET /api/activity/stream`) is keyed by five activity filters and reports only status changes,
so it cannot carry "this request changed" ([evidence](../constitution/requests/12-pages-learn-of-changes-by-push/evidence.md)).
The code and map/05 say "no pub/sub exists in this codebase"; this ADR ends that.

## Decision

1. **One org change stream.** A new route `GET /api/changes/stream` (server-sent events) is
   scoped to the caller's org (`get_identity`, [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)).
   One loop per org, shared by every subscriber of that org, ticks every 1 s. It is `async` and
   reads the database only through `asyncio.to_thread` ([ADR 0028](0028-migrations-run-once-per-process-not-per-connection.md)).
2. **The frame carries no data.** `event: change`, data `{kind, key, version}`. `kind` is
   `request`, `repo` or `job`. An empty `key` means "some row of this kind in your org". The page
   re-reads through the route it already uses, so every permission check stays where it is.
3. **Reconnect.** Every frame has a monotonic `id:` equal to `version`. A reconnect sends
   `Last-Event-ID`; the loop replays what it still holds, else sends one `event: reset`, and the
   page re-reads. First frame `retry: 3000`; `: keep-alive` every 10 s; `Cache-Control: no-cache`,
   `X-Accel-Buffering: no` — the framing `/api/activity/stream` already uses.
4. **One channel per tab.** The client holds one `EventSource` for changes per tab, ref-counted
   and shared by every page that subscribes, in the shape of `subscribeToActivity`.
5. **Poll only as the fallback.** While the stream is open a page does not poll. On a stream
   error the page falls back to `usePoll` at its old interval with ADR 0264's "Reconnecting…"
   line, and stops polling when the stream returns.
6. **Pages.** The request page, the repo checklist (one poller, not two) and the Product
   understanding job move to the stream. Waiting-for-org (no org yet), run strips and the
   activity feed stay as they are.
7. **Built in two steps, same contract.** First the loop derives versions from the current rows
   (an interim source), so the pages work and can be proven; then [ADR 0266](0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md)'s
   change record replaces that source. The frame does not change.

## Rejected

- **New event types on `/api/activity/stream`.** Its loop key is `(org_id, repo, agent, actor,
  status)`; a request page has none of those, and it diffs status only.
- **A slow safety poll while the stream is live.** It doubles reads and adds no signal.
- **Data in the frame.** It would bypass each route's permission checks and grow two contracts.
- **WebSockets.** Two-way is not needed; SSE already runs here, works over HTTP/2 (`main.bicep`),
  and needs no new dependency.

## Consequences

- One more route and one event contract: `map/05-surface-map.md` row for the route, the
  data-contract row for the frame, the runtime-flow row; "no pub/sub" is removed from map/05 and
  `_app.py`.
- The App Service idle limit (230 s) is written into `07-deployment-view.md`; the 10 s keep-alive
  stays under it. No new env var, no new dependency.
- Spec [phase-b/99](../constitution/specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md).
