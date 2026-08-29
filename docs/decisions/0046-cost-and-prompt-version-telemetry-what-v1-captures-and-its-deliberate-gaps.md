# 0046. Cost, token & prompt-version telemetry: what v1 captures, how usage crosses the LLM seam, and the gaps left deliberate

**Status:** Accepted
**Date:** 2026-08-29
**Implements:** [phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) /
unit **P6** — closes gaps 1 and 2 of the 2026-08-10 Phase B review (cost/token capture, prompt-version
stamping).
**Relates to:** [ADR 0007](0007-storage-backend-router.md) (the storage seam these columns are additive
to), [ADR 0009](0009-jsonl-as-source-of-truth-audit-log.md) (JSONL stays the audit source of truth),
[ADR 0019](0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) (Alembic owns the schema),
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §5 (which parked
native-run cost/token/prompt capture here).

## Context

`ClaudeAgentSDKClient` already *receives* `ResultMessage.total_cost_usd` and `.usage` and drops them on
the floor ([agent_core/models/agent_sdk_client.py](../../agent_core/models/agent_sdk_client.py) inspects
the `ResultMessage` only for `.is_error`). Nothing links a run to the prompt revision that produced it,
so no eval work beyond fixture-replay is possible. Per-agent provider config shipped in 2026-08
(`load_config(repo_root, agent=...)`) — Feature Build can run on a cheap model while Change Impact runs
on Claude — but with no cost or token data nobody can tell whether that trade was worth making. That is
the concrete "why now".

Three execution paths hand back three different receipts:

| Path | What it is | What the provider returns |
|---|---|---|
| **SDK-engine** | `ClaudeAgentSDKClient` spawns the `claude` CLI | `total_cost_usd` **and** token `usage` |
| **legacy-engine** | `UnifiedLLMClient` calls Fireworks / OpenAI / Anthropic over HTTP | token `usage` block, **no cost** |
| **native-skill** | reasoning happens in the caller's Claude Code session; `agent-cli` only drives deterministic helpers and reports via `POST /api/runs` (ADR 0044) | nothing reaches our code |

The seam every agent depends on is `LLMClient.call(system_prompt, user_content) -> str`
([agent_core/models/client.py](../../agent_core/models/client.py)). It returns a bare string; the usage
numbers have nowhere to go. Both concrete clients and every agent and test are built on that signature.

The effective prompt an agent actually sends is not the packaged file. It is the resolved `system.md`
(the packaged default **or** a repo-specific override loaded from `prompt_dir`), **plus** the appended
detection-mode block (`_DETECTION_MODE_INSTRUCTIONS[mode]`, Change Impact only), **plus** the resolved
`user_template.md`. A hash over the packaged default alone would mislabel every run that used an override
or a detection mode.

## Decision

### 1. v1 coverage: SDK gets everything, legacy gets tokens, native gets nulls — and the gaps are deliberate

| Path | `cost_usd` | `input_tokens` / `output_tokens` | `prompt_hash` |
|---|---|---|---|
| **SDK-engine** | real, from `ResultMessage.total_cost_usd` | real, from `ResultMessage.usage` | real |
| **legacy-engine** | **null** | real, from the provider's `usage` block | real |
| **native-skill** | null (optional passthrough — see item 5) | null (optional passthrough) | null |

- **No price table.** Converting legacy-engine tokens to dollars would need a per-model USD rate table
  maintained in this repo, re-touched on every vendor price change, for a product with no paying
  customers. Token counts already answer the cheap-model-vs-Claude question well enough. A rate table
  can be added later without a schema change; until then legacy `cost_usd` is null, not estimated.
- **Native-skill cost/token is null by construction.** The reasoning runs in a session `agent-cli`
  cannot observe. `POST /api/runs` gains *optional* cost/token fields now (item 5) so a future
  mechanism can fill them without an endpoint change, but nothing fills them in this unit.
- **These nulls are recorded here as intentional**, not as latent bugs. A consumer of the run record
  must treat `cost_usd is None` as "not captured for this engine", never as "$0".

### 2. Usage crosses the `LLMClient` seam via a side-channel attribute, not a return-type change

`call(system_prompt, user_content) -> str` is **unchanged**. After each call, the client sets
`self.last_usage: Optional[LLMUsage]` — a small value object `{cost_usd, input_tokens, output_tokens}` —
which the caller may read. `UnifiedLLMClient` populates it from the provider `usage` block with
`cost_usd=None`; `ClaudeAgentSDKClient` populates it from the non-error `ResultMessage`.

This is a K1 seam touch, hence this ADR. **Rejected — change `call()` to return `{text, usage}`.** It is
the cleaner long-term shape, but it rewrites every agent, every call site, and every test at once — a
blast radius the never-break-a-run rule does not justify for a v1 telemetry add-on. The side-channel is
additive: code that ignores `last_usage` behaves exactly as before. If a second consumer ever needs
usage inline, the return type can change then, on evidence.

`last_usage` reflects the **most recent** call on that client instance. A run that makes several LLM
calls (e.g. Product Understanding then Change Impact, on separate client instances) **accumulates**:
each agent adds its client's `last_usage` into running totals on the `ContextBus`, and the run record is
written from those totals at completion.

