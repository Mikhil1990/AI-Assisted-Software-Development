# 0223. An unclaimed question persona defaults its displayed assignee to the org's earliest admin

**Status:** Accepted — owner ruling 2026-09-28 (request 04 statement #71); read-back owed before
this ADR closes.
**Date:** 2026-09-28
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statement #71
**Extends:** [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) (admin is
substitute approver), [ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(persona slots are admin-assigned).
**Narrows:** nothing — [ADR 0222](0222-the-server-computes-the-requests-one-clickable-item-and-refuses-anything-else.md)
§Consequences moved the sign-off assignee picker into `SignoffTabBody`; this ADR gives the question
card (`RequestDecisionCard`) the picker it never had, on the same admin-only terms.

## Context

Production evidence (dossier `229ee667`, statement #71, `docs/status/frontend-ux.md` "2026-09-27 —
request page deadlock diagnosed"): the owner, an org admin, could not self-assign or reassign a
`planning_question` gate from the pop-up — no control existed there at all, unlike a sign-off section
(which already has an admin-only picker per ADR 0222). The owner's ruling: the picker should offer the
org's members for that persona, and when nothing is assigned, the org admin is the default — not a
bare "unassigned" with no path forward.

## Decision

1. **A question card the viewer may act on** (`RequestDecisionCard`, only when `canAct` is true — the
   controller's designated item, never rendered elsewhere) **gains an assignee row**, mirroring
   `SignoffTabBody`'s existing block: admins get a `<select>` of the org's members
   (`fetchOrgMembers` — the same unfiltered roster the sign-off picker already uses, no new
   "eligible holders" concept invented); everyone else sees the resolved name as plain text.
2. **The displayed default, when nothing is assigned, is the org's earliest admin** —
   `approval.assigned_to ?? dossier.claims[persona] ?? orgAdminId(members)`, computed client-side from
   data the page already fetches. No new server field, no migration.
3. **Assignment reuses `POST /api/dossiers/{id}/assignments` exactly as-is** — the same route the
   sign-off picker calls (`assignDossierPersona`). It already sets the dossier's persona claim *and*
   backfills every pending approval for that persona (`set_pending_approvals_assignee`), so picking a
   name on the question card and picking one on the sign-off tab are the same act with the same
   consequence — there is no second assignment concept to keep in sync.
4. **This is a display and default-assignment rule, not a permission change.** The server's own
   checks (`_require_org_admin`, `_require_persona_or_admin`, ADR 0045's admin-substitute rule) are
   untouched — an admin could already act on any gate via `isAdmin` in `requestFlowController` before
   this ADR. Nothing here widens who may approve; it only gives the admin something to click instead
   of a dead end.

## Rejected alternatives

- **A new "persona-eligible holders" roster**, filtered to who is allowed to hold each persona —
  rejected: no such concept exists anywhere else in the codebase (the sign-off picker itself lists
  every org member, unfiltered); inventing one here for a targeted bug-fix session would be scope
  well beyond the owner's ask.
- **A new server field/endpoint for the admin default** — rejected: every input (`approval.assigned_to`,
  `dossier.claims`, the already-fetched `members` roster with `role`) is already on the page; a new
  field would be a needless contract change and, per the task's own preference, the read-time
  derivation needs no migration.

## Consequences

- `RequestDecisionCard` and the new `QuestionAssigneeRow` (`agent_monitoring/frontend/src/pages/Dossier.tsx`)
  are the only surfaces touched; `orgAdminId` (`agent_monitoring/frontend/src/pages/requestFlow.ts`) is
  the one new pure helper, reused by both the question card and available to the sign-off picker if a
  later session wants the same default there.
- No migration, no new endpoint, no new test surface beyond the one pre-authorized regression test
  (K7) covering the controller-gated activation rule (ADR 0222 §2's tie-break, not this ADR's
  assignment default — that is left to review, per the session's two-test budget).
