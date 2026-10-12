# Evidence — request 12

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-12 · **By:** Claude Code · claude-opus-5-5. Source: the review
[.audit-reports/push-vs-pull-evidence-2026-10-12.md](../../../../.audit-reports/push-vs-pull-evidence-2026-10-12.md).
Every line below was re-checked with `sed -n`/`grep -n` on 2026-10-12. Only the facts the decisions need.

## SCENARIO TODAY

| Scenario step | What happens today | `path:line` |
|---|---|---|
| I start a repo connection; the checklist updates | Two pollers read the same route every 2 s while `queued`/`running` | `frontend/src/pages/product/onboarding.tsx:183`, `frontend/src/pages/Product.tsx:319` |
| The understanding job on Product finishes | A plain `setInterval` reads `GET /api/jobs/{id}` every 2 s; errors are swallowed | `frontend/src/pages/Product.tsx:335` |
| I open a request; a teammate decides | The page re-reads the whole request every 3 s while it is `open` | `frontend/src/pages/Dossier.tsx:3313` |

(`frontend/` = `agent_monitoring/frontend/`.)

## KNOWN

- The activity stream is poll-and-diff: a loop re-reads `db.list_activity` every 2.5 s per filter set and emits only `unified_status` changes — `agent_monitoring/api/_app.py:4067`, `:4095`, `:4098`.
- The stream framing exists: monotonic `id:`, `Last-Event-ID` replay from a 100-frame buffer, named `event: removed`, `: keep-alive` every 10 s, `X-Accel-Buffering: no` — `_app.py:4106`, `:4260`, `:4288`, `:4295`; `map/05-surface-map.md:166`.
- The client shares one `EventSource` per key, ref-counted, closes 5 s after the last subscriber, falls back to polling on error — `frontend/src/api.ts:969`–`:1045`; `frontend/src/hooks/useActivityFeed.ts:47`, `:60`.
- Two places state "no pub/sub exists in this codebase" — `_app.py:4098`, `:4250`; `map/05-surface-map.md:166`.
- Job subprocesses write the database themselves: the orchestrator starts `agent-cli` with `subprocess.Popen` — `agent_core/orchestrator.py:273`. The checklist's one writer is `update_repo_connection_onboarding_state` — `agent_monitoring/db_sqlite.py:1815`, `db_postgres.py:1762`.
- `db.py` only picks a backend; it has no write choke point — `agent_monitoring/db.py:12`–`:16`. Each backend opens raw connections — `db_sqlite.py:102`, `db_postgres.py:113`.
- Production runs one uvicorn process — `docker-entrypoint.sh:19`; `docs/architecture/07-deployment-view.md:100`–`:104`.
- Production SQLite is on SMB, deliberately not WAL — `db_sqlite.py:92`–`:98`.
- HTTP/2 is on, so an open stream does not use up the six HTTP/1.1 connections — `infra/dashboard/main.bicep:117`–`:123`.
- **No change key exists.** `dossiers`, `approvals`, `repo_connections`, `jobs` have no `updated_at` or version column (scratch DB at migration head `0073`, `PRAGMA table_info`; grep of `agent_monitoring/migrations/versions/`). No `CREATE TRIGGER` exists anywhere under `agent_monitoring/`.
- The request page's read draws on these tables: `dossiers`, `approvals`, `recommendations`, `dossier_learnings`, `dossier_notes`, `packets` (subject `dossier`), `feature_scores`, `sessions`, `dossier_persona_delegations` — `_app.py:4984`–`:5130`.
- Tables that carry a request id directly: `dossier_learnings.dossier_id`, `dossier_notes.dossier_id`, `feature_scores.dossier_id`, `sessions.dossier_id`, `dossier_persona_delegations.dossier_id`, `packets.subject_id` when `subject_type='dossier'`. `approvals` link through `run_id` and a server rule (`_helpers.dossier_gate_approvals`, called at `_app.py:4996`); `recommendations` link through `approval_id`.
- Org column names differ: `tenant_id` on most tables; `org_id` on `sessions` and `repo_connections`; none on `dossier_persona_delegations` (scratch DB `PRAGMA table_info`).
- A dialect-branching migration pattern exists — `agent_monitoring/migrations/versions/0014_org_member_roles.py`. Next free migration: `0074`.
- ADR 0068's "no periodic poller" binds the observability connector family only — [ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md).

## UNKNOWN

- Live App Service instance count — searched: repo (`main.bicep:92`–`:97` sets no capacity). Lives in Azure; the owner verifies.
- Webhook handler write paths — searched: not traced. They enqueue only (ADR 0059), so their writes happen in a job subprocess, which the database record covers either way.
- Postgres cost of the stream's read — no Postgres in production; not measured.
- The 230 s App Service idle timeout — documented nowhere in the repo.

## CONFLICTING

- none.

## NEED MORE EVIDENCE

- none. (The `api.ts:168` timer named open by the review is the boot `fetchMe` request timeout, not a poller — `frontend/src/api.ts:161`–`:177`. Closed.)
