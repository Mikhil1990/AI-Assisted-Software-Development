# Task 05 — Map rows, workflows, the deployment note, and the owner's demo

**Spec:** [phase-b/99](../spec-plan.md) · VD8, Review Note 7 · session B (last task) · no migration · docs only

## ⚠️ Before you start

- Task 04 is verified and logged.
- Reconcile every section the `docs_sync` hook named during tasks 01–04; that list is the reconcile set.
- Do not hand-edit anything between `<!-- BEGIN/END GENERATED -->` markers.

## Steps

1. `docs/constitution/product/map/05-surface-map.md`: add the `GET /api/changes/stream` row (frame, org scope,
   fallback, ADR 0265); in the `/api/activity/stream` row (`:166`) remove "no pub/sub exists in this codebase".
   Remove the same words from `_app.py:4098` and `:4250` comments.
2. The `map/` data-contract row for `change_log` and the frame; the runtime-flow row "a write → trigger →
   change_log → org loop → page re-read"; the module edge `_app.py → db.list_changes_since`. Write in the
   `change_log` row: "a table added to a page's read needs its trigger in a new migration" (Review Note 7).
3. `docs/architecture/07-deployment-view.md`: one sentence — App Service closes an idle connection after 230 s;
   the change and activity streams send a keep-alive every 10 s.
4. `docs/architecture/workflows/01-repo-and-product-brain.md` and `02-persona-work-cycle.md`: any step that says
   the checklist or the request page polls now says it updates from the change stream and polls only on error.
5. Request 12's `request.md` Steps row → this spec's state. Spec Status → `partial` with what is not verified,
   or as the owner rules. Append the implementation-log entry.

## Evaluation Criteria

1. **(A7)** `grep -rn "no pub/sub" docs/constitution/product/map/ agent_monitoring/api/_app.py` prints nothing.
2. `grep -c "changes/stream" docs/constitution/product/map/05-surface-map.md` ≥ 1; `grep -c "230" docs/architecture/07-deployment-view.md` ≥ 1.
3. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Stop hook.
4. `uv run python scripts/render_help_docs.py --check` exits 0 if any help page changed (none expected — no user-visible wording changes).
5. **(A8)** The owner's demo on app.vyomgrid.com, Walk (1)–(3) of request 12 — waits for a deploy the owner asks for.
   Not done in this session unless the owner deploys; record it as open.
