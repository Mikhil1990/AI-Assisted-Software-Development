# Spec Plan — `assigned_to` and the Per-Person Approval Queue

**Unit:** [S2](../../../../roadmap/unit-catalog.md#s2--assigned_to-and-the-per-person-decision-queue) · **Track S — Stakeholder governance** · **Stream:** `agent-context`
**Status:** **built 2026-08-29** (`140 passed`; migration `0015_approvals_assigned_to`). Task 01 complete — see [phase-b implementation log](../../../../status/phase-b-implementation-log.md).
**Implements:** [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(`assigned_to` is required work, not an optional gap) and its scope is narrowed by
[ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
("S2 is dossier-scoped, not run-scoped").
**Inherits:** [phase-b/03 — Approval Inbox](../03-approval-inbox/spec-plan.md) (the `approvals` table and
`GET /api/approvals` this extends) and the self-claim flow built by
[ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
(`POST /api/dossiers/{id}/claim`, `dossiers.claims_json`).

---

## Start here

**What this spec does.** Adds a stored `assigned_to` column to `approvals`, populates it for the three
dossier persona-gate types (`feature_scope`, `feature_spec`, `test_coverage`) from the dossier's
existing claim map, and adds `?assigned_to=me` to `GET /api/approvals` so a signed-in user can fetch
only the rows claimed against them.

**Why it exists.** [approval-model.md](../../../../product/approval-model.md) has listed `assigned_to`
as missing since it was written — "nothing can render 'your inbox' — there is only one global queue."
ADR 0035 makes a per-stakeholder queue a decision requirement, not a nice-to-have: each stakeholder
holds a queue for a feature's whole lifecycle, and that queue cannot be rendered from one global list.

**The decisions are all closed** (§ Verified Decisions). Do not re-open them. In particular: this unit
touches only the three dossier gate types (VD1); it does not add an admin/oversight view of another
user's queue (VD3); and it does not touch the SPA (VD4) — those are both explicitly deferred, not
overlooked.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — `assigned_to` column, write path, read filter](tasks/01-assigned-to-column-and-filter.md) | Migration adds `approvals.assigned_to`; the three dossier-gate creation sites and the claim endpoint populate it from `dossiers.claims_json`; `GET /api/approvals?assigned_to=me` returns only the caller's rows; two signed-in users claiming different personas on the same org see disjoint filtered results. `uv run pytest` green at or above baseline. | `agent-context` |

**One task.** The whole unit is one column, one write path reused at three call sites, and one read
filter — the kind of change [`unit-catalog.md`](../../../../roadmap/unit-catalog.md) calls "short
chain" for S2. Splitting it into more than one task file would separate a migration from the only code
that uses it, which nothing here justifies.

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. phase-b/10 closed at **137 passed** (2026-08-29); confirm your number and say so if it differs —
phase-b/11's migration (Alembic head `0015`, decisions closed but not yet built) may have landed first
and shifted the baseline; see Risks.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **`assigned_to` is populated only for the three dossier gate types.** `code_correction_patch`,
   `code_correction_pr`, `feature_spec_build`, and `policy_guardrail` have no persona and no claim to
   resolve `assigned_to` from — they must stay `NULL`. Do not invent an assignee for them (e.g.
   `resolved_by` at creation time is meaningless — nothing has resolved yet).
2. **A pending gate for an unclaimed persona has `assigned_to = NULL` and is correctly invisible to
   `?assigned_to=me` for everyone.** This is not a bug to work around. It still appears in the
   unfiltered `GET /api/approvals` list, exactly as today. Per VD1, making unclaimed-but-claimable
   items appear in every eligible user's filtered queue is explicitly out of scope.
3. **Claiming must backfill existing pending rows, not just future ones.** `feature_scope` and
   `feature_spec` gates are created together, before anyone has necessarily claimed either persona
   (`agent_core/cli.py::_open_dossier_scope_and_spec_gates`). A user claiming `business_stakeholder`
   afterward must see the gate that already existed become theirs — set `assigned_to` on every
   `pending` approval for that dossier's `primary_run_id` whose `persona` matches the claimed persona,
   not only on approvals created after the claim.
4. **Do not overwrite `assigned_to` on an already-resolved approval.** Backfill only rows with
   `status = 'pending'`. A resolved approval's `assigned_to` is part of its historical record and must
   not change retroactively when a persona is (re-)claimed later.
5. **The claim endpoint's existing 409-on-conflict behavior is unchanged.** This task adds a
   side-effect to a successful claim; it does not touch `_require_persona_claim` or the "same user
   re-claiming is a no-op" behavior.
6. **`?assigned_to=me` resolves against `identity.user_id`, never a value taken from the query itself
   beyond the literal string `"me"`.** Do not accept a raw user id in the query parameter — VD3 scoped
   this to `"me"` only; anything else is a 422 or is ignored, not silently honored.
7. **SQLite and Postgres both need the column** — `approval-model.md`'s schema table is "identical in
   both." Write the migration once; do not hand-edit one backend's schema file separately from the
   other, the way `approvals` already does not (see `db_sqlite.py` / `db_postgres.py`'s parallel
   `create_approval`/`list_approvals` functions this task extends).

---

## Problem

`approvals` has a `persona` column (who the gate is *for*, as a role) but nothing recording who it is
*assigned to* (a specific person). `approval-model.md`'s "What the schema does not have" table has
named this gap since the table was written. [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
turns it from a documented gap into required work: every stakeholder needs a queue, and a queue cannot
be rendered from a shared global list with no owner field.

The self-claim flow ([ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md),
built) already records *who claimed which persona on which dossier* in `dossiers.claims_json` — a
`{persona: user_id}` map, written by `POST /api/dossiers/{id}/claim`. What is missing is carrying that
fact onto the `approvals` rows themselves, so `GET /api/approvals` can filter by it without every
caller re-deriving the join.

---

## Planned Scope

| # | Requirement | Status | Note |
|---|---|---|---|
| 1 | `approvals.assigned_to` column (nullable, free text — matches `resolved_by`'s no-hard-FK pattern) | ❌ Not built | Task 01 |
| 2 | The three dossier-gate creation sites resolve `assigned_to` from the dossier's existing claim at creation time | ❌ Not built | Task 01 |
| 3 | `POST /api/dossiers/{id}/claim` backfills `assigned_to` on matching pending approvals after a successful claim | ❌ Not built | Task 01 |
| 4 | `GET /api/approvals?assigned_to=me` filters to `identity.user_id` | ❌ Not built | Task 01 |
| 5 | Admin/oversight view of another user's queue (`?assigned_to=<user_id>`) | ❌ Out of scope | VD3 |
| 6 | SPA "my queue" toggle or any `Approvals.tsx` change | ❌ Out of scope | VD4 |
| 7 | `expires_at`, `supersedes` (the other two columns ADR 0035 names alongside `assigned_to`) | ❌ Out of scope | Not required by S2's own done-condition; separate units if/when scheduled |
| 8 | `assigned_to` on non-dossier gate types (`code_correction_patch`, `code_correction_pr`, `feature_spec_build`, `policy_guardrail`) | ❌ Out of scope | VD1 — no persona/claim exists to resolve it from; those types stay single-operator-global as today |

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `approvals` table, `create_approval`/`create_patch_approval`/`list_approvals` | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | The column and its read/write helpers extend these, not a parallel table |
| Dossier claim map | `agent_monitoring/db.py::update_dossier_claims`, `dossiers.claims_json` | The source of truth `assigned_to` is resolved from — no new assignment mechanism |
| `POST /api/dossiers/{id}/claim` | `agent_monitoring/api.py::api_claim_dossier_persona` (~L2099) | Gains the backfill side-effect (Review Note 3) |
| Dossier gate creation | `agent_monitoring/api.py` (~L545, `_open_dossier_scope_and_spec_gates`'s equivalent) and `agent_core/cli.py::_open_dossier_scope_and_spec_gates` (feature_scope, feature_spec) + `agent_core/cli.py:395` (test_coverage) | The three call sites that gain the creation-time resolve (Review Note 3 covers pre-existing rows; this covers new ones) |
| `identity.user_id` | `agent_monitoring/auth.py::Identity` | What `"me"` resolves to — same identity every other authenticated route already depends on |
| `DOSSIER_GATE_TYPES` | `agent_monitoring/api.py:501` | The three types this applies to; do not extend the tuple as part of this task |
| Migration convention | `agent_monitoring/migrations/versions/0014_org_member_roles.py` | Nullable `ADD COLUMN`, no `CHECK`, SQLite hand-recreate not needed (unlike `0014`, this is a plain additive nullable column — no backfill-with-constraint complexity) |

---

## API Contract

**`GET /api/approvals`** — existing route, new optional query param.

| Param | Type | Notes |
|---|---|---|
| `status` | string | unchanged |
| `assigned_to` | string, optional | Only the literal value `"me"` is honored — resolves to `identity.user_id`. Any other value: ignored (falls back to unfiltered), matching the existing permissive-query-param style of this route rather than introducing a new 422 case for what is still an internal/early API. |

Response shape unchanged — existing `approvals` rows now carry `"assigned_to": "<user_id>" | null`.

**`POST /api/dossiers/{dossier_id}/claim`** — unchanged request/response shape; gains a write
side-effect (backfilling `assigned_to` on matching pending approvals) that is not reflected in the
response body, matching how the route today doesn't echo dossier state either.

---

## Data Changes

`approvals` gains one column:

| Column | Type | Default | Notes |
|---|---|---|---|
| `assigned_to` | TEXT, nullable | `NULL` | No FK (matches `resolved_by`'s existing free-text-or-`users.id` pattern, `approval-model.md` schema table) |

Migration: additive `ADD COLUMN`, both SQLite and Postgres, following `0014`'s per-dialect split but
without `0014`'s `CHECK`-constraint complexity (there is no fixed value set to enforce here, so SQLite
needs no table-recreate — a plain `ALTER TABLE approvals ADD COLUMN assigned_to TEXT` suffices there
too). Exact next revision number is decided at implementation time — see Risks.

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | Migration: `approvals.assigned_to TEXT NULL`, both dialects | 01 |
| 2 | `db_sqlite.py`/`db_postgres.py`: `create_approval`/`create_patch_approval` (or a shared helper) accept an optional `assigned_to` param and include it in the `INSERT` | 01 |
| 3 | `db_sqlite.py`/`db_postgres.py`: new `set_pending_approvals_assignee(conn, org_id, run_id, persona, user_id)` — `UPDATE approvals SET assigned_to = ? WHERE tenant_id = ? AND run_id = ? AND persona = ? AND status = 'pending'` | 01 |
| 4 | `db_sqlite.py`/`db_postgres.py`: `list_approvals` accepts an optional `assigned_to` filter | 01 |
| 5 | At each of the three dossier-gate creation call sites, look up the dossier by `run_id` (`get_dossier_by_run_id`), read `claims_json`, and pass the persona's existing claim (if any) as `assigned_to` | 01 |
| 6 | `api_claim_dossier_persona`: after `db.update_dossier_claims`, call `set_pending_approvals_assignee(conn, identity.org_id, dossier["primary_run_id"], body.persona, identity.user_id)` | 01 |
| 7 | `api_list_approvals`: accept `assigned_to: Optional[str] = None`; when `== "me"`, pass `identity.user_id` through to `db.list_approvals` | 01 |
| 8 | Tests (K7 — confirm with the user): column present after migration; a gate created after a claim carries `assigned_to` immediately; a gate created before a claim is backfilled on claim; `?assigned_to=me` returns only the caller's rows; a second user's claim on a different persona does not leak into the first user's filtered view; a resolved approval's `assigned_to` is untouched by a later claim | 01 |
| 9 | `map/04-data-contracts.md`: add the column; `map/05-surface-map.md`: note the new query param | 01 |
| 10 | Close-out: `docs/status/phase-b-implementation-log.md` entry, `docs/status/agent-context.md` dated entry, flip this Status line, `specs/README.md` row, unit-catalog S2 entry, `approval-model.md`'s "What the schema does not have" table (strike `assigned_to`) | 01 |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-29 decision session — see
[direction-wedge.md](../../../../status/direction-wedge.md)). Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Is `assigned_to` populated for every approval type, or only dossier persona gates?~~ | **RESOLVED** — dossier gate types only (`feature_scope`/`feature_spec`/`test_coverage`); non-dossier types have no persona/claim to resolve it from (VD1), consistent with ADR 0040's "S2 is dossier-scoped" |
| 2 | ~~Is `assigned_to` a stored column or computed at read time by joining `dossiers.claims_json`?~~ | **RESOLVED** — stored column, written at gate-creation time and backfilled on claim (VD2); a join-at-read design was rejected |
| 3 | ~~Does `GET /api/approvals?assigned_to=` accept an arbitrary user id (e.g. for admin oversight), or only the literal `"me"`?~~ | **RESOLVED** — `"me"` only in this unit (VD3) |
| 4 | ~~Does this unit touch the SPA (a "my queue" toggle), or stay API/store-only?~~ | **RESOLVED** — API/store only; no SPA change (VD4) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **`assigned_to` is populated only for the three dossier persona-gate types** (`feature_scope`, `feature_spec`, `test_coverage`). Every other `approvals.type` has no persona and no claim map to resolve an assignee from, and stays `NULL` / globally visible exactly as today. Consistent with [ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md), which names S2 as "dossier-scoped, not run-scoped." | User | 2026-08-29 |
| VD2 | **`assigned_to` is a stored column, written at gate-creation time from the dossier's existing claim and backfilled on `POST .../claim`.** Not computed by a join at read time. A stored column is what [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s consequences call for directly ("that column is now required work") and is the same shape `expires_at`/`supersedes` will need if/when those units are scheduled — a join-based design would have to be unwound to add them later. | User | 2026-08-29 |
| VD3 | **`GET /api/approvals?assigned_to=` honors only the literal value `"me"`, resolved against the caller's own `identity.user_id`.** An admin- or manager-facing view of *another* user's queue is deliberately deferred — it would require deciding who may view whose queue (a second, separate authorization question) that this unit does not need answered to satisfy its own done-condition (`unit-catalog.md`: "two signed-in users see disjoint inboxes for the same org"). | User | 2026-08-29 |
| VD4 | **No SPA change in this unit.** `Approvals.tsx` and its data-fetch path are untouched; this is an API/store-only vertical slice. A "my queue" toggle, if wanted, is a follow-on task against this same API rather than a reason to widen this one. | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | One column, one migration, one new store helper (`set_pending_approvals_assignee`), a parameter added to two existing functions (`create_approval`/`list_approvals`), and one query-param branch on an existing route. No new table, no new endpoint, no new framework. |
| **Storage seam** | All reads/writes go through `db_sqlite.py`/`db_postgres.py`'s existing paired functions — no direct SQL in `api.py`. |
| **[ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)** | Directly closes the `assigned_to` gap it names as required work — the precondition for a per-stakeholder queue. |
| **[ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)** | Scope held to dossier gates, matching its explicit "S2 is dossier-scoped" note — not widened to every approval type. |
| **Verification** | Done-condition is `curl`/`pytest`-checkable: a migrated column, a filtered `GET` returning the right subset for two distinct real users in the same org, and `uv run pytest` at or above baseline. |

---

## Success Criteria

- [ ] `uv run pytest` baseline recorded before the first edit, and reported again after (task 01)
- [ ] Migration adds `approvals.assigned_to` (nullable) on both SQLite and Postgres; existing rows read back with `assigned_to = NULL`
- [ ] A `feature_scope`/`feature_spec`/`test_coverage` gate created *after* its persona is claimed on the dossier carries the claimant's `user_id` in `assigned_to` from creation
- [ ] A gate created *before* its persona is claimed starts `NULL` and is backfilled to the claimant's `user_id` immediately on `POST /api/dossiers/{id}/claim`
- [ ] `GET /api/approvals?assigned_to=me` returns only the caller's `assigned_to`-matching rows
- [ ] Two signed-in users who have claimed different personas on dossiers in the same org see disjoint results from `GET /api/approvals?assigned_to=me`
- [ ] A resolved approval's `assigned_to` is unchanged by a later claim of the same persona on the same dossier
- [ ] Non-dossier approval types (`code_correction_patch` etc.) are unaffected — `assigned_to` stays `NULL`, and they are absent from every `?assigned_to=me` result
- [ ] `map/04-data-contracts.md` and `map/05-surface-map.md` reflect the new column and query param
