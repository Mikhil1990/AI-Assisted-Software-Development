# Task 05 — A nested label folds into its outer part, and routes become seams

**Spec:** [phase-b/91](../spec-plan.md) · VD5, VD6, VD11 · contract rows A8–A9 · session C · no migration

## ⚠️ Before you start

- Confirm session B (`tasks/03`, `tasks/04`) is logged verified.
- Read VD5, VD6, VD11, ADR 0093 §1/§5, ADR 0159 §1/§4, spec 84 VD14, and Review Notes 2, 7, 9.
- **Never zero consumer rows** on a seam this writes. **Never delete** anything on this path (the normal button).
- Role "other" keeps kind `service` (VD11) — do not touch `_ROLE_TO_KIND`.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/agents/product_import.py::sync_roster_from_parts` (`:143`): per connection, drop parts with a
   labelled proper ancestor (segment-wise; root is everyone's ancestor) and report them as `folded`.
2. After blocks: read each connection's verified `route` links; resolve the provider by longest ticked-path prefix
   of `target_path`; upsert seams and the `unknown` consumer row per VD6; report `seams_written`, `seams_skipped`,
   `seam_conflicts`.
3. `run_understanding` / the job output prints those counts.
4. Reconcile hook-named docs (map/03 roster row, map/04 `product_seams`; `agent_core/cli/proddb.py:44`'s table note
   "`import-product` only — ADR 0159 §3" becomes "`import-product` and `understand-product` (ADR 0244 §3)");
   append the implementation-log entry.

## Evaluation Criteria

1. **(A8)** Scratch product with the owner's personalAgent labels and **no** existing blocks:
   `sync_roster_from_parts` writes blocks for `android`, `backend`, `deploy`, `docs` and none for `android/app`;
   `folded` = `[{"path": "android/app", "into": "android"}]`.
2. **(A8)** Same with an existing `mikhil1990-personalagent--android-app` block: it is still there afterwards,
   unchanged (Review Note 9).
3. **(A9)** With session B's verified route links for personalAgent: `product_seams` has rows with identifier
   `POST /v1/ask`, `GET /v1/events`, `POST /v1/events` (and `GET /health`), provider
   `mikhil1990-personalagent--backend`; each has exactly one `seam_consumers` row `unknown`/`unknown`.
4. A second run writes 0 seams and 0 consumer rows (row counts before/after printed).
5. A seam that already has a `declared` consumer gets no `unknown` row added.
6. A route link whose handler file is outside every ticked path writes no seam and appears in `seams_skipped`.
7. `py_compile` exits 0; at session end `uv run pytest tests/test_brain_claims_leave_sections_alone.py tests/test_close_update_leaves_other_closes_alone.py -q` → all passed.
