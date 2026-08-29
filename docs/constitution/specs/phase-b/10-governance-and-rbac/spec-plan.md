# Spec Plan: Governance, RBAC & Escalation Routing

**Unit:** [S1 — Roles & admin](../../../../roadmap/unit-catalog.md#s1--roles--admin) · **Track S — Stakeholder graph** · **Stream:** `stakeholder-sync`
**Phase:** B — Agent Monitoring + Human Platform
**Status:** **built 2026-08-29** (all three tasks; `137 passed`). Scope is unit **S1 only** —
the org **admin role** and its enforcement. Items 3–8 of Planned Scope (routing, SLA, escalation,
extra notification channels, supervision console) **stay deferred** with their stated trigger.
**Implements:** [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the role model, route boundary, backfill, and the substitute-approver capability) and the
consequence [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
named ("an admin role is a prerequisite, not a future nicety").
**Depends on:** [phase-d/01 — Accounts, Orgs & Repo Connections](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
(built — `org_members`, `_require_org_membership`, `GET /api/me`),
[phase-b/12](../12-retire-anonymous-local-path/spec-plan.md) (built — auth is enforced, there is a
real `Identity` on every request).
**First link of chain S1 → S3 → S6.** S3 (per-feature persona-slot assignment) and S6 (consultant /
auto coverage fallback) both need this admin role to exist first.

---

## Start here

**What this spec does.** Adds a binary `admin | member` role to org membership, enforces it on the
routes that mutate an org's configuration, and surfaces the caller's role so the SPA can hide the
controls a non-admin cannot use. After it: a non-admin org member gets `403` on an admin-only route;
an admin gets `200`; `uv run pytest` passes.

**Why it exists.** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
made admin-assignment the entry point to the entire stakeholder graph — the admin picks people for
persona slots when a feature is defined. There is no admin role to do that with. This spec builds the
smallest thing that unblocks S3: the role and its enforcement, nothing downstream.

**The decisions are all closed** (§ Verified Decisions, and
[ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
Do not re-open them. In particular:

- the role is **binary** `admin | member` on `org_members` — not a separate table, not a `viewer`
  tier, not an `owner` tier (VD1);
- admin gates **org-configuration mutations only** — reads and approval resolve/reject stay open to
  any member (VD3); do **not** make the inbox admin-only, that is S3's call;
- the "builder" / substitute-approver capability is **recorded only** in S1 — no enforcement, because
  there is no persona assignment yet (VD8);
- the Platform-Admin boundary ([ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md))
  is **not touched** — no `platform_roles` writes, no `/platform/*` routes (VD7).

| Task | Session ends with | Stream |
|---|---|---|
| [01 — role column, migration, backfill, helpers](tasks/01-role-column-and-helpers.md) | `org_members.role` exists (`admin`\|`member`, `NOT NULL DEFAULT 'member'`, `CHECK`); migration `0014` backfills the earliest member of each org to `admin`; `db.get_org_role` and `api._require_org_admin` exist and are unit-tested; no route uses them yet. `uv run pytest` green at/above baseline. | `stakeholder-sync` |
| [02 — enforce admin on config-mutation routes](tasks/02-enforce-admin-on-config-routes.md) | `POST /api/orgs/{id}/invites`, the repo-connection routes, `PUT /api/orgs/{id}`, and the new `PUT /api/orgs/{id}/members/{user_id}` all `403` a non-admin and `200`/`204` an admin. Last-admin demotion → `409`. Reads and approval actions unchanged. | `stakeholder-sync` |
| [03 — `/me` role field + minimal SPA gating](tasks/03-me-role-and-spa-gating.md) | `GET /api/me` and the switch-org response carry `role`; the SPA hides invite / repo-admin / rename controls for a non-admin. `claude plugin validate` N/A; frontend typecheck/build passes. | `stakeholder-sync` |

**All three tasks are built (2026-08-29)** — see `docs/status/phase-b-implementation-log.md`. Task 01
= commit `ad63987`; tasks 02–03 landed together. Nothing below is open work.

**Do task 01 first and verify it in isolation** — the column, migration and helpers are testable with
`pytest` and `alembic upgrade head` before any route changes. 02 depends on 01; 03 depends on 02.

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. phase-b/13 closed at **126 passed** (2026-08-29); confirm your number and say so if it differs.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **The migration must backfill, or every existing org has zero admins and the done-condition test
   cannot construct an admin without raw SQL.** `NOT NULL DEFAULT 'member'` alone makes every current
   member a non-admin. The `upgrade()` must run an `UPDATE` setting `role='admin'` for the row with
   `MIN(created_at)` per `org_id` (VD2). Verify with `alembic upgrade head` against a DB seeded with a
   multi-member org.
2. **`MIN(created_at)` ties.** If two members share the exact `created_at` string, pick deterministically
   (e.g. also order by `user_id`) so the migration is reproducible. In practice `create_org` writes the
   creator microseconds before anyone else, but do not rely on that for correctness.
3. **`_require_org_admin` must reuse `_require_org_membership`'s 404-vs-403 distinction.** An org that
   does not exist is `404`; an org the caller is in but is not an admin of is `403`; an org the caller
   is not in at all is `403` (membership check fails first). Do not collapse these — the existing
   `test_auth_boundary.py` asserts the 403/404 split for the membership helper and the admin helper
   must not regress it.
4. **Approval resolve/reject stay open to any member (VD3).** If the diff adds
   `_require_org_admin` to `POST /api/approvals/{id}/approve` or `/reject`, it has pre-empted S3 and
   regressed the working single-operator inbox. The only routes that gain the admin check are the
   org-configuration mutations listed in Implementation Plan step 5.
5. **Last-admin protection is on demotion *and* on member removal.** `PUT …/members/{id}` setting
   `role='member'` on the sole admin → `409`. If a member-removal route exists or is added, removing
   the sole admin is also `409`. An org with no admin is unrecoverable through the API.
6. **An admin demoting themselves is allowed** — as long as another admin remains. Only the
   *last* admin is protected, not "the caller".
7. **`GET /api/me` role is the caller's role in the *current* org**, not a global attribute. A user
   who is admin of org A and member of org B sees `role: "admin"` when `org_id` is A and
   `role: "member"` when it is B. The `switch-org` response must reflect the *new* org's role, matching
   how `_me_payload`'s `org_id` override already works.
8. **No new enum value for "builder" (VD8).** The `CHECK` constraint is exactly
   `role IN ('admin', 'member')`. The substitute-approver capability is documented in ADR 0045 and
   built by S3/S6 — nothing in this spec's code references it.
9. **Both backends.** The migration is one Alembic revision that runs on SQLite and Postgres;
   `db_sqlite.py` and `db_postgres.py` both get `get_org_role` and any changed member queries. A
   change to one backend file only is incomplete.

---

## Problem

The rest of the [Agent Human Platform](../../../../vision/components/agent-human-platform.md) spec's
checklist: RBAC, team routing rules, SLA tracking on pending approvals, an escalation router, and
notification channels beyond the Slack nudge. Every item on it assumes more than one *kind* of member.

The spec stood as **"❌ deferred, gated on a second real approver"** since Phase B v1. **That gate was
passed by decision:** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
makes persona-slot assignment an **admin act**, so an admin role is a prerequisite for the stakeholder
graph, not a future nicety. [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
then settled *what* the role is.

The rest of the checklist (items 3–8 below) is still genuinely deferred — the trigger for *those* is
unchanged. This spec's scope is unit **S1**: the role and its enforcement.

Today: `org_members` has `(org_id, user_id, created_at)` and no role column — the `0002` migration
comment says so explicitly ("No role column (D6) — every member has the same standing in v1").
`agent_monitoring/api.py` has `_require_org_membership` and no `_require_org_admin`.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Authentication on the dashboard | ✅ Built | phase-d/01 (2026-08-23); anonymous path retired by phase-b/12 (2026-08-29) — **the old prerequisite for everything here, now met** |
| 2 | Roles and permissions | 🟢 **This spec (S1)** | Binary `admin \| member` on `org_members`; admin gates org-configuration mutations; `/me` exposes the caller's role |
| 3 | Team routing rules | ❌ Deferred | Per-feature persona assignment is unit **S3** ([ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)); needs S1 first |
| 4 | SLA tracking on pending approvals | ❌ Deferred | Queue aging / colour bands is unit **S5** ([ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment) |
| 5 | Escalation router | ❌ Deferred | The coverage-fallback tiers are unit **S6** ([ADR 0038](../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md), amended by [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)) |
| 6 | Notification channels beyond Slack | 🟡 Partial | Slack incoming-webhook nudge exists; Teams/email do not. Not scheduled |
| 7 | Tenant isolation enforcement | ✅ Built | phase-d/01 — `_require_org_membership` + org-scoped queries; `test_auth_boundary.py` covers it |
| 8 | Supervision console | ❌ Deferred | Phase B v1 ships an inbox, not a console. Not scheduled |

**Trigger for items 3–8** (unchanged, kept for the record): worth building once a second real
**approver** exists *and/or* the approval backlog stops being servable by one pull-based operator.
Units S2–S6 are how that work is now scheduled — each with its own done-condition in the
[unit catalog](../../../../roadmap/unit-catalog.md).

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `_require_org_membership(conn, identity, org_id)` | `agent_monitoring/api.py` (~L729) | `_require_org_admin` is the same shape with an extra role check after the membership check |
| `is_org_member(conn, org_id, user_id)` | `agent_monitoring/db_sqlite.py:803` / `db_postgres.py` | `get_org_role` is the analogous single-row lookup returning `'admin'` / `'member'` / `None` |
| `add_org_member(conn, org_id, user_id)` | `db_sqlite.py:795` / `db_postgres.py` | Gains an optional `role='member'` param; `create_org`'s call site and `_personal_org` pass `role='admin'` for the creator |
| `list_org_members` | `db_sqlite.py:810` | `SELECT` gains `m.role`; the `OrgMember` frontend type + `/api/orgs/{id}/members` response gain it |
| `_me_payload(conn, identity, org_id=None)` | `agent_monitoring/api.py` (~L907) | The single identity representation — add `role` here and both `/api/me` and switch-org get it |
| Alembic single-revision migration | `agent_monitoring/migrations/versions/0013_audit_reports.py` (head) | `0014_org_member_roles` chains off it; `op.add_column` + `op.create_check_constraint` (or a batch op for SQLite) + the backfill `UPDATE` |
| `OrgMember` interface + `inviteMember` | `agent_monitoring/frontend/src/types.ts:128`, `src/api.ts:178` | Where the frontend consumes membership; `role` is added to the type and gated UI reads `me.role` |
| PAT-minting test helper `_mint_pat` | `tests/agent_monitoring/test_auth_boundary.py` | The admin/non-admin boundary tests mint two PATs (one admin, one member) in the same org |

---

## API Contract

**Changed — `GET /api/me`** response gains `role` (the caller's role in `org_id`):

```
{ "user_id": "...", "org_id": "...", "role": "admin" | "member", "orgs": [ { "id": "...", "name": "...", "role": "admin" | "member" } ] }
```

`POST /api/session/switch-org` returns the same shape with `role` reflecting the *new* org.

**New — `PUT /api/orgs/{org_id}/members/{user_id}`** — change a member's role. Admin-only.

| | |
|---|---|
| Auth | cookie (CSRF) or bearer PAT; caller must be `admin` of `{org_id}` |
| Body | `{ "role": "admin" \| "member" }` |
| `200` | `{ "user_id": "...", "role": "..." }` |
| `403` | caller is not an admin of the org |
| `404` | org does not exist, or `{user_id}` is not a member of it |
| `409` | the change would leave the org with no admin |
| `422` | `role` not one of the two values |

**Changed — admin-only enforcement** (no contract change, a `403` is now possible for a non-admin
member) on: `POST /api/orgs/{org_id}/invites`, `PUT /api/orgs/{org_id}`,
`POST /api/orgs/{org_id}/repos`, `DELETE /api/orgs/{org_id}/repos/{repo_id}`,
`POST /api/orgs/{org_id}/repos/{repo_id}/onboard`, `POST /api/orgs/{org_id}/repos/{repo_id}/reindex`.

**`GET /api/orgs/{org_id}/members`** response rows gain `role`.

---

## Data Changes

One Alembic revision, `0014_org_member_roles`:

- `ALTER TABLE org_members ADD COLUMN role TEXT NOT NULL DEFAULT 'member'` with
  `CHECK (role IN ('admin', 'member'))`. SQLite needs `op.batch_alter_table` for the `CHECK`; Postgres
  takes `op.add_column` + `op.create_check_constraint` directly.
- Backfill: `UPDATE org_members SET role = 'admin'` for the row with the minimum `created_at`
  (tie-broken by `user_id`) within each `org_id` (VD2).
- `downgrade()` drops the column (and the constraint on Postgres).

No other table changes. `platform_roles` is untouched (VD7).

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | `0014_org_member_roles` migration: add `role` column + `CHECK`; backfill earliest member per org to `admin` | 01 |
| 2 | `add_org_member` gains `role: str = "member"`; `create_org`'s member insert and `_auth_callback_impl::_personal_org` pass `role="admin"` for the creator | 01 |
| 3 | `db.get_org_role(conn, org_id, user_id) -> str \| None` in both backend files + the `db.py` facade export | 01 |
| 4 | `agent_monitoring/api.py::_require_org_admin(conn, identity, org_id)` — calls `_require_org_membership` then checks `get_org_role == 'admin'`, else `403` | 01 |
| 5 | Swap `_require_org_membership` → `_require_org_admin` on the six config-mutation routes (§ API Contract) | 02 |
| 6 | New route `PUT /api/orgs/{org_id}/members/{user_id}` — admin-only; `422` on bad role; `404` if target not a member; `409` if it would zero the org's admins; `db.set_org_role` helper (both backends) | 02 |
| 7 | Last-admin guard: `db.count_org_admins(conn, org_id)` (both backends); the `PUT` route and any member-removal path refuse to drop the count below 1 | 02 |
| 8 | `list_org_members` `SELECT` + `/api/orgs/{id}/members` response + `OrgMember` TS type gain `role` | 02 |
| 9 | `_me_payload` adds `role` (caller's role in the effective org) and `role` on each `orgs[]` entry; `MeResponse` TS type updated | 03 |
| 10 | SPA: read `me.role`; hide the invite button, repo add/remove/onboard/reindex controls, and the org-rename field for a non-admin (`role !== 'admin'`). No admin console screen | 03 |
| 11 | Tests (K7 — confirm with the user): `_require_org_admin` unit test; admin `200` / member `403` on one config route via real PATs (`test_auth_boundary.py` style); `PUT …/members/{id}` promote/demote; last-admin `409`; `/me` role per org; migration backfill via `alembic upgrade head` on a seeded multi-member org | 01–02 |
| 12 | `map/05-surface-map.md` (new `PUT` route, admin-gating on the six), `map/04-data-contracts.md` (`role` on `org_members`, `/me`, member rows), `map/02-module-graph.md` if a new module edge appears (it should not) | each task |
| 13 | Close-out: `docs/status/phase-b-implementation-log.md` per step; `docs/status/stakeholder-sync.md` dated entry; flip this Status line when task 03 is done; `specs/README.md` row; `unit-catalog.md` S1 row; `CLAUDE.md` §8 | each task / final |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-29 decision session — see
[direction-wedge.md](../../../../status/direction-wedge.md) and
[ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Role vocabulary — binary, or richer (owner/viewer)?~~ | **RESOLVED** — binary `admin \| member` (VD1; [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §1) |
| 2 | ~~Role storage — column on `org_members` or a separate table?~~ | **RESOLVED** — column on `org_members` (VD1) |
| 3 | ~~Backfill — which existing members become admin?~~ | **RESOLVED** — earliest-joined member per org (VD2; [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §3) |
| 4 | ~~Which routes are admin-only?~~ | **RESOLVED** — org-configuration mutations only; reads + approval resolve/reject stay member-open (VD3; [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §2) |
| 5 | ~~Can an admin promote/demote members, and is the last admin protected?~~ | **RESOLVED** — yes; last-admin demotion/removal → `409` (VD6; [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §4) |
| 6 | ~~Is the Platform-Admin boundary (ADR 0017) touched?~~ | **RESOLVED** — no; `platform_roles` untouched, no `/platform/*` (VD7) |
| 7 | ~~Frontend scope?~~ | **RESOLVED** — `/me` role field + minimal SPA gating of dead controls; no admin console (VD5) |
| 8 | ~~The "builder" / admin-as-substitute-approver idea?~~ | **RESOLVED** — a capability of the admin role, **not** a new enum value; **recorded only** in S1, built by S3/S6; inserts as tier **1b** in ADR 0038's fallback order (VD8, VD9; [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5–6) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **The org role is binary `admin \| member`, stored as a `role` column on `org_members`** (`NOT NULL DEFAULT 'member'`, DB `CHECK`). Not a separate table — [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)'s separateness requirement is about the *platform*-admin boundary only. No `viewer` tier (contradicts open display) and no `owner` tier (no powers to gate) in S1; the `CHECK` can widen later without a data migration. | User | 2026-08-29 |
| VD2 | **An org's first admin is its earliest-joined member.** `POST /api/orgs` writes the creator as `admin`; the `0014` migration backfills `MIN(created_at)` (tie-broken by `user_id`) per org to `admin`, everyone else `member`. Prod DB is effectively empty, so the blast radius is nil; the rule is written down so it is not re-decided per environment. Backfilling *all* members to `admin` was rejected. | User | 2026-08-29 |
| VD3 | **The admin role gates org-configuration mutations only:** `POST invites`, the repo-connection routes (`create` / `delete` / `onboard` / `reindex`), `PUT /api/orgs/{id}` (rename), and the new `PUT …/members/{id}`. Every `GET`, and **approval resolve/reject**, stay open to any member. Approval routing — who decides a given approval — is unit **S3**; S1 must not pre-empt it by making the inbox admin-only. | User | 2026-08-29 |
| VD4 | **New helpers, mirroring the existing membership helper:** `agent_monitoring.db.get_org_role(conn, org_id, user_id)` and `agent_monitoring/api.py::_require_org_admin`, which keeps `_require_org_membership`'s 404-vs-403 distinction (`404` = org absent; `403` = member-but-not-admin *or* not a member). | User | 2026-08-29 |
| VD5 | **Frontend scope is minimal.** `GET /api/me` and the switch-org response gain the caller's `role` in the current org (and `role` on each `orgs[]` entry). The SPA hides the admin-only controls for a non-admin (they would `403` anyway). **No admin console / member-management screen** — that overlaps S3's assignment surface and would be built twice. | User | 2026-08-29 |
| VD6 | **An admin may promote/demote another member** via `PUT /api/orgs/{org_id}/members/{user_id}` `{role}`, admin-only. **The last admin is protected:** demoting or removing the final admin returns `409`. An admin may demote *themselves* as long as another admin remains. | User | 2026-08-29 |
| VD7 | **The Platform-Admin boundary is not touched.** No writes to `platform_roles`, no `/platform/*` routes, no internal-ops auth. [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) still governs it; this spec does not foreclose it. | User | 2026-08-29 |
| VD8 | **"Builder" is a capability of the `admin` role, not a third enum value.** An admin may act as the **substitute decider** on an approval when the assigned decider is unavailable — attributed to the admin and flagged as a substitution, never rendered as the assigned persona deciding. **Not enforced in S1** (there is no persona assignment yet — that is S3). S1 records it; **S3 / S6 build the substitution flow and its attribution flag.** | User | 2026-08-29 |
| VD9 | **ADR 0038's coverage-fallback order is amended:** assigned human → **admin substitute (tier 1b)** → paid consultant → admin-enabled auto. The org's own accountable admin is tried before any billed or automated fallback. ADR 0038's consultant and auto tiers and their accountability reasoning are unchanged; a pointer line is added to ADR 0038's header. | User | 2026-08-29 |
| VD10 | **The spec stays at `phase-b/10` and is not renumbered.** It is rewritten from "deferred" to a Mode-B plan scoped to unit S1; Planned Scope items 3–8 remain deferred with their stated trigger and are now scheduled as units S2–S6 in the catalog. | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity / anti-bloat** | One column, one migration, one helper, one new route, one `/me` field. Refuses a permissions table, a `viewer`/`owner` tier, and an admin console for a binary role. |
| **Execution Enforcement** | The deferral that stood since Phase B v1 is lifted *only* for the slice a decision (ADR 0037) forced; items 3–8 keep their explicit trigger rather than being pulled forward. |
| **[ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)** | The org role sits on `org_members`; `platform_roles` stays reserved and untouched, so the platform boundary is still an additive change, not a retrofit. |
| **Storage seam** | The migration is one Alembic revision for both backends; `get_org_role` / `set_org_role` / `count_org_admins` are added to `db_sqlite.py` **and** `db_postgres.py` behind the `db.py` facade. |
| **HITL model** | S1 does not change who decides an approval. It records (VD8) that the admin is the first substitute when an assigned decider is absent — the flow itself is S3/S6, keeping a named accountable human in every record. |
| **Verification** | Done-conditions are `pytest` assertions and `curl`/TestClient status codes (`403` vs `200`, `409` for last-admin), plus `alembic upgrade head` on a seeded DB — external signal only. |

---

## Success Criteria

- [x] `alembic upgrade head` on a DB with a two-member org sets the earlier member to `role='admin'`, the other to `'member'`
- [x] `agent_monitoring.db.get_org_role` returns `'admin'` / `'member'` / `None` correctly for member, non-member, absent-org
- [x] A non-admin member's PAT gets `403` on `POST /api/orgs/{id}/invites`; an admin's PAT gets `200`
- [x] The same `403` / `200` split on `PUT /api/orgs/{id}` and the repo-connection routes
- [x] `GET /api/runs`, `GET /api/orgs/{id}/members`, and `POST /api/approvals/{id}/approve` still succeed for a non-admin member (VD3 — not regressed)
- [x] `PUT /api/orgs/{id}/members/{user_id}` `{role:"admin"}` by an admin → `200`; by a member → `403`; demoting the sole admin → `409`; unknown role → `422`
- [x] `GET /api/me` returns `role` = the caller's role in `org_id`; after `switch-org` to an org where they are a member, `role` is `"member"`
- [x] The SPA hides the invite / repo-admin / rename controls when `me.role !== "admin"`; the frontend build/typecheck passes
- [x] `map/05-surface-map.md` and `map/04-data-contracts.md` reflect the new route, the admin-gating, and the `role` fields
- [x] `uv run pytest` passes at ≥ the recorded baseline + the new tests
- [x] `platform_roles` has no new reads or writes (`grep -rn platform_roles agent_monitoring/` unchanged from baseline)

---

## Review Notes (post-build watch list for *other* specs)

- **S3** must build the substitute-decider flow (VD8) and render a substitution visibly differently
  from an assigned-persona decision — collapsing them is the "rubber stamp" failure
  [ADR 0038](../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) §2
  names.
- **S6** implements the coverage fallback with **tier 1b** (admin substitute) ahead of the consultant
  and auto tiers (VD9).
- Any code that treats `role` as more than a binary flag before S1's `CHECK` is widened by a later
  decision is out ahead of the spec.