### 3. One prompt-version hash per run — the effective prompt of the run's primary reasoning agent

The run record carries a single `prompt_hash`. It is `sha256:` + the first 16 hex chars of
`SHA-256(effective_system_prompt + "\x00" + effective_user_prompt)`, where "effective" means fully
resolved: override-or-packaged `system.md`, plus the detection-mode block if one was appended, plus the
resolved `user_template.md`.

- Computed **inside the agent**, immediately before `self.llm_client.call(...)`, and written to
  `ContextBus.prompt_hash`.
- **Last writer wins, and the primary agent runs last.** For `impact` the only writer is Change Impact;
  for `correct` the pipeline runs Change Impact then Code Correction, so Code Correction's hash is the
  one kept; `plan` → Feature Planning; `build` → Feature Build; `review` → PR Review. Product
  Understanding contributes usage totals but does not write `prompt_hash`. No action→agent lookup table
  is needed — ordering already produces the right answer.
- **Hash only.** There is no prompt registry to resolve a hash back to text, and building one is not in
  this unit. Two runs with the same hash used the same effective prompt; a changed hash means the
  effective prompt changed. The per-agent effective prompts are already in the `ContextBus` snapshot if
  a future unit wants a resolvable index. **Rejected — store the full effective prompt text on every
  run row** (row bloat) and **a per-agent hash map on the row** (JSON blob for a correlation nobody has
  asked for).

### 4. Schema fields are additive, nullable, and dual-written best-effort

`cost_usd`, `input_tokens`, `output_tokens`, `prompt_hash` are new **nullable** columns on `runs` (both
the SQLite and Postgres backends) and new optional fields on `AgentRunRecord`. One Alembic migration
adds them. They ride the existing dual-write path: JSONL via `model_dump`, SQLite best-effort — a write
failure here is logged and swallowed exactly as today. A run that predates this unit, or an engine that
does not supply a value, leaves the column `NULL`. Nothing about a run that succeeds today can fail
because of this change (the Phase B v1 risk posture, [phase-b/01](../constitution/specs/phase-b/01-run-history-store/spec-plan.md)).

### 5. `POST /api/runs` gains optional cost/token passthrough

`RunIngestRequest` gains `cost_usd`, `input_tokens`, `output_tokens` — all optional, all defaulting to
`None`. If present the server writes them onto the run record; if absent the columns stay `NULL`. This
costs three optional fields now and means a future native-run cost mechanism needs no endpoint or schema
change — consistent with ADR 0044 §5's stated intent. `prompt_hash` is **not** added to the ingest body
in this unit: a native run has no single "effective prompt" our code composed.

### 6. Scope stops before the Evaluation Engine and the provider side-by-side

Planned-scope items 6 (Agent Evaluation Engine — drift, regression, prompt effectiveness) and 7
(Fireworks-vs-Claude side-by-side) stay **out**. They keep their existing triggers in the spec. This
unit delivers the data those features need — per-run cost, tokens, and a prompt identity — and nothing
that consumes it beyond display and one aggregate.

## Consequences

- **`AgentRunRecord` + `runs` gain four nullable columns**; `docs/constitution/product/map/04-data-contracts.md`
  updates the run contract. One Alembic migration (`0015_*`), no data backfill.
- **A new `LLMUsage` value object and a `last_usage` attribute** on both LLM clients;
  `docs/constitution/product/map/02-module-graph.md` — no new module edge (it is within
  `agent_core/models/`), but the `LLMClient` protocol description in
  `map/05-public-surfaces.md` notes the new optional attribute.
- **`ContextBus` gains `llm_cost_usd`, `llm_input_tokens`, `llm_output_tokens`, `prompt_hash`** (all
  `Optional`, on the snapshot) plus an `accumulate_llm_usage` helper.
- **Every primary LLM agent** (`change_impact`, `code_correction`, `feature_planning`, `feature_build`,
  `pr_review`) computes and stamps the effective-prompt hash; Product Understanding accumulates usage.
- **`GET /api/stats` gains `total_cost_usd`** (sum over the org's runs, `NULL`s skipped); `get_stats`
  changes in both backends; the `Stats` TS type gains the field and it is surfaced in the run-stats
  view. `GET /api/runs/{id}` already returns `SELECT *`, so the per-run fields flow with no route
  change; `RunDetail.tsx` renders cost, tokens, and the prompt hash.
- **`RunIngestRequest` gains three optional fields**; `map/05-public-surfaces.md` and
  `map/04-data-contracts.md` note the extended body.
- **The spec's success criterion "Two provider configurations can be compared on cost and quality
  together" is partially met**: cost is comparable only where both configs run on the SDK engine;
  where one is legacy, the comparison is on tokens + the (null-aware) cost. Recorded as a known limit.
- **`legacy-engine cost is permanently null until a rate table exists.**  If a customer needs
  dollar-accurate cross-vendor numbers, that is a new unit (rate table + a `cost_source` marker), not a
  patch to this one.
