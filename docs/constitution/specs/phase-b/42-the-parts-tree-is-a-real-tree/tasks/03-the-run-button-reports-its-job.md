# U4 · tasks/03 — Re-run understanding reports its job; the spec closes

**Session C.** Stream `frontend-ux`. **No migration, no backend change, no new route.** Two functions
touched: one new helper in `api.ts`, one handler in `Product.tsx`. Closes the spec (flip the Status
line to `built`).

This is the smallest session in the spec. If it grows past the button, you have taken VD12's rejected
branch.

## ⚠️ Before you start

- Read [ADR 0142](../../../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §6 and §7, and the spec's VD11–VD13.
- **Closed, not choices:** poll the job id the route already returns; **no** backend checkpointing,
  **no** concurrency in the derivation, **no** verification pass over drafts. `_run_loop`
  (`agent_core/onboarding_interview.py`) and `derive_product_sections_from_inputs`
  (`agent_core/agents/product_import.py`) are **out of scope** — if a criterion seems to need either,
  stop and say so rather than editing them.
- Read before editing: `api.ts` (`startUnderstanding` at ~line 515, and the `pauseJob`/`resumeJob`/
  `cancelJob` helpers — note there is **no** job-fetch helper today), `Product.tsx`
  `handleRerunUnderstanding` (~lines 1268–1280) and the onboarding poll it already runs
  (~lines 1114–1130 — copy that interval shape, do not invent a new one),
  `agent_monitoring/api/_app.py:3511` `GET /api/jobs/{job_id}` for the response shape.
- Do **not** run `vitest`. The user runs and verifies it.

## Steps

1. **`api.ts`**: add `fetchJob(jobId)` → `GET /api/jobs/{job_id}`, typed to the fields this needs
   (`id`, `status`, and the error field the route actually returns — read it, do not guess the name).
2. **`Product.tsx`**: `handleRerunUnderstanding` keeps the `{id}` that `startUnderstanding` returns in
   state instead of discarding it, and stops calling `reloadJourney` immediately.
3. **Poll** while the job status is `queued` or `running`, on the same `setInterval` shape the page
   already uses for onboarding checklists. Clear the interval on terminal status and on unmount.
4. **Say what is happening.** The button is disabled and reads **Queued…** then **Running…** while the
   job is live. On success: **Done**, and `reloadJourney` runs **once**, at that point. On failure:
   **Failed**, with the job's error shown through the existing `actionError` path. Polling stops
   either way.
5. A page reload while a job is in flight is allowed to lose the poll — the job id is not persisted.
   Say so in the log rather than building persistence for it.
6. **Record the open question** (VD13): one line in `docs/status/not-built.md` — derived baseline
   sections and profile facts have no automated check before a person sees them (ADR 0034/0048 stand);
   revisit from `model_pass_telemetry`. No code.
7. **Close the spec**: Status line → `built · 2026-09-16` (or the real date), implementation log entry,
   `map/05` if the Product surface row needs it.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | The id is used | `grep -n "startUnderstanding" src/pages/Product.tsx` and the surrounding lines show the returned `id` stored, not discarded. |
| 2 | It polls the right route | **Network log** of one click: `POST /api/products/{id}/understand`, then repeated `GET /api/jobs/{id}` until terminal, then exactly **one** journey refetch. Paste the request list. |
| 3 | The user sees the states | Screenshots of the button reading **Queued…**, **Running…**, and **Done** on a real (or stubbed-slow) job. |
| 4 | Failure is visible | Force a failing job → the button reads **Failed** and the job's error is shown. Screenshot. |
| 5 | Polling stops | The network log shows no `GET /api/jobs/{id}` after the terminal status. Same log as criterion 2. |
| 6 | No double-run | The button is disabled while the job is live — clicking it repeatedly produces exactly one `POST`. Network log. |
| 7 | Backend untouched | `git diff --stat` contains **no** file under `agent_core/` or `agent_monitoring/api/`. Paste it. (VD12.) |
| 8 | Admin-only unchanged | A member still does not see the button (the server's admin check is unchanged). Screenshot or a note that the existing check was not edited. |
| 9 | Open question recorded | The new line in `docs/status/not-built.md`. Paste it. |
| 10 | Build + tests + status | `npx tsc --noEmit` exit 0, `npm run build` exit 0; `npx vitest run` and `uv run pytest` **owed by the user**; `uv run python scripts/spec_status_rollup.py --check` exit 0 after the Status flip. |

## Close the loop

Flip the spec Status line to `built` (test counts owed by the user); one dated entry in
`docs/status/phase-b-implementation-log.md` naming stream `frontend-ux` and stating plainly that
backend checkpointing was deliberately **not** built and is a separate unit; every section the
`docs_sync` hook names. K7, K8, N18.
