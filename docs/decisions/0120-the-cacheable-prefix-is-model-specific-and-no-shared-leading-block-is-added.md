# 0120. The cacheable prefix is model-specific; no shared leading block is added

**Status:** Accepted
**Date:** 2026-09-12

Extends [ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md)
with the measurement it was written without. Nothing in ADR 0117 is reversed.

## Context

[ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md)
made Fireworks prompt caching fire at all (the `x-session-affinity` header) and reordered three
prompt bodies static-first. It recorded one thing it could not explain: *"cache granularity is
block-based, not token-exact. The probe cached 2,048 of 2,821 tokens and 3,514 of 3,651."* Those two
numbers are inconsistent with each other — 3,514 is not a multiple of anything 2,048 is — and the
minimum cacheable prefix was never established. That number governs whether ADR 0117's reorderings
are worth anything, because this repository's static system prompts are small.

A staircase experiment was run on 2026-09-12 with the configured key: identical prompts at a ladder
of sizes, each step given a step-unique nonce at the very front so no two steps share a prefix, three
consecutive calls per step under one affinity key, reading `usage.prompt_tokens_details.cached_tokens`.

**The two models behave completely differently, and that resolves the inconsistency — the two earlier
observations were two different models.**

| | `glm-5p3-flash` | `deepseek-v4p1-flash` |
|---|---|---|
| Granularity | **2,048-token blocks**, exactly | 1 token |
| Cached tokens at prompt length *P* | `floor(P/2048) × 2048` | `P − 130`, constant tail |
| Minimum cacheable prefix | **2,048 tokens** | **~200 tokens** |
| Measured | 1,735 → 0 · 2,126 → 2,048 · 3,762 → 2,048 · 6,150 → 6,144 · 7,387 → 6,144 · 8,534 → 8,192 | 125 → 0 · 198 → 68 · 346 → 216 · 659 → 530 · 1,247 → 1,118 · 4,947 → 4,818 |

The ~130-token tail on DeepSeek is **fixed, not the trailing message**: with the same prefix and a
trailing user message of ~8 tokens the tail was 130; at ~110 tokens it was 129.

Every static system prompt in the repository was then measured against the live tokenizer, not
estimated:

| Prompt | class / model | chars | tokens | caches? |
|---|---|---|---|---|
| `feature_planning.DEFAULT_SYSTEM_PROMPT` | A · deepseek | 3,242 | **730** | yes |
| `product_understanding._REQUIRED_PERSONAS_SYSTEM_PROMPT` | A · deepseek | 2,265 | **544** | yes |
| `infrastructure._PROPOSE_SYSTEM_PROMPT` | C · glm | 1,424 | 341 | **no** |
| `change_impact.DEFAULT_SYSTEM_PROMPT` | A′ · glm | 1,496 | 313 | **no** |
| `sre.DEFAULT_SYSTEM_PROMPT` | B · glm | 1,130 | 267 | **no** |
| `infrastructure.DEFAULT_SYSTEM_PROMPT` | C · glm | 1,157 | 252 | **no** |
| `devops.DEFAULT_SYSTEM_PROMPT` | B · glm | 975 | 227 | **no** |
| `infra_audit.DEFAULT_SYSTEM_PROMPT` | B · glm | 938 | 195 | **no** |
| `audit.DEFAULT_SYSTEM_PROMPT` | B · glm | 832 | 183 | **no** |
| `skill_compiler._LEARNED_SYSTEM_PROMPT` | C · glm | 642 | 139 | **no** |
| `skill_compiler._SKILL_SYSTEM_PROMPT` | C · glm | 572 | 126 | **no** |
| `packet_shape_review._SYSTEM_PROMPT` | C · glm | 485 | 110 | **no** |

**Every glm-served static prefix in the repository is 110–341 tokens, and glm's floor is 2,048.**
Not one of them caches a single token, and no reordering can change that. The two that do cache are
the two DeepSeek ones — which is why ADR 0117's 96% measurement was real: it was taken on
`product_understanding`, a class-A DeepSeek agent.

## Decision

**1. No shared leading block is added to any prompt. The idea is closed, with arithmetic.**

The proposal was a byte-identical block at the front of several agents' prompts, so that many
sub-threshold prefixes become one that clears glm's 2,048-token block. It does not pay, and the
break-even is general:

> Padding a real static prefix of *P* tokens up to a block of *B* tokens pays only if
> **P · c_cold > B · c_cached**, i.e. **P > B · (c_cached / c_cold)**.

