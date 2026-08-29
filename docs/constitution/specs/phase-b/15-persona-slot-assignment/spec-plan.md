# Spec Plan — Persona Slot Assignment per Feature

**Unit:** [S3](../../../../roadmap/unit-catalog.md#s3--persona-slot-assignment-per-feature) · **Track S — Stakeholder graph** · **Stream:** `stakeholder-sync`
**Status:** decisions closed 2026-08-29 ([ADR 0050](../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)); ready to schedule — Mode B, `tasks/01` first.
**Implements:** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
(persona↔human assignment is an admin act, per feature, from the org's members) and the tier-1b
substitute-decider obligation [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§5 placed on S3 (phase-b/10 VD8). Scoped by [ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
(dossier-scoped) and [ADR 0050](../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(reuse `claims_json`; eligibility + third-party delegation deferred).
**Inherits:** [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s
dossier flow (`dossiers.claims_json`, `_require_persona_claim`, the `Dossier.tsx` claim control — all
**replaced** here), [phase-b/10](../10-governance-and-rbac/spec-plan.md) (`org_members.role`,
`_require_org_admin`, `db.get_org_role`), [phase-b/14](../14-per-person-approval-queue/spec-plan.md)
(`approvals.assigned_to`, `set_pending_approvals_assignee`, `GET /api/approvals?assigned_to=me`).

---

## Start here

**What this spec does.** Replaces self-service persona claiming on a Feature Dossier with **admin
assignment** from the org's member roster, and builds the **admin-as-substitute-decider** flow
(tier 1b) that phase-b/10 recorded but did not enforce.

**Why it exists.** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
superseded ADR 0022's self-service claim mechanism the moment a role system existed: "whoever is
fastest claims the slot, which is not the same as whoever is accountable." S1 (phase-b/10) shipped
the `admin｜member` role, so the prerequisite is met and the mechanism can be rewritten.

**The decisions are all closed** (§ Verified Decisions and [ADR 0050](../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)).
Do not re-open them. In particular:

- storage is **`dossiers.claims_json`, unchanged** — only the writer route changes (VD1); no
  migration, no new table;
- `POST /api/dossiers/{id}/claim` and its SPA buttons are **deleted**, not deprecated (VD2);
- an admin may act as **substitute decider on any dossier gate** — allowed, flagged by inference
  (`resolved_by` is an admin and `!= assigned_to`), **unenforced** (VD4, VD5);
- **persona eligibility on profiles** (VD6) and **third-party delegation** (VD7) are deferred with a
  record — not this unit;
- this unit **does** change the SPA (VD3) — unlike S2 — because "an admin assigns a member to a slot"
  is a UI act and the claim control being removed already lives on `Dossier.tsx`.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — admin-assignment route, substitute auth, delete the claim path](tasks/01-admin-assignment-and-substitute-auth.md) | `POST /api/dossiers/{id}/assignments` (admin-only) sets `claims_json[persona]` for any org member and backfills `approvals.assigned_to`; `_require_persona_claim` → `_require_assigned_or_substitute` (assigned user **or** org admin) at its three call sites; `POST /api/dossiers/{id}/claim` + `DossierClaimRequest` removed. `uv run pytest` green at/above baseline. | `stakeholder-sync` |
| [02 — `Dossier.tsx` assignee select + substitute marker](tasks/02-dossier-assignment-ui.md) | The claim-button row is replaced by an admin-only `<select>` per persona populated from `GET /api/orgs/{id}/members`; a non-admin sees assignments read-only; an admin can act on any gate; a resolution where the resolver is an admin ≠ the assignee renders "(substitute)". Frontend typecheck/build passes. | `stakeholder-sync` |

**Two tasks.** 01 is a backend auth rewrite verifiable with `pytest` + TestClient status codes
before any UI exists; 02 is the SPA change and depends on 01's route. Splitting further would
separate the new route from the only helper that reads it.

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. The runbook records **144 passed** (2026-08-29); confirm your number and say so if it differs
(phase-d/09 `tasks/03` is in flight in a parallel session and may shift it).

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **`_require_assigned_or_substitute` must keep `_require_persona_claim`'s exact three call sites**
   — `_approve_dossier_gate` (api.py ~L579), `reject_approval`'s dossier branch (~L655), and
   `api_ratify_dossier_section` (~L2242). Missing one leaves a gate an admin can't substitute on, or
   a self-claim check that no longer has a claim to check.
2. **`assigned_to IS NULL` is a substitution when an admin resolves it, not "normal".** An admin
   resolving an *unassigned* gate is the common tier-1b case (nobody was assigned, the admin steps
   in). The inference is `resolver is admin AND resolved_by != assigned_to` — and `NULL != <admin
   id>` is true. Do not special-case `NULL` to mean "not a substitution".
3. **An admin who *is* the assignee is not substituting.** If `claims_json[persona] == admin_user_id`,
   `resolved_by == assigned_to`, so the inference correctly reports a normal decision. Don't flag
   every admin resolution.
4. **Reassignment overwrites, it does not `409`.** ADR 0022's claim route `409`'d a slot already held
   by someone else. The assignment route is admin-only and reassignment is a legitimate admin act —
   `POST .../assignments` with a new `user_id` for an already-assigned persona returns `200` and
   replaces it. Also run `set_pending_approvals_assignee` again so pending rows follow the new
   assignee (Review Note 5).
5. **Reassignment must re-backfill pending approvals, and must not touch resolved ones.** Same rule
   phase-b/14 Review Notes 3–4 set for claiming: `set_pending_approvals_assignee` already filters
   `WHERE status = 'pending'`, so reuse it verbatim — but call it on every assignment write, not just
   the first.
6. **`user_id` is validated against the dossier's org membership.** `POST .../assignments` with a
   `user_id` who is not a member of the dossier's org is `422` (or `404` — match the route's existing
   error style). Do not write an arbitrary string into `claims_json` the way the self-claim route
   trusted `identity.user_id`.
7. **`_maybe_open_closing_gate` still reads `claims_json["business_stakeholder"]` for the closing
   gate's `assigned_to`** (api.py ~L568). That path is unchanged and correct — `claims_json` is still
   the store. Don't rewire it.
8. **The SPA `useIdentity()` hook already exposes `role`** (`Me.role: "admin" | "member"`, types.ts
   ~L130, shipped by phase-b/10 task 03). Gate the `<select>` on `identity.role === "admin"`; do not
   add a new `/me` field.
9. **`GET /api/orgs/{org_id}/members` is member-open** (phase-b/10 VD3 — only *mutations* are
   admin-gated). A non-admin viewing the dossier can still fetch the roster; the read-only rendering
   is a frontend choice, not an API restriction, and that is fine.
10. **`claimDossierPersona` in `api.ts` and every import of it must go** when the route is deleted —
    `Dossier.tsx` imports it today. A dangling import fails the frontend build, which is the check.

---

## Problem

Persona↔human assignment on a Feature Dossier is **self-service**: `POST /api/dossiers/{id}/claim`
lets any org member claim any open slot, first-come. [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
replaced that decision with admin assignment — "the admin knows who does what in their organisation" —
but the code still runs the claim mechanism because, until S1, there was no admin role to assign
through. There now is.

Separately, [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§5 recorded that an admin is the **first substitute decider** (tier 1b) when an assigned person
cannot act — attributed to the admin, flagged as a substitution — and named S3 as the unit that
builds the flow. phase-b/10 VD8: "S1 records it; S3 / S6 build the substitution flow and its
attribution flag."

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `dossiers.claims_json` `{persona: user_id}` map | `agent_monitoring/db.py::update_dossier_claims`, `db_sqlite.py`/`db_postgres.py` | The assignment store — unchanged; the new route writes it instead of the claim route |
| `_require_org_admin(conn, identity, org_id)` | `agent_monitoring/api.py` ~L771 | Gating the new `POST .../assignments` route (`403` non-admin / `404` non-member) |
| `db.get_org_role(conn, org_id, user_id)` | `db_sqlite.py`/`db_postgres.py` (phase-b/10) | The substitute check inside `_require_assigned_or_substitute` |
| `set_pending_approvals_assignee(conn, org_id, run_id, persona, user_id)` | `db_sqlite.py`/`db_postgres.py` (phase-b/14) | Backfilling `approvals.assigned_to` on every assignment write |
| `_require_persona_claim` call sites | `_approve_dossier_gate`, `reject_approval` dossier branch, `api_ratify_dossier_section` | Replaced in place by `_require_assigned_or_substitute` |
| `_dossier_claims` / `_maybe_open_closing_gate` / `api_get_dossier` `claims` field | `agent_core/cli.py`, `agent_monitoring/api.py` | Readers of `claims_json` — all unchanged |
| `GET /api/orgs/{org_id}/members` → `OrgMember[]` (`user_id`, `email`, `display_name`, `role`) | `agent_monitoring/api.py::api_list_members` | Populating the assignee `<select>` |
| `useIdentity()` → `Me.role` | `agent_monitoring/frontend/src/identity.tsx`, `types.ts` | Gating the `<select>` vs read-only text |
| `Dossier.tsx` claim row + `SectionRow` | `agent_monitoring/frontend/src/pages/Dossier.tsx` | The claim UI being replaced; `myClaims` / `iHaveClaimed` logic becomes `assignedToMe` / admin |

---

## API Contract

**`POST /api/dossiers/{dossier_id}/assignments`** — new, admin-only, CSRF-protected (mirrors the
deleted claim route's `Depends(require_csrf_header)`).

| Field | Type | Notes |
|---|---|---|
| `persona` | string | One of the five dossier personas: `business_stakeholder`, `product_manager`, `domain_expert`, `tech_lead`, `qa_test_owner`. `422` otherwise. |
| `user_id` | string | Must be a current member of the dossier's org. `422`/`404` otherwise. |

Responses: `200 {"dossier_id", "persona", "assigned_to": user_id}` · `403` non-admin member ·
`404` dossier absent / org not the caller's · `422` bad persona or non-member `user_id`.
Reassigning an already-assigned persona is `200` (overwrite), not `409`.

**`POST /api/dossiers/{dossier_id}/claim`** — **deleted** (route, `DossierClaimRequest`,
`claimDossierPersona` in `api.ts`, `handleClaim` + claim buttons in `Dossier.tsx`).

**`GET /api/dossiers/{dossier_id}`** — response unchanged in shape; `claims` now reflects admin
assignments rather than self-claims (same `{persona: user_id}` structure).

No change to `GET /api/approvals`, `POST /api/approvals/{id}/approve|reject`,
`POST /api/dossiers/{id}/sections/{s}/ratify` **contracts** — but the last three now also succeed for
an org admin who does not hold the slot (substitute), and a `403` for a non-admin non-assignee is
unchanged.

---

## Data Changes

**None.** `claims_json`, `approvals.assigned_to` (migration `0015`), and `org_members.role`
(migration `0014`) all exist. First Track-S unit with no migration.

---

## Implementation Plan

| # | Step | Task |
|---|---|---|
| 1 | `agent_monitoring/api.py`: add `_require_assigned_or_substitute(conn, dossier, persona, identity)` — permits if `claims_json[persona] == identity.user_id` **or** `db.get_org_role(conn, identity.org_id, identity.user_id) == "admin"`; raises `DossierGateForbidden` otherwise | 01 |
| 2 | Swap `_require_persona_claim` → `_require_assigned_or_substitute` at all three call sites; delete `_require_persona_claim`. The `api_ratify_dossier_section` site already maps the exception to `403` — keep that; add the same mapping to the approve/reject sites if not already present | 01 |
| 3 | Add `POST /api/dossiers/{dossier_id}/assignments` (`require_csrf_header`, `_require_org_admin`): validate `persona` ∈ the five, validate `user_id` ∈ `db.list_org_members`, `claims[persona] = user_id`, `db.update_dossier_claims`, then `db.set_pending_approvals_assignee(conn, org_id, dossier["primary_run_id"], persona, user_id)` when `primary_run_id` is set | 01 |
| 4 | Delete `POST /api/dossiers/{dossier_id}/claim`, `api_claim_dossier_persona`, `DossierClaimRequest`. Add an `AssignPersonaRequest` model | 01 |
| 5 | Tests (K7 — confirm with the user): admin assigns → `claims_json` + pending `assigned_to` set; non-admin `POST .../assignments` → `403`; non-member `user_id` → `422`; reassignment overwrites + re-backfills, resolved rows untouched; an admin approves an unassigned `feature_scope` gate → `200`; a non-admin non-assignee → `403`; the assigned non-admin → `200` | 01 |
| 6 | `agent_monitoring/frontend/src/api.ts`: replace `claimDossierPersona` with `assignDossierPersona(dossierId, persona, userId)`; `types.ts` if a shape is needed | 02 |
| 7 | `Dossier.tsx`: remove the "Claim a persona slot" button row and `handleClaim`; in `SectionRow`, render the persona line as an admin-only `<select>` (options from a `useOrgMembers` fetch of `GET /api/orgs/{orgId}/members`, value = `dossier.claims[persona] ?? ""`) or, for a non-admin, read-only text (`display_name`/`email` of the assignee, or "unassigned") | 02 |
| 8 | `Dossier.tsx`: `iHaveClaimed` → `canAct = assignedToMe || identity.role === "admin"`; gate the Approve/Reject/Ratify controls on `canAct` | 02 |
| 9 | `Dossier.tsx`: where a gate/section is resolved, if `approval.resolved_by` matches an admin member's `user_id` and `!== approval.assigned_to`, append " (substitute)" to the "resolved by" line | 02 |
| 10 | `map/05-surface-map.md` (new route, deleted route, admin-gating on assignments, substitute path on approve/reject/ratify); `map/04-data-contracts.md` if the `claims`-source note needs updating (no schema change) | each task |
| 11 | Docs: [approval-model.md](../../../../product/approval-model.md) (assignment is admin-set; admin may substitute), [personas.md](../../../../product/personas.md) (drop "self-service"), [hitl-decision-model.md](../../../../product/hitl-decision-model.md) if it references claiming | 02 |
| 12 | Close-out: `docs/status/phase-b-implementation-log.md` per task; `docs/status/stakeholder-sync.md` dated entry; flip this Status line when task 02 is done; `specs/README.md` row; `unit-catalog.md` S3 entry; `runbook.md` §1/§2; `CLAUDE.md` §8 if the state-of-the-world line needs it | each / final |

---

## Decisions Required Before Implementation

**All decisions are answered** (2026-08-29 decision session —
[ADR 0050](../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md),
[direction-wedge.md](../../../../status/direction-wedge.md)). Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Storage — reuse `claims_json`, or a new `dossier_persona_assignments` table?~~ | **RESOLVED** — reuse `claims_json`; only the writer route changes (VD1; ADR 0050 §1) |
| 2 | ~~Keep `POST /claim` as a deprecated alias, or delete it?~~ | **RESOLVED** — delete route + model + SPA buttons (VD2; ADR 0050 §1) |
| 3 | ~~Does S3 ship SPA UI, or stay API/store-only like S2?~~ | **RESOLVED** — ships a minimal `Dossier.tsx` change (VD3; ADR 0050 §5) |
| 4 | ~~Scope of the substitute/delegation flow?~~ | **RESOLVED** — ADR 0045 tier-1b admin substitute only; ADR 0037 third-party delegation deferred (VD4, VD7; ADR 0050 §2, §4) |
| 5 | ~~Substitution flag — schema column or inference?~~ | **RESOLVED** — inferred from `resolved_by` (admin) `!= assigned_to`; no column (VD5; ADR 0050 §2) |
| 6 | ~~Is "the assigned person cannot act" enforced before an admin substitutes?~~ | **RESOLVED** — unenforced; admin self-certifies (VD4; ADR 0050 §2) |
| 7 | ~~Persona eligibility on user profiles (ADR 0037) — build now?~~ | **RESOLVED** — deferred; admin assigns any org member (VD6; ADR 0050 §3) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **Assignment reuses `dossiers.claims_json`** as the `{persona: user_id}` map, and phase-b/14's `approvals.assigned_to` denormalisation is unchanged. Only the writer changes: `POST /api/dossiers/{id}/assignments` (admin-only) replaces `POST /api/dossiers/{id}/claim` (self-service). No migration, no new table. A dedicated table was rejected as over-built for a map that already works and is already denormalised where queries need it. | User | 2026-08-29 |
| VD2 | **`POST /api/dossiers/{id}/claim`, `DossierClaimRequest`, `claimDossierPersona`, and the SPA claim buttons are deleted**, not deprecated. [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) supersedes the mechanism; the production DB is effectively empty (phase-b/12 backfill was a no-op), so nothing depends on it. | User | 2026-08-29 |
| VD3 | **S3 ships a minimal SPA change** to `Dossier.tsx` — unlike S2 (API-only). The done-condition ("an admin assigns a member to a persona slot") is a UI act, and the claim control being removed already lives there. The claim-button row becomes an admin-only assignee `<select>` from `GET /api/orgs/{id}/members`; a non-admin sees assignments read-only. No new screen, no admin console. | User | 2026-08-29 |
| VD4 | **An org admin may act as substitute decider on any pending dossier gate** (approve / reject / ratify sections 11–12), without holding the slot — `_require_assigned_or_substitute` permits the assigned user **or** any `role == 'admin'` member. This is **unenforced**: no "slot unassigned" or "gate stale N days" precondition — the admin self-certifies that the assigned person cannot act, consistent with [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) ("surfaced, not enforced") and S1's posture. This builds the tier-1b step [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5–6 / phase-b/10 VD8 assigned to S3. | User | 2026-08-29 |
| VD5 | **A substitute decision is flagged by inference, not a new column.** When an approval's `resolved_by` is an org admin **and** `resolved_by != assigned_to` (including `assigned_to IS NULL`), the resolution is a substitution and renders "resolved by ‹admin› (substitute)" — never as the assigned persona deciding (ADR 0045 §5 / ADR 0038 §2 accountability line). `resolved_by` already records the acting human; phase-b/14 set the precedent of not adding a `decided_by`. An explicit `resolved_via` column is added only if a later unit needs to *query* substitutions. | User | 2026-08-29 |
| VD6 | **Persona eligibility on user profiles is deferred.** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)'s "user profiles expand to carry which persona slots they can be assigned to" is not built by S3 — the admin assigns any current org member from the full roster. An eligibility list plus its management screen is a self-contained piece of work with no done-condition in the S3 unit-catalog entry; it becomes its own unit if scheduled. Recorded as a deferral, not an oversight. | User | 2026-08-29 |
| VD7 | **Third-party delegation is deferred.** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)'s "the admin may grant decision rights to someone else for a specific decision" is not built by S3 — the ADR 0045 tier-1b admin substitute already covers "the assigned person is absent" with an accountable human, and naming a *different* member as decider for one gate needs a `delegated_to` concept the `approvals` schema lacks. Revisit in S6 or a dedicated unit. | User | 2026-08-29 |
| VD8 | **The spec is a new `phase-b/15` directory** — the S1 spec (phase-b/10) is not reopened. Its Planned-Scope items 3–8 stay deferred; S3 is one of the units they were split into (phase-b/10 VD10). | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | No migration, no new table, no new store function. One new route, one new auth helper replacing an old one, one deleted route, one SPA control swapped. Reuses `claims_json`, `_require_org_admin`, `get_org_role`, `set_pending_approvals_assignee` verbatim. |
| **Storage seam** | No direct SQL in `api.py` — all reads/writes go through `db.update_dossier_claims` / `db.get_org_role` / `db.set_pending_approvals_assignee` / `db.list_org_members`, already paired across `db_sqlite.py` / `db_postgres.py`. |
| **[ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)** | Directly retires the self-service claim code the ADR's decision already superseded; assignment becomes an admin act from the org's own people. |
| **[ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)** | Builds the tier-1b substitute-decider flow S1 recorded and deferred to S3 (VD8), with the ADR's accountability line — attributed to the admin, flagged as a substitution, never rendered as the persona deciding. |
| **[ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)** | The substitute path is surfaced (flagged), not enforced (no precondition) — the same posture. |
| **HITL model** | A named accountable human decides every gate — the assignee, or an admin substitute recorded as such. No automated ratification, no timeout-consent. |
| **Verification** | Done-conditions are TestClient status codes (`403`/`200`/`422`), `claims_json` / `assigned_to` assertions, and `pytest` + frontend build — external signal only. |

---

## Success Criteria

- [ ] `uv run pytest` baseline recorded before the first edit, reported again after (task 01)
- [ ] `POST /api/dossiers/{id}/assignments` by an admin sets `claims_json[persona]` and backfills `assigned_to` on the persona's pending approvals; response is `200`
- [ ] The same call by a non-admin member → `403`; for an org the caller is not in → `404`; with a `user_id` who is not an org member → `422`; with an unknown `persona` → `422`
- [ ] Reassigning an already-assigned persona → `200` (overwrite), pending approvals follow the new assignee, resolved approvals' `assigned_to` unchanged
- [ ] `POST /api/dossiers/{id}/claim` returns `404` (route removed); the frontend build has no reference to `claimDossierPersona`
- [ ] An org admin who does not hold the `business_stakeholder` slot can approve an unassigned `feature_scope` gate → `200`; a non-admin non-assignee → `403`; the assigned non-admin → `200`
- [ ] `GET /api/dossiers/{id}` `claims` reflects admin assignments; `_maybe_open_closing_gate` still resolves the closing gate's `assigned_to` from `claims_json["business_stakeholder"]`
- [ ] `Dossier.tsx`: an admin sees a `<select>` of org members per persona; a non-admin sees the assignee (or "unassigned") as read-only text; the Approve/Reject/Ratify controls are enabled for the assignee and for any admin
- [ ] A gate resolved by an admin who is not its assignee renders "resolved by ‹admin› (substitute)"; one resolved by its assignee renders without the marker
- [ ] `map/05-surface-map.md` and `map/04-data-contracts.md` reflect the route change; `approval-model.md` and `personas.md` no longer describe claiming as self-service
- [ ] `uv run pytest` at or above baseline; frontend typecheck/build passes
