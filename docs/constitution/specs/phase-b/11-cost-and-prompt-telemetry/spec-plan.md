# Spec Plan: Cost, Token & Prompt-Version Telemetry

**Status:** `built` · 2026-08-29 · unit P6 · tests 142 · [ADR 0046](../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md). SDK-engine runs get real cost + tokens from `ResultMessage`; legacy-engine gets tokens only (`cost_usd` null — no rate table, deliberate); native gets nulls + optional `POST /api/runs` passthrough. One `prompt_hash` per run over the four LLM-calling primaries' effective prompt. Additive nullable columns, Alembic `0016`. `GET /api/stats.total_cost_usd` + `RunDetail.tsx` line + Activity "Total spend". **Open:** one live-model end-to-end run (no credentials in the build env)

**Phase:** B — Agent Monitoring + Human Platform · **Unit:** P6 (track P)
**Version:** v2+ — **BUILT 2026-08-29** (tasks 01–03; ADR 0046). All Success Criteria met except one live-model end-to-end run (no SDK/provider credentials in the build environment — engine capture, agent wiring and the record path are each verified in isolation).
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md)
**Blocks:** a real evaluation engine beyond [05-eval-harness](../05-eval-harness/spec-plan.md)

---

## Problem

Two small gaps that every comparable observability tool treats as table stakes, both deferred
from v1 as good-to-haves:

1. **Cost/token capture.** `ClaudeAgentSDKClient` already *receives*
   `ResultMessage.total_cost_usd` and `.usage` — and discards them. The data is in hand and
   thrown away, which is the cheapest possible gap to close.
2. **Prompt-version stamping.** Nothing links a run to which `agent_core/prompts/*/system.md`
   revision produced it. Without that, no eval work beyond fixture-replay is possible: you
   cannot correlate a quality change to a prompt change you cannot identify.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `cost_usd` / token usage on `AgentRunRecord` | ✅ Built (tasks 01/02) | SDK: real from `ResultMessage`. Legacy: tokens only, `cost_usd` null (no rate table — ADR 0046 §1). Native: null passthrough (VD10) |
