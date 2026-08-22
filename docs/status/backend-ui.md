> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Backend / UI — Phase B v1 built (2026-08-10)

[roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui) v1
is code-complete: `agent-cli` local commands now record run history and a Code Correction
PR now lands in a real approval inbox instead of only an ordinary GitHub PR notification.
The multi-tenant/RBAC/orchestrator parts of the full specs stay deferred (Phase B v2+).

- `agent_monitoring/db.py` — SQLite store (`runs`, `context_snapshots`, `approvals` tables,
  no migration framework — additive `CREATE TABLE IF NOT EXISTS`). `agent_monitoring/history.py`'s
  `AgentHistoryEngine` dual-writes here alongside the existing JSONL log (a SQLite failure
  is logged and swallowed, never breaks the JSONL write).
- `agent_monitoring/instrumentation.py` — thin wrapper `cmd_review`/`cmd_impact`/`cmd_correct`
  in `agent_core/cli.py` call to start/finish a run record and persist the `ContextBus`
  snapshot. Run recording starts only after the credentials/dry-run/no-incident checks pass
  (i.e. once real agent execution begins) — dry-runs and early no-op exits are deliberately
  not recorded as runs in v1.
- `agent_monitoring/api.py` — FastAPI app (`agent-cli serve`, needs `uv sync --extra
  monitoring`), binds `127.0.0.1` only, no auth. JSON endpoints under `/api/*`
  (`/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/context`, `/api/approvals`,
  `POST /api/approvals/{id}/approve|reject`) plus server-rendered pages at `/` (run
  history), `/runs/{id}` (detail + the read-only pipeline-stage canvas), `/approvals`
  (inbox). **Refinement vs. the original plan:** approve/reject use plain HTML forms
  (`/ui/approvals/{id}/approve|reject`, full-page POST/redirect) rather than htmx —
  same "no build step, no JS framework" goal, but avoids adding htmx as an external
  asset/CDN dependency; the JSON API still exists separately under `/api/*` for
  programmatic use.
- `agent_core/eval_harness.py` — minimal eval/regression harness (`agent-cli eval`),
  replays fixture diffs (`tests/fixtures/eval_cases/<case>/`) through Product
  Understanding → Incident Learning → Change Impact Analysis and diffs the report
  against a saved-good expected file. No scoring rubric, no CI gate — drift detection only.
- `tests/` — top-level pytest suite (50 tests as of this writing) covering the SQLite
  layer, dual-write, CLI instrumentation (via a stub `LLMClient`, no real API calls),
  the FastAPI app (JSON + HTML routes), the eval harness, and the pre-apply HITL gate.
  Run with `uv sync --extra dev --extra monitoring && uv run pytest`.
- **Pre-apply HITL gate — ✅ built 2026-08-11:** `agent-cli correct --require-patch-approval`
  pauses `CodeCorrectionAgent` after patch generation, before it ever touches the repo —
  a `code_correction_patch` approval must be resolved via the API/UI before apply/test/push/PR
  runs. See [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)
  for the full mechanism.

Still not built: RBAC/multi-user, notification routing (Slack/Teams/email), SLA tracking,
cost/token capture, prompt-version stamping — all tracked as Phase B v2+.

**2026-08-16 — React/Vite SPA frontend — ✅ built.** `agent_monitoring/frontend/` (React +
Vite + TypeScript) closes the three gaps a competitive scan of LangSmith/Langfuse/LangGraph
Studio's *frontend* patterns surfaced: an aggregate dashboard/landing page (`GET /api/stats`,
new but schema-free — small aggregate queries over the existing `runs`/`approvals` tables),
an expandable per-agent trace timeline on the run detail page (parses the same `ContextBus`
JSON blob client-side instead of showing it raw), and a tenant text-filter on the run list
(a full tenant *switcher* dropdown is still open — no `GET /api/tenants` endpoint yet, tracked
as the concrete remaining gap). Mounted at `/app` alongside the untouched v1 Jinja2 UI at `/`
— both serve off the same `/api/*` endpoints, so nothing that worked before changed behavior.
Full write-up, what got mounted where and why, and explicitly-excluded patterns (prompt
playground, LLM-judge scoring, drag-and-drop graph editor) in
[roadmap/implementation-plan.md § Phase B v1.5](../roadmap/implementation-plan.md#v15--reactvite-spa-frontend--built-2026-08-16).

Full specs for what these would eventually become: [agent-human-platform.md](../vision/components/agent-human-platform.md), [agent-monitoring-platform.md](../vision/components/agent-monitoring-platform.md).
