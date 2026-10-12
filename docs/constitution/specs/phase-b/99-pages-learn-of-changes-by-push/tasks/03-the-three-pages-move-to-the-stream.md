# Task 03 — The request page, the checklist and the Product job move to the stream

**Spec:** [phase-b/99](../spec-plan.md) · VD6, VD10 · session A (last task) · no migration · SPA only

## ⚠️ Before you start

- Tasks 01 and 02 are verified and logged.
- Read Review Notes 1, 2 and 3 now.
- Read before editing: `frontend/src/pages/Dossier.tsx:3290`–`:3330`; `frontend/src/pages/product/onboarding.tsx:160`–`:200`;
  `frontend/src/pages/Product.tsx:300`–`:360`.
- Out of scope: `App.tsx`'s Waiting-for-org poll, `useRunContexts`, the activity feed.

## Steps

1. `Dossier.tsx:3313`: replace `usePoll(read, dossier?.status === "open", 3000)` with
   `useLiveRead(read, (k, key) => k === "request" && (key === id || key === ""), dossier?.status === "open", 3000)`.
2. `product/onboarding.tsx:183`: replace its `usePoll` with `useLiveRead(read, (k, key) => k === "repo" && key === <connection id>, <same active>, 2000)`.
3. `Product.tsx:319`: delete the second checklist `usePoll`; the checklist component of step 2 is the only reader.
   *(Amended 2026-10-12, request 12 #8: replaced by `useLiveRead(<same read>, (k, key) => k === "repo" && repos.some((r) => r.id === key), inFlight, 2000)` — the Overview's five steps read it.)*
4. `Product.tsx:335`: replace the `setInterval` on `GET /api/jobs/{id}` with
   `useLiveRead(readJob, (k, key) => k === "job" && key === <job id>, <job active>, 2000)`; a read error sets
   the page's existing error line instead of being swallowed.
5. Run the related tests (VD10). Append the implementation-log entry; it records session A done and Tier 1 live.

## Evaluation Criteria

Local stack as in task 01; Playwright from the session scratchpad.

1. `grep -n "usePoll\|setInterval" frontend/src/pages/Dossier.tsx frontend/src/pages/Product.tsx frontend/src/pages/product/onboarding.tsx`
   shows no `usePoll` call and no `setInterval` on a data read in these three files (imports removed too).
2. **(A2)** With the request page and Product open in one tab sequence, the Playwright network log shows exactly
   1 request to `/api/changes/stream` per tab.
3. **(A3)** Request page open, stream live: 0 requests to `/api/dossiers/<id>` in a 10 s idle window; a scratch
   approval resolution for that request appears on the page ≤ 2 s later (Review Note 2).
4. **(A3)** Product page during a scratch onboarding: 0 requests to the checklist route in a 10 s idle window
   with no write; each scratch `update_repo_connection_onboarding_state` shows on the checklist ≤ 2 s later.
5. **(A3)** A scratch job status change to `completed` shows on the Product page ≤ 2 s later.
6. **(A4)** Playwright blocks `**/changes/stream`: the page keeps its data, shows "Reconnecting…", and polls
   at its fallback interval; unblocking stops the polls within one interval.
7. `npm run build` exits 0; `npx vitest run src/pages/Dossier.test.tsx` — report the count; its 4 known failures
   are pre-existing (phase-b/97), any new failure is this task's to fix.
