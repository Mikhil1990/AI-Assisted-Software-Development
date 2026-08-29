# 0050. Persona slot assignment replaces self-service claiming with admin assignment; eligibility and third-party delegation are deferred

**Status:** Accepted
**Date:** 2026-08-29
**Builds on:** [0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
(assignment is an admin act, per feature, from the org's own people),
[0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the binary `admin｜member` role, and the admin as tier-1b substitute decider — recorded in S1,
built here).
**Supersedes:** the self-service persona-claim mechanism
[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) shipped
(`POST /api/dossiers/{id}/claim`, `_require_persona_claim`) — ADR 0037 already superseded the
*decision*; this ADR retires the *code*.
**Unblocks:** unit **S3** — the spec plan for
[phase-b/15](../constitution/specs/phase-b/15-persona-slot-assignment/spec-plan.md) can be written
against a decided assignment model. **S6** (persona coverage fallback) inherits the tier-1b step
this ADR builds.

## Context

[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) closed R3 and made
persona↔human assignment an **admin act, per feature**, from the organisation's own members —
superseding ADR 0022's self-service claiming, which was a workaround for the absence of a role
system. [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
then built the `admin｜member` role (unit S1) and recorded — without enforcing — that an admin is the
**first substitute decider** (tier 1b) when an assigned person cannot act, flagged as a substitution
and attributed to the admin. VD8 of phase-b/10 names S3 as the unit that builds that flow.

What exists today (all from ADR 0022 / phase-b/14):

- `dossiers.claims_json` — a `{persona: user_id}` map, written by `POST /api/dossiers/{id}/claim`
  (any org member, self-service; `409` if already claimed by someone else).
- `agent_monitoring/api.py::_require_persona_claim(dossier, persona, actor_user_id)` — gates
  `_approve_dossier_gate`, `_reject_dossier_gate`, and `api_ratify_dossier_section`: a user may act
  on a persona's gate only if `claims_json[persona] == actor_user_id`.
- phase-b/14 denormalises the claim onto `approvals.assigned_to` (resolved at gate creation from
  `claims_json`, backfilled on `POST .../claim`); `GET /api/approvals?assigned_to=me` filters on it.
- SPA: a "Claim a persona slot" button row on `Dossier.tsx` (`claimDossierPersona` / `handleClaim`).

ADR 0037 also calls for two capabilities beyond bare assignment: (a) **persona eligibility on user
profiles** ("which persona slots they can be assigned to"), and (b) the admin **granting decision
rights to a specific other person** for one decision when the assigned person is unavailable. Neither
has a done-condition in the S3 unit-catalog entry.

## Decision

### 1. Admin assignment reuses `claims_json`; only the writer changes

`dossiers.claims_json` stays as the `{persona: user_id}` map, and phase-b/14's `assigned_to`
denormalisation onto `approvals` is unchanged. The self-service writer is replaced by an admin-only
one:

- **New route** `POST /api/dossiers/{dossier_id}/assignments`, body `{ "persona": ..., "user_id": ... }`,
  **admin-only** (`_require_org_admin`, `403` for a non-admin member, `404` for an org they are not
  in). It sets `claims_json[persona] = user_id` for any org member (not only the caller), overwriting
  an existing assignment (reassignment is an admin act, not a `409`), and runs phase-b/14's
  `set_pending_approvals_assignee` backfill exactly as the claim route did.
- `user_id` must be a current member of the dossier's org (`404`/`422` otherwise). Any of the five
  dossier personas may be assigned (`business_stakeholder`, `product_manager`, `domain_expert`,
  `tech_lead`, `qa_test_owner`).
- **`POST /api/dossiers/{id}/claim`, `DossierClaimRequest`, `claimDossierPersona`, and the SPA claim
  buttons are deleted.** ADR 0037 is unambiguous that self-service claiming is superseded, and the
  production database is effectively empty (the phase-b/12 `tenant_id` backfill was a no-op).

A dedicated `dossier_persona_assignments` table was rejected: it forces a migration plus rewiring
every reader of `claims_json` (`_require_persona_claim`, `_maybe_open_closing_gate`, `_dossier_claims`,
`api_get_dossier`) for a map that already works and is already denormalised where queries need it.

### 2. The admin is the tier-1b substitute decider — allowed, flagged by inference, unenforced

`_require_persona_claim` is replaced by `_require_assigned_or_substitute(conn, dossier, persona,
identity)`: the action is permitted if **either** `claims_json[persona] == identity.user_id`
**or** `get_org_role(conn, org_id, identity.user_id) == "admin"`. An admin may therefore resolve or
reject any pending dossier gate, and ratify sections 11/12, without holding the slot.

- **A substitute decision is not enforced against a precondition.** No "slot must be unassigned" and
  no "gate must be N days stale" check — an admin self-certifies that the assigned person cannot act.
  This matches [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  ("staleness is surfaced, not enforced") and S1's non-enforcement posture. A staleness or
  uncovered-slot trigger, if wanted, is S5/S6 work.
- **The substitution is flagged by inference, not a new column.** When an approval's `resolved_by`
  is an org admin **and** `resolved_by != assigned_to` (including `assigned_to IS NULL`), the
  resolution is a substitution and must render as *"resolved by ‹admin› (substitute)"* — never as
  though the assigned persona considered it (the accountability line of ADR 0045 §5, ADR 0038 §2,
  [product-vision.md §6.3](../vision/product-vision.md)). `resolved_by` already records the acting
  human; a `decided_by` / `resolved_via` column would record a fact the existing two columns already
  imply, and phase-b/14 set the precedent of not adding one.

### 3. Persona eligibility on user profiles is deferred

ADR 0037's "user profiles expand to carry which persona slots they can be assigned to" is **not
built by S3**. The admin assigns any current org member from the full roster
(`GET /api/orgs/{id}/members`). An eligibility list plus the screen to manage it is a self-contained
piece of work with no done-condition in the S3 unit-catalog entry, and assignment is fully usable
without it. Recorded as an explicit deferral, not an oversight; it becomes its own unit if scheduled.

### 4. Third-party delegation is deferred

ADR 0037's "the admin may grant decision rights to someone else — for a specific decision, when the
assigned person is unavailable" is **not built by S3**. S3 builds only the ADR 0045 tier-1b flow
(the admin *themselves* acts as substitute, Decision 2). Naming a *different* member as the decider
for one specific gate needs a `delegated_to` concept the `approvals` schema does not have (there is
no `delegated` state — [approval-model.md](../product/approval-model.md)), and the tier-1b admin
substitute already covers the "assigned person is absent" case with an accountable human. Recorded as
a deferral; revisit in S6 or a dedicated unit.

### 5. S3 ships a minimal SPA change

Unlike phase-b/14 (S2, API/store-only), S3's done-condition — *"an admin assigns a member to a
persona slot"* — is a UI act, and `Dossier.tsx` already carries the claim control being removed. S3
replaces the claim-button row with an **admin-only assignee `<select>` per persona**, populated from
`GET /api/orgs/{id}/members`; a non-admin sees assignments read-only. The admin may act on any gate
(Decision 2), and a substituted resolution renders with the "(substitute)" marker (Decision 2). No
new screen, no admin console (that overlap with S1's deferred console still stands).

## Rejected alternatives

- **A `dossier_persona_assignments` table.** Decision 1 — over-built for a map that works and is
  already denormalised onto `approvals`.
- **Keep `POST /claim` as a deprecated alias.** Rejected — ADR 0037 supersedes the mechanism, not
  just deprecates it, and an empty prod DB means nothing depends on it.
- **An explicit `approvals.resolved_via` / `is_substitution` column.** Rejected for S3 — `resolved_by
  != assigned_to` with an admin resolver already carries the fact; add the column only if a later
  unit needs to *query* substitutions directly.
- **Enforce a precondition on substitution** (slot unassigned, or gate stale N days). Rejected —
  contradicts ADR 0039's "surfaced, not enforced", and the staleness clock it needs is not built.
- **Build eligibility and third-party delegation now.** Rejected as scope the S3 done-condition does
  not require; both are recorded deferrals, not silent drops.

## Consequences

- **Unit S3 is now Mode B — buildable.** Spec
  [phase-b/15](../constitution/specs/phase-b/15-persona-slot-assignment/spec-plan.md), two task
  files: (01) admin-assignment route + `_require_assigned_or_substitute` + deletion of the claim
  path, backend; (02) the `Dossier.tsx` assignee `<select>` + substitute marker, SPA.
- **No migration.** `claims_json`, `approvals.assigned_to`, and the `org_members.role` column
  (migration `0014`) are all already present. This is the first Track-S unit with no schema change.
- **New helpers:** `agent_monitoring/api.py::_require_assigned_or_substitute` replaces
  `_require_persona_claim` at its three call sites. No new store function —
  `db.update_dossier_claims`, `db.set_pending_approvals_assignee`, and `db.get_org_role` all exist.
- **Surface change:** `POST /api/dossiers/{id}/assignments` added; `POST /api/dossiers/{id}/claim`
  removed. `map/05-surface-map.md` updated by the implementation.
  [approval-model.md](../product/approval-model.md) and [personas.md](../product/personas.md) updated
  to say assignment is admin-set, not self-claimed, and that an admin may substitute.
- **S6 inherits** the tier-1b step now that the substitute flow exists — it slots the admin
  substitute ahead of consultant/auto in the coverage fallback it implements
  ([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
  §6, VD9).
- **Does not decide:** persona eligibility (Decision 3), third-party delegation (Decision 4), any
  staleness/uncovered-slot trigger, or an admin console — all recorded deferrals.
