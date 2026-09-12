# 0116. The workload-class table is repinned onto live Fireworks slugs; `qwen3p7-plus` does not exist

**Status:** Accepted — the **class-D model** stands as written again: [0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md) moved it to Nemotron Lightning and is superseded by [0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md), which restores `glm-5p3-flash` and keeps `max_tokens` 8000. The **one part of this ADR that does not stand** is its rule that an agent added without an entry lands in class D: retired by 0118 §3 and upheld by 0119 §3 — the process-wide default is a deliberate middle and inherits no class. Classes A, A′, B, C and E stand as written; the class-A pick is re-confirmed on measurement by [0120](0120-the-cacheable-prefix-is-model-specific-and-no-shared-leading-block-is-added.md) §4. **Class A′ gains a `max_tokens` ceiling from [0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §1** — 12000, because at the inherited 4000 `change_impact` returned an empty report on 3/3 measured runs. **Class A's membership is narrowed by [0121](0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md) §4:** `pr_review` is removed from the table — it makes no model call of its own — and the three paths on which this table was never in force are closed there.
**Date:** 2026-09-12

Supersedes [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md).

## Context

[ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)
decided that an agent's model follows its **workload class**, not its name, and wrote a five-class
table. That decision is not in question here. What is in question is every slug in it.

ADR 0069 recorded its own exposure in §Consequences: *"Model slugs are unverified against the live
registry. Only `qwen3p7-plus` is confirmed in use. The other four were read from Fireworks' published
serverless pricing and must be resolved against `GET /v1/models` with a real key before being pinned."*

That verification was run on **2026-09-12**, with the configured key, as a minimal
`POST /v1/chat/completions` against each slug:

| Slug | Result |
|---|---|
| `accounts/fireworks/models/qwen3p7-plus` | **HTTP 404** — `Model not found, inaccessible, and/or not deployed` |
| `accounts/fireworks/models/deepseek-v4p1-flash` | HTTP 200 |
| `accounts/fireworks/models/glm-5p3-flash` | HTTP 200 |
| `accounts/fireworks/models/deepseek-v4-flash-0731` | HTTP 200 |
| `accounts/fireworks/models/glm-5p3` | HTTP 200 |

**The one slug ADR 0069 believed was confirmed is the one that does not exist.** It is the
process-wide default in `config/local.json`, the hardcoded fallback in `cli_config.py`, the Pydantic
default on `LLMConfig`, the Fireworks default in `providers.py`, the pinned class-C constant in both
`packet_shape_review.py` and `skill_compiler.py`, the GitHub Action's default, and the value
`scripts/bootstrap_repo.py` writes into a fresh config. Every class-C and class-D call, plus every
agent with no per-agent entry — which today is **every agent**, because no `llm.agents` block has
ever existed in `config/local.json` — resolves to a 404. Class A and class B were never reachable
either: the per-agent block that would have selected them was never written.

So ADR 0069's table has been decided but never *in force*. This ADR repins it onto slugs that
resolve, and writes the per-agent block that makes the classes real.

Current published serverless pricing (docs.fireworks.ai/serverless/pricing, read 2026-09-12),
per 1M tokens, input / cached-input / output:

| Model | Standard |
|---|---|
| DeepSeek V4.1 Flash | $0.22 / **$0.007** / $0.66 |
| DeepSeek V4 Flash (0731) | $0.22 / $0.007 / $0.66 |
| GLM 5.3 Flash | **$0.15** / $0.03 / **$0.50** |
| GLM 5.3 | $1.40 / $0.26 / $4.40 |

## Decision

**The workload-class table stands; its model column is replaced.** Classes, membership rules, and
"the class table is the unit of change" are carried over from ADR 0069 unchanged.

| Class | Agent keys | Model |
|---|---|---|
| **A — long-context repo reasoning** | `product_understanding`, `pr_review`, `feature_planning` | `accounts/fireworks/models/deepseek-v4p1-flash` |
| **A′ — `change_impact`** | `change_impact` | `accounts/fireworks/models/glm-5p3-flash` |
| **B — narrating bounded deterministic findings** | `audit`, `infra_audit`, `devops`, `sre` | `accounts/fireworks/models/glm-5p3-flash` |
| **C — structured output on a fail-closed path** | `infrastructure`, `auto_persona_decision`, `shape_review`, `skill_compile` | `accounts/fireworks/models/glm-5p3-flash`, `temperature` 0.0–0.2, grammar mode |
| **D — document drafting for human ratification** | `baseline_deriver`, `session_digest` | `accounts/fireworks/models/glm-5p3-flash`, `max_tokens` 8000 (briefly Nemotron Lightning under [0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md); restored by [0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md)) |
| **E — code generation** | `feature_build`, `code_correction` | `claude-agent-sdk` |

The process-wide default becomes `accounts/fireworks/models/glm-5p3-flash` — class D's model — so
ADR 0069's rule that *"an agent added without an entry lands in class D"* keeps holding rather than
landing it on a 404. (**Amended by [0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md) §3:**
class D moved to Nemotron Lightning and the default did *not* follow it, so the default is now a
deliberate middle rather than class D's model, and that inheritance rule is retired.)

Three things follow, and are part of the decision:

1. **Class B moves off a working model deliberately.** `deepseek-v4-flash-0731` resolves; it is not
   broken. Class B is bounded single-shot narration of an already-computed finding — low reuse, so
   cold input and output dominate, and there GLM 5.3 Flash is cheaper on both legs ($0.15 + $0.50 vs
   $0.22 + $0.66, ≈30% less per call). Cached-input price is the leg class B least exercises, which
   is exactly why the class-A reasoning below does not apply to it.

2. **Class A splits, because one of its four members was measured and does not fit it.**
   DeepSeek V4.1 Flash is chosen for class A on its cached-input price ($0.007/M, ~4.3×
   cheaper than GLM 5.3 Flash's $0.03/M) against a large reused prefix. It is *dearer* than
   GLM 5.3 Flash on both cold input and output, so it only pays above a cache hit rate of

   > h > (0.07 + 0.16·O/I) / 0.093 ≈ **0.79** at a typical O/I of 0.02.

   A real Change Impact prompt was measured on this repository (2026-09-12, `HEAD~1..HEAD`):
   **545,386 chars, of which 1,801 — 0.33% — are static.** The 493,545-char Product
   Understanding block is not the codebase map; it is a diff-scoped projection of it
   (`edges` alone is 321,519 chars) and changes with every diff. `change_impact` therefore
   cannot reach 0.79 by any prompt ordering, and is pinned to `glm-5p3-flash`, which is
   ~31% cheaper per call at that size ($0.021 vs $0.031 at ~136k input tokens).

   The other three class-A members do carry genuinely static blocks — the org product
   profile, mirrored docs and repo profile for `product_understanding`, the product rules
   for `feature_planning` — and those blocks were reordered to the front of the prompt by
   [ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md).
   Measured after that change: **3,514 of 3,651 input tokens (96%) served from cache** on a
   repeated `product_understanding` prefix. Above 0.79, so the class-A pick holds for them.

   This is one extra row, which ADR 0069 §3.3 warns against accumulating. It is justified
   here because it rests on a measurement rather than an opinion, and the measurement names
   its own expiry: if `change_impact`'s prompt ever stops being diff-derived, the row folds
   back into class A.

3. **The five agent keys outside the table inherit the default, as ADR 0069 already specified.**
   `onboarding_interview`, `repo_profile_deriver`, and `connector_remediation` are live
   `load_config(agent=…)` keys with no class row; they land on the process-wide default, which is
   class D's model. This ADR does not classify them — doing so is a separate decision with its own
   evidence. `shape_review` and `skill_compile` are already declared class C *in code*
   (ADR 0099 §5, ADR 0112) and are written into the table above only to record what those modules
   already assert.

Rejected: **leaving the process-wide default on a 404 and relying on per-agent entries alone** (one
missing entry becomes a hard failure with a misleading "model not found" at call time); **moving
class C/D to `glm-5p3` rather than `glm-5p3-flash`** (9× the input price to draft text a human
ratifies and to emit a fixed JSON verdict); **pinning class A to `glm-5p3`** (the frontier-tier
price ADR 0069's cost analysis already concentrated on Change Impact, without the measurement that
would justify it).

## Consequences

- **ADR 0069 is superseded in full** and its Status line points here. Its class *definitions* survive
  verbatim in the table above; nothing about the classes themselves is re-decided, so the reasoning
  in ADR 0069 §Context remains the reasoning for this table.
- **The class-C pinned constants stay hardcoded, and that is now an explicit position.**
  `packet_shape_review.SHAPE_REVIEW_MODEL` and `skill_compiler.SKILL_COMPILE_MODEL` are pinned with
  `setattr(cfg, "model", …)` *after* `load_config(agent=…)` resolves, so a per-agent config entry
  cannot change them. That was deliberate in ADR 0099/0112 — both passes are fail-closed and their
  `*_workload_config()` declaration is what the tests assert against ADR 0069's class-C row — and it
  stays deliberate here. The cost is real and is recorded rather than fixed: **these two keys are not
  config-steerable**, which is a narrow, knowing exception to ADR 0005's config-only rule, not a
  drift. Moving them onto config is its own change with its own ADR.
- **`config/local.json` gains an `llm.agents` block for the first time.** Until now the per-agent
  mechanism existed and was empty; the classes were a document, not a behaviour.
- **Per-agent spend is still not observable**, but the cache-hit rate that class A's choice hinges
  on now is. `UnifiedLLMClient` still leaves `LLMUsage.cost_usd` as `None` (ADR 0046 §1), so the cost
  claims above remain arithmetic on published prices. Cache hits, however, *are* reported on
  serverless as `usage.prompt_tokens_details.cached_tokens` — the documentation describes
  `fireworks-cached-prompt-tokens` as dedicated-only and is behind the API — and
  [ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md)
  captures it as `LLMUsage.cached_input_tokens`. The 0.79 threshold is therefore checkable against
  real traffic rather than argued.
- **Class C's grammar-mode requirement remains a decision, not an implementation** — unchanged from
  ADR 0069; both sites still parse free text.
- **Slug rot is now a known failure mode with a known signature.** A retired slug fails as a runtime
  `404` on the first call of a path that may run rarely (`skill_compile` runs at a dossier close).
  Nothing in the suite catches it, because no test makes a live call. This ADR does not add one;
  it records that the live probe above is the only signal we have and is a manual step.
