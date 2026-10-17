# 0094. A feature is decided twice; level 1 is a gate on the dossier, and the callback rate is the benchmark

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0250](0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md) removed §6's close-time drift question and §7's drift check; §5 stands.
**Date:** 2026-09-05
**Builds on:** [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
(the Feature Dossier is the work object — re-scoped here, not replaced),
[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(product scope), [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
(blocks, seams, the unknown-consumer rule),
[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) (the baseline is a
mirror, never a target), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced), [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(`claims_json`, admin-assigned).
**Scopes:** unit **D8**; spec [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
`tasks/06`–`tasks/09`.

## Context

[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
and [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
give a product one picture and one roster. Neither says what is *done* with them. The brain is
useless as a shelf: its whole justification is that it is **queried during work** — once when a
feature is being decided, and again mid-build when a repo needs to know what it must not break.

Two properties of the built system make this cheap rather than new. The **Feature Dossier**
([ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)) is already
the object a feature *is*, with persona gates and an admin-assigned `claims_json`. The **approvals
queue** already carries assignment, aging, urgency-with-a-reason and staleness. Nothing here needs a
new queue, a new work object, or a new session kind.

What the design does need is a way to know whether it is working. The 2026-09-05 session settled that
too, and settled it twice — the first answer (count the callbacks) was correct and insufficient.

## Decision

### 1. A feature is decided twice before any code, at two levels

| Level | Who runs it | Decides | Ends with |
|---|---|---|---|
| **1 — Feature** | the brain, on first receipt | which blocks and seams this touches, which repos execute what, what a human must clarify, who signs | a feature spec: scope per repo, seams involved, gates |
| **2 — Technical** | each affected repo, against **its own** code index | how this repo does its slice | a technical spec, then task files |
| **3 — Build** | each repo | nothing — decisions are closed | code, verified per task |

**The brain orchestrates level 2; it does not perform it.** It hands each repo its slice and the seam
contracts that slice must honour, then the repo decides locally. **The brain never knows another
repo's file paths**, and repos never talk to each other — every cross-repo question and answer goes
through the brain, which is what keeps it auditable and free of N² coupling.

**Level 1 must be correct and over-inclusive, not exact.** Over-returning is the right failure for a
dispatch layer; level 2 filters imprecision for free against the repo's own index.

### 2. Level 1 is a gate on the front of the existing dossier flow — not a new session kind

No new object, no new queue, no new session type. The dossier is **re-scoped from
`repo_connection_id` to `product_id`** and gains **`dossier_touches`** — rows linking a dossier to the
blocks, seams and sections it touches, each stamped `predicted` (at level 1) or `actual` (at close).

**A human sits in every level-1 feature request. The pass never self-answers.** This is deliberately
the opposite of the session's own lean toward "self-answer when confident": a dispatch decision that
is wrong and unreviewed is only discovered at level 3, when it is rework.

### 3. The per-repo hand-off is a stored document, stamped with the §05 version it was cut from

Not a transient message. It is stored, and it records **which version of §05 it was derived from**, so
that a later disagreement can be attributed to a specific picture of the product rather than argued
from memory. This is a prerequisite for §5's counter meaning anything.

### 4. A mid-flight callback is a `seam_change` approval, with a human-ticked breaking question

Level 3 may call back to the brain, **but only for the unforeseen.** A repo that discovers the plan
was wrong raises a change against the seam. It lands in the existing approvals queue as a new
**`seam_change`** gate assigned to that seam's owner. It carries a human-ticked
***"does this break existing callers?"*** — the platform stores identifier, owner and consumers, never
the schema ([ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
§1), so it **cannot compute breakage and must not pretend to.** Ticked ⇒ every consuming connection is
notified before it lands. On approval the truth is updated and every affected repo is re-notified.

**This is a real path, not a failure path.** It should be rare, and how rare is the measurement.

### 5. The benchmark is the callback rate *and* predicted-vs-actual — never one alone

**How often level 3 has to call back is the measure of how good levels 1 and 2 were.** A callback
means something knowable was not decided while deciding was cheap.

The count alone is not enough, and the reason is the whole point: *"the plan was right, nobody needed
to ask"* and *"the repo went its own way and never asked"* both read as **zero callbacks**. So:

- **Denominator: per feature**, with a **separate tally of callbacks caused by an unknown consumer** —
  the sub-count that should fall fastest, because it is the risk
  [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
  §5 names as the headline one.
- **At close, `dossier_touches.predicted` is compared to `dossier_touches.actual`.**
- **Low callbacks + `predicted ≈ actual` = real success. Low callbacks + `predicted ≠ actual` = silent
  drift**, which is the failure the count alone would have reported as a triumph.

**The benchmark is a measurement, never a gate.** Nothing may block, warn on, or auto-resolve against
it — [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) applies
unchanged, and a metric that starts governing behaviour is the governor that ADR rejected.

### 6. When the brain and the code disagree: the code wins the text, and a person is always asked

At close, when `actual ≠ predicted`, a question goes to **whoever signed** the affected section:
*"we expected X, the code did Y — fine, or is something wrong?"*

**Their answer decides whether it scores against the metric.** Only a human-classified *"something
wrong"* counts as a miss; a harmless difference does not.

This settles mirror-versus-contract without contradicting either:
**mirror for the text** ([ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
— reality is what the baseline describes, always), **contract for the accountability** (the decide-twice
flow reads as a commitment, and a departure from it is surfaced to the person who signed).
**Drift can never be silent.**

### 7. Exactly two mandatory human touchpoints per feature

The **level-1 decision** at the start, and the **close-time drift check** at the end. That pair is
what makes the benchmark trustworthy, and it is also this design's throughput limit.

**It is recorded here so it does not quietly become three or four.** Any future unit that adds a third
mandatory human stop in the normal path is changing this decision and needs an ADR that supersedes it.
A gate that fires only on a condition — the `seam_change` callback, a staled ratification — is not a
third mandatory touchpoint; a stop that every feature passes through is.

## Rejected alternatives

- **A new "level-1 session kind."** Rejected: the dossier already is the object, with gates,
  assignment and a queue. A parallel session type would be a second work object with a different name
  ([ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)'s rejected
  alternative, restated one layer up).
- **Level 1 self-answers when it is confident, and stops for a human only when unsure.** This was the
  session's own lean and it was **overruled deliberately.** A pass that usually decides alone is a
  pass whose failures surface only at level 3; and a human stop that fires unpredictably is one people
  learn to route around rather than staff.
- **The brain performs level 2 as well** (one central planner that knows every repo's files).
  Rejected: it re-creates the merged-code-index the vision explicitly forbids, and it puts the brain in
  the position of being wrong about a tree it cannot see.
- **Repo-to-repo messaging for cross-repo questions.** Rejected: N² coupling, unauditable, and it
  routes around the signed picture that makes any of this accountable.
- **Compute whether a seam change is breaking.** Rejected — the platform does not hold the schema
  ([ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
  §1) and an inferred verdict on a breaking change is the kind of confident wrongness that costs more
  than the tick box saves.
- **The callback count alone as the benchmark.** Rejected mid-session: it cannot distinguish a good
  plan from an ignored one. `predicted`/`actual` is the second signal, and it is free in the design.
- **The brain overwrites the signed text at close when reality differs.** Rejected: that is
  close-time learning silently superseding a human signature, which
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) forbids
  outright. The text does follow reality — but the person who signed is asked.
- **Blocking a feature on a poor callback score.** Rejected: it converts a measurement into a
  governor, and a governor that fires on a metric nobody can appeal is exactly ADR 0039's rejected
  shape.

## Consequences

- **`dossiers` is re-scoped to `product_id`** and gains `dossier_touches`. `sections_json`,
  `claims_json` and the five existing gates are unchanged.
- **A new approval type, `seam_change`**, on the existing `approvals` table — no migration, in the
  established pattern (`section_ratification`, `cloud_change`, `pr_review`).
- **The callback counter is derived, never authored** — it is computed from `approvals` rows of type
  `seam_change` joined to `dossier_touches`, with no stored score and no LLM in the path
  ([ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)).
- **The close-time drift question is a third *conditional* gate**, opened only when
  `actual ≠ predicted`. It is not a mandatory touchpoint in the sense of §7 — it fires on a condition
  — but it is the second of the two *design* touchpoints because every feature's close evaluates it.
- **A per-repo hand-off document is a stored, version-stamped artifact**, which means the §05 version
  it cites must remain resolvable after the section moves on. It is a description, not customer source
  ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) is unaffected).
- **`product-vision.md` §1's after-the-code half gains its first mechanism** — a feature's close now
  feeds what actually happened back into the picture, instead of the picture only ever being derived
  forward.
- **Nothing in this ADR may become a poller.** Callbacks, drift checks and notifications are all
  event-shaped, consistent with [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
  prohibition on periodic pollers elsewhere in the system.

## Amendment (2026-09-08) — amended by ADRs 0100/0104; §3's substrate generalized by ADR 0099

[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) amends
§2/§7 (the persona set is computed over-inclusive and ratified at level-1 — the two-touchpoint cap is
explicitly preserved) and [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
amends §2 again (the write-up is the level-1 intake; both declare "does not supersede").
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
generalized §3: `dossier_handoffs` is folded into the `packets` table as the `repo_handoff` type — §3's
decision text survives verbatim as 0099's §3, but the table it names no longer exists.

**Amended 2026-10-03:** [ADR 0250](0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md) supersedes §6 (no close-time drift question; the difference goes into the session digest and reads "not classified") and §7 (the two mandatory touchpoints are the level-1 decision and the closing go/no-go). §5 stands.
