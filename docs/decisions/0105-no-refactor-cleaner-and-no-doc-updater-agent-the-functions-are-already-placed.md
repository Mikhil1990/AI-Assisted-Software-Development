# 0105. No Refactor Cleaner and no Doc Updater agent — both functions are already placed elsewhere

**Status:** Accepted
**Date:** 2026-09-07
**Builds on:** [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness is surfaced, never auto-resolved), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a human decision ratifies), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(doc prose is drafted by a thin helper, not a new agent), [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
(a writing agent's input is an admitted packet, fail-closed), [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(after-the-code agents propose, they do not act), [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
(tech debt is one of the eight work kinds, raised by a human, run through the existing loop).

## Context

The 2026-09-07 agent-prompt-revision session (`docs/status/agent-context.md`) used the role
decomposition from *"Everything Claude Code"* (affaan-m, Anthropic hackathon winner) as a checklist
for what a well-scoped agent prompt should cover. Their roles map onto ours cleanly except for two:
**Refactor Cleaner** and **Doc Updater** have no counterpart in the six-agent loop. The session
queued the question of whether either should become a role here.

Constraints that bind any new writing agent in this product:

- **Anti-bloat.** A new agent is a new unit, a new spec, a new `SKILL.md`, a new registry entry, a
  new persona-gate question, and a second execution model to keep in sync (the open **D14** cost).
  The default answer to "should there be a new agent" is **no**.
- **Every writing agent is gated on an admitted, signed packet** ([ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md))
  and a human approval. The six packet types are frozen; a seventh may only be argued at unit **A2**
  ([ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7).
- **The after-the-code half of the product is ratification and staleness surfacing, not
  auto-editing** ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
  [product-vision.md §6.4](../vision/product-vision.md)). Staleness is shown; a human resolves it.
- The affaan-m checklist is a **prompt-scoping aid**, not an org chart. It describes chores a solo
  developer delegates inside one general-purpose coding assistant that has no HITL graph, no packet
  model and no persona ratification. Roles that do not map are not necessarily gaps.

### Doc Updater — what already covers it

1. **"Update documentation" is already a stated responsibility of the Feature Build Agent**
   (`docs/vision/objective.md`). Feature-anchored doc changes travel with the feature, gated by the
   `feature_spec` packet the agent already consumes. No new role is needed for the case that has an
   anchor.
2. **"Which doc section does this code change touch" is already answered** by the docs↔code bridge:
   `map/`, the `docs_sync` PostToolUse hook, D2's stored section↔code correspondence edges, D3's
   staleness propagation, and D7's documentation mirror. A "Doc Updater" that recomputed this would
   duplicate built machinery.
3. **"Draft the prose for a section" already has a pattern that is deliberately not an agent** —
   `BaselineDeriver` ([ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)):
   an input-gated `LLMClient` helper with per-section prompt templates, **no capability card, no
   registry entry**. When the product needs more section drafting, it extends this helper.
4. **Auto-writing doc updates outside a feature would collide head-on with
   [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) /
   [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)**: an
   agent-derived section is `observed` and a human signature is the only thing that ratifies. An
   autonomous Doc Updater would be a machine trying to occupy the seat the product reserves for a
   person.

### Refactor Cleaner — what already covers it

1. **A refactor writes code with no feature to anchor it** — the exact unanchored-write shape the
   admission boundary exists to stop. There is **no packet type a refactor consumes**: it has no
   `feature_intent` and no `feature_spec`, and the six types are frozen. "We would add one later" is
   an argument against the role, not a detail to defer.
2. **Tech-debt work already has a front door.** [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
   made `tech debt` one of the eight work kinds: a human raises a work request, it is decided at the
   level-1 gate, and it flows through the *existing* Feature Planning → Feature Build loop, producing
   the packets those agents already require. A refactor is not a missing agent; it is an input to the
   loop we have.
3. **"Technical debt identification" is already scoped** — to the deferred Backend / Frontend /
   Database Architecture Agents (`docs/vision/components/`, `objective.md`), and explicitly as
   **identify and propose** (output: "prioritized tech debt backlog", "constitution update
   proposals"), never as autonomous rewriting — consistent with
   [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)'s
   read-and-propose line for every after-the-code agent.

## Decision

**Neither Refactor Cleaner nor Doc Updater becomes a role in this product. Both functions are
already placed:**

- **Doc Updater** — feature-anchored doc changes are the **Feature Build Agent's** existing
  responsibility; "which doc is now stale" is the **docs↔code bridge + D2/D3/D7**; section-prose
  drafting is the **`BaselineDeriver` helper pattern** ([ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)),
  which is deliberately not an agent; and unanchored auto-editing of docs is **forbidden** by
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) /
  [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md).
- **Refactor Cleaner** — refactor and tech-debt work is a **work request of kind `tech_debt` /
  `enhancement`** ([ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md))
  that runs through the **existing loop**; tech-debt *identification* belongs to the deferred
  **Architecture Agents** as read-and-propose. An autonomous code-writing agent with no packet to
  consume is the one shape the admission boundary ([ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md))
  is built to reject.

No unit-catalog entry is created for either.

### What would change our mind

- **Doc Updater** — a customer with a large existing doc corpus where (a) feature-close drafting by
  Feature Build proves insufficient in practice, **and** (b) D3's staleness surface produces a
  standing backlog faster than the ratifying humans can clear it. The response would still not be an
  agent: it would be a **proposal-only drafting helper** riding the D3 staleness signal, extending
  the `BaselineDeriver` pattern, with every draft landing as `observed` for human ratification —
  never a write.
- **Refactor Cleaner** — the Architecture Agents (Backend / Frontend / Database) get built and
  produce a *ratified* tech-debt backlog, **and** a customer wants ratified backlog items executed
  without a human hand-raising each as a work request. The question then is narrow and mechanical —
  "may a ratified backlog item auto-generate a `tech_debt` work request that still passes through
  the level-1 gate and produces the normal packets" — and it is a change to
  [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)'s
  intake, not a new autonomous writing agent.

## Consequences

- **Easier:** the agent roster stays at six loop agents plus the deferred catalog; no new spec,
  `SKILL.md`, registry row, persona gate, or D14-shaped execution-model duplication. The "should
  there be a Doc/Refactor agent" question stops being re-asked — this ADR is the answer.
- **Harder:** a team that wants "just clean this up" as a one-shot autonomous action does not get
  it; they raise a `tech_debt` work request and it goes through planning and approval like any other
  change. That friction is intentional — it is the admission boundary working as designed.
- **Deferred / ruled out** (each needs a new ADR or an amendment to revisit): a proposal-only
  doc-drafting helper on the staleness signal; auto-generation of a work request from a ratified
  Architecture-Agent backlog item; any writing agent whose input is not an admitted packet.
- **No change** to the deferred Architecture Agents in `docs/vision/components/` — their
  identify-and-propose scope already covers tech-debt detection and is untouched here.
