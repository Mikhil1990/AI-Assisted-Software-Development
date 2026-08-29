# Spec Plan: React/Vite SPA Frontend

**Status:** `built` · mounted at `/app`; tenant switcher open

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1.5 — ✅ built 2026-08-16
**Depends on:** [02-read-api](../02-read-api/spec-plan.md) (consumed as-is), [06-web-ui-v1](../06-web-ui-v1/spec-plan.md) (kept as rollback)

---

## Problem

v1's UI was scoped as a no-build-step MVP for a single local operator. A second real user —
the external tester deploying on GCP + Supabase — changed two things it wasn't designed for:
someone other than the builder now has to navigate it without hand-holding, and `tenant_id`
exists on every record while nothing in the UI surfaces it.

This is a **frontend-only** rebuild. The backend does not change shape.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | React + Vite + TypeScript against existing `/api/*` | ✅ Built | `agent_monitoring/frontend/`; hand-scaffolded (the environment's Node 18 predates `create-vite`'s Node 20+ requirement; Vite 5 supports Node 18 fine) |
| 2 | Dashboard — run volume, per-agent pass/fail, pending count, approval turnaround | ✅ Built | `Dashboard.tsx` over the new `GET /api/stats` |
| 3 | Run list — filterable table | ✅ Built | `RunList.tsx` (status + tenant text filter) |
| 4 | Run detail — clickable pipeline row | ✅ Built | `<PipelineStages>`; a `failed` stage deep-links to `/approvals#run-<id>` |
| 5 | Expandable per-agent timeline of the `ContextBus` | ✅ Built | `<details>` per field, parsed client-side from the same blob — no backend schema change |
| 6 | Approval inbox via `fetch()`, with reject reason and inline diff viewer | ✅ Built | `Approvals.tsx` |
| 7 | FastAPI serves the built bundle — one process | ✅ Built | `StaticFiles` mount; dev mode proxies Vite → FastAPI, CORS as fallback |
| 8 | Mounted at `/app`, **not** `/` | ✅ Built | Deviation from a literal "replaces run_list.html": a same-path takeover would have broken the rollback path the original scope required |
| 9 | Deep-route refresh works | ✅ Built | Catch-all `index.html` fallback — plain `StaticFiles(html=True)` only serves the mount root |
| 10 | Tenant **switcher** | ❌ Not built | Text filter only; needs a `GET /api/tenants`-shaped endpoint that doesn't exist. The concrete remaining gap |
| 11 | Auth | ❌ Not built | Two users on one shared local instance is a step toward needing it, not the trigger |
| 12 | Prompt playground / LLM-judge scoring / drag-and-drop editor | — | Explicitly **not adopted**: no interactive prompt loop exists; the eval harness is fixture-replay, not per-trace scoring; the agent sequence is fixed code |

---

## Functional Behavior

Four screens over the unchanged JSON API. `agent-cli serve` prints whether `/app` is
available — skipped, not an error, when `npm run build` hasn't run (`dist/` doesn't ship in
the repo).

---

## Contracts

Both UIs serve off the same endpoints and the same data, verified side by side. The SPA adds
exactly one backend endpoint (`/api/stats`) and no schema change — the per-agent timeline is
client-side parsing of a blob the API already returned.

---

## Risks & Open Questions

- `dist/` isn't committed, so a fresh clone has no `/app` until someone runs `npm run build`.
- Two UIs to keep working against one API.
- Tenant scoping is still cosmetic — a filter, not isolation, and there is no auth behind it.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Frontend-only; one small aggregate endpoint, no new tables, no new framework on the backend |
| **Execution Enforcement** | Rollback path preserved rather than assumed unnecessary |

---

## Success Criteria

- [x] All four screens work against the live API
- [x] Deep links survive a hard refresh
- [x] The v1 UI is unaffected
- [x] Missing `dist/` degrades to a message, not an error
- [ ] Tenant switcher

---

## Review Notes

Check that the SPA still adds no backend schema dependency — client-side parsing of the
context blob is what keeps the API free to evolve. And confirm the `/app` catch-all didn't
start shadowing `/api/*` or the v1 routes.
