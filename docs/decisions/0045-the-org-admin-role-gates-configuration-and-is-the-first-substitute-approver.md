# 0045. The org admin role gates configuration mutations and is the first substitute approver

**Status:** Accepted — §2 scope list amended by [0166](0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md) — agent on/off is org configuration.
**Date:** 2026-08-29
**Builds on:** [0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
(admin assignment is a prerequisite), [0017](0017-platform-admin-boundary-reserved-not-built.md)
(the *platform*-admin boundary stays separate and unbuilt).
**Amends:** the tier order in
[0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md).
**Unblocks:** unit **S1** — the spec plan for
[phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) can now be written
against a decided role model.
**Substitute flow built by:** [0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(unit S3) — Decision 5's tier-1b admin substitute is implemented as `_require_assigned_or_substitute`,
unenforced, with the substitution flagged by inference (`resolved_by` is an admin ≠ `assigned_to`).

## Context

[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) closed R3 ("no roles in
v1") and made **admin assignment** a prerequisite for the whole stakeholder graph: an admin picks
people for persona slots when a feature is defined. That ADR named the consequence —
"[phase-b/10 — Governance, RBAC & Escalation] … its gate has been passed by decision" — but did not
say what the admin role *is*, which routes it gates, or how an org acquires its first admin.

Today every `org_members` row has identical standing. The `0002_identity_tables` migration reserved
the shape for a role ("No role column (D6)") but did not add one. `agent_monitoring/api.py` has one
authorization helper, `_require_org_membership` (404 for an org that does not exist, 403 for one the
caller is not in); there is no `_require_org_admin`.

Unit **S1** is the first, independently-shippable slice: the admin role and its enforcement, nothing
downstream of it (per-feature slot assignment is S3; the consultant / auto coverage fallback is S6).
This ADR settles the product-shaped questions S1 needs answered before a line of it is written.

## Decision

### 1. The role is binary, and it lives on `org_members`

`org_members` gains a `role` column: `admin` or `member`, `NOT NULL DEFAULT 'member'`, with a
database `CHECK` constraint. Not a separate table — [ADR 0017](0017-platform-admin-boundary-reserved-not-built.md)'s
separateness requirement is specifically about the **platform**-admin boundary, which must never be
inferable from org membership; an *org* role on the membership row does not touch that. The
`platform_roles` table stays reserved, unwritten, and unread.

Two values only. A read-only "viewer" tier is rejected: it contradicts
[ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) / ADR 0037's open display
("every member sees every decision on every feature"). A distinct "owner" tier is rejected for S1:
its only extra powers (billing, org deletion) have no routes to gate yet. The `CHECK` constraint can
be widened later without a data migration if either becomes real.

### 2. The admin role gates org-configuration mutations, and nothing else

**Admin-only** (returns `403` to a non-admin member, `404` for an org they are not in at all):

- `POST /api/orgs/{org_id}/invites` — granting membership
- `POST` / `DELETE /api/orgs/{org_id}/repos…`, `…/onboard`, `…/reindex` — repo connections
- `PUT /api/orgs/{org_id}` — renaming the org
- the new member-role routes (§4)

**Open to any member** (unchanged): every `GET`, every run/job/approval **read**, and — for now —
resolving and rejecting approvals in the inbox. Approval routing is S3's job: *which* persona must
sign *what* is a per-feature decision, and S1 must not pre-empt it by making the whole inbox
admin-only. The single-operator inbox that works today keeps working.

### 3. An org's first admin is its earliest member; existing orgs are backfilled the same way

On `POST /api/orgs`, the creating user is written as `admin` (they are already added as the first
member). The backfill migration sets the **earliest-joined member of each existing org** (`MIN(created_at)`)
to `admin` and everyone else to `member`. `create_org` has always added the creator as the first
member, so "earliest member" is "creator" in every real row. The production database is effectively
empty (the phase-b/12 `tenant_id` backfill was a no-op), so the blast radius is nil; the rule is
written down so it is not re-decided per environment.

Rejected: backfilling *all* existing members to `admin`. It preserves today's behaviour exactly but
makes every multi-member org start as all-admins, which the admin then has to walk back — the wrong
default.

### 4. An admin manages roles; the last admin cannot be removed

`PUT /api/orgs/{org_id}/members/{user_id}` with `{ "role": "admin" | "member" }`, admin-only, lets an
admin promote or demote another member. Demoting or removing the **final** admin of an org returns
`409` — an org with zero admins can never invite, connect a repo, or manage itself again.

### 5. "Builder" is a capability of the admin role — the first substitute approver

The admin role carries one forward-looking capability, named **builder**: an admin may act as the
**substitute decider** on an approval when the assigned decider is unavailable. It is a capability of
`admin`, **not** a third role value — Decision 1's binary enum stands.

- The admin is **not** the default decider for any approval. They step in only when the assigned
  person cannot.
- A substitute decision is **attributed to the admin and flagged as a substitution** — it must never
  render as though the assigned persona considered it. (Same accountability line as
  [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) §2 and
  [product-vision.md §6.3](../vision/product-vision.md).)

**None of this is enforced in S1.** S1 has no persona assignment yet (that is S3), so there is no
"assigned decider" to substitute *for*. S1 records the capability; **S3 / S6 build the substitution
flow and its attribution flag.**

### 6. The fallback tier order gains a step (amends ADR 0038)

[ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)'s coverage
order becomes:

| Tier | Who decides |
|---|---|
| 1 | **Assigned human** (ADR 0037) |
| **1b** | **Admin, as substitute** (this ADR) — tried before any paid or automated fallback |
| 2 | **Paid consultant** (ADR 0038) |
| 3 | **Admin-enabled auto** (ADR 0038) |

Rationale: the org's own admin is a named, accountable human who already has authority over the org;
routing an uncovered decision to a billed consultant or a delegated model *before* asking the admin
inverts "prefer the accountable human in the room". ADR 0038's accountability reasoning is unchanged —
the admin's substitute decision is a human decision, recorded and attributed.

## Rejected alternatives

- **A separate `admin_roles` / RBAC-permissions table.** Over-built for a binary role with one
  gated route class. Revisit if per-permission grants ever become real.
- **`builder` as a third role value** (`admin | builder | member`). The user's own framing —
  "an admin *is* a smart builder" — makes it a facet of `admin`, not a peer of it. A third value
  would need its own assignment surface for no S1 benefit.
- **Gating approval resolve/reject on admin in S1.** Pre-empts S3's per-feature routing and would
  regress the working single-operator inbox to admin-only in the interim.
- **Making the admin substitute the *last* resort (after auto).** Contradicts "prefer the
  accountable human"; auto exists precisely for when no suitable human, admin included, will act.

## Consequences

- **Unit S1 is now Mode B — buildable.** Its spec plan
  ([phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)) is rewritten from
  "deferred" to a scoped implementation plan; items 3–8 of its old Planned Scope
  (routing, SLA, escalation, notification channels, supervision console) stay deferred with their
  stated trigger.
- **One migration** (`0014_org_member_roles`): add the column + `CHECK`, backfill per Decision 3.
  Both backends, one Alembic revision.
- **New helpers:** `agent_monitoring.db.get_org_role(conn, org_id, user_id)` and
  `agent_monitoring/api.py::_require_org_admin`, mirroring `_require_org_membership`'s 404-vs-403
  shape.
- **Surface change:** `GET /api/me` and the `POST /api/session/switch-org` response gain the
  caller's `role` in the current org, so the SPA can hide admin-only controls. New route
  `PUT /api/orgs/{org_id}/members/{user_id}`. `map/05-surface-map.md` and `map/04-data-contracts.md`
  updated by the implementation.
- **ADR 0038 is amended, not superseded** — its consultant and auto tiers and their accountability
  reasoning stand; only the order changes, and a pointer line is added to its header.
- **S3 inherits a named obligation:** build the substitute-decider flow (Decision 5) and its
  substitution attribution flag. **S6 inherits** the tier-1b step (Decision 6) in the coverage
  fallback it implements.
- **Does not decide:** what platform operations are or who holds platform-admin
  ([ADR 0017](0017-platform-admin-boundary-reserved-not-built.md) still governs that), nor any
  per-permission RBAC finer than the binary role.

## Amendment (2026-09-08) — §3's org-creation mechanism is retired by ADR 0091

[ADR 0091](0091-org-founding-is-founder-link-only-new-signins-wait.md) retired `POST /api/orgs` and
with it this ADR's §3 backfill narrative ("on `POST /api/orgs`, the creating user is written as
admin"): orgs are founded only by consuming an owner-minted founder link, and the founding owner becomes
the admin at that moment. The binary `admin｜member` role, the config-mutation gate, the first-substitute
rule and the last-admin irremovability are unchanged.
