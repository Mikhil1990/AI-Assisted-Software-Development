# 0246. The Design run waits for its questions; a decision is asked once; "AI can decide" is a recorded delegation

**Status:** Accepted — code built 2026-10-02, owner demo pending
**Date:** 2026-10-02
**Stream:** `agent-context`
**Builds on:** [ADR 0242](0242-analysis-waits-for-the-intake-answers-a-pending-intake-question-holds-the-level-2-jobs.md) (Analysis waits), [ADR 0243](0243-a-specs-own-open-decisions-are-asked-through-the-one-question-channel-and-hold-its-sign.md) (spec decisions), [ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md), [ADR 0239](0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md).
**Widens:** ADR 0242 §1–§3 (also analysis-targeted questions hold level-2), [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §4 (duplicate linking no longer needs the same producing stage), ADR 0239 §2 (a fourth answer source).

## Problem
Request 6467c069 (owner's words, 2026-10-02): the Design run started while Design questions were still open and wrote the spec
without the late answers; each of four decisions was asked two or three times (brief, Analysis, Design); "AI can decide" was
plain text nobody read, so the spec said "taking the recommended option" with nothing recording that the AI chose; Analysis ran
before its own questions existed.

## Decision (owner-closed 2026-10-02)
1. **D2.** The Design run is not queued while any Design-stage question is pending or queued. §12 queues it through
   `start_or_hold_design_run`, or holds it in `__dossier_meta__.held_design_run`; the last answer (or reject/kill, or a Design flush
   that opens nothing) queues it once.
2. **N6.** Analysis (the `level-2` job) also waits for questions aimed at Analysis — pending, or queued while Analysis is on the
   request's path. They open when Analysis goes live, so the hold clears as they are answered.
3. **D3.** The first answer counts. Before a replay-less question is opened (brief intake, queued flush, a spec's decisions) the
   request is searched: an answered twin → the new row is written already resolved with that answer; an open twin → no second
   card, and a spec row is closed by the open one's answer. A planning run's own questions (which feed a replay) are always asked.
   *Same decision* = same `decision_id` (minted on each brief decision, carried by every question made from it), else equal
   normalized wording, else same persona with ≥ 0.6 word overlap (deterministic, no model call; the four SMS repeats scored 0.66–1.0).
   The Analysis/Design model is **not** asked to cite ids — only the overlap catches its restatements.
4. **D4.** An "AI can decide" button fills the answer box; the server records the source `delegated_to_ai`. The run's prompt
   gets an `## AI choices` section; its `ai chose:` line attaches to the matching `decisions_verified` row (`delegated_to_ai`,
   `ai_choice`), and the signer's ledger line reads "decided by the AI — its choice: …" (or "its choice was not stated").
5. **N5.** A question for a persona outside the ratified set narrows by kind to a ratified, claimed owner like an unset one; with
   none, the existing chain stands (the admin answers as substitute, ADR 0045).
6. **Bug fixed in passing.** The citation regexes read only `A:` and never matched the sourced form `A (own words, …):` that ADR 0239
   writes, so a recorded option or own-words answer could not close a spec decision.

## Consequences
No migration, no new route. Optional `ai_choices` on `FeaturePlanResult`. Late answers after a spec exists are not made better
(ADR 0220 §3 re-sign path unchanged); the stored analysis packet is written back as before, with the delegated row marked.
