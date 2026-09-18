# 0166. Turning an agent on or off is org configuration, so it is admin-only

**Status:** Accepted — amends [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)'s §2 scope list
**Date:** 2026-09-19
**Raised by:** UI redesign session 6 ([ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)).
The Agents page offered its on/off switch to every member; `PATCH /api/orgs/{org_id}/agents/{name}` checks
org membership only. An agent that is switched off is never asked to run for the whole org, which is
configuration, not a personal action.

## Decision

1. **`PATCH /api/orgs/{org_id}/agents/{name}` joins ADR 0045's admin-only list.** A non-admin member
   gets `403`. Everything else on the Agents page (reading the cards, activity and details) stays open
   to every member.
2. **The SPA shows a member the state in words** ("On · an admin can change this") instead of the
   switch. One screen for every member is preserved: the same card renders for all, and only the
   control differs, as with the other config gates (ADR 0045 §5).
3. **The server check is not built yet.** A UI-only gate is cosmetic. It is queued in
   [backlog.md](../status/backlog.md) as a code-lane item (`_require_org_admin` on the route, a
   403 test). Until it lands, a member with a hand-made request can still flip an agent.

## Consequences

- No new route, no migration, no shape change. The frontend change is `pages/Agents.tsx` only.
- Rejected: leaving the switch open to members. It contradicts ADR 0045's rule that org configuration
  is admin-gated, and a member who turns an agent off silently stops work for everyone.
