# 0122. A truncated empty reply raises at the client, and Change Impact's ceiling rises to 12000

**Status:** Accepted
**Date:** 2026-09-12

Amends [ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
**class A′** row with a `max_tokens` ceiling, on the same "a ceiling is insurance, not spend"
arithmetic [ADR 0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md) §2
established for class D. Adds one behaviour to the
[ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) client seam; the protocol itself is
unchanged. Closes **CX.1** and **G1.3**, **G2.1**, **G1.1** and **G2.2** from
[the context-sharing audit](../status/context-sharing-audit-2026-09-12.md).

## Context

[ADR 0121](0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)'s
session noticed, and did not act on, one run where Change Impact returned 4,000 completion tokens
and an empty `content` string. It recorded the observation honestly as a single sample that did not
reproduce on the retry.

It reproduces. Measured 2026-09-12 against the live Fireworks API with the configured key, on this
repo's working-tree diff (a 64,146-token prompt), capturing the provider's raw `finish_reason`,
`completion_tokens_details.reasoning_tokens` and `len(content)`:

| agent key | model | `max_tokens` | n | `finish_reason` | completion | reasoning | `len(content)` |
|---|---|---|---|---|---|---|---|
| `change_impact` | `glm-5p3-flash` | **4000** | 3/3 | **`length`** | 4000 | 4000 | **0** |
| `change_impact` | `glm-5p3-flash` | 8000 | 1 | `stop` | 6669 | 4756 | 7958 |
| `change_impact` | `glm-5p3-flash` | 12000 | 1 | `stop` | 6311 | 4141 | 8820 |
| `change_impact` | `glm-5p3-flash` | 16000 | 1 | `stop` | 6384 | 4065 | 9505 |
| `feature_planning` (Format A) | `deepseek-v4p1-flash` | 4000 | 3/3 | `stop` | 619–981 | 313–727 | 1131–1488 |
| `feature_planning` (Format B) | `deepseek-v4p1-flash` | 4000 | 2/2 | `stop` | 2229–2447 | 926–1204 | 5249–5661 |
| `product_understanding` (`compute_required_personas`) | `deepseek-v4p1-flash` | 4000 | 2/2 | `stop` | 1479–1583 | 901–968 | 2569–2787 |

**This is not an intermittent fault. At the inherited ceiling, Change Impact produced an empty
report on every run** — GLM 5.3 Flash is a reasoning model, it spent the entire 4,000-token budget
on `reasoning_content`, and `content` came back as `""`. `_call_fireworks` returned that string,
every consumer read it as "the analysis found nothing worth saying", and the deterministic
blast-radius section appended after it made the report look populated.

Above the ceiling the model stops on its own at 6,311–6,669 completion tokens, and raising the
ceiling further to 16,000 does not increase what it emits. **The ceiling was the whole of the
problem.**

Two findings from the same audit are the same failure in a different place: `feature_build`'s
self-check swallowed its own exception and returned `""` (G1.3), and `PRReviewAgent`'s merge
recommendation read severity out of the LLM's markdown, so a reworded report silently became
"Review required" (G2.1).

## Decision

**1. Class A′ (`change_impact`) carries `max_tokens: 12000`.**

| Class | Agent keys | Model |
|---|---|---|
| **A′ — `change_impact`** | `change_impact` | `accounts/fireworks/models/glm-5p3-flash`, `max_tokens` 12000 |

Config-only, mirrored in `config/local.json` and `config/config.example.json`. 12,000 rather than
class D's 8,000: the observed 6,669 leaves 8,000 with ~1.3k of headroom on a prompt *smaller* than
the ones a customer repo will send. Output is billed on tokens emitted and the model stopped at the
same place under a 16,000 ceiling, so 12,000 bills exactly what 8,000 would — it buys margin and
costs nothing. **No other class's ceiling moves**: the four other keys measured here all finished
comfortably inside 4,000, and raising a ceiling on evidence we do not have is guessing.

**2. `UnifiedLLMClient` raises when a reply is empty *because* it was truncated.**

New `LLMEmptyContentError`, raised from the shared `_guard_truncated_empty` on all three adapters
(Fireworks and OpenAI via `_openai_content`; Anthropic on `stop_reason: max_tokens`). The message
names the model, the ceiling, the completion-token count and how many of those were reasoning — the
four numbers that say what to do about it.

This is a seam change, which is why it is an ADR: **failure behaviour changes for every call site at
once.** That is the point. A silent `""` is the worst possible outcome for a system whose agents all
consume each other's narratives — W1–W7 and W11–W13 every one of them read an agent's prose. A loud
failure at the client is recoverable; an empty report that reads as "no findings" is not detectable
at all. `LLMClient` gains no member and no agent changes, so [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md)
holds: agents still depend on the protocol, and provider choice is still config-only.

The guard also makes the protocol's `-> str` true. `content: null` is legal for a reasoning model
and `_call_fireworks` used to hand that `None` straight back.

**3. The guard is deliberately narrow.** Only a reply the *provider itself* marks as cut off
(`finish_reason: length` / `stop_reason: max_tokens`) raises. An empty reply that finished normally
is returned unchanged: it has not been observed, and raising on it would fail every caller the first
time a model legitimately has nothing to say. Named here so the next session does not read the
narrowness as an oversight.

**4. A swallowed self-check and a scraped severity are both replaced by structure.**

- `FeatureBuildResult` gains `self_check_error: str = ""` — non-empty exactly when `_self_check`
  raised. `_self_check` returns `(report, error)`; the failure stays non-fatal (a build that
  produced a patch is not discarded because its commentary pass fell over) but is no longer
  indistinguishable from a clean check. The PR body says `(self-check FAILED: …)` rather than
  `(self-check not run)`, and `agent-cli build` prints `Self-check DID NOT RUN: …` where it
  previously printed nothing. Defaulted and never required, per `map/04` § Rules.
- `PRReviewAgent._merge_recommendation` reads `product_understanding.blast_radius_score`'s
  `severity_label` — the same deterministic number the `--require-patch-approval-if-blast-radius-exceeds`
  gate and RICE read ([ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)) — and appends the
  radius and score to the recommendation. The emoji text match stays as the fallback, so an absent
  score (no codebase map, PU skipped) degrades rather than fails.

**5. Incident Learning runs on the planning, level-2, build and PR-review paths.**

It already ran on `impact`, `correct`, `native`, `eval_harness` and `dossier`, so the identical diff
earned incident citations through one entry point and none through another. `IncidentLearningAgent`
is deterministic and takes no client: this resolves no model, opens no seam, and an absent
`incidents/` directory yields an empty list rather than an error.

- **PR review** (G2.2) runs it inside `PRReviewAgent.execute`, between PU and CIA — the agent owns
  that sequence, so a caller cannot insert into it — and Change Impact's existing
  `{{PAST_INCIDENTS}}` slot, which was filled with `"(none)"` on this path, carries it. No new
  prompt slot.
- **Planning** (G1.1) runs it at the caller in `cli/plan_build.py`, and
  `feature_planning.DEFAULT_USER_TEMPLATE` gains a `{{PAST_INCIDENTS}}` section **in the stable half,
  between the PU context and the feature request**. The incidents correlated for a feature do not
  change between clarifying rounds; appending them last would have moved the growing-answers
  boundary earlier and destroyed a cache hit this agent measurably gets ([ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md) §3,
  96% on DeepSeek). `SHARED_RULES` gains one bullet telling the planner what to do with a non-empty
  section, regenerated into the plugin skill by `scripts/render_agent_rules.py` ([ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)).
- **`cmd_build`** gets it too, for the same reason: its self-check *is* a Change Impact call, and
  Change Impact is given incidents everywhere else.
- **`cmd_plan_context`** — the native/plugin half of the same path — gets it as well, and its JSON
  payload gains `past_incidents` and `incident_blind_spots` (additive; `cmd_context` has always
  emitted both). This is forced by [ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md):
  the rules are authored once and rendered into every execution path, so a rule naming a "Past
  incidents" section that the native caller never receives would make the two paths disagree. The
  plugin is bumped to **0.6.11** ([ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md)).

## Alternatives rejected

- **Per-agent empty-content parsing instead of a client guard.** No seam change and no ADR, but the
  fix has to be repeated at every consumer and the consumers nobody edits stay silently broken. The
  failure is a property of the transport, not of any one agent's parsing.
- **A truncation flag on `LLMUsage` for agents to branch on.** `LLMUsage` already carries
  `cached_input_tokens` without persisting it ([ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md) §5);
  a second field that nothing reads, plus the `runs` column and the migration mirrored across both
  backends it would eventually want ([ADR 0007](0007-storage-backend-router.md)), is cost with no
  reader. Rejected for the same reason 0117 rejected persisting the first one.
- **Raising every reasoning-model class to 12000.** Four of the five keys measured finished inside
  4,000. See §1.
- **Graph-assisted incident correlation (G3.2) in the same session.** It widens which incidents
  `agent-cli correct` will act on, so `correct`'s "refuses to act when no incident matches" safety
  property starts firing on different inputs — behaviour, not plumbing. This repo has no
  `incidents/` directory, so a widened match could not be verified here against real data. Deferred
  to its own session.

## Consequences

- **`change_impact` produced a usable report for the first time on this repo's own diff.** Verified
  after the change: 11,049 characters at `max_tokens: 12000`, against 0 before.
- **`effective_prompt_hash` moves for `feature_planning`** ([ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §3) —
  both `SHARED_RULES` and `DEFAULT_USER_TEMPLATE` changed. Expected and intended. No file under
  `agent_core/prompts/baseline/` was touched, so no `prompt_version` marker moved and no baseline
  section needs re-derivation or human re-ratification.
- **A truncated call is now a failed run rather than a run with an empty report.** `agent-cli
  impact`, `review` and the hosted `impact-pr` job will surface a `LLMEmptyContentError` where they
  previously wrote a hollow report. That is the intended trade, and the ceiling in §1 is what keeps
  it from firing in practice on the one key that was hitting it.
- **`blast_radius` did not move.** Nothing in this ADR touches the depth-2 walk, the
  `--require-patch-approval-if-blast-radius-exceeds` gate, `derive_impact_from_blast_radius`/RICE,
  or the dossier payloads. §4 *reads* `blast_radius_score`; it does not compute it.
- **`claude plugin validate --strict` was not run** — the `claude` CLI is not on PATH in this
  environment. `scripts/render_agent_rules.py` (no `--write`) reports the rules consistent across all
  four agents, which is the check that matters for what changed; the manifest validation is owed.
- **Unverified:** no live PR was reviewed and no `incidents/` directory exists in this repo, so the
  PR-review and planning incident paths were verified by driving the agents directly against a
  fixture postmortem, not by an end-to-end `agent-cli review` against a real GitHub PR. The
  Anthropic adapter's guard was not exercised against a live Anthropic response — this repo's
  configured provider is Fireworks.