For glm 5.3 Flash that is `2048 × (0.03 / 0.15)` = **410 tokens**. Every glm prefix in the table is
below it — the largest, `infrastructure._PROPOSE_SYSTEM_PROMPT`, is 341. Padding it to 2,048 would
cost $0.0000614 per call at the cached rate in place of $0.0000512 per call at the cold rate: the
change is a **loss**, not a small gain. And the padding is invented text, so the first call of every
new prefix pays $0.000307 cold for tokens that carry no instruction.

For the DeepSeek agents there is nothing to clear: they already cache everything but a fixed ~130
tokens, from ~200 tokens up. A shared block would save them one cold call per replica and nothing
after.

So the rule is: **reordering existing repeated content to the front can pay; manufacturing content to
reach a block boundary never does.** ADR 0117 §3's convention stands unchanged; this ADR only forbids
padding to serve it.

**2. Short trailing instructions after the variable block are free on DeepSeek and near-free on glm,
and stay.** The ~130-token tail DeepSeek never caches is fixed at the end of the prompt regardless of
what sits there, so an instruction like *"Return the JSON object described in your instructions"*
occupies space that was never cacheable. On glm it falls in the sub-block remainder that is also
never cached. Instruction-following was the constraint on this work and it costs nothing to honour:
**no trailing instruction is to be moved or removed for cache reasons.**

**3. `change_impact` stays excluded, now on a second independent ground.** ADR 0117 §4 excluded it at
0.33% static; its static prefix is 313 tokens against a 2,048-token floor, so even a 100%-static
prompt of that size would cache nothing on the model it is pinned to.

**4. ADR 0116's class-A pick is re-confirmed, and the threshold is met with room.** DeepSeek's cheaper
cached input only pays above a ~79% hit rate. Sustained runs of twelve identical calls under one
affinity key measured **11/11 repeats hitting, at 95.6–96.7% of input tokens cached**, in three runs
of four. The fourth run hit 4/11 at 34% — recorded because it happened, not explained; serverless
replica placement is not ours to control, and one adverse run in four does not move a decision whose
threshold the other three clear by fifteen points.

## Consequences

- **`skill_compiler.compile_agent_skill`'s reorder currently caches nothing, and that is not a
  mistake to undo.** It is class C on glm, and its leading wiki block is the five authored seeds —
  2,520 chars, ≈600 tokens — with no learned pages compiled yet, so it sits far below the 2,048-token
  floor. The reorder is the right shape for when the wiki grows past that floor and is worth keeping;
  it is simply worth nothing today. **This is the first concrete cost of glm's block size** and the
  one place in the repo where the floor is plausibly crossable later.
- **The prefix-breaker sweep came back clean.** All 21 `LLMClient.call(...)` sites were checked for
  `json.dumps` without `sort_keys`, interpolated timestamps or run ids, set iteration and per-call
  f-strings in the *static* portion. `skill_compiler` sorts both page maps and passes `sort_keys=True`;
  `session_digest._collect_files` returns `sorted`; `onboarding_interview` sorts its remaining-field
  list; `CodebaseMap.get_relevant_endpoints/entities/edges` use their set argument only for membership
  tests and preserve the underlying list order; `extract_rules_for_files` ignores its `files` argument
  entirely ([ADR 0097](0097-the-repo-profile-is-sent-whole-keyword-extraction-against-an-80-line-document-is-worse-than-useless.md) §3).
  Nothing was found to fix. The `time.time()` interpolations in `code_correction` are branch and patch
  filenames, not prompt text.
- **The instrument is recorded so the next session does not re-derive it.** Block size and minimum
  prefix are **per-model and must be re-measured whenever a class changes model** — they are not a
  Fireworks-wide constant, which is precisely the assumption that made ADR 0117's two numbers look
  contradictory.
- **No code changed for this ADR.** It is a measurement and a closed option; the only edits in its
  session were [ADR 0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md)'s
  config revert and the `config.example.json` api-key fix.
- **`cached_input_tokens` is still not persisted** (ADR 0117 §5), so everything above is on-demand
  measurement, not a trend. A hit-rate regression would be invisible.
- **The real cost lever is still untouched and is now the obvious next unit:** Change Impact's
  493,545-char Product Understanding block, three quarters of it `edges`. At ~136k input tokens a call
  it dwarfs every routing and ordering choice in ADRs 0116–0120 combined, it caches nothing by
  construction, and capping or summarising it is unspecified anywhere.
