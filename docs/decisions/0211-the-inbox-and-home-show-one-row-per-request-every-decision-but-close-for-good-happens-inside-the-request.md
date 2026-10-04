# 0211. The Inbox and Home show one row per request; every decision but close-for-good happens inside the request

**Status:** Accepted
**Date:** 2026-09-25
**Unit:** correction to request [01](../constitution/requests/01-open-dossier/request.md) (statements #17–#22) · stream `frontend-ux`
**Supersedes by name:** [ADR 0186](0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)
§1 (Approve / Send back on the Inbox card) and [ADR 0205](0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md)
§2 (the dialog that opens by itself over any page; "the question stays in the Inbox"). Neither ADR is edited.
ADR 0186 §2 (an admin closes a request by hand) stands. ADR 0205 §1 and §3 stand for the request page.
**Amends:** [ADR 0184](0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)
§3 (the Inbox is a summary surface — now one row per request, not one card per gate) and
[ADR 0163](0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)'s
"Needs you" rows (same rule).
**Builds on:** [ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
(the kind-prefixed heading), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(who may decide — unchanged), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (a sign control never renders without its artifact).

## Context

The owner's statement #6 ("questions should be asked one at a time, when needed") was recorded
narrower than meant. The owner's rule (2026-09-25): a persona sees what they need to approve
**inside the request**, never as a separate line in the Inbox — "at the higher level it's always
per feature (or any other top-level label), but never a section of that feature."

Verified 2026-09-25: the Inbox and Home's "Needs you" render one card per approval row with no
grouping, so one request can show several cards at once — one per planning-question persona
(ADR 0206), one `feature_spec_build` per repo hand-off, an overlapping `level_1_decision` and old
persona gates after a scope re-open (the withdrawal runs only when the new level-1 is approved),
and grandfathered dossiers with every gate open (ADR 0185 §7). Each card is titled by its section
(`APPROVAL_TITLE`), with the request as a subordinate line.

## Decision

1. **One row per request at the top level.** The Inbox (every tab) and Home's "Needs you" group
   approvals by the request they belong to (`dossier_id`) and show one row per request. The row's
   title is the request's heading (ADR 0183), which carries its kind — so the rule holds the same
   for every label: feature, enhancement, bug, incident, security, tech debt, hotfix, compliance,
   other. A section, gate, persona or question is never a row of its own.
2. **"Waiting on you" is a label on the row.** The row says "Waiting on you" when any of its
   pending gates is assigned to the viewer or the viewer's persona slot, otherwise who it waits
   on; it shows how many things are open and how long the oldest has waited. Clicking the row
   opens the request page.
3. **Only close-for-good is decided at the top level.** The row carries no Approve / Send back.
   An org admin can close the request from its row — ADR 0186 §2's route and rules, unchanged.
4. **Inside the request, the viewer's items are their own section.** The request page shows a
   "Waiting on you" section first: every pending gate that needs the viewer, each with its own
   controls and artifact, planning questions included. Everyone else's pending items stay in the
   page's other sections.
5. **Questions are asked on the request page only.** No dialog opens by itself over other pages.
   The question thread (ADR 0197 §6 / ADR 0205 §1) is what renders inside the request.
6. **Gates that belong to no request stay single rows.** `profile_ratification`,
   `section_ratification`, `policy_guardrail`, a webhook `pr_review`, `cloud_change` and a
   `code_correction_patch` with no request have no page to group under; each is its own row, titled
   by what it is, with its ADR 0113 card and in-place controls as today. They are top-level items,
   not sections of anything.

## Rejected alternatives

- **One row per gate, with the request as a subtitle** (today): the rule the owner corrected.
- **A quick Approve kept on the row for the simplest gate**: a second place to decide; the owner
  kept only close-for-good.
- **The Inbox becomes Sessions filtered to "waiting on me"**: the owner kept "waiting on me" as a
  label on the row, with the Inbox keeping its own tabs.
- **The self-opening question dialog, grouped by request**: the owner chose the request page only.

## Consequences

- SPA only: no route, no migration, no API change. The grouping key is already on every approval
  row (`request.dossier_id`).
- Spec phase-b/69 `tasks/04` (the focused dialog, never built) is retired.
- The level-1 / persona-gate overlap after a scope re-open is no longer visible at the top level;
  inside the request both still show, which is correct while both are pending.
- Notifications (email / Slack) stay parked (ADR 0205, owner 2026-09-24).

**2026-10-04 correction note:** §1 made the Inbox's Pending tab a list of requests with a pending
card, so an open request dropped out of Pending the moment its last card was decided (production
request `cf5cca77`, while the Design job ran) and the owner lost sight of it. The owner's rule, in
their words: "as long as any gate is in progress it cant leave pending". Now `GET
/api/requests/in-progress` lists every open request with no pending card, and the Pending and All
tabs show each as one more row after the card rows — its stage and "In progress — nothing to decide
right now", no decision buttons. Still one row per request: a request with a card keeps its row; a
closed request shows only through an open card, as before. The badge, Home's "Needs you" and the
Approved/Rejected tabs are unchanged — they count decisions waiting on a person. No other decision
changed.
