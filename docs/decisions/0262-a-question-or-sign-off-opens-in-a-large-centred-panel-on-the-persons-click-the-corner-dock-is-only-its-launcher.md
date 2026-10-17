# 0262. A question or sign-off opens in a large centred panel on the person's click; the corner dock is only its launcher

**Status:** Accepted — decided 2026-10-12, code built (open demo: see its spec Status line); request 11 read-back ✓ 2026-10-12 (#23)
**Date:** 2026-10-12
**Stream:** `frontend-ux`
**Request:** [11-decisions-show-the-workflow-of-each-option](../constitution/requests/11-decisions-show-the-workflow-of-each-option/request.md) — statements #4–#9, #11–#13, #15, #21
**Builds on:** [ADR 0219](0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md) §1, §4, §5 (kept);
[ADR 0211](0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) §5 (no dialog opens by itself over other pages — kept);
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1 (the signer sees what they sign);
[ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md) (colour is never the only signal).
**Supersedes in part:** ADR 0219 §2 (all actions in a pop-up docked in the bottom-right corner) and
§3's tab-as-the-action-surface; ADR 0221 §1's "the corner pop-up holds every pending question and
sign-off" — the dock now *lists* them and the panel *holds* them. 0221 §1's order (the viewer's own
first) and its read-only rule for anyone who cannot act stand. Request 04's scenario wording "a corner
pop-up shows my question or sign-off" is superseded by the owner (request 11 #13).

## Problem

Every question and sign-off is answered in the corner dock: 416 px wide, at most 70% of the screen
high, with the whole brief log above the question
(`agent_monitoring/frontend/src/pages/Dossier.tsx:1575`, `:2780`–`:2818`). Questions run to 532
characters (median 171). Of 25 recorded answers since ADR 0239, 18 took the recommendation. The owner
wants people to push back when a recommendation is wrong, and that needs a window that is easy to read
(request 11 #1, #3).

## Decision (owner-closed 2026-10-12)

1. **A question or a sign-off opens in a large centred panel over the request page**, which is
   dimmed (#6). On a phone it fills the screen. It is not a side sheet and not the dock grown in place.
2. **The corner dock stays, as the launcher only.** Its tab strip lists the open items on that
   request; clicking a tab opens that item in the panel. The "Waiting on you" link opens it too.
   **Later** and Esc close the panel back to the dock; nothing is lost.
3. **The panel opens only on the person's own click** (#15) — never by itself, also not on the
   request page when an item waits. The person sees the request first.
4. **A question shows the workflow of each option as an ASCII diagram, always visible** from the
   moment the panel opens until it is answered (#4, #5). There is no "See workflow" button. Switching
   the option switches the diagram and its two lines (Users, Trade-off); the question and the option
   text stay, in full (#4).
5. **On open, the diagram shows the first option.** It is viewed, not chosen — nothing is
   preselected (unit A7 stands) (#7).
6. **Several questions in one gate show one at a time**: "Question 1 of N", Back / Next, one Send
   at the end (#8).
7. **Sign-offs use the same panel** (#9): the document to sign, with a rail beside it that stays in
   view.
8. **The question comes first.** The brief log and earlier learnings fold at the bottom, never above
   the question.
9. **The accepted mockup is the design reference** (#12, #13):
   [request 11 mockup/](../constitution/requests/11-decisions-show-the-workflow-of-each-option/mockup/).
   Its sizes, breakpoints and keys are recorded as the spec's Verified Decisions, not here.
10. **The sign-off rail shows what the mockup shows** (#13), from data that exists today: the
    version you sign, the named risks, the open questions, Sign / Send back, and the document's own
    headings to jump to.
11. **"Assigned to" and the Auto setting sit in the footer line** (#21), at the bottom left, the same
    place on every question and sign-off: "Assigned to <name> · Change". "Change" opens the
    existing assignee picker and, on a sign-off, the existing Auto setting. Nothing new is built
    behind it.

## Rejected

- **Open the panel by itself on arrival** (#15) — it hides the request people came to read, and it
  invites a fast answer without reading.
- **A right side sheet; the dock grown in place** (#6) — both leave the options and the diagram cramped.
- **A "See workflow" button** (#5) — the diagram must be in view without an action.
- **Open on the recommended option, or on today's workflow** (#7) — it nudges toward the recommendation.
- **All questions of a gate in one scroll** (#8).
- **Questions only, sign-offs left in the dock** (#9).
- **"Assigned to" in the sign-off rail** (#21) — a question has no rail, so the control would sit in
  two places.

## Consequences

- A question whose options carry no diagram (every question today) opens in a one-column panel. What
  an option carries, and who writes it, is request 11's next decision, not this ADR.
- The question thread in `ApprovalCard` and `SignoffTabBody`'s content renderer move from the dock
  body into the panel; the dock keeps only its tab strip.
- `docs/constitution/product/map/` and the help pages that name "the corner pop-up" change when the
  spec is built.
