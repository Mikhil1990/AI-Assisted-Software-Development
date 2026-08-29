# Spec Plan: Server-Rendered UI v1

**Status:** `built` · kept as the SPA's rollback path

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10; superseded by [07-spa-frontend](../07-spa-frontend/spec-plan.md), kept running as a rollback path
**Depends on:** [02-read-api](../02-read-api/spec-plan.md), [03-approval-inbox](../03-approval-inbox/spec-plan.md)

---

## Problem

The v1 UI existed to prove the backend was usable by a human, with the least possible
tooling. The stack decision was explicit: **server-rendered Jinja2, not a React/Vite SPA** —
no build step, no node toolchain, no separate dev server, matching the wedge's
local-first/no-dashboard-required philosophy.

Recorded here because it is still running, and because the reasoning explains why the SPA
that replaced it was mounted alongside rather than over it.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Run history table at `/` | ✅ Built | `run_list.html` |
| 2 | Run detail at `/runs/{id}` — context + report | ✅ Built | `run_detail.html` |
| 3 | Pipeline-stage visibility on the detail page | ✅ Built | Which stage the run reached or failed at, from the persisted snapshot |
| 4 | Approval inbox at `/approvals` with diff view | ✅ Built | `approvals.html` |
| 5 | Approve/reject **without htmx** | ✅ Built | Plain HTML forms → `/ui/approvals/{id}/...` → 303 redirect. Same no-build-step goal, avoids a CDN/JS dependency — a refinement vs. the original sketch |
| 6 | Minimal pipeline canvas | ✅ Built | CSS flexbox spans, not literal `<svg>` — read-only stage status via `derive_pipeline_stages()` |
| 7 | Read-only canvas, **not** a drag-and-drop editor | ✅ Built | Gap 7 of the 2026-08-10 review: the agent sequence is fixed code, so there is nothing to compose — only to see |
| 8 | No auth | ✅ Built (as scoped) | Same localhost-only constraint as the API |
| 9 | Removal once the SPA is verified | ❌ Not done | Deliberately kept — a same-path takeover would have removed the rollback path |

---

## Functional Behavior

Three pages served by the same FastAPI process that serves `/api/*`. Approve/reject are
full-page POSTs with a redirect — no client-side state at all, which is what made it a
one-day build.

---

## Contracts

The v1 UI and the SPA are both clients of `/api/*` and read the same data. Neither is
privileged; both were verified side by side via `TestClient`.

---

## Risks & Open Questions

- Two UIs is a maintenance cost that only pays for itself as a rollback path — worth
  revisiting once the SPA has run for a while.
- No auth, same as everything else in Phase B.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | No build step, no JS framework, no CDN asset |
| **Anti-bloat** | Read-only canvas — refused to build a composer for a fixed pipeline |

---

## Success Criteria

- [x] Run history, detail, and inbox all render
- [x] Approve/reject work with JavaScript disabled
- [x] Pipeline stages reflect the persisted snapshot
- [x] Unchanged by the SPA's arrival

---

## Review Notes

If someone proposes deleting these routes, the question to ask is whether the SPA has been
verified long enough to give up the rollback path — that was the stated condition.
