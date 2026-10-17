# 0269. The Triage approver may add a stage the AI dropped, not only remove one

> **Number clash (noted 2026-10-18):** two ADRs carry 0269. This is the Triage approver one; the other is [0269-every-question-option-car…](0269-every-question-option-carries-its-workflow-diagram-the-only-when-rule-is-reversed.md). Cite by file name. Not renumbered, because commits, code comments and map rows already cite "ADR 0269" for both.

**Status:** Accepted — owner-directed 2026-10-15
**Date:** 2026-10-15
**Stream:** `frontend-ux`
**Request:** none — owner-directed change (the ADR 0209 §1 exception).
**Amends:** [ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §2 — the "never invent a stage outside `stage_path.proposed`" filter.
**Builds on:** [ADR 0220](0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) §2 (a skipped stage passes; its sections are `not_required`).

## Problem
The intake pass picks which stages a request goes through. It can be wrong. Example from the
owner: a request labelled "tech debt" for an architecture review made the AI skip
Implementation. We cannot make the AI always right.

ADR 0217 §2 let the approver confirm the path at Triage, but only by removing stages
(`ratified_stages` kept only keys in `stage_path.proposed`). A stage the AI dropped could not
come back. The Triage card had no stage list at all.

## Decision
1. At Triage the approver sees all seven stages. The AI's picks are pre-ticked. The approver
   may tick or untick any stage. Only the owner of the gate or an org admin can do this — the
   same check as the rest of the level-1 approve (ADR 0151).
2. `ratified_stages` on the level-1 approve keeps every key of `REQUEST_STAGES`, not only the
   keys in `stage_path.proposed`. Keys outside `REQUEST_STAGES` are dropped. Intake, Triage and
   Release readiness are always added. The result keeps `REQUEST_STAGES` order (ADR 0217 §2's
   ordering rule stands). So a ratified path is never empty and never falls back to the
   proposal by accident.
3. Absent `ratified_stages` still means "the proposal stands" — the screen sends the list only
   when the approver changed it (the `ratified_repos` rule, ADR 0177 §1).
4. A section marked `not_required` because its stage or its person was off the path goes back
   to `unstarted` when a later level-1 approval (a re-open) puts both back on the path. Without
   this, a stage added back at a re-open would pass with nobody signing.
5. The approve button counts only the people who will really be asked: a ticked person whose
   stage is unticked is not counted, because no gate opens for them (ADR 0220 §1).

6. **Correction 2026-10-15 (workflow review).** (a) A ratified path with Implementation but
   without Design is refused (409). A build starts only from a Design spec, so such a request
   would have nothing to build from (a PR can still be linked by hand). The card disables the button and says why. (b) The ratified
   path is written before level-1 decides whether the Analysis run waits for its questions —
   otherwise an added-back Analysis started before its questions opened.
   (c) Ticking a stage also ticks its people on the card. (d) A re-open that drops a stage
   withdraws the pending gate of a person who stays ticked. (e) A Design stage added back after
   Analysis was signed starts its run at once. (f) A closed request cannot be re-opened at level-1. (g) Design without Analysis stays allowed: the Analysis run starts at every Triage approval,
   and its spec can be signed with the packet Sign button, which starts Design (ADR 0258 §1).

## Consequences
- The proposed path is still kept on the dossier (`stage_path.proposed`); the approval's
  `patch_data` still records `computed_stages` and `ratified_stages`, so the gap between the
  AI's pick and the human's pick stays visible.
- A request may still close with no PR when Implementation is off the path (ADR 0220 §2). The
  approver can now prevent that by ticking Implementation.
- No migration, no new route, no seam change. The dossier GET's `stages[]` gains `suggested`,
  `fixed` and `personas`.
