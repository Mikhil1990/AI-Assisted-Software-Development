# 0102. Decision verbs expand beyond approve/reject as a separate column; recycle regenerates from the reason; value is advisory RICE, kept apart from risk

**Status:** Accepted
**Date:** 2026-09-06
**Builds on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify, each persona has a queue), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)
(deterministic scoring split from LLM narrative), [ADR 0013](0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)
(rejection write-back), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
(the packet and its `supersedes`).
**Scopes:** unit **D12**; spec [phase-d/21](../constitution/specs/phase-d/21-decision-verbs-and-feature-scoring/spec-plan.md).

## Context

Two gaps, both long recorded and neither closed.

**Decisions are binary.** `approvals.status` is `pending | approved | rejected`. A reviewer who wants
to say *"not now"*, *"never"*, *"go back and do it again knowing this"*, or *"yes, provided X"* has one
option: reject with a reason. And
[approval-model.md](../product/approval-model.md)'s state machine records the consequence — a reject
persists the reason, stops the pipeline, and **nothing consumes the reason**. It is marked ⬜ *no
regeneration from reason* in that document today.

**Nothing scores value.** Change Impact produces a deterministic *risk* score
(`BlastRadiusScore`, `agent_core/context/context_bus.py`). No object anywhere says whether a feature is
worth building, so the Business Stakeholder's gate — *"is this worth building now, at this priority?"*
([hitl-decision-model.md](../product/hitl-decision-model.md) row 1) — is asked with no evidence in front
of it.

## Decision

### 1. The new verbs are a separate `decision` column, not new `status` values

`approvals.status` is load-bearing across roughly fourteen dispatch branches in
`agent_monitoring/api/_helpers.py`, both database backends, the notification path and the SPA. Widening
its vocabulary would mean auditing every one of them for a value they were never written to see, and
the first one missed silently mis-routes a gate.

So `status` keeps its three values and a new `decision` column carries the verb:

| `decision` | `status` becomes | Meaning |
|---|---|---|
| `approve` | `approved` | as today |
| `approve_with_conditions` | `approved` | proceeds; the conditions are recorded and travel with the packet |
| `reject` | `rejected` | as today |
| `kill` | `rejected` | not now and not later — the subject is closed, nothing is regenerated |
| `hold` | stays `pending` | not now; the item stays in the queue and keeps aging |
| `recycle` | `rejected` | go again, knowing this (§2) |

Every existing branch continues to read `status` and continues to be correct. `decision` is additive
and `NULL` on every row written before this change.

### 2. Recycle re-runs the producing agent with the reason as input, and supersedes

A recycle passes the reviewer's reason back to the agent that produced the packet, which runs again
with that reason in its input and writes a **new** packet whose `supersedes` points at the old one
([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§1). The old packet stays readable — the trail of *what was asked for and what came back* is the value.

This closes approval-model.md's ⬜ *no regeneration from reason* directly, and it is the smallest thing
that does. **The regeneration is not cascading**: a recycled packet does not invalidate the packets
derived from it. Downstream staleness is *surfaced* by the existing correspondence and staleness
machinery (D2/D3), not resolved by a fan-out of expensive re-runs triggered by one reviewer's comment.

### 3. `hold` needs no expiry

[phase-b/27](../constitution/specs/phase-b/27-queue-aging-and-urgency/spec-plan.md) (unit S5) already
derives `age_days` on `GET /api/approvals`, bands the queue fresh/aging/stalled, and lets a stakeholder
other than the assignee raise urgency with a reason. A held item is a pending item, so it ages and can
be escalated through machinery that already exists. An `expires_at` would be a timer that auto-resolves
a human decision, which is
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) violated by clock.

### 4. Feature value is **RICE**, advisory, shown at `feature_scope`

**(Reach × Impact × Confidence) ÷ Effort**, stored on its own row keyed to the dossier and versioned —
a re-score writes a new version rather than overwriting, so *what the number was when the decision was
made* survives.

