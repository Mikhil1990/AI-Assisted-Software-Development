# Stream ledger: frontend UI / UX

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). This is a **dated
ledger** — append, never rewrite.

**Scope:** the React/Vite SPA at `/app`, its screens, navigation, copy, and UX
decisions. Docs-lane only here — component code changes go through `/tech-change`
locally.

**Authoritative state lives elsewhere; this tracks stream work:**
- What the UI ships today → [backend-ui.md](backend-ui.md)
- Navigation model → [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
- Superseded screen inventory (do not follow) → `docs/product/dashboard-spec.md`

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

### 2026-08-31 — Agents page first-load (SDK import deferred)
The SPA was not the unique cost: Activity is eager, Agents is lazy like Approvals/Settings.
The first-visit stall was `GET /api/agents` importing `claude_agent_sdk` through
`AgentSDKConfig`. Fixed in `agent_core/models/agent_sdk_client.py` (import moved into
`_call_async`). Status: [backend-ui.md](backend-ui.md). No `Agents.tsx` / `App.tsx` change.
Stayed off `api.py` so it does not collide with unit D2 (correspondence edges).

### 2026-09-04 — Frontend test harness added (vitest + RTL); the "no frontend test runner" note is now stale
A code-test-review pass flagged the SPA as untested and handed over a list of ~44 tests
grouped by file. Implemented directly (a test harness + tests, not a spec — this was a
`/tech-change` session, not the spec lane):

- `agent_monitoring/frontend/vitest.config.ts` (jsdom env) + `src/test/setup.ts`
  (cleanup + CSRF-cookie reset between tests) + `src/test/testUtils.tsx`
  (`renderWithProviders` — MemoryRouter + IdentityContext + ToastProvider,
  `stubFetch`/`jsonResponse` helpers, `makeMe()` fixture). `package.json` gained a
  `test` script (`vitest run`) and devDependencies `vitest`, `@testing-library/react`,
  `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom`. No MSW — `api.ts`'s
  single `request()` choke point is thin enough to stub `global.fetch` directly, as the
  review predicted.
- 44 tests across 7 files, matching the reviewed count exactly:
  `src/format.test.ts` (5), `src/api.test.ts` (10), `src/App.test.tsx` (6),
  `src/components/Nav.test.tsx` (5), `src/pages/Approvals.test.tsx` (9),
  `src/pages/Dossier.test.tsx` (4), `src/components/ConnectCloud/CloudGrantCard.test.tsx` (5).
- **The review's file list needed one correction before writing tests**: `components/ConnectCloud.tsx`
  (1,932 lines) no longer exists — R14 (`docs/status/phase-b-implementation-log.md` ~L6661)
  split it into `src/components/ConnectCloud/` (`index.tsx`, `CloudGrantCard.tsx`,
  `DelegationPanel.tsx`, `Preflight.tsx`, `ValidationReport.tsx`, `Remediation.tsx`,
  `EvidencePanel.tsx`, `CopyBlock.tsx`, `copy.ts`, `validation.ts`) before this session
  started. The tests target `CloudGrantCard.tsx` directly (it carries the connect →
  verify → connected flow the review's 6 rows describe); `components/ConnectCloud.tsx`
  as a single file was never touched.
- Verified: `npx vitest run` → 44/44 passed; `npx tsc -b` clean (test files type-check
  under the existing `tsconfig.json`, no config change needed); backend
  `uv run pytest` → 524 passed, untouched by this frontend-only change.
- **This retires the "no frontend test runner in this repo" note** repeated through
  `phase-b-implementation-log.md` (units R13/R14/R15, e.g. ~L4835, L5371-5372, L5679,
  L5742, L5823, L5898, L5920, L6023, L6233, L6661) and in `onboarding.md`/the connector
  playbook's "owed" list — those entries are historical (accurate when written) and are
  not rewritten (append-only ledger), but a reader should know the harness now exists
  for anything touching `Nav.tsx`/`Approvals.tsx`/`Dossier.tsx`/`ConnectCloud/`/`App.tsx`/
  `api.ts`/`format.ts` going forward. The R13/R14/R15 rendering criteria those entries
  verified by `tsc`/`build` alone were not re-verified here — this session added
  coverage, it did not re-run those specs' checkpoints.
- Not done: `Approvals.tsx`'s delta-diff panel, `Dossier.tsx`'s recommendations/auto-
  delegation toggle, and the rest of `ConnectCloud/` (GCP paste-back, Azure reference
  fields, `DelegationPanel`, `EvidencePanel`) have no dedicated tests yet — the review's
  list was scoped to the highest-failure paths, not full coverage.
