# 0205. A question reaches its person as a focused dialog that opens on their next visit, one question at a time

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U19**, stream `frontend-ux`). Spec
[phase-b/69](../constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md). **Changed 2026-10-18 (owner review):** §2's "opens by itself on the person's next visit" no longer holds: [ADR 0262](0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) opens the panel only on the person's click.
**Date:** 2026-09-24
**Supersedes by name:** [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§6's "no new modal" sentence, and spec phase-b/66 decision 6's matching clause. That clause was
recorded without the owner's Claude Code interaction ruling (ADR 0204). The rest of §6 stands: the
card thread and the data-driven trigger.
**Builds on:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4 (one card, the same for every viewer), [ADR 0204](0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md)
(questions come up in the moment), [ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)
(each person sees only their own questions).

## Context

A question card that waits in the Inbox is easy to miss. The owner's ruling: questions should reach
people the way Claude Code asks its user — a focused prompt with the question, its options and one
answer, then back to work. Confirmed 2026-09-24: **it opens on the person's next visit**, and
notifications are parked (P3, not in scope).

## Decision

### 1. The dialog is the card's question thread, shown in focus

The same thread component that ADR 0197 §6 made data-driven (the options, which are never
preselected, one answer field, reject-as-answer) is rendered inside a focused dialog. **It is not a
second way to answer questions.** It posts to the same approve and reject routes with the same
payload, and it carries the same authority checks (ADR 0151: the owner or an admin). Rendering
never changes what is answered (ADR 0113 §4).

### 2. It opens by itself for the person the question is assigned to

When a signed-in person loads any page of the app and has pending question gates
`assigned_to = me` (the existing `GET /api/approvals?assigned_to=me&status=pending`, filtered to
approvals that carry a question thread), the dialog opens over the current page:

- one question at a time, blocking questions first, then oldest first;
- each question shows its feature's heading and one line on why it is being asked (the question's
  own text carries the purpose, ADR 0199);
- **Answer** resolves the question and moves to the next one; **Later** dismisses the dialog for
  this browser session only. Nothing is stored on the server, and the question stays in the Inbox.

An admin is **not** shown questions assigned to other people in this dialog. Admin substitution
for questions with no assignee stays in the Inbox, where it is today (ADR 0045).

### 3. "One card for every viewer" is kept and clarified

A question's card and dialog look the same to anyone who opens it. That is what ADR 0113 §4
guarantees. Who is *shown* a question unprompted is a routing matter (ADR 0203 §4). The business
stakeholder is never prompted with a technical question, because routing never assigns one to them.

## Rejected alternatives

- **The Home page only.** Nothing interrupts the person, and the question is easy to miss. The
  owner chose the dialog.
- **A second answer surface with its own payload.** That would be a second path to the same
  decision, and the two would drift.
- **Server-side "snooze" state.** A column for a preference that belongs to one browser session.

## Consequences

- SPA only: one dialog component, mounted once in the app shell, that reuses the thread component.
  No route, no migration.
- Notifications (email and Slack targeting) stay parked (owner, 2026-09-24).
