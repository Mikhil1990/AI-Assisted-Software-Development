# 0242. Analysis waits for the intake answers — a pending intake question holds the level-2 jobs

**Status:** Accepted — code built 2026-10-01, owner demo pending
**Date:** 2026-10-01
**Unit:** **U34** ([unit-catalog.md](../roadmap/unit-catalog.md)) · stream `agent-context`
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statement #100
**Scopes:** spec [phase-b/77](../constitution/specs/phase-b/77-split-planning-analysis-then-design/spec-plan.md)
**Amends:** [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§5 — only *when* the `level-2` job is enqueued. One job per newly-cut hand-off, carrying that packet's id, stands.
**Builds on:** [ADR 0206](0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md)
§2 (intake opens the brief's decisions as gates at the `intake` stage),
[ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md)
§2/§5/§6 (an earlier-stage question locks the live stage and goes first; every question blocks),
[ADR 0222](0222-the-server-computes-the-requests-one-clickable-item-and-refuses-anything-else.md) (one clickable item).

## Context

Code review 2026-10-01, item #8. Approving level 1 enqueued the `level-2` (Analysis) job at once
(ADR 0103 §5). Intake questions open with no replay, so an answer never re-runs Analysis: the spec was
drafted before anyone answered, and later answers never reached it. Worse, the next-action chooser only
offered questions tagged with the live stage, which is never `intake`, so an intake question asked
after level 1 was not anyone's turn and could not be answered at all.

## Decision

The owner, 2026-10-01: **"Draft waits for answers (Recommended)" — Analysis doesn't start until intake
questions are answered (or none are open).**

1. At level-1 approval, if any intake-stage question on the request is pending, the hand-offs are cut
   as before, but their `level-2` jobs are **held** on the dossier's meta (`held_level_2`), not enqueued.
2. When the last pending intake question is answered, rejected or killed, the held jobs are enqueued —
   one per hand-off, skipping a withdrawn hand-off or one that already has a `level-2` job. Answering
   twice, or approving level 1 twice, enqueues nothing more.
3. If no intake question is pending at approval, nothing changes: `level-2` is enqueued at approval.
4. The request page offers a pending question for the live stage **or any earlier stage** (intake
   included), earliest stage first, then sign-off order — what ADR 0218 §2/§5 already said. Its persona
   is therefore never refused as out of turn.

## Rejected alternatives

- **Re-run Analysis on each intake answer.** Drafts twice and still drafts first without the answers.
- **Leave timing alone and only fix the chooser.** The spec would still be drafted without the answers.

## Consequences

- A request whose intake question is never answered never starts Analysis — surfaced on the request
  page as that question being the next action, not enforced elsewhere (ADR 0039).
- Level 1 can still be approved before the open-dossier job has opened the intake questions; then
  rule 3 applies and Analysis starts at once, as before.
- No migration: the hold lives in the dossier's existing meta blob.
