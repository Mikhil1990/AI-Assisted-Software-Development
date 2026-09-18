# 0160. Every high- or max-reasoning-effort agent gets a 32,000-token ceiling, and no agent runs at max

**Status:** Accepted
**Date:** 2026-09-18
**Stream:** `agent-context`
**Extends:** [ADR 0156](0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md)
(the `reasoning_effort` column) and [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
(a ceiling is insurance, not spend). Raises the per-key ceilings ADR 0119 (class D, 8000) and
ADR 0122 (`change_impact`, 12000) set; neither ADR is edited.

## Context

A reasoning model writes its private reasoning and its answer into the same `max_tokens`
allowance. When reasoning uses it all, the reply comes back empty — and the reasoning tokens are
still billed. OpenAI's reasoning-model guide names exactly this failure and recommends
**reserving at least 25,000 tokens for reasoning and output** when working with these models
([Reasoning models](https://developers.openai.com/api/docs/guides/reasoning)).

This repo has now hit it three times:

- `change_impact` at the inherited 4000 → empty report on 3/3 runs (ADR 0122, raised to 12000).
- `doc_ranker` borrowing `baseline_deriver`'s `high`/8000 → empty on 3/3 runs (ADR 0158 §2,
  2026-09-18 — fixed there by dropping it to `low`).
- And the exposure was still wide open: **seven** keys at `reasoning_effort: high` or `max` set no
  ceiling at all and inherited the top-level `llm.max_tokens` default of **4000** —
  `product_understanding`, `pr_review`, `feature_planning` (DeepSeek-V4.1-flash),
  `infrastructure_propose` (`max`), `repo_profile_deriver`, `connector_remediation`, plus the
  ranking pass before its fix. Only `change_impact` (12000), `onboarding_interview` (12000),
  `baseline_deriver` (8000) and `session_digest` (8000) had ever been measured and raised.

Both models serving these keys take a **1,040k-token context** and allow up to **131,072 output
tokens** on Fireworks ([GLM 5.3 Flash](https://fireworks.ai/models/fireworks/glm-5p3-flash),
[DeepSeek V4.1 Flash](https://fireworks.ai/models/deepseek-ai/deepseek-v4p1-flash)), so there is
no window or provider constraint pressing on the ceiling at these sizes.

## Decision

**Every key at `reasoning_effort: high` or `max` carries `max_tokens: 32000`.** Ten keys, in
`config/config.example.json` and `config/local.json` alike.

- **One number, not a per-key tuning.** 32,000 clears the ≥25,000 reserve with headroom, is a
  quarter of the 131,072 provider cap, and needs no per-agent measurement to be safe. Per-key
  tuning is how seven keys ended up at an untuned 4000: each was waiting on a measurement nobody
  took.
- **It is a ceiling, not spend** (ADR 0122). A call that needs 1,500 tokens still uses 1,500.
  What changes is that a call which *would* have been cut off now finishes.
- **Low-effort keys are unchanged** at the inherited 4000. They reason little by construction, their
  replies are bounded (class B narration, class C structured output), and none has been measured
  truncating.

### No agent runs at `reasoning_effort: max`

The two `max` keys — `change_impact` and `infrastructure_propose` — drop to **`high`**, by the
user's call in the session that wrote this ADR: `max` spends reasoning the task does not repay.
`change_impact` was put at `max` because ADR 0122 found it reasoning-hungry, but what ADR 0122
actually measured was a *4000-token ceiling* producing empty replies — the ceiling was the
failure, not the effort level, and that ceiling is now 32,000. If `change_impact` quality drops
measurably at `high`, raising it back is a telemetry-backed change, not a default.

## Consequences

- The empty-reply failure is closed for every reasoning-heavy key at once rather than one incident
  at a time.
- A call that previously failed fast by truncating now runs to completion — slower and costing its
  real length, which is the point.
- No new cost when nothing was truncating; a run-away reasoning trace can now spend up to 32,000
  tokens where it was capped at 4,000–12,000. Telemetry (`model_pass_telemetry`) is where that would
  show up.
- Adding a new high/max key without `max_tokens` quietly reintroduces the 4000 inheritance. The
  config block's `_comment` now says so; nothing enforces it.

## Alternatives rejected

- **"Set it very high."** Unnecessary — nothing needs more than 32k today — and a very high ceiling
  mostly buys a larger worst case for a runaway trace.
- **Raise the global `llm.max_tokens` default instead.** Would silently move every low-effort key
  too, for no measured reason, and hide which keys are reasoning-heavy.
- **Keep measuring and raising per key.** That is the status quo that left seven keys exposed.
