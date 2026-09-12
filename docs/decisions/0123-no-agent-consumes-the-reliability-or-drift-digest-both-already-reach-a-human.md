# 0123. No agent consumes the reliability or drift digest — both already reach a human, by design

**Status:** Accepted
**Date:** 2026-09-12
**Builds on:** [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
(SRE "feeds unit D4," singular), [ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
(the attach-to-gate pattern, stated as general), [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(Track C credentials are scoped, not ambient), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a human decision ratifies).
**Scopes:** unit **A10** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); corrects G1.2,
G6.1 and the agent-reuse half of G7.1 in
[the context-sharing audit](../status/context-sharing-audit-2026-09-12.md).
**Answers:** unit-catalog A10's four open decisions in full.

## Context

The context-sharing audit's original wording said the SRE reliability digest and the infra drift
digest each "reach nobody." That was already narrowed once, on 2026-09-12, for the reliability
digest: `agent_monitoring/api/_app.py:2407` attaches the latest `kind="reliability"` `audit_reports`
row to a `section_ratification` gate opened on arc42 §11, per ADR 0073 — a human, at release
sign-off, sees it.

This session found the same is true of the drift digest, by a different mechanism the catalog entry
did not know about. `agent-cli infra-audit --report-baseline` (built, `agent_core/cli/infra.py:196-252`,
part of D4 / spec `phase-d/14`) posts the drift narrative directly into arc42 §07 (Deployment View)
as the section's own `observed` baseline text via `report-baseline --arc42-section 07`. A human
ratifying §07 sees it as the section's own content, the same way a human ratifying §11 sees the
reliability digest as attached evidence. Two different D4 mechanisms — merge-into-text for §07,
attach-to-gate for §11 — but the same outcome: **both digests already reach the accountable human,
at the gate where the product intends release evidence to land.**

That leaves exactly what the catalog entry named as the real question: not "does this reach anyone"
but **agent-to-agent reuse** — should Feature Planning, Change Impact, or any other agent consume
either digest as part of its own reasoning (G1.2: "a feature changing deployment config sees no
drift/pipeline context")?

Two more things settle this before it becomes a new design question:

- **ADR 0061 already decided the reliability digest's reach.** Its agent table states the SRE
  agent's role is "problem-finder... feeds unit **D4** (§11 Risks sign-off)" — singular, scoped, by
  design. It was never intended to feed another agent's context; SRE proposes no remediation, and
  neither should whatever consumed its output downstream.
- **ADR 0073 already states its own generalization.** *"This generalizes, not a one-off for §11: any
  future case where a differently-cadenced signal needs to inform a ratification decision without
  becoming part of the ratified text follows the same shape — attach to the gate's `patch_data`,
  leave the section alone."* A future consumer, if one were ever needed, already has its contract
  specified. There is no decision 2 left to make.

What remains genuinely open is whether *building* a new consumer is warranted at all, given no
signed customer or observed failure asks for it.

## Decision

**No agent consumes the reliability or infra-drift digest beyond the SRE agent's own aggregation.
Both digests reach their accountable human at the release-sign-off gate (§07, §11), and that is
where they stay.**

1. **Which agent, if any (decision 1): none.** Feature Planning and Change Impact run most of the
   time with no bound `tenant_env` — Track C cloud read access is deliberately scoped per ADR 0057,
   not ambient in every agent run. Wiring either digest into their context would mean the signal is
   absent on the large majority of runs (the same "consumer that is usually empty" trap the audit
   already named for G1.6/G10.1), and there is no signed-customer or observed-planning-failure
   evidence that decisions are going wrong for lack of this context today. Building it now would be
   a consumer nobody asked for, which the unit-catalog entry itself named as a valid outcome to
   avoid manufacturing.
2. **At what gate, and as what (decision 2): the question is closed, not chosen.** If a future
   session ever finds real evidence a consumer is needed, ADR 0073's attach-to-gate pattern is
   already the contract — evidence attaches to the ratification act, it never merges into another
   agent's running prompt. This is a standing precedent from this decision forward, not a fresh
   choice each time.
3. **Staleness (decision 3): nothing new to design.** No new ratified artifact is created by this
   decision. D3's existing staleness mechanism (`agent_monitoring/staleness.py`, ADR 0039) already
   governs §07 and §11 exactly as it does every other baseline section.
4. **G7.2 — does a deployment failure becoming an incident record ride this unit (decision 4): no,
   it gets its own future Mode A, and is not scheduled now.** G7.2 is a write path into the incident
   corpus, not digest consumption — a different mechanism with its own ratification design (who
   signs an auto-drafted postmortem, what triggers "deployment failure," how it relates to the
   existing human-written-postmortem flow in W3/W4). Folding it into a unit that is closing as
   "no build" would smuggle a second, harder decision into this session. It is named here so the
   next audit does not rediscover it as a surprise gap (the same treatment A5 already gets in the
   unit catalog), and left unscheduled until there is a concrete trigger.

## Rejected alternatives

- **Wire Feature Planning to read the SRE `SignalBundle` or the drift digest directly.** Rejected:
  crosses the credential-scoping boundary ADR 0057/0061 deliberately drew for Track C, for a benefit
  that is speculative absent a real feature that needed it.
- **Fold G7.2 into this unit's scope.** Rejected: it is a distinct ratification question (an
  auto-drafted postmortem is a new kind of thing a human would have to sign, unlike attaching an
  existing digest to an existing gate) and deserves its own Mode A rather than riding along a
  "nothing to build" session.

## Consequences

- **A10 closes with no code.** This ADR is the deliverable.
- **The unit catalog's A10 row and G6.1's audit wording are corrected** to state both digests reach
  a human today, narrowing the open question to "no agent consumer, by design" rather than leaving it
  looking unresolved.
- **G7.2 is named as a future unit, not queued** — recorded so a later audit does not re-flag it as
  an undiscovered gap.
- **No migration, no new code, no new agent.**
