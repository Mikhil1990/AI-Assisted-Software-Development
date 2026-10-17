# 0117. Prompt prefixes are ordered static-first, and Fireworks requests carry a session-affinity key

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0268](0268-feature-planning-runs-on-glm-5p3-flash-at-high-effort-as-a-measured-trial.md) moves `feature_planning` to GLM-5.3 Flash (trial).
**Date:** 2026-09-12

## Context

Fireworks caches prompts by **exact longest matching prefix** — no semantic matching, no fuzzy
matching. One differing token invalidates everything behind it. Cached input is priced at a fraction
of cold input (for GLM 5.3 Flash, $0.03/M vs $0.15/M; for DeepSeek V4.1 Flash, $0.007/M vs $0.22/M),
so where a prompt repeats, ordering is money.

Two questions were asked of this repository on 2026-09-12: does any prompt put variable content ahead
of reused static content, and does caching fire at all today. The second answer turned out to govern
the first.

**Caching was firing nowhere.** Three consecutive requests with a byte-identical 2,821-token prefix
each returned `cached_tokens: 0`. Serverless spreads consecutive requests across replicas, and a
replica can only reuse a prefix it already holds. Adding the `x-session-affinity` header — nothing
else changed — made the next repeat return `cached_tokens: 2048` and
`fireworks-cached-prompt-tokens: 2048`. `UnifiedLLMClient` has never sent that header: `_call_fireworks`
builds `Authorization` and `Content-Type` and nothing more. **Every prompt-ordering improvement in
this repository would have been worth exactly zero without it.**

The ordering audit itself covered all 21 `LLMClient.call(...)` sites and every file-based prompt
template, and mostly found the opposite of what was expected:

- **The system/user split already does the right thing nearly everywhere.** The system message is the
  prefix by construction, and it is the static part at every site. The twelve file-based templates
  (`prompts/baseline/*`, `session_digest`, `repo_profile`, `connector_remediation`,
  `connector_escalation`) are already short static preamble → one `{{INPUT_DOCUMENT}}` → short static
  trailer. The class-B narrators (`audit`, `infra_audit`, `devops`, `sre`) have user content that is
  100% per-call findings — nothing to reorder. `infrastructure.propose_change` and
  `packet_shape_review` already put the stable block (inventory; declared shape) ahead of the volatile
  one (intent; uploaded document).
- **There is far less reused static content than assumed.** A real Change Impact prompt measured
  545,386 chars, of which **1,801 — 0.33% — are static**. The codebase map is never sent whole; what
  is sent is a diff-scoped projection of it (`edges` 321,519 chars, `endpoints` 34,230,
  `entities` 26,197) that changes with every diff.
- **Three sites genuinely had it backwards**, with a large block that really is identical
  call-to-call sitting behind a per-call one.

Anthropic's caching, which the six `claude_plugin/skills/*/SKILL.md` bodies run under via the Claude
Agent SDK, works differently — explicit `cache_control` breakpoints and a minimum cacheable length,
placed by the harness, not by us. The Fireworks rules do not carry over and the skill bodies are not
ours to order; they are out of scope here.

## Decision

**1. Fireworks requests carry a repository-scoped `x-session-affinity` key, resolved from config.**

`LLMConfig` gains an optional `session_affinity_key`; `cli_config.load_config` sets it to
`"repo-" + sha256(resolved repo_root)[:16]`; `UnifiedLLMClient._call_fireworks` sends it as
`x-session-affinity` when present. The repository is the right grain: it is where a prefix actually
repeats. Every agent on one repo shares the value — their system prompts differ, so they never
collide on a prefix, and one replica holding all of them beats a different replica each time.

**`LLMClient.call(system_prompt, user_content) -> str` is unchanged.** The identifier is derived at
config-resolution time from an argument `load_config` already takes, so it rides on the config object
every client already carries. [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md)'s protocol
is untouched, no agent changes, no call site moves. Rejected: **widening `call()` with a cache-key
parameter** — it would change the protocol both clients satisfy and touch all 21 call sites to pass a
value that is constant for the process.

