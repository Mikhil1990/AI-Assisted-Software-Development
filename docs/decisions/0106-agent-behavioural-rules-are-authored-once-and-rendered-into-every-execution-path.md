# 0106. An agent's behavioural rules are authored once in the agent module and rendered into every execution path; a skill file may not author agent behaviour

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0180](0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md) retired the subprocess path for code correction; "both execution models stay" holds for the other agents.
**Date:** 2026-09-07
**Builds on:** [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(coding tools are interchangeable means; nothing may be reachable through one vendor's plugin only),
[ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)
(per-workload-class routing — untouched by this decision),
[ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
(the generated-from-one-source convention this reuses),
[ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)
(`effective_prompt_hash`).
**Resolves:** the "two execution models under one agent name" problem named by
[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§3 and explicitly deferred by
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§8.
**Scopes:** unit **D14**; spec [phase-d/24](../constitution/specs/phase-d/24-one-authored-source-per-agent/spec-plan.md).

## Context

Four agents in the loop can be executed two ways, and each way carries its own copy of the agent's
reasoning rules:

- **The subprocess path.** `agent-cli impact｜correct｜plan｜build` starts a fresh `LLMClient` call
  against `DEFAULT_SYSTEM_PROMPT` in the agent module. It has none of the caller's conversation.
- **The native path.** The plugin's `change-impact`, `code-correction`, `feature-planning` and
  `feature-build` skills have the *coding tool's own conversation* do the reasoning, after a
  deterministic CLI step gathers context. Its rules are a **hand-typed copy** of the agent's prompt,
  pasted into `SKILL.md` as a block quote.

Nothing enforces that the two copies agree, and **they no longer do.** Verified 2026-09-07:

| Pair | State |
|---|---|
| `change_impact` | `SKILL.md`'s 18-line quote is missing the stack-agnostic rule and the repo-profile-wins rule, both added to `agent_core/agents/change_impact.py` on 2026-09-07 |
| `code_correction` | 13-line quote, same two rules missing |
| `feature_build` | 14-line quote, missing *"the Task File is an approved, ratified plan — implement it as written; do not re-plan, re-scope, or substitute a different approach"*, the stack-agnostic rule, and the widened refuse-if-unimplementable escape hatch |
| `feature_planning` | **no quote at all.** `SKILL.md` Step 3 gives nine lines of loose guidance where `DEFAULT_SYSTEM_PROMPT` has six rules — including *"scope is settled before you are called… ask about **how**, never **whether**"*. The native planning path is not told scope is settled, and Step 2 invites exactly the *whether* question the subprocess prompt forbids |

The drift is one day old and was produced by a session that improved the prompts correctly, updated
the ledger honestly (*"reduced from three copies to two, not closed"*), and had no mechanism available
to it that would have caught the omission. **That is the defect: not the copies, but that copying is
the supported way to add a rule.**

The cost is behavioural, not a bypassable gate —
[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§3's actual requirement (one admission implementation both paths reach) is met by `agent-cli
admit-packet`. What is at stake is that the same-named agent behaves differently depending on which
door the customer walked through, and the door customers actually walk through is the one carrying the
older rules.

## Decision

### 1. Both execution models stay

Neither path is retired. They are not two implementations of one thing; they are one thing executed
under two different constraints, and each is right for its constraint:

- the native path reasons **with the caller's conversation in context**, which is why it exists and why
  it is the better interactive surface;
- the subprocess path runs **unattended**, which is what CI, the job queue and every webhook fan-out
  need, and which a coding tool's interactive session cannot provide.

Collapsing to one would forfeit whichever constraint it dropped. The problem to solve is the
duplication of *behaviour*, and that does not require collapsing the execution models.

### 2. An agent's behavioural rules are authored exactly once, in the agent module

Each of the four loop agents grows a single delimited **shared rules block** inside its module, and
`DEFAULT_SYSTEM_PROMPT` is composed from it. The agent module is the authored source because it is
what actually executes, it is where `prompt_dir`'s per-repo override already resolves against
(unchanged by this ADR), and it is tool-neutral Python prose rather than any vendor's file format.

### 3. The `SKILL.md` copy is **generated** from that source, between markers, and never hand-edited

`scripts/render_agent_rules.py` renders each agent's shared rules block into its skill file between
`<!-- BEGIN GENERATED: agent-rules … -->` / `<!-- END GENERATED: agent-rules -->` markers, exactly the
convention [ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
already established for build status. `--write` renders; `--check` exits non-zero on any difference and
runs on Stop alongside `scripts/spec_status_rollup.py --check`.

### 4. The rendered text is **byte-identical** to the source, and plumbing lives outside the block

The two copies are not word-for-word today: the skill version names the JSON fields it reads
(`product_understanding`, `modified_files`, `past_incidents`) where the agent version says *"the
provided context"*. Those field names are **plumbing, not rules** — they describe where the native path
finds its input, not how the agent should behave.

They move out of the shared block, into the skill file's own surrounding prose, so that the generated
block can be compared by **plain string equality**. A drift check that is a string comparison is one
nobody can argue with and one that cannot quietly stop working; a check that must understand
per-path substitutions is a template engine, and a template engine for prompts is a second thing to
keep correct. Fidelity is traded for a check that will still be running in a year.

The same cut leaves each path's **output mechanics** outside the block, where they legitimately differ:
the subprocess path must emit a parseable fenced ` ```diff ` block and exact `##` headings for its
own parser; the native path writes files with the Write tool. Those are transport, not behaviour.

### 5. A `SKILL.md` may not author agent behaviour, and `feature-planning` is the proof it is needed

The rule is stated as a boundary, not a convention: **no behavioural rule for a loop agent may exist
only in `claude_plugin/`.** `feature-planning` is the case that shows why a drift *check* alone would
not have sufficed — it has no quote to compare, so a check would have passed a file that is missing
four rules including the one that keeps the planning path from re-opening settled scope. Rendering, not
comparing, is what closes that.

### 6. ADR 0069's routing classes and ADR 0031's tool-agnosticism are untouched — and 0031 is strengthened

Nothing here changes which model serves which workload class: the subprocess path composes its prompt
from the same constant it always did, and the native path makes no `LLMClient` call to route. And
because the authored artifact is tool-neutral prose in `agent_core/`, adding a second coding tool means
adding a second **rendering target** to the script — not re-typing the rules into a second vendor's
format. Today, three rules exist *only* inside a Claude-Code-specific file; after this, none do. That is
ADR 0031 held more tightly than the status quo holds it, not loosened.

## Rejected alternatives

- **Native reasoning wins; the subprocess path retires to a headless fallback.** Rejected: it makes a
  Claude-Code-specific file the authoritative home of the product's core reasoning, which is the exact
  collision with [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  the unit catalog warned about, and leaves unattended execution (CI, the job queue, every webhook
  fan-out) with no worker.
- **The subprocess path wins; skills become thin wrappers that shell to `agent-cli`.** Genuinely one
  prompt, and it would solve the provenance gap in
  [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md)
  for free. Rejected: it throws away the stated reason the native path exists — a nested subprocess
  reasons with none of the conversation's context — and degrades the surface customers actually use in
  order to fix a problem that does not require degrading it.
- **A lint that compares the two hand-written copies, without generating either.** Rejected: it is not
  one source, it is two sources plus an objection. A lint over prose gets argued with, waived, and
  eventually skipped, and it cannot fix `feature-planning`, which has nothing to compare.
- **Shared rules with per-path substitutions.** Rejected under §4: more faithful, but it needs a
  template engine and gives up string-equality checking.
- **Extract the rules to a neutral Markdown file that both the Python constant and the `SKILL.md`
  render from.** Rejected: the 2026-09-07 prompt session deleted exactly such a packaged-file layer
  (`agent_core/prompts/{change_impact,code_correction}/`) because it shadowed the in-module default and
  silently dropped `{{PAST_INCIDENTS}}`. Re-introducing a file layer to fix duplication would rebuild
  the thing that duplication just cost us. The per-repo `prompt_dir` override remains the supported way
  to substitute prompt text for one repository.

## Consequences

- **Four `SKILL.md` files gain a generated block** and lose their hand-typed quotes;
  `feature-planning` gains one it never had, which changes that skill's behaviour — it will now be told
  scope is settled upstream. `claude_plugin/` needs a version bump and
  `docs/status/plugin-packaging.md` a dated entry.
- **`scripts/render_agent_rules.py` is a new deterministic surface** with `--write` / `--check`, wired
  into the Stop hook. `map/05-surface-map.md` and `map/02-module-graph.md` record it, including the new
  generated-artifact dependency `claude_plugin/skills/*/SKILL.md` ← `agent_core/agents/*.py`.
- **`effective_prompt_hash` ([ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md))
  changes for any agent whose constant is restructured**, even where the composed prompt is unchanged —
  historical run records will not match new ones. Expected, and the reason the restructure should be a
  pure re-composition wherever possible. **Stamping a `prompt_hash` on native runs is explicitly not
  taken here**: ADR 0046 §1/VD10 says a native run has no single effective prompt our code composed,
  and a generated rules block is not the whole of what the conversation reasoned with. It stays `None`.
- **Adding a behavioural rule becomes a one-file edit plus `--write`.** This is the point: the failure
  mode was never carelessness, it was that the careful path required remembering a second file.
- **This ADR does not converge what the two paths *produce*** — packets, approvals and run provenance.
  That is [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md),
  decided alongside it.