It is shown at the **`feature_scope`** gate, whose signer is the Business Stakeholder and whose question
is literally the worth-it question. It is **not** shown at `level_1_decision`, whose signer is the
Architect deciding scope-of-touch.

Three of the four inputs are pre-filled for the human to edit, and the split is visible in the UI:

| Input | Source | Kind |
|---|---|---|
| **Reach** | — | **human only**; nothing in the system knows it |
| **Impact** | partly from the CIA blast radius | agent-derived, human-editable |
| **Confidence** | packet provenance — signed agent packets raise it, `absent` and `thin` uploads lower it | agent-derived, human-editable |
| **Effort** | the task graph | agent-derived, human-editable |

**It never blocks and there is no threshold.** Nothing may refuse, warn on, or auto-resolve against a
RICE score. It is a number in front of a person who is deciding, which is the entirety of its job —
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) applies, and a
score that starts governing is the governor that ADR rejected.

### 5. The value score and the risk score stay separate objects

RICE is not folded into `BlastRadiusScore` and the blast radius is not folded into RICE beyond feeding
Impact as an editable input. A high-value / high-risk feature must not be able to render as a
high-value / safe one, which is exactly what a single blended number would do.
[ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)'s separation holds: both scores are
deterministic, neither is an LLM judgment.

**No cycle-health or DORA scoring is in this scope**, deliberately.

## Rejected alternatives

- **Kill / hold / recycle as new `status` values.** Rejected: `status` is read by ~14 dispatch branches
  across two backends and the SPA, none of which were written to see a fourth value.
- **A recycle that merely re-opens the packet for editing.** Rejected: cheapest and fully
  deterministic, but it is "hold with a note" wearing a different name, and it leaves approval-model.md's
  regeneration gap open.
- **A recycle that cascades to every downstream packet.** Rejected: most correct semantically, and it
  fans an expensive multi-agent re-run out of a single review comment. Downstream staleness is already
  *surfaced* by D2/D3, which is the ADR 0039-consistent answer.
- **`hold` with an `expires_at` that auto-resolves.** Rejected: a clock resolving a human gate is
  ADR 0035 violated on a timer, and S5's aging bands already make a held item visible.
- **RICE at the `level_1_decision` gate**, where the derivable inputs are nearest to hand. Rejected: its
  signer is the Architect, and a worth-it call in front of the wrong persona is a worth-it call nobody
  makes.
- **A blocking RICE threshold** ("nothing below 3 proceeds"). Rejected outright — it makes a
  human-editable estimate into a gate, and every such gate ends in the estimate being tuned to clear it.
- **One blended value-and-risk score.** Rejected: it destroys the distinction that makes either number
  worth reading.
- **DORA / cycle-health metrics in this scope.** Rejected as scope, not as an idea: unit D8's callback
  and predicted-vs-actual benchmark
  ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §5) is the
  measurement this system has, and a second unvalidated one would compete with it.

## Consequences

- **One migration adds `decision` to `approvals`** (nullable) and creates the RICE score table. Both
  backends, `db_sqlite.py` and `db_postgres.py`, in the established shape.
- **`resolve_approval` and the SPA approval UI gain the verb set.** The reject-reason field becomes the
  reason field for `reject`, `kill` and `recycle` alike; a reason stays mandatory for all three.
- **`approve_with_conditions` records conditions that nothing enforces.** That is intentional — the
  conditions travel with the packet and are shown to downstream signers; a machine-enforced condition is
  a different feature and would need its own ADR.
- **A recycle re-runs an agent, so it costs money and time.** It must be a deliberate verb in the UI,
  never the default landing spot for a reviewer who meant "reject".
- **[approval-model.md](../product/approval-model.md)'s state-machine diagram and its "what the schema
  does not have" table both change** — `supersedes` and regeneration-from-reason stop being ⬜.
- **[hitl-decision-model.md](../product/hitl-decision-model.md) row 10** ("reject with a reason") widens
  to the full verb set and must be reconciled.
