# 0063. The SRE/Ops approver is an org-scoped persona slot, not a per-dossier claim

**Status:** Accepted
**Date:** 2026-08-30
**Builds on:** [0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(admin-assigned persona slots, reusing a `{persona: user_id}` map),
[0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the binary `admin｜member` role; the admin as first substitute approver),
[0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
(the SRE/Ops persona is the approver on every R7/R8/R9 proposal gate),
[0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(an SRE/Ops approval gate is one of the two write controls).
**Unblocks:** units **R7** (`phase-b/22`), **R8** (`phase-b/23`), **R9** (`phase-b/24`) — the
`cloud_change` proposal gate now has a decided assignee-resolution model. **R10** (`phase-b/25`)
is unaffected (its digest opens no gate).

## Context

ADR 0061 names the **SRE/Ops persona** as the human approver on every Track C proposal gate
(R7 config changes, R8 pipeline re-runs, R9 new-pipeline authoring), and ADR 0057 makes that gate
one of the two controls that stand between a proposal and a cloud mutation. The R7/R8/R9 spec
plans (VD4 of `phase-b/22`, the equivalents in 23/24) were written as **"resolve `assigned_to`
via the org's SRE/Ops slot (S3 assignment; admin substitute per S1/S3)."**

That resolution model does not exist. What S3 ([ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md))
built is **per-dossier**:

- persona↔user assignment lives in `dossiers.claims_json`, a `{persona: user_id}` map on **one
  Feature Dossier row**;
- the five personas are `business_stakeholder｜product_manager｜domain_expert｜tech_lead｜qa_test_owner`
  — there is no `sre_ops`;
- `_require_assigned_or_substitute(conn, dossier, persona, identity)` needs a **dossier row** to
  gate against;
- `POST /api/dossiers/{id}/assignments` is the only assignment writer, and it is dossier-scoped.

A `cloud_change` proposal is **not** attached to a Feature Dossier. It is an operational sanction
to run a plan against the org's cloud/CI account — it has no feature, no spec, no dossier. So none
of S3's machinery can carry it, and "the org's SRE/Ops slot" had no schema, no route, and no
resolver. This is a seam ADR 0061 left open (it explicitly deferred "a fourth reliability-lead
persona beyond SRE/Ops" but never located SRE/Ops itself at the org level).

Raised as a K1 seam during the R7 implementation session (2026-08-30); the user chose to decide it
now rather than ship an interim (`assigned_to` = the org admin) or split it into its own session.

## Decision

### 1. A new org-scoped assignment table: `org_personas`

```
org_personas
  org_id      TEXT  NOT NULL   -- FK-free, matches org_members
  persona     TEXT  NOT NULL   -- 'sre_ops' is the only value v1 (CHECK-free; app-validated)
  user_id     TEXT  NOT NULL   -- a current member of org_id
  assigned_by TEXT             -- the admin who set it (attribution, like claims)
  assigned_at TEXT
  PRIMARY KEY (org_id, persona)
```

One row per (org, persona). This is deliberately **not** `claims_json` reused: `claims_json` is a
column on a dossier row, and there is no org-level row to hang a JSON map off without inventing
one. A narrow table with a composite PK is the smaller change and needs no backfill (v1 orgs have
no SRE/Ops assignment until an admin makes one).

`persona` is a column, not a table-per-persona, so a later "reliability lead" or "release manager"
slot (ADR 0061's deferred fourth persona) is a new allowed value, not a migration.

### 2. Admin assigns it, exactly like S3

- **New route** `POST /api/orgs/{org_id}/personas`, body `{ "persona": "sre_ops", "user_id": ... }`,
  **admin-only** (`_require_org_admin` — `403` for a member, `404` for an org the caller is not in).
  `user_id` must be a current member of `org_id` (`422` otherwise). `persona` must be in the
  allowed set (`422` otherwise). Upserts the `(org_id, persona)` row — reassignment is an admin act,
  not a `409` (same as S3's `POST .../assignments`).
- **New route** `GET /api/orgs/{org_id}/personas` — any member; returns the `{persona: {user_id,
  assigned_by, assigned_at}}` map for display (ADR 0037's "display is open to all").
- On (re)assignment, pending `cloud_change` approvals for that org are re-pointed to the new
  `user_id` (mirrors S3's `set_pending_approvals_assignee` backfill; a resolved approval keeps its
  historical assignee).

### 3. Gate creation resolves through `org_personas`; the admin is the substitute

When the execution runtime posts a proposal (`post_cloud_proposal`, VD5), the hosted side:

1. resolves `assigned_to = org_personas[org_id]['sre_ops'].user_id`;
2. if no SRE/Ops row exists, falls back to the org's **admin** (`org_members.role = 'admin'`,
   earliest by `created_at` — the ADR 0045 first-substitute-approver rule), and records on the
   approval that this is a substitute assignment;
3. opens **one** `approvals` row, `status = 'pending'`, carrying the proposal JSON.

Approving that row records that the plan is **sanctioned to run**. It applies nothing — there is no
on-approve hook, per ADR 0057 and the R7 Review Notes.

### 4. S6 auto-coverage does not reach a cloud gate

ADR 0053's tier-3 auto-coverage is defined for the three dossier gate types on `product_manager`
/ `business_stakeholder` / `qa_test_owner`. A `cloud_change` gate is none of those and `sre_ops`
is not a `COVERED_AUTO_PERSONAS` value. A cloud change always waits for a human (VD4 of `phase-b/22`
stands).

### 5. The `cloud_change` approval's shape

- It reuses the existing `approvals` table. `approvals.type = 'cloud_change'` (the column is
  `type`, not `kind` — VD6 of `phase-b/22` is corrected to say `type`); the proposal JSON (VD1
  structure) lives in the existing `approvals.patch_data` payload column. **No new approvals
  column.**
- It has no dossier. `approvals.persona = 'sre_ops'`, `approvals.assigned_to` per §3.
- It anchors to a run: `post_cloud_proposal` creates an `infra-propose` / `pipeline-*` run record
  the same way `infra-audit` does (`start_run_record`), and the approval hangs off that `run_id`,
  which carries the `tenant_id` for org scoping. `_require_assigned_or_substitute` is **not** used
  (it is dossier-bound); a new `_require_cloud_change_approver(conn, approval, identity)` checks
  `identity.user_id in (approval['assigned_to'], <org admin>)`.

## Consequences

- **Positive.** R7/R8/R9 share one decided assignee model. The SRE/Ops persona is a real,
  admin-managed org slot — consistent with ADR 0037/0050 for dossier personas, one table smaller.
  A future org-level persona is a new `persona` value.
- **Negative / deferred.** Persona *eligibility* (which members may hold `sre_ops`) is not
  modelled — any member may be assigned, same gap ADR 0050 left for dossier personas. There is no
  SPA screen for org-persona assignment in this unit (the route exists; the Dossier-style UI is a
  `frontend-ux` follow-up) — assignment is API/admin-CLI only for now, stated in the R7 log.
- **Migration.** `0023_org_personas` — additive `CREATE TABLE`, no change to `approvals` /
  `dossiers` / `org_members`, no backfill.
- **Scope note.** This decision was taken inside a Mode B session because it blocked the scheduled
  R7 build and the user chose to resolve it in place (escalation protocol step 3). It is recorded
  here rather than only in the spec because it is seam-shaped (K1/N9).
