# Task 01 — `assigned_to` column, write path, read filter

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** S2 · **Stream:** `agent-context`

## ⚠️ Before you start

1. **Read the spec's Review Notes 1–7 before touching code.** Each one names a specific way a naive
   implementation of "add a column and filter by it" fails this task's own success criteria (backfill
   scope, which rows stay `NULL`, which types are in scope at all).
2. **All four Decisions Required rows are closed (VD1–VD4).** Do not re-derive them: dossier gate types
   only, stored column not a join, `"me"` only (no arbitrary-user-id view), no SPA change.
3. **Record the test baseline first**: `uv sync --extra dev --extra monitoring && uv run pytest`.
   phase-b/10 closed at 137 passed (2026-08-29). If phase-b/11's migration (`0015`, decisions closed,
   not yet built as of this writing) has landed in the meantime, your migration number and starting
   count will both differ from what's written here — that's expected, say what you actually got.
4. **This task touches `agent_core/cli.py` as well as `agent_monitoring/`** — the `feature_spec` and
   `test_coverage` gate-creation calls live there (`_open_dossier_scope_and_spec_gates`, and the
   standalone `test_coverage` call near it), not in `agent_monitoring/api.py`. Confirm both files'
   current line numbers with a fresh `grep` before editing — line numbers cited in the spec are from
   the state of the repo when the spec was written and may have shifted.

## Steps

1. **Migration.** New Alembic revision under `agent_monitoring/migrations/versions/`, `down_revision`
   set to whatever the actual current head is (`0014_org_member_roles` unless phase-b/11's migration
   landed first). Add `approvals.assigned_to TEXT NULL` on both dialects — a plain `ADD COLUMN`, no
   `CHECK`, no SQLite table-recreate (unlike `0014`, there is no constraint to add). `downgrade()` drops
   the column.
2. **Store — write.**
   - `db_sqlite.py`/`db_postgres.py`: give `create_approval` an optional `assigned_to: Optional[str] =
     None` parameter, included in the `INSERT`. Decide whether `create_patch_approval` /
     `create_feature_spec_build_approval` / `create_guardrail_approval` need the same parameter for
     consistency even though this task never passes a value to them (VD1) — prefer adding it uniformly
     if it's a one-line change per function, since `assigned_to` is a real column on every row now.
   - Add `set_pending_approvals_assignee(conn, org_id, run_id, persona, user_id)`: `UPDATE approvals SET
     assigned_to = ? WHERE tenant_id = ? AND run_id = ? AND persona = ? AND status = 'pending'` (both
     dialects).
3. **Store — read.** `list_approvals` gains an optional `assigned_to: Optional[str] = None` param;
   when set, add `AND assigned_to = ?` to the existing query (both the `status`-filtered and unfiltered
   branches).
4. **Gate creation call sites** — resolve the persona's existing claim and pass it through:
   - `agent_core/cli.py::_open_dossier_scope_and_spec_gates` (`feature_scope` + `feature_spec` calls).
   - `agent_core/cli.py`'s `test_coverage` call (near where the build-run join happens, per the spec's
     Existing System Fit table).
   - Any equivalent site in `agent_monitoring/api.py` if one independently creates a dossier gate (check
     — the spec's Existing System Fit table notes this needs confirming against current line numbers).
   - Each site: `dossier = db.get_dossier_by_run_id(conn, org_id, run_id)`; if found,
     `claims = json.loads(dossier["claims_json"])`; pass `claims.get(persona)` as `assigned_to`.
5. **Claim endpoint.** In `api_claim_dossier_persona`, after the existing
   `db.update_dossier_claims(...)` call, add:
   `db.set_pending_approvals_assignee(conn, identity.org_id, dossier["primary_run_id"], body.persona,
   identity.user_id)`. Only reachable on the success path (after the 409 check), so no extra guard
   needed.
6. **Read endpoint.** `api_list_approvals` gains `assigned_to: Optional[str] = None`; when the value is
   exactly `"me"`, call `db.list_approvals(..., assigned_to=identity.user_id)`; any other non-`None`
   value is ignored (falls back to unfiltered) per VD3 — do not add a 422 branch for this, matching the
   route's existing permissive style.
7. **Tests** (K7 — confirm scope with the user before writing, per project convention; this list is what
   the success criteria imply, not a mandate to add more):
   - Migration applies cleanly; a fresh `approvals` row reads back `assigned_to = None`.
   - A `feature_scope`/`feature_spec` gate created after `business_stakeholder`/`product_manager` is
     already claimed on the dossier carries that `user_id` immediately.
   - A gate created before the claim starts `NULL`; claiming afterward backfills it via
     `set_pending_approvals_assignee`.
   - `GET /api/approvals?assigned_to=me` (as user A) excludes a row `assigned_to`'d to user B.
   - Two org members claiming different personas on different (or the same) dossiers get disjoint
     `?assigned_to=me` results.
   - Resolving an approval, then claiming the same persona again elsewhere, does not change the
     resolved row's `assigned_to` (the `WHERE status = 'pending'` clause is what protects this — a
     regression test should assert it directly, not just trust the SQL).
   - A non-dossier approval (e.g. `code_correction_patch`) never appears in any `?assigned_to=me`
     result and its `assigned_to` stays `NULL` throughout.
8. **Docs.**
   - `map/04-data-contracts.md`: add the `assigned_to` column to the `approvals` table entry.
   - `map/05-surface-map.md`: note the new `assigned_to` query param on `GET /api/approvals`.
   - `docs/product/approval-model.md`: strike `assigned_to` from "What the schema does not have," and
     add a line to the schema table noting it's now built (scoped to the three dossier gate types).
   - `docs/status/phase-b-implementation-log.md`: dated entry — steps done, criteria met/not met with
     the real command output, test count before/after, files touched.
   - `docs/status/agent-context.md`: dated entry per this stream's convention.
   - Flip `spec-plan.md`'s Status line, update its `specs/README.md` row, and update
     `unit-catalog.md`'s S2 entry to point at this spec.

## Evaluation Criteria

All of the spec's Success Criteria checklist, verified by real command output:

- `uv run pytest` — full output and pass count, both before (baseline) and after.
- `alembic upgrade head` (or the project's equivalent invocation) succeeds against a scratch DB; the
  `approvals` table has the new column (`PRAGMA table_info(approvals)` on SQLite, `\d approvals` on
  Postgres, or the equivalent already used elsewhere in this repo's migration tests).
- A concrete `curl`/`pytest`-driven walk-through of: create dossier → open scope+spec gates unclaimed →
  claim `business_stakeholder` as user A → `GET /api/approvals?assigned_to=me` as A includes the
  `feature_scope` row and excludes the `feature_spec` row (still unclaimed) → claim `product_manager` as
  user B → B's `?assigned_to=me` includes `feature_spec` and excludes `feature_scope`.
- State plainly which criteria could not be verified and why, if any — do not let one pass silently.
