# 0074. A `section_ratification` gate opened for a persona slot is gated to that slot's holder

**Status:** Accepted
**Date:** 2026-09-01
**Extends:** [ADR 0063](0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
(the `org_personas` table, admin-substitute resolution, `_require_cloud_change_approver`) from the
`cloud_change` gate to `section_ratification`.
**Builds on:** [ADR 0047 §5](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(the `section_ratification` gate type, built self-service/unpermissioned for sections 01/03/12/10/11),
[ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) (the
admin is the first substitute approver).
**Scopes:** unit **D4**; spec [phase-d/14](../constitution/specs/phase-d/14-release-signoff/spec-plan.md).

## Context

Unit D1 built `section_ratification` as a **self-service claim** (`SectionRatificationOpenRequest`'s
own docstring: "`persona` is a self-service claim … recorded on the approval, not permission-checked").
`_approve_section_ratification` performs no identity check at all — any org member can resolve any
open `section_ratification` gate, for any section. That was a deliberate, correct choice for sections
01/03/12/10/11 at the time: those sections have no assignable accountable individual, only a labeled
persona, and ADR 0047 never claimed to solve access control, only the ratify/stale mechanism.

Unit D4 puts a real accountable individual behind the label for the first time: [ADR 0063](0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
built `org_personas`, an admin-assigned, org-scoped `(org_id, persona) → user_id` slot, specifically so
"the SRE/Ops persona is a real, admin-managed org slot" rather than a label anyone can act on. It is
already the enforced approver for every Track C `cloud_change` proposal. A "release sign-off …
accountable to SRE/Ops" ([product-vision.md §6.4](../vision/product-vision.md)) that anyone in the org
could click past would not be a sign-off from SRE/Ops in any sense `org_personas` was built to give —
it would just be a label next to an unenforced button, while the identical-shaped `cloud_change` gate
next to it in the same UI *is* enforced. No ADR requires closing this gap, but leaving it open makes
the accountability claim self-evidently thin.

## Decision

**Approving or rejecting a `section_ratification` gate opened against the `sre_ops` persona is
restricted to the org's assigned `org_personas['sre_ops']` holder, or any org admin acting as the
first substitute (ADR 0045) — the same rule `_require_cloud_change_approver` already enforces for
`cloud_change` gates. Every other `section_ratification` persona (01/03/12/10/11's existing
self-service pattern) is unchanged.**

- **`api_open_section_ratification` resolves `assigned_to` server-side when `persona == "sre_ops"`.**
  Today it records only the caller-supplied `persona` string and leaves `assigned_to` null — a gap
  that predates this ADR because nothing needed an assignee before D4. The resolution logic already
  exists as `_resolve_cloud_change_assignee`; it is generalized to
  `_resolve_org_persona_assignee(conn, org_id, persona)` (same body, renamed — the `cloud_change` call
  site is unchanged in behavior) and reused here (extend before create, guardrail A5/A7).
- **A new check, `_require_section_ratification_approver`, gates the resolve path**, added as one more
  branch in `approve_approval` / `reject_approval` next to `SECTION_RATIFICATION_GATE`. It is a no-op
  for every persona except `sre_ops`: sections 01/03/12/10/11's ratifications (and any future
  self-service persona) resolve exactly as D1 built them, unpermissioned. Only a gate whose `persona`
  is `sre_ops` — which today means only sections 07 and 11 opened through D4's flow — requires
  `identity.user_id == approval["assigned_to"]` or the caller to hold the org admin role, mirroring
  `_require_cloud_change_approver` line for line.
- **This is a persona-keyed rule, not a section-keyed one.** If a later unit assigns `sre_ops` (or any
  other `org_personas`-backed persona) as the ratifying persona for some other section, it inherits
  this gate automatically — no per-section allowlist to maintain.

## Rejected alternatives

- **Leave `section_ratification` fully self-service, as D1 built it, for 07/11 too.** Rejected: it
  would make D4's central claim — "an SRE/Ops sign-off" — mean nothing more than "someone in the org
  clicked a button," identical to every other unpermissioned baseline section, when the whole reason
  `org_personas` exists is that this specific gate needed to mean something. Recorded as the explicit
  alternative the user was offered and did not choose (Mode A record).
- **A brand-new, D4-specific approval type (e.g. `release_ratification`) instead of extending
  `section_ratification`'s resolve path.** Rejected: `section_ratification` already carries everything
  D4 needs (`baseline_section_id`, `target_version`, the D1 refuse-on-stale-target guard, D3's
  staleness propagation) — a new type would either duplicate all of that or need its own staleness
  wiring, violating extend-before-create for no benefit over a persona-keyed branch in the existing
  resolve path.
- **Gate every `section_ratification` persona through `org_personas`, retiring the self-service
  pattern entirely.** Rejected as out of scope and out of proportion: 01/03/12/10/11 have no
  `org_personas` slot defined for their accountable party (typically Tech Lead, per
  `spec-ontology.md` § Section ownership) and no ADR has asked for one. Narrowing this decision to the
  one persona that already has an org-scoped slot (`sre_ops`) is the smallest change that makes D4's
  accountability claim real.

## Consequences

- **No migration.** `org_personas` and `_resolve_cloud_change_assignee` already exist (ADR 0063); this
  reuses and renames, it does not add a table.
- **`_resolve_cloud_change_assignee` is renamed `_resolve_org_persona_assignee`** and takes `persona`
  as a parameter instead of hardcoding `"sre_ops"` — a signature change to one internal helper, its
  `cloud_change` call site passes `persona="sre_ops"` explicitly, behavior identical.
- **An org with no `sre_ops` slot assigned** gets the ADR 0045/0063 fallback: the earliest-joined org
  admin is the substitute approver, and the ratification records that fact — same shape as
  `cloud_change`, no new fallback rule invented.
- **The other four `section_ratification` personas are unaffected** — this is a narrowing, not a
  precedent that all ratification becomes access-controlled; a future persona gets this treatment only
  when it, too, is `org_personas`-backed.
