# 0221. The corner pop-up is a request's only action surface, hosted planning runs Analysis first, and every request refusal is worded in the reader's register

**Status:** Accepted — owner rulings 2026-09-27 (request 04 statements #50–#53); read-back confirmed 2026-09-27 (#54).
**Date:** 2026-09-27
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #46–#53
**Extends:** [ADR 0219](0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md) §2–§3 (the pop-up holds every item, not only the viewer's);
[ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §7 / contract C12 (the register rule reaches refusal copy).
**Builds, does not re-decide:** [ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3 (Analysis and Design are separate runs) — at the hosted entry point it was never wired to.
**Spec:** [phase-b/83](../constitution/specs/phase-b/83-request-flow-controller/spec-plan.md) (unit U40, step S10)

## Context

The owner found three defects on the deployed app on 2026-09-27 (evidence in the request's `evidence/`):

- **A question still sat on the page with live buttons** (#46). The pop-up (spec phase-b/81) lists
  only items assigned to the viewer or to a persona slot they hold. An unassigned question, or one
  owed by someone else, falls to the page's "Decisions" list (`RequestDecisions`), which renders a
  full `ApprovalCard` — and an admin can act on it there. ADR 0219 §2 said "all actions are in a
  pop-up"; the build read "all *my* actions".
- **§12 can never be signed on any hosted request** (#47). Hosted planning (`agent-cli level-2`,
  enqueued when scope is agreed) hard-codes `planning_phase="full"`. The full-run prompt has no
  `## Acceptance Criteria` heading, so `result.acceptance_criteria` is always empty and the
  `feature_spec` packet is written with `[]`; `section_artifact_ready("analysis", "12")` refuses
  until that list is non-empty. The Analysis run that writes real criteria (spec phase-b/77) is only
  reachable from a developer's own `agent-cli plan --phase analysis`. The refusal the persona then
  reads is hand-written developer prose.
- **A question never names its stage** (#48), and **nothing owns the flow on the page** (#49): three
  surfaces each filter "mine" separately, and A is what fell between them.

## Decision

1. **The corner pop-up holds every pending question and sign-off on the request** (#50) — the
   viewer's own first, then everyone else's, each tab naming who it is for. Whether a tab's controls
   are live follows the server's existing rule (assignee, persona holder or admin); anyone else sees
   the tab read-only. The request page carries **no action controls anywhere**: the "Decisions" list
   loses its buttons and becomes read-only status, like the stage blocks (ADR 0219 §1). This
   extends ADR 0219 §2–§3; §4 (inside the request only) and §5 (one Inbox row) are unchanged.
2. **Hosted planning runs Analysis first** (#51). The `level-2` job runs the Analysis phase, so §12
   gets real acceptance criteria, and signing §12 starts the Design run, as ADR 0217 §3 decided.
   The all-in-one run stays for planning outside a request (the plugin's `feature-planning`, a bare
   `agent-cli plan`), where no §12 exists. **Requests already stuck at §12 are left as they are**
   (#52) — they are closed by hand; no re-run, no change to what Send back does.
3. **Every refusal a persona reads on a request is worded in that persona's register** (#53) — the
   C12 rule (register follows the answering persona; tech or non-tech) extends from what the AI
   drafts to what the app says when it refuses an action on a request's gates, sections and
   questions. The wording is a fixed map, written once, no model call.

## Rejected alternatives

- **Only unassigned items move to the pop-up; others' stay on the page read-only** — keeps two
  surfaces deciding what is actionable, the gap class that produced A.
- **Keep the all-in-one run and make it also write acceptance criteria** — Design would never be
  its own run on hosted requests, contradicting ADR 0217 §3.
- **Send back on §12 re-runs Analysis**, and **a one-off re-run per stuck request** — the owner
  chose to close old requests by hand instead.
- **Reword only the §11/§12 refusals** — leaves every other refusal a persona can hit in developer prose.

## Consequences

- The page no longer offers any action surface; if the pop-up fails to render, nothing on the page
  can be acted on. The pop-up is the one place to verify.
- Requests planned before the deploy stay stuck at §12 until closed by hand.
- Fixing the hosted entry point exercises spec phase-b/77's §12 → Design enqueue on the hosted worker
  for the first time. That job's arguments do not name a repo connection today, so it would run
  against `/app` (the ADR 0015/0149 "never `/app`" rule). Spec phase-b/83 fixes this as part of building §2.

---

**2026-10-12:** §1's "the corner pop-up holds every item" — superseded in part by [ADR 0262](0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) §11: the dock lists every item and opens the large panel on a click. §1's viewer-first order and read-only rule stand (the panel shows a viewer who cannot act the same item, read-only).
