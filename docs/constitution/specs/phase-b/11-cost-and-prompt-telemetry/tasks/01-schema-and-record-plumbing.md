# Task 01: Schema + record plumbing

**Spec:** [Cost, Token & Prompt-Version Telemetry](../spec-plan.md) — Verified Decisions VD1, VD2, VD6, VD9
**Depends on:** nothing. Pure schema + record wiring; independently testable with `pytest`.
**Stream:** `agent-context`
**Decisions:** all closed — [ADR 0046](../../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §4 (additive, nullable, dual-write best-effort). No capture yet — the columns exist and round-trip; task 02 fills them.

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. Expected ≈ **137 passed** (phase-b/10 unit S1 closed at `137 passed`, 2026-08-29 — specs/README.md line 97). If yours differs, say so before starting — do not absorb it.
2. **Additive only.** VD1. Four **nullable** columns. No column is `NOT NULL`, none has a non-NULL default, there is no backfill. A run written before this task, or by an engine that supplies nothing, leaves them `NULL`.
3. **Never break a run.** [ADR 0046](../../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §4 / Phase B v1. The SQLite dual-write stays inside the existing try/except-and-log in `agent_monitoring/history.py`. A failed cost write is logged and swallowed exactly as a failed status write is today.
4. **Alembic owns the schema** ([ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)). One revision, down-revision `0015_approvals_assigned_to`. Do not hand-edit `CREATE TABLE` anywhere.
5. **`NULL` is not `0`.** A consumer must read `cost_usd is None` as "not captured", never "$0". Keep that in the field docstrings.
6. **This task does not touch any LLM client or agent.** If you find yourself editing `agent_core/models/client.py` or `agent_core/agents/`, stop — that is task 02.

---

## Steps

1. **`LLMUsage` value object** (`agent_core/models/client.py`, VD3). `class LLMUsage(BaseModel): cost_usd: Optional[float] = None; input_tokens: Optional[int] = None; output_tokens: Optional[int] = None`. Add `last_usage: Optional[LLMUsage] = None` to the `LLMClient` Protocol and set `self.last_usage = None` in both `UnifiedLLMClient.__init__` and `ClaudeAgentSDKClient.__init__` (populating it is task 02).

2. **`AgentRunRecord` fields** (`agent_monitoring/history.py`, VD1). Add `cost_usd: Optional[float] = None`, `input_tokens: Optional[int] = None`, `output_tokens: Optional[int] = None`, `prompt_hash: Optional[str] = None`. Because `_append` uses `model_dump(exclude_none=True)`, the JSONL trail carries them automatically when set and omits them when `None` — no `_append` change.

3. **`ContextBus` fields + helper** (`agent_core/context/context_bus.py`, VD6). Add `llm_cost_usd`, `llm_input_tokens`, `llm_output_tokens` (`Optional[float]`/`Optional[int]`, default `None`) and `prompt_hash: Optional[str] = None`. Add:
   ```python
   def accumulate_llm_usage(self, usage) -> None:
       if usage is None:
           return
       if usage.cost_usd is not None:
           self.llm_cost_usd = (self.llm_cost_usd or 0.0) + usage.cost_usd
       if usage.input_tokens is not None:
           self.llm_input_tokens = (self.llm_input_tokens or 0) + usage.input_tokens
       if usage.output_tokens is not None:
           self.llm_output_tokens = (self.llm_output_tokens or 0) + usage.output_tokens
   ```
   Type the param loosely (`usage: "LLMUsage | None"` under `TYPE_CHECKING`, or just no annotation) to avoid an `agent_core.models` import cycle if one exists — check first.

4. **Alembic migration** `agent_monitoring/migrations/versions/0016_run_cost_and_prompt_telemetry.py` (VD2). `down_revision = "0015_approvals_assigned_to"`. `upgrade()`: `op.add_column("runs", sa.Column("cost_usd", sa.Float(), nullable=True))` and likewise `input_tokens` / `output_tokens` as `sa.Integer()`, `prompt_hash` as `sa.String()`. `downgrade()`: drop all four. SQLite needs `with op.batch_alter_table("runs") as batch: batch.add_column(...)` for the add too if you match the repo's existing batch style — check `0011_approval_job_id.py` and `0005_actor_attribution.py` and copy whichever pattern they use for `runs`.

5. **`record_run_complete` — both backends** (`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, VD9). Add trailing optional params `cost_usd=None, input_tokens=None, output_tokens=None, prompt_hash=None`. Extend the `UPDATE runs SET ...` to also set the four columns (`COALESCE` not needed — a re-complete with `None` legitimately clears, but that path does not occur). Mirror in `db.py`'s router if it re-exports a typed signature.

6. **`record_run_start` / `record_terminal_run`** (`agent_monitoring/db_sqlite.py`, `db_postgres.py`, `history.py`). `record_run_start`'s `INSERT OR REPLACE` / `INSERT ... ON CONFLICT` gains the four columns, written from `record.*` (all `None` at start for the subprocess path; populated for `record_terminal_run`'s already-terminal record). Add the four placeholders to the column list and values tuple.

7. **`AgentHistoryEngine.complete_run` + `finish_run_record`** (`history.py`, `instrumentation.py`, VD9). `complete_run` gains the four optional params and forwards them to `_write_sqlite_complete` → `db.record_run_complete`, and includes them on the `record` it builds for the `"complete"` JSONL event. `finish_run_record(run_id, status, context, ...)` reads `context.llm_cost_usd` / `llm_input_tokens` / `llm_output_tokens` / `context.prompt_hash` and passes them into `engine.complete_run(...)`.

8. **Round-trip test** (`tests/agent_monitoring/test_db.py`, K7 — confirm with the user first). One test: `record_run_start` a running row, then `record_run_complete(conn, run_id, "succeeded", cost_usd=0.0123, input_tokens=100, output_tokens=50, prompt_hash="sha256:abc123")`, then `get_run` and assert the four fields round-trip. One test: a `record_run_complete` with the four params omitted leaves them `NULL`.

9. **Map.** `docs/constitution/product/map/04-data-contracts.md` — the `runs` / `AgentRunRecord` contract row gains the four nullable fields with their "NULL = not captured" semantics.

---

## Evaluation Criteria

- [ ] `uv run python -c "from agent_monitoring import db; c = db.get_connection(); print([r[1] for r in c.execute('PRAGMA table_info(runs)')])"` lists `cost_usd`, `input_tokens`, `output_tokens`, `prompt_hash`
- [ ] `uv run alembic -c agent_monitoring/alembic.ini heads` shows `0016_run_cost_and_prompt_telemetry`; `alembic downgrade -1` then `upgrade head` is clean
- [ ] A fabricated run row round-trips all four fields through `record_run_complete` → `get_run` (new test)
- [ ] `record_run_complete` with the four params omitted → columns are `NULL`, not `0` (new test)
- [ ] `grep -rn "cost_usd\|last_usage" agent_core/models/client.py` shows `LLMUsage` + the `last_usage` attribute declared (value still `None` — task 02 populates it)
- [ ] `grep -rn "accumulate_llm_usage\|llm_cost_usd" agent_core/context/context_bus.py` present
- [ ] `grep -rn "ResultMessage\|total_cost_usd" agent_core/models/agent_sdk_client.py` **unchanged** from baseline (task 02's job)
- [ ] `uv run pytest` passes at ≥ baseline + new tests
- [ ] `map/04-data-contracts.md` updated

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per spec-plan §2.3.1 — steps by number, criteria + signal, test count before/after, files touched, and that task 02 (engine capture) is next.
- Reconcile every doc section the `docs_sync` hook names.
