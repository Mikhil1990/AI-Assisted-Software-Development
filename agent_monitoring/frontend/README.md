# Agent Monitoring SPA (Phase B v1.5)

React + Vite + TypeScript frontend against the existing `agent_monitoring/api.py`
`/api/*` JSON endpoints. Frontend-only — the backend doesn't change shape. See
`docs/roadmap/implementation-plan.md` § "Phase B v1.5" for the full scope/rationale.

Mounted at `/app` by `agent_monitoring/api.py::create_app()` (not at `/`) — the existing
Jinja2 UI (`/`, `/runs/{id}`, `/approvals`) stays exactly as it is for a rollback path
during this transition. Both UIs work off the same `/api/*` endpoints and the same
SQLite/Postgres data.

## Dev mode

```bash
npm install
npm run dev
```

Runs the Vite dev server on `:5173` with hot reload. `vite.config.ts` proxies `/api/*`
requests to `http://127.0.0.1:8000` (the FastAPI backend — run `uv run agent-cli serve`
in another terminal), so relative `fetch("/api/...")` calls in `src/api.ts` work without
any CORS setup in dev. `agent_monitoring/api.py` also sets `CORSMiddleware` for
`http://localhost:5173` as a fallback if you ever call the API's own port directly
instead of going through the Vite proxy.

## Build & serve from FastAPI

```bash
npm run build
```

Writes `dist/`. `agent_monitoring/api.py` mounts it automatically at `/app` if `dist/`
exists — nothing else to wire up. Visit `http://127.0.0.1:8000/app` after `agent-cli
serve`. If `dist/` doesn't exist (fresh checkout, no `npm run build` yet), the mount is
skipped and only the Jinja2 UI at `/` is served — the backend never errors on a missing
frontend build.

## Structure

- `src/api.ts` — typed fetch wrappers for every `/api/*` endpoint.
- `src/types.ts` — TS types mirroring the backend's Pydantic/dict response shapes.
- `src/pages/Dashboard.tsx` — aggregate stats (`GET /api/stats`, added alongside this SPA).
- `src/pages/RunList.tsx` — sortable/filterable run history (`GET /api/runs`).
- `src/pages/RunDetail.tsx` — pipeline-stage row (now clickable — deep-links a `failed`
  stage into `/approvals#run-<id>`) + an expandable per-agent timeline parsed from the
  `ContextBus` JSON blob client-side (`GET /api/runs/{id}/context`) + the rendered report.
- `src/pages/Approvals.tsx` — approve/reject via `fetch()` instead of full-page POSTs,
  with the reject-reason field and an inline diff viewer for `code_correction_patch`
  approvals.

## Known gaps (not built in this pass)

- No tenant switcher in the nav yet — `tenant_id` exists on every `runs`/`approvals` row
  but isn't surfaced as a filter control (`RunList.tsx` takes a tenant text filter, no
  dropdown of known tenants — there's no `GET /api/tenants` endpoint yet).
- `npm audit` flags a moderate react-router-dom advisory (open-redirect via backslash in
  `<Link>`/`useNavigate`) with no fix available inside the `^6.x` line used here — the
  fix requires react-router-dom 7, a bigger jump than this pass's scope. Low real-world
  risk for a local, single-operator monitoring tool with no untrusted-input links
  rendered anywhere in this app; revisit when there's a reason to move to v7 anyway.
- No auth — same "must gain auth before exposed beyond localhost" caveat as the rest of
  Phase B.