**2. `x-prompt-cache-isolation-key` is deliberately not sent.** Fireworks keeps serverless caches
separate per Fireworks account, and within an account a prefix is only ever reused when it is
byte-identical — so a cached prefix can carry no content the requester did not itself send, and one
org cannot read another's through it. An isolation key would partition our own cache and *lower* the
hit rate this ADR exists to raise, in exchange for isolation we already have. If Fireworks ever
withdraws the account-level guarantee, this is the line to revisit.

**3. Prompt bodies are ordered stable-to-volatile: instructions, schema and reused documents first;
the diff, the ticket, the request, the growing transcript last.** This is the convention for new
prompts. It is *not* a licence to reorder existing ones: applied where the audit showed a measurable
gain, which was three sites, and deliberately not applied at the rest.

| Site | Before | After |
|---|---|---|
| `skill_compiler.compile_agent_skill` | agent key → current skill body → authored pages → learned pages | authored pages → learned pages → agent key → current skill body |
| `product_understanding._REQUIRED_PERSONAS_USER_TEMPLATE` | feature description → kind → write-up → product profile → mirrored docs → repo profile | product profile → mirrored docs → repo profile → feature description → kind → write-up |
| `feature_planning.DEFAULT_USER_TEMPLATE` | feature request → clarifying answers → PU context → product rules | product rules → PU context → feature request → clarifying answers |

Each has a reason that the other sites lack. `compile_agent_skill` is called **once per agent in a
loop** with an identical wiki and a different agent — wiki-first makes that shared block one cached
prefix across the whole run. `compute_required_personas` carries three org/repo documents that are
byte-identical for every feature in an org. `feature_planning` runs 2–3 clarifying rounds on one
feature, where the rules and PU context are fixed and only the answers grow — answers last means each
round reuses the previous round's prefix.

**4. `change_impact` is explicitly excluded and left as it is.** At 0.33% static there is no ordering
that helps it, and `PU_CONTEXT` is as diff-derived as the diff. Reordering it would change
`effective_prompt_hash` and the report's section order for no gain.
[ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
answers `change_impact` with a cheaper model instead.

**5. Cache hits become observable per call — and deliberately no further.** `LLMUsage` gains
`cached_input_tokens`, read from `usage.prompt_tokens_details.cached_tokens` on the OpenAI-shaped
adapters and `usage.cache_read_input_tokens` on the Anthropic one. It is readable on
`client.last_usage` after every call, which is what made this ADR's own measurements possible.

It is **not** accumulated into `ContextBus` or persisted to `runs`. `accumulate_llm_usage` still
carries three fields, and adding a fourth means a bus field, a `runs` column and a migration mirrored
across both storage backends (ADR 0007) — a change with its own cost, for a number nothing yet reads.
So the hit rate is measurable on demand, not trended. Whoever wants the trend should add it then.

## Consequences

- **Verified end to end, not argued.** Through the real client, on a repeated
  `product_understanding` prefix: call 1 `cached=0`, call 2 and call 3 `cached=3514` of `3651`
  input tokens — **96%**. Before this change the same three calls cached nothing.
- **`SKILL_COMPILE_PROMPT_VERSION` is bumped `1` → `2`.** It is folded into
  `learned_page_input_digest` / `agent_skill_input_digest`, so the reorder correctly forces one
  recompile of every agent skill rather than letting the no-op gate serve bodies built from the old
  prompt.
- **`effective_prompt_hash` moves for `feature_planning`.** That is what the field is for (ADR 0046
  §3) — it records that the effective prompt changed. Runs before and after this date are not
  comparable by prompt hash.
- **The affinity key is a routing hint and carries nothing else.** No prompt content, no org id, no
  path — the repo root is hashed before it leaves the machine. It changes if a repo is cloned to a
  different path, which costs one cold call.
- **Cache granularity is block-based, not token-exact.** The probe cached 2,048 of 2,821 tokens and
  3,514 of 3,651 — a short static prefix below one block caches nothing at all, which is a second
  reason the class-B narrators were left alone.
- **Nothing enforces the ordering convention.** No test asserts that a new prompt puts its static part
  first; a prompt written the other way round will simply be slower and dearer, silently. Now that
  `cached_input_tokens` is captured, a check against it is possible — it is not built here.
- **The real cost lever at Change Impact is not the model.** Its 493k-char PU block, three quarters of
  it `edges`, is the thing to attack; capping or summarising it would save more than any routing
  choice. Out of scope for this ADR, and not yet specified anywhere.