| 2 | Cost visible per run in the UI | ✅ Built (task 03) | `RunDetail.tsx` — cost, tokens, prompt hash (VD12) |
| 3 | Aggregate cost on the dashboard | ✅ Built (task 03) | `GET /api/stats` `total_cost_usd`, NULLs skipped; "Total spend" in the Activity header (VD11) |
| 4 | Hash/tag of the effective prompt per run | ✅ Built (task 02) | One `prompt_hash` per run — the four LLM-calling primaries stamp it (PU is deterministic; PR-review inherits Change Impact's), effective prompt, hash-only (ADR 0046 §3, VD7) |
| 5 | Correlate runs to prompt revisions | ✅ Partial, as designed (task 02) | Hash identifies *that* the effective prompt changed; resolving a hash → text needs a prompt registry — a later unit, not this one |
| 6 | Agent Evaluation Engine — drift, regression, prompt effectiveness | ⛔ Out of scope | ADR 0046 §6 — keeps its trigger; grows out of [05](../05-eval-harness/spec-plan.md) once this data exists |
| 7 | Fireworks-vs-Claude side-by-side comparison | ⛔ Out of scope | ADR 0046 §6 — keeps its trigger; cost comparison is token-based where either config is legacy-engine |
| 8 | Per-agent provider config (the thing that makes cost comparison actionable) | ✅ Built (2026-08-16) | `load_config(repo_root, agent=...)` — per-agent overrides via `llm.agents.<agent>` or env; wired into every multi-agent command |

---

## Start here

| Step | Task file | Ends with |
|---|---|---|
| 1 | [tasks/01-schema-and-record-plumbing.md](tasks/01-schema-and-record-plumbing.md) | four nullable columns on `runs` (both backends) + `AgentRunRecord` + `ContextBus` fields; Alembic `0016`; `finish_run_record` writes them from the ContextBus totals; dual-write still best-effort |
| 2 | [tasks/02-capture-at-the-engines.md](tasks/02-capture-at-the-engines.md) | `LLMUsage` + `last_usage` on both clients (SDK from `ResultMessage`, legacy from the `usage` block, `cost_usd=None`); `effective_prompt_hash` helper wired into the five primary agents; PU accumulates usage |
| 3 | [tasks/03-surfaces.md](tasks/03-surfaces.md) | `RunIngestRequest` optional passthrough; `GET /api/stats` `total_cost_usd`; `Run` + `Stats` TS types; `RunDetail.tsx` shows cost / tokens / prompt hash |

**Test baseline to record before Step 1:** run `uv sync --extra dev --extra monitoring && uv run pytest`
and note the count. Expected ≈ **137 passed** (phase-b/10 unit S1 closed at `137 passed`, 2026-08-29 —
specs/README.md line 97); if yours differs, say so before starting.

**Review Notes** (regressions that pass a naive reading of the success criteria):
- The prompt hash must cover the **effective** prompt — override-or-packaged `system.md` **plus** the
  appended detection-mode block **plus** the resolved `user_template.md`. A hash over the packaged
  default alone silently mislabels every override/detection-mode run. Verify by flipping `--detection-mode`
  and asserting the hash changes.
- The SDK `usage` capture must sit where `message.is_error` is already checked, and must **not** raise
  if `total_cost_usd` / `usage` are absent on some SDK version — `last_usage` stays `None`, the run does
  not break.
- `last_usage` is **per client instance and per call**. A run with Product Understanding + a primary
  agent uses two client instances; totals must **accumulate** on the `ContextBus`, not overwrite.
- `total_cost_usd` in `GET /api/stats` must **skip `NULL`s** (legacy + native + pre-unit runs), not
  coerce them to 0 — a `SUM` already does this; a Python fold must replicate it.
- Confirm the SQLite `cost_usd` write is still inside the same try/except-and-log dual-write pattern
  (Phase B v1 never-break-a-run rule).

## Verified Decisions

Implementation-shape decisions closed 2026-08-29. Product-shape decisions are in
[ADR 0046](../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md);
do not re-open either set.

| # | Decision | Detail |
|---|---|---|
| VD1 | **New columns** | `runs.cost_usd` (`REAL`/`DOUBLE PRECISION`, NULL), `runs.input_tokens` (`INTEGER`, NULL), `runs.output_tokens` (`INTEGER`, NULL), `runs.prompt_hash` (`TEXT`, NULL). Mirror as `Optional[float]` / `Optional[int]` / `Optional[str]` fields on `AgentRunRecord` (default `None`). |
| VD2 | **Migration** | One Alembic revision `0016_run_cost_and_prompt_telemetry`, down-revision `0015_approvals_assigned_to`, `op.add_column` × 4 in `upgrade`, `op.drop_column` × 4 in `downgrade`. No backfill. SQLite `drop_column` needs `batch_alter_table` (match `0011`/`0005` style). |
| VD3 | **`LLMUsage`** | `class LLMUsage(BaseModel): cost_usd: Optional[float] = None; input_tokens: Optional[int] = None; output_tokens: Optional[int] = None`. Lives in `agent_core/models/client.py`. `LLMClient` protocol gains `last_usage: Optional[LLMUsage]` (default `None` on both concrete clients, set after each `call()`). |
| VD4 | **Legacy token parse** | In `UnifiedLLMClient._call_fireworks` / `_call_openai` / `_call_anthropic`: on a 200, read `data.get("usage")` — OpenAI/Fireworks `prompt_tokens` / `completion_tokens`; Anthropic `input_tokens` / `output_tokens`. Set `self.last_usage = LLMUsage(cost_usd=None, input_tokens=..., output_tokens=...)`. Missing/partial `usage` ⇒ the fields it lacks stay `None`; never raise. |
| VD5 | **SDK capture** | In `ClaudeAgentSDKClient._call_async`, in the `ResultMessage` branch (non-error): `self.last_usage = LLMUsage(cost_usd=getattr(message, "total_cost_usd", None), input_tokens=<usage.input_tokens>, output_tokens=<usage.output_tokens>)`, guarded so an absent attribute yields `None`. `retry_with_backoff` wraps `_call_async`; `last_usage` reflects the successful attempt. |
| VD6 | **ContextBus** | Add `llm_cost_usd: Optional[float] = None`, `llm_input_tokens: Optional[int] = None`, `llm_output_tokens: Optional[int] = None`, `prompt_hash: Optional[str] = None`. Add `accumulate_llm_usage(self, usage: Optional["LLMUsage"]) -> None` — for each of the three numeric fields, `field = (field or 0) + value` **only when `value is not None`**; leaves the field `None` if no call ever supplied that number. |
| VD7 | **Prompt hash** | Helper `effective_prompt_hash(system_prompt: str, user_content: str) -> str` in `agent_core/agents/base.py` (or a new `agent_core/agents/_prompt_hash.py` if `base.py` is kept import-light) → `"sha256:" + hashlib.sha256((system_prompt + "\x00" + user_content).encode()).hexdigest()[:16]`. Each primary agent (`ChangeImpactAnalysisAgent`, `CodeCorrectionAgent`, `FeaturePlanningAgent`, `FeatureBuildAgent`, `PRReviewAgent`), right before its `self.llm_client.call(...)`, sets `context.prompt_hash = effective_prompt_hash(system_prompt, user_content)` on the **fully composed** strings (after the detection-mode append). Last writer wins; the primary agent runs last in every pipeline. |
| VD8 | **Usage accumulation wiring** | Every agent that calls an LLM (`ProductUnderstandingAgent` + the five primaries) calls `context.accumulate_llm_usage(self.llm_client.last_usage)` immediately after `self.llm_client.call(...)`. |
| VD9 | **Record write** | `finish_run_record(...)` reads `context.llm_cost_usd` / `llm_input_tokens` / `llm_output_tokens` / `prompt_hash` and passes them to `engine.complete_run(...)`, which forwards to `db.record_run_complete(...)`. Extend `record_run_complete` (both backends) with the four optional params, appended to the existing `UPDATE runs SET ...`. `record_terminal_run`'s single `_write_sqlite_start` also carries them (from the record). |
| VD10 | **Native passthrough** | `RunIngestRequest` gains `cost_usd: Optional[float] = None`, `input_tokens: Optional[int] = None`, `output_tokens: Optional[int] = None`. `api_ingest_run` copies them onto the `AgentRunRecord` it builds. No `prompt_hash` field. `agent-cli report-run` does **not** gain flags for them in this unit (no source to populate them). |
| VD11 | **Stats aggregate** | `get_stats` (both backends) adds `total_cost_usd`: `SELECT SUM(cost_usd) FROM runs WHERE tenant_id = ?` (NULL if every row is NULL → return `0.0` or `None`; pick `None` and let the UI show "—"). `Stats` TS type gains `total_cost_usd: number | null`. Surface it in the view that renders run stats (`fetchStats` currently feeds only `Nav.tsx`'s approval badge — add a compact "total spend" figure to the Activity page header; if that is more than a one-line addition, a `total_cost_usd` line in `Nav.tsx`'s existing stats fetch is the fallback). |
| VD12 | **Per-run UI** | `Run` TS type gains `cost_usd: number | null`, `input_tokens: number | null`, `output_tokens: number | null`, `prompt_hash: string | null`. `RunDetail.tsx` renders them near `initiated_by` — cost as `$0.0000` or "—", tokens as `in / out`, hash as a monospace `<code>` (full 23-char `sha256:...` string). No new API call — `GET /api/runs/{id}` already returns `SELECT *`. |

## Functional Behavior (proposed)

```
LLM call completes
  → ResultMessage { total_cost_usd, usage }
  → recorded on the run record  (currently: discarded)
run starts
  → hash(system prompt + user template) → stamped on the run
  → later: "did quality change when prompt X changed?" becomes answerable
```

Item 8 is why this matters more than it did in August: per-agent provider config already lets
Feature Build run on a cheap model while Change Impact runs on Claude — but with no cost data,
nobody can tell whether that trade was worth making.

---

## Contracts (proposed)

Both fields are additive to `AgentRunRecord` and must follow the dual-write path's
never-break-a-run rule. Prompt hashing must cover the *effective* prompt — including
repo-specific overrides and the detection-mode block — or the stamp identifies the wrong thing.

---

## Risks & Open Questions

*(all resolved by [ADR 0046](../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) — kept for the record)*

- ~~Cost from the SDK covers SDK-engine runs only; legacy-engine runs need their own accounting.~~
  **Resolved:** legacy-engine records token counts, `cost_usd` stays null — no rate table in this unit
  (ADR 0046 §1). Recorded as a deliberate gap, not a bug.
- ~~The native-skill path has no run record at all, so its cost is invisible by construction.~~
  Native runs now reach the store (phase-b/13). Cost/token stay null; `POST /api/runs` gains optional
  passthrough fields (VD10) so a future mechanism needs no endpoint change.
- ~~A prompt hash over the packaged prompt alone would silently mislabel every run that used an
  override.~~ **Resolved:** the hash is computed inside the agent over the fully composed effective
  prompt (override/packaged `system.md` + detection-mode block + resolved user template) — VD7, and a
  named Review Note.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Two fields and a hash — no telemetry pipeline |
| **Execution Enforcement** | Deferred explicitly, with the dependency (stamping → evals) recorded |

---

## Success Criteria

- [x] Every SDK-engine run records cost and token usage; every legacy-engine run records token usage (cost null) — *engine capture verified with fakes; live-model run still owed*
- [x] `GET /api/stats` returns `total_cost_usd` (NULLs skipped, `null` when all-NULL) and it is surfaced as "Total spend" in the Activity header
- [x] A run's `prompt_hash` identifies the exact effective prompt that produced it (changes when `--detection-mode` changes — verified)
- [x] Two provider configs can be compared on tokens always, and on cost where both run on the SDK engine (documented limit — ADR 0046)
- [x] No run that succeeds today fails because of these additive columns (dual-write still best-effort) — `142 passed`, unchanged across all three tasks

---

## Review Notes

Moved up to the **Start here** section (read them before implementing, not at review time).
