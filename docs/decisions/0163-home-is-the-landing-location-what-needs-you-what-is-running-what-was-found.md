# 0163. Home is the landing location — what needs you, what is running, what was found

**Status:** Accepted — amends [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)'s location list
**Date:** 2026-09-18
**Raised by:** the same review as [ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md).
The org index (`/app/orgs/:orgId/`) renders `Activity.tsx`: a filter bar with five dropdowns over
two seven-column tables. A first-time user lands on empty tables with nothing pointing to setup,
and a returning user sees their own pending decisions only as a count on the nav's Inbox badge.

## Decision

1. **A new location, Home, becomes the org index route.** It sits first in the nav.
   Activity moves to its own route (`/app/orgs/:orgId/activity`) and keeps everything it
   shows today.
2. **Home has three sections, in this order**, built only from reads that already exist
   (`GET /api/approvals`, `GET /api/activity`, `GET /api/stats`, and a run's context for its
   reached stages). No route, table or response shape is added:
   - **Needs you** — pending decisions, newest-urgent first, each opening its Inbox card.
   - **Working now** — queued and running work: which agent, on what, elapsed time, and the
     stages reached so far. The server exposes reached stages, not a live "current step".
     Home shows what exists and does not invent a step.
   - **Recently finished** — completed runs and jobs, leading with the outcome, each opening
     its result.
3. **Setup takes Home's place while there is nothing to show.** Until a repository is
   connected, Home leads with one next step (connect a repository) instead of three empty
   sections, as an honest empty state ([ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)).
4. **Same for every member.** No section appears, hides or reorders by role or persona
   ([ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) /
   [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). "Needs you"
   is filtered by the viewer's own assignments, which is data, not a rendering branch — the
   same rule as the Inbox's own *assigned to me* read.

## Rejected

- **Keep Activity as the landing page and put summaries on top of it.** This mixes a
  personal "what do I do now" view with an org-wide log. Each ends up worse at its job, and
  Activity's filters then apply to the summary too, which they should not.

## Consequences

The nav grows from seven locations to eight. `App.tsx`'s index route, `Nav.tsx`, and
`map/05-surface-map.md` § SPA client-side routing change together. A saved link to the old
index still works, because it now opens Home.
