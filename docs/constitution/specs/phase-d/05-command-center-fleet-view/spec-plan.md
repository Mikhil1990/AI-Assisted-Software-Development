# Spec Plan: Command Center — Multi-Run Fleet View



**Status:** `built` · 2026-08-26 · unit P3 · decisions closed 2026-08-24; `tasks/01` (backend: unified feed) and `tasks/02` (sessions 2a and 2b: SSE transport + fleet view page replacing `Dashboard`+`RunList`, row controls, persisted view state, command palette) all implemented 2026-08-24; build/typecheck/pytest verified at the time. The four live-browser Evaluation Criteria that two prior sessions had to defer (no browser-automation tool available) were verified 2026-08-26 by bootstrapping Playwright (Python package, pointed at the host's existing `google-chrome-stable`, isolated in a scratch venv — not added to project deps) against a real `agent-cli serve` process on a fresh SQLite DB: SSE-driven row updates with no manual reload (and the documented polling fallback when `EventSource` is forced closed client-side), pause/ resume working from row controls, cancel gated behind an actual `window.confirm()` (dismiss leaves the job un-cancelled, accept moves it to History), filter/grouping state and scroll position both surviving a real page reload via the same URL, and ⌘K opening the command palette with working run/agent search and navigation. See [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry for the full method and per-criterion evidence. Spec complete, no open work.

---

## Start here

The Command Center — Multi‑Run Fleet View provides a single, live view of all in‑flight jobs (queued, running, waiting on human) across an organization. It merges job and run data into one feed, shows per‑run stage progress, and lets operators pause, resume, or cancel jobs directly from the UI. Filters, grouping, and scroll position persist across page reloads, and a command palette (⌘K) enables quick navigation and run start. This replaces the old Dashboard and RunList screens, giving operators real‑time operational insight instead of static history.

---

## Review Notes

When picked up: check that no second control path was introduced. Any code that touches a
running job outside `orchestrator.py`'s lifecycle — or starts git-mutating work outside
`RepoLock` — is the regression, and it reintroduces a race that was already fixed once.

---

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D1 | **Yes — runs flow through the job queue.** Webhook/UI-initiated runs enqueue rather than running synchronously; execution happens against the [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) cache model, not a credentialed hosted clone | User | 2026-08-23 |
| D2 | **SSE.** One-way server→client stream for status updates only; every write (enqueue/pause/resume/cancel) stays a POST through the existing job endpoints. No WebSocket infrastructure exists anywhere in the codebase today (confirmed by search) — SSE is the smallest real answer for a stack that has never had a long-lived connection, matches the spec's own framing, and needs no bidirectional channel since nothing here requires the client to push over the live connection itself. Falls back to polling `/api/activity` on a dropped connection, per the spec's Contracts section | User | 2026-08-24 |
| D3 | **Deferred.** Approve/reject at the terminal gate stays the only feedback channel into a run; scope item 8, the `POST /api/runs/{id}/feedback` route, the `run_feedback` table, and Implementation Plan step 9 are all cut from this spec's v1. No agent in this codebase polls for input mid‑execution today — every agent is a batch process over `ContextBus` (confirmed by reading `agent_core/context/context_bus.py` and the orchestrator) — so shipping this would mean modifying every agent's execution loop, not adding a UI feature. Matches the minimal‑slice pattern already set across specs 06/07/08/09 (defer the deepest, riskiest item; ship the working v1 slice) | User | 2026-08-24 |
| D5 | **Anyone in the org** can cancel — the only implementable answer given [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 (no roles in v1) | User | 2026-08-23 |

## Success Criteria

- [ ] An operator can see every run in flight across the org in one view
- [ ] Status advances without a manual refresh, and degrades to polling cleanly
- [ ] Pause / resume / cancel work from the UI through the existing job endpoints
- [ ] Reloading restores filters, grouping, and position
- [ ] Filtering an org with thousands of runs does not ship them all to the browser

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
