# 0258. A stalled stage is derived on read, and the owner restarts it from the last passed gate

**Status:** Accepted — owner-directed code-lane change 2026-10-05 (§2/§3 narrowed to the owner's rule the same day, before commit)
**Date:** 2026-10-05
**Stream:** `agent-context`
**Request:** none — owner-directed bug fix (the ADR 0209 §1 exception).
**Amends:** [ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3 (what queues the Design run), [ADR 0246](0246-the-design-run-waits-for-its-questions-a-decision-is-asked-once-and-ai-can-decide-is-a-recorded-delegation.md) D2 (unchanged hold, one more caller).

## Problem

Request `decbcfa9-…` on app.vyomgrid.com stopped at Design. No question was open. No job ran.
Its §12 was `not_required`, so the owner signed the Analysis spec with the packet **Sign** button
(`POST /api/packets/{id}/sign`). Only the §12 ratify route queued the Design run. The Sign route did not.
Nothing else queues it, and nothing showed that the request had stopped.

## Decision

1. **Signing an Analysis spec queues the Design run, whichever route signs it.** One helper,
   `queue_design_after_analysis_sign`, runs after the §12 ratify and after the packet Sign route. It acts only
   when the packet is a signed `feature_spec` of an open dossier, its manifest phase is `analysis`, Design is on
   the stage path, the packet names a repo, and no Design job for that packet exists. It goes through
   `start_or_hold_design_run`, so the ADR 0246 hold is unchanged. A failure is logged and never fails the sign.
   The §12 route now also skips a closed request, a skipped Design stage, a non-analysis packet and a duplicate.
2. **"Stalled" is derived when the request is read.** No poller, no scheduler, no write (ADR 0039, ADR 0068).
   The request response carries one field, `stall`: `null`, or `{stage_key, reason, can_restart}`.
   The rule is the owner's: **the live gate is in progress, no job for the request is queued or running, nobody has
   a question to answer, and nothing is ready to sign.** "Something to answer" is a pending approval or question on
   the request, a question queued for the live stage, or a run held for an answer. "Something to sign" is an
   unsigned spec, or the live stage's own sign-off with its artifact ready. A failed or finished run with none of
   these is stalled too; the reason names a failed run. Repos play no part in this test.
   Only Analysis and Design can be stalled, because a server job feeds them; every other stage waits on a person or
   on Claude Code. If the check cannot decide, or the request is not open, `stall` is `null`.
3. **The owner restarts a stalled step from the last passed gate.** `POST /api/dossiers/{id}/restart-stage`
   re-runs the starter that gate already uses. Repos matter only here: Design → the Design run of the request's
   current signed Analysis spec (through `start_or_hold_design_run`, so a question that opened meanwhile holds it);
   Analysis → one `level-2` per signed hand-off whose repo has no spec yet. It is allowed for the signer of that
   gate's packet (`_require_packet_owner`, ADR 0151). It refuses with 409 unless `stall` says stalled now. It never
   signs, withdraws, edits or answers anything (ADR 0035). After it runs a job is queued, so a second call refuses.

## Consequences

- Requests already stalled in prod need one restart each. The fix does not find them on its own.
- Two Restart clicks at the same instant can queue twice: the check and the insert are not atomic, the same as the other run starters.
- Intake, Triage, Implementation, Verification and Release readiness get no stall reason in v1.
