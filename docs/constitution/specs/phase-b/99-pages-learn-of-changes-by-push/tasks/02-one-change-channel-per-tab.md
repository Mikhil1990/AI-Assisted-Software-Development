# Task 02 — One change channel per tab and one hook

**Spec:** [phase-b/99](../spec-plan.md) · VD5 · session A · no migration · SPA only

## ⚠️ Before you start

- Task 01's criteria are verified and logged.
- Read Review Notes 2 and 3 now.
- Read before editing: `agent_monitoring/frontend/src/api.ts:960`–`:1045` (`subscribeToActivity`,
  `_activityStreams`); `frontend/src/hooks/usePoll.ts` (whole); `frontend/src/hooks/useActivityFeed.ts:40`–`:80`.
- `usePoll` is reused unchanged. No new dependency (ADR 0264). No new test (K7).

## Steps

1. In `api.ts`, add `ChangeFrame = {kind: "request" | "repo" | "job"; key: string; version: number}` and
   `subscribeToChanges(onFrame, onState): () => void`. One module-level `EventSource` to
   `${BASE}/changes/stream`, ref-counted, closed 5 s after the last unsubscribe. Listen for `change` and
   `reset` with `addEventListener`; `onState("live")` on `open`, `onState("down")` on `error`. A `reset`
   is passed to every subscriber as a frame that matches all.
2. Add `frontend/src/hooks/useLiveRead.ts`: `useLiveRead(read, match, active, fallbackMs)`. While `active`,
   subscribe; on a matching frame or `reset`, call `read()` (one read at a time — a frame during a read
   sets one follow-up read). Track `live`; call `usePoll(read, active && !live, fallbackMs)`. On the change
   from `down` to `live`, call `read()` once.
3. Append the implementation-log entry.

## Evaluation Criteria

1. `cd agent_monitoring/frontend && npx tsc --noEmit` exits 0; `npm run build` exits 0.
2. `grep -c "new EventSource" agent_monitoring/frontend/src/api.ts` is exactly 2 (activity + changes).
3. `grep -n "usePoll" agent_monitoring/frontend/src/hooks/useLiveRead.ts` shows exactly one call, with
   `active && !live` (Review Note 3).
4. `git diff --stat agent_monitoring/frontend/src/hooks/usePoll.ts` is empty.
5. The page-level proof of this hook is task 03's criteria (no page uses it yet).
