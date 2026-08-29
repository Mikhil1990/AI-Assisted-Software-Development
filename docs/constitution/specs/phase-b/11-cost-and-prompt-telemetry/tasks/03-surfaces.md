# Task 03: Surfaces (native passthrough, stats aggregate, run-detail UI)

**Spec:** [Cost, Token & Prompt-Version Telemetry](../spec-plan.md) — Verified Decisions VD10, VD11, VD12
**Depends on:** task 01 (columns) and task 02 (values are being written for real runs).
**Stream:** `agent-context`
**Decisions:** all closed — [ADR 0046](../../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §1 (native passthrough optional), §5, §6.

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv run pytest`. Note task 02's close-out count.
2. **`GET /api/runs/{id}` needs no route change.** It already returns `SELECT *` — task 01's columns flow through. Do not add a serializer.
3. **Stats `SUM` must skip `NULL`.** VD11 / Review Note. SQL `SUM(cost_usd)` already ignores `NULL`; if you fold in Python, replicate that — do not turn a legacy/native/pre-unit run's `NULL` into `0.0`. If every row is `NULL`, return `None` (not `0.0`) and the UI shows "—".
4. **No `prompt_hash` on `RunIngestRequest`.** VD10. A native run has no single effective prompt our code composed. Only `cost_usd` / `input_tokens` / `output_tokens`, all optional.
5. **`agent-cli report-run` gets no new flags** in this unit — nothing on the native side can populate them yet. The endpoint accepts the fields for a future mechanism; the CLI is unchanged.
6. **Frontend: the "dashboard" is thin.** `fetchStats` currently feeds only `Nav.tsx`'s approval badge — there is no dashboard page. Surface `total_cost_usd` as a compact figure in the Activity page header. If that turns into real layout work, fall back to a single line and note it — do not design a stats dashboard here (that is Evaluation-Engine territory, ADR 0046 §6).

---

## Steps

1. **`RunIngestRequest`** (`agent_monitoring/api.py`, VD10). Add `cost_usd: Optional[float] = None`, `input_tokens: Optional[int] = None`, `output_tokens: Optional[int] = None`. In `api_ingest_run`, copy them onto the `AgentRunRecord` being built. `record_terminal_run` → `_write_sqlite_start` already carries them after task 01 step 6.

2. **`get_stats` — both backends** (`agent_monitoring/db_sqlite.py`, `db_postgres.py`, VD11). Add `total_cost_usd` to the returned dict: `SELECT SUM(cost_usd) AS s FROM runs WHERE tenant_id = ?` → `row["s"]` (already `None` when all-NULL). Add it to the `return {...}` alongside `total_runs`.

3. **`Stats` TS type** (`agent_monitoring/frontend/src/types.ts`, VD11). Add `total_cost_usd: number | null;`.

4. **`Run` TS type** (`agent_monitoring/frontend/src/types.ts`, VD12). Add `cost_usd: number | null;`, `input_tokens: number | null;`, `output_tokens: number | null;`, `prompt_hash: string | null;`.

5. **`RunDetail.tsx`** (VD12). Near the `initiated_by` block, render:
   - **Cost** — `run.cost_usd != null ? \`$${run.cost_usd.toFixed(4)}\` : "—"`
   - **Tokens** — `run.input_tokens != null || run.output_tokens != null ? \`${run.input_tokens ?? "?"} in / ${run.output_tokens ?? "?"} out\` : "—"`
   - **Prompt** — `run.prompt_hash ? <code>{run.prompt_hash}</code> : "—"`
   Match the surrounding field markup.

6. **Activity page stats figure** (VD11). Wherever the Activity view shows a header/summary, add "Total spend: {total_cost_usd == null ? "—" : `$${total_cost_usd.toFixed(2)}`}" from a `fetchStats()` call (reuse the existing hook if there is one; a `useEffect` + `useState` matching the page's style otherwise).

7. **Tests** (K7 — confirm with the user). `tests/agent_monitoring/`:
   - `POST /api/runs` with `cost_usd`/`input_tokens`/`output_tokens` in the body → `db.get_run` shows them on the row.
   - `POST /api/runs` **without** those fields → the columns are `NULL`.
   - `get_stats` returns `total_cost_usd` = the sum over non-NULL rows; `None` when all rows are NULL.

8. **`tsc --noEmit`** in `agent_monitoring/frontend/` — clean.

9. **Map.** `docs/constitution/product/map/04-data-contracts.md` — extend the `POST /api/runs` request body contract (the three optional fields) and the `GET /api/stats` response (`total_cost_usd`). `docs/constitution/product/map/05-public-surfaces.md` — note `GET /api/stats` now returns `total_cost_usd`.

---

## Evaluation Criteria

- [ ] `curl -s localhost:8000/api/stats -H 'Authorization: Bearer <PAT>'` returns a `total_cost_usd` key
- [ ] `POST /api/runs` with `{"cost_usd": 0.05, "input_tokens": 200, "output_tokens": 90, ...}` → `db.get_run` shows those values; the same POST without them → `NULL`
- [ ] `GET /api/runs/{id}` for a task-02 SDK run returns non-null `cost_usd` / `input_tokens` / `output_tokens` / `prompt_hash` (the unit-catalog P6 done-condition)
- [ ] `RunDetail.tsx` shows cost, tokens, and the prompt hash for that run; shows "—" for a legacy run's cost
- [ ] The Activity view shows a total-spend figure
- [ ] `get_stats` `total_cost_usd` is `None` (not `0.0`) when every run row has `cost_usd IS NULL` (new test)
- [ ] `cd agent_monitoring/frontend && npx tsc --noEmit` → clean
- [ ] `uv run pytest` passes at ≥ baseline + new tests

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per §2.3.1 — criteria + signal, test count before/after, files touched.
- **Flip the spec Status line** to note the unit is built, update its Planned-Scope statuses, tick the Success Criteria.
- Update `docs/constitution/specs/README.md` line 98 (the phase-b/11 row) and `docs/roadmap/unit-catalog.md` P6 to built.
- `CLAUDE.md` §8's "Not built" bullet — strike the cost/token line for P6 (coordinate: do not touch the S1 line).
- Reconcile every doc section the `docs_sync` hook names.
