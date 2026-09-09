# 0035. Only human decisions ratify; each stakeholder holds a decision queue for the feature's lifetime

**Status:** Accepted
**Date:** 2026-08-27
**Answers:** [open question #21](../vision/open-questions.md), raised by
[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md).
**Extends:** [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) from
one flow into the general model.

## Context

[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) settled that the
Product Architecture Baseline is **derived current state**, maintained by agents. That opened a hole:
[spec-ontology.md](../vision/spec-ontology.md) defines **stale** as *"still ratified, but against a
version that no longer holds"* — staleness is relative to a signature. If agents continuously re-derive
the baseline and nothing is ever signed, nothing can ever go stale, and
[product-vision.md §6.1](../vision/product-vision.md)'s core capability has no anchor.

Three shapes were put forward: sign every section on derivation; sign only when a dossier merges; or
separate *observed* (agent-derived) from *ratified* (human-signed).

## Decision

**Only a human decision ratifies. Agent output is never a signature, however confident.**

- **Agent-derived content is `observed`, not `ratified`.** A baseline section an agent wrote or refreshed
  carries the fact that it describes the system, and nothing more. It cannot go stale, because it was
  never signed — it is simply re-derived when the system moves.
- **A human ratification is what creates something that *can* go stale.** When a stakeholder signs, the
  signature records **what version they signed against**. When that upstream version moves, their
  decision becomes stale and returns to them with the delta. This is the whole mechanism, and it is why
  the two statuses must not collapse.
- **Each stakeholder holds a queue, with two halves: decisions to be made, and decisions made.** Not one
  global inbox. The queue *is* the persona's working surface — pending items are what the platform is
  asking of them; resolved items are their record, and are what goes stale later. This generalises what
  the built system already does for the Feature Dossier flow
  ([ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) and for
  Developer patch approvals.
- **A stakeholder stays attached to a feature for its whole lifecycle, not for one gate.** Signing is not
  an exit. Whoever holds a decision on a feature remains in that feature's picture until the feature
  closes — receiving the staleness returns, the re-ratifications, and the later-stage decisions that
  belong to them. This is [product-vision.md §4/§5](../vision/product-vision.md)'s *bookending* made
  general: not "some personas appear twice," but "a persona engaged on a feature is engaged until it
  ends."

## Rejected alternatives

- **Ratify every baseline section on first derivation.** Rejected: it demands a signature for every
  section of a system nobody has asked a question about yet, which is a documentation project with extra
  steps — exactly what [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
  ruled out. It also makes the first experience a wall of approvals.
- **Ratify only when a dossier merges into the baseline.** Cheapest, and rejected: between merges the
  baseline would be entirely unsigned, so nothing could go stale during the period when most drift
  actually happens.
- **Treat a high-confidence agent derivation as a provisional signature.** Rejected on principle.
  [product-vision.md §6.3](../vision/product-vision.md) is explicit that evidence informs a decision and
  never closes one; a provisional signature is a signature, and the moment one exists the accountability
  story is gone.

## Consequences

- **`assigned_to` stops being optional.** [approval-model.md](../product/approval-model.md) § *What the
  schema does not have* lists it as the reason "nothing can render 'your inbox' — there is only one
  global queue." A per-stakeholder queue is the decision above, so that column is now required work, not
  a documented gap. `expires_at` and `supersedes` are pulled in with it: a queue that never expires an
  item and cannot mark a decision superseded will not survive contact with a real team.
- **Sections need a `ratified_against_version` field**, not just a status. A signature that does not
  record what it was signed against cannot be told it is stale — this is the minimum viable staleness
  mechanism and it is a data-model requirement, not a UI one.
- **Two statuses must be distinguishable everywhere** — `observed` and `ratified`. Any screen, API, or
  agent that flattens them re-opens the hole this ADR closes.
- **Lifecycle membership needs an end condition.** "Until the feature closes" requires a feature to have
  a close — the Feature Dossier's Business Stakeholder go/no-go is the built version of that
  ([phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)), and it now has
  to mean "this dossier is done and its stakeholders are released," not just "one gate passed."
- **Review-deadlock risk goes up, and [open question #16](../vision/open-questions.md) gets sharper.**
  Keeping stakeholders engaged for a whole lifecycle multiplies the number of open items per person.
  The blocking-edge budget and the deadlock rule are now the most load-bearing unanswered question in the
  model — a queue that only fills is worse than no queue.
- [Open question #21](../vision/open-questions.md) is **closed** by this ADR.

## Amendment (2026-08-27) — what the queue shows, and what runs it

The queue is a working surface, so it has to communicate state at a glance rather than list rows.
Added to this decision:

- **Age is shown in days, and colour-banded.** How long an item has been waiting on a person is the
  queue's primary signal — a decision nobody has looked at for eleven days is the thing the platform
  exists to surface.
- **Urgency can be raised by another stakeholder, with a reason.** Not a self-declared priority field and
  not a global severity: a named person marks another person's pending item as urgent and says why. The
  reason is part of the record, because urgency without a reason is noise and gets ignored within a week.
- **The whole feature's queue state is managed for its lifetime**, consistent with the lifecycle
  membership above.

### Which agent runs this — deliberately, mostly none

**The display logic is deterministic and must not be an agent.** Age in days, colour bands, sort order,
the urgency flag and its reason, and who is waiting on whom are all computable from the `approvals` rows
and their timestamps. Routing them through an LLM would violate
[ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) — scores are deterministic and never
blended into model prose — and would make a queue that must be trustworthy depend on a component that is
not. This belongs in `agent_monitoring` as platform logic, alongside the existing approvals API.

**Raising urgency is a human action, not an inference.** It is a write by one stakeholder against
another's pending item: an API call, a record, and a notification. No agent decides that something is
urgent.

**What *is* agent-shaped is judgment, and no existing agent covers it.** Two jobs need one:

1. **Routing** — deciding which personas must sign what for a given feature, and therefore what appears
   in whose queue. [spec-ontology.md](../vision/spec-ontology.md) already identifies this as the Tech
   Lead's real function and notes it "is not a section" — it is a per-feature judgment made before any
   section is drafted.
2. **Triage** — noticing a queue has stalled and proposing what to do about it (who is blocking, what
   could be unblocked, what should be dropped to advisory).

None of the six built agents fits. Product Understanding, Change Impact, Incident Learning, Code
Correction, Feature Planning and Feature Build all operate on **repository artifacts**; this operates on
**people and pending decisions**. Forcing it into one of them would be the "duplicate mechanism" failure
the guardrails warn about, in reverse — a wrong-shaped home rather than a second one.
[objective.md](../vision/objective.md) §3 *Agent Human Platform* names approvals, escalations and
supervision as responsibilities, but as a **platform section, not an agent**; nothing in its ~20-agent
catalog drafts a routing decision.

**Decision: no new agent is created now.** Build the deterministic half — it is the whole of what this
amendment describes as visible behaviour, and it needs no model. The routing/triage agent is recorded as
a **named gap** in the catalog, to be created only when routing is actually being automated rather than
made by whoever opens the feature. Creating an agent that only formats a queue would give it no judgment
to exercise and a permanent excuse to be invoked.

**Consequence:** the gap list in [objective.md § The document layer](../vision/objective.md) gains a
fifth entry — nothing routes decisions to personas or triages a stalled queue. It joins the four already
there (no drafting agent for sections 02/04/08/09, no post-QA business validation, no post-release
go-to-market, and no Security-Compliance / SRE-Ops ownership).

> **Correction (2026-08-27, same day).** The *routing* half of that gap is closed and was never really
> agent-shaped: [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) makes persona
> assignment an **admin act** — the admin picks people from a dropdown when a feature is defined, because
> the org's admin holds the authoritative answer and an agent would only be guessing at it. The fifth gap
> narrows to **triage alone** (noticing a stalled queue and proposing what to do), and even that is
> partly relieved by [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)'s
> consultant and auto fallbacks. Still not scheduled, and still not a new agent.

## Amendment (2026-09-08) — ADR 0100 adds an agent-computed *proposal*, still human-ratified

[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) (spec
phase-d/19, built) adds one input the correction above predates: Product Understanding computes an
**over-inclusive proposed** required-persona set for a feature, which a **human** ratifies or edits at
the level-1 gate. The principle stands unchanged — the agent proposes, only a human decides, and
assigning *people* to slots stays an admin act (ADR 0037). What 0100 changed is only that the
authoritative answer for "which personas a feature needs" no longer pre-exists; it is proposed, then
ratified.
