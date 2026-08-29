# Spec Plan: Monitoring Read API

**Status:** `built` · `/api/*` read API. Originally localhost-only with **no auth**; hosted auth arrived with phase-d/01 and the anonymous path was retired by phase-b/12

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10 (`/api/stats` added in v1.5)
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md)
**Blocks:** [06-web-ui-v1](../06-web-ui-v1/spec-plan.md), [07-spa-frontend](../07-spa-frontend/spec-plan.md)

---

## Problem

Persisted runs need a query surface — one that both the server-rendered UI and, later, a SPA
could consume without either becoming the other's dependency. This is the read layer of the
Agent Monitoring Platform spec; the orchestrator half is [09](../09-orchestrator-job-queue/spec-plan.md).

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | `GET /api/runs` with tenant/status filters and pagination | ✅ Built | `agent_monitoring/api.py` (FastAPI) |
| 2 | `GET /api/runs/{id}` | ✅ Built | |
| 3 | `GET /api/runs/{id}/context` — the persisted snapshot | ✅ Built | Plus derived pipeline-stage status |
| 4 | Approval endpoints | ✅ Built | See [03-approval-inbox](../03-approval-inbox/spec-plan.md) |
| 5 | `GET /api/stats` — aggregates | ✅ Built (2026-08-16) | `get_stats()` in both backends; `COUNT`/`GROUP BY` plus a Python-side turnaround average — no new tables |
| 6 | `/api/*` prefix so bare paths stay free for HTML | ✅ Built | The one path-naming refinement vs. the original sketch |
| 7 | Launch via `agent-cli serve` | ✅ Built | Needs `uv sync --extra monitoring` |
| 8 | Binds `127.0.0.1`, no auth | ✅ Built | **Deliberate and load-bearing** — must gain auth before any exposure beyond localhost |
| 9 | Job endpoints | ✅ Built (2026-08-17) | `POST/GET /api/jobs*`, mirrored by `agent-cli jobs` |
| 10 | `GET /api/tenants` | ❌ Not built | Why the SPA has a tenant text-filter and not a switcher |
| 11 | Authentication | ❌ Not built | Blocks [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) and any remote access |

---

## Functional Behavior

One FastAPI app serves three things: JSON under `/api/*`, the v1 Jinja2 UI at `/`, and the
SPA bundle at `/app`. One process to run locally — which is the reason the SPA was mounted
into the same app rather than served separately.

---

## Contracts

- `/api/*` is the stable programmatic surface; both UIs are clients of it, neither is
  privileged.
- The context endpoint returns the raw persisted blob plus derived stage status — parsing
  into per-agent sections is the client's job (the SPA does this), keeping the schema free.

---

## Risks & Open Questions

- **No auth is the single biggest constraint in the whole platform.** It blocks the hosted
  HITL gate, remote approval, PM-facing approval UI, and multi-user anything.
- No rate limiting or payload caps; snapshots can be large.
- Localhost binding is the only isolation mechanism between tenants today.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | One app, one process, no separate API service |
| **Execution Enforcement** | The no-auth limit is stated everywhere it matters, not assumed away |

---

## Success Criteria

- [x] Runs, context, approvals, stats and jobs all queryable as JSON
- [x] Both UIs run off the same endpoints against the same data
- [x] Binds localhost only
- [ ] Authenticated

---

## Review Notes

The invariant that matters most: nothing binds this app to a non-localhost interface while
auth is absent. Second: no endpoint trusts a client-supplied `tenant_id` for an
authorization decision.
