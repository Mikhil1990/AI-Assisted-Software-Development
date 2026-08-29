# Task 01: Run Ingest Endpoint (`POST /api/runs`)

**Spec:** [Native Skill Runs Reach Run History](../spec-plan.md) — Implementation Plan steps 1–6
**Depends on:** nothing. This is the server half and is independently testable with `curl` / `pytest`.
**Stream:** `agent-context`
**Decisions:** all closed — VD1 (new authenticated ingest endpoint), VD2 (never a `jobs` row), VD3 (terminal record only), VD6 (subprocess path untouched), VD7 (no cost/token). [ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md).

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. phase-b/12 closed at **126 passed** (2026-08-29). If yours differs, say so before starting.
2. **Confirm the new tests with the user (K7).** Step 5 adds endpoint tests. Ask at the top of the session.
3. **`initiated_by` and `tenant_id` are server-stamped, always.** Review Note 1. The Pydantic request model must not even have those fields; if it does, they are ignored. Derive both from the `Identity` the PAT resolves to.
4. **Write with `tenant_id = identity.org_id`.** Review Note 2. `list_runs` filters by org; a run written with any other tenant is invisible and the done-condition fails silently. Do **not** copy the `tenant_id="local"` literal from the existing `start_run_record` call sites.
5. **This is a `POST` for an already-terminal run.** VD3. No `status="running"` accepted, no companion completion route. Reject a non-terminal `status` with `422`.
6. **Do not change the subprocess path.** VD6. `agent_monitoring/instrumentation.py` and every `agent-cli` `start_run_record` call site stay exactly as they are.
7. **Go through the storage seam.** Call `AgentHistoryEngine` / `agent_monitoring.db.*` — no raw SQL in the route. Whatever you call must write **both** the JSONL trail (ADR 0009) and the SQLite/Postgres row.

---

## Steps

1. **Request model** (`agent_monitoring/api.py`, near the other Pydantic bodies). Fields per spec-plan § API Contract: `action`, `repo`, `pr_number` (default `0`), `status`, `started_at`, `completed_at`, `report` (optional), `error` (optional), `context_snapshot` (optional `dict`). Validator: `status in {"succeeded", "failed", "pending_approval"}` else `422`.

2. **Route** `@app.post("/api/runs", status_code=201)`, `identity: Identity = Depends(get_identity)`. No CSRF concern — a bearer PAT is `auth_source == "token"`, already exempt in `_check_csrf`. (A cookie caller would need CSRF; that is acceptable — native skills use a PAT. If simpler, gate the route to `auth_source == "token"` and `403` a cookie, and note it.)

3. **Build the record server-side:**
   ```
   record = AgentRunRecord(
       run_id=str(uuid.uuid4()),
       tenant_id=identity.org_id,
       repo=body.repo,
       pr_number=body.pr_number,
       action=body.action,
       deployment_model="native",
       status=body.status,
       started_at=body.started_at,
       completed_at=body.completed_at,
       error=body.error,
       report_chars=len(body.report) if body.report else None,
       initiated_by=<identity.email or identity.user_id>,
   )
   ```
   Match `_resolve_initiated_by`'s output shape (an email) so the actor filter on `GET /api/runs?actor=` behaves consistently with subprocess runs.

4. **Persist.** Use `AgentHistoryEngine`: `engine.start_run(...)` then `engine.complete_run(run_id, status=..., report=body.report, error=body.error)` — two calls, one terminal outcome, JSONL + SQLite both written. Then, if `body.context_snapshot` is present, `db.save_context_snapshot(conn, record.run_id, json.dumps(body.context_snapshot))`. If a single-call helper reads cleaner, `db.record_run_start(conn, terminal_record)` + a JSONL append is acceptable **only if** the JSONL trail still gets both events.

5. **`AgentRunRecord.deployment_model`** — update its doc comment / any `Literal` to include `"native"` alongside `"A"` / `"B"`. Confirm `list_runs`, `get_run`, `api_list_runs` need no change (they don't filter on `deployment_model`).

6. **Tests** (`tests/agent_monitoring/test_api.py` or a new `test_run_ingest.py`), K7-confirmed:
   - mint an `api_tokens` row for a seeded org+user; `POST /api/runs` with `Authorization: Bearer <plaintext>` and a `succeeded` body → `201`, response has `run_id`.
   - `db.list_runs(conn, that_org)` returns the run; `initiated_by` == the token owner; `deployment_model` == `"native"`.
   - body carrying `initiated_by="attacker@evil.com"` / `tenant_id="other-org"` → those are ignored (row has the token's values).
   - a second seeded org does **not** see the run via `list_runs`.
   - no `Authorization` header → `401`.
   - `status="running"` → `422`.
   - `context_snapshot={"git_diff": "..."}` → retrievable via `db.get_context_snapshot` / `GET /api/runs/{id}/context`.

7. **Map.** `docs/constitution/product/map/05-public-surfaces.md`: add `POST /api/runs` (auth: bearer PAT; creates a terminal native run). `docs/constitution/product/map/04-data-contracts.md`: add the request body contract and note the server-controlled fields.

---

## Evaluation Criteria

- [ ] `curl -s -X POST localhost:8000/api/runs -H 'Authorization: Bearer <PAT>' -H 'Content-Type: application/json' -d '<terminal body>'` → `201 {"run_id": "..."}`
- [ ] That `run_id` appears in `GET /api/runs` (same token) with `initiated_by` = the token owner and `deployment_model` = `"native"`
- [ ] The same `GET /api/runs` with a **different** org's PAT does not return it
- [ ] `initiated_by` / `tenant_id` in the request body have no effect
- [ ] `POST /api/runs` with no credential → `401`; with `"status":"running"` → `422`
- [ ] `GET /api/runs/{run_id}/context` returns the posted `context_snapshot`
- [ ] The JSONL trail (`data/agent_history.jsonl` or `AGENT_HISTORY_PATH`) has a start **and** a complete event for the run
- [ ] `grep -n 'instrumentation\|start_run_record' agent_core/cli.py` is unchanged from baseline (VD6)
- [ ] `uv run pytest` passes at ≥ 126 + the new tests
- [ ] `map/05-public-surfaces.md` and `map/04-data-contracts.md` show the endpoint

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per spec-plan §2.3.1: steps by number, criteria + signal, test count before/after, files touched, where task 02 starts.
- Reconcile every doc section the `docs_sync` hook names.
