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
