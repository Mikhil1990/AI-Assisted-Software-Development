# Task 06 — Parts-tree hint, "folded into" marker, confirm a caller, Start fresh

**Spec:** [phase-b/91](../spec-plan.md) · VD5, VD7, VD9, VD10 · contract rows A10–A11 · session D · no migration

## ⚠️ Before you start

- Confirm session C (`tasks/05`) is logged verified.
- Read VD5, VD7, VD9, VD10, ADR 0244 §5, and Review Notes 8, 9.
- **Start fresh never touches** `baseline_sections`, `approvals`, `section_claim_checks`, the parts answer,
  `doc_mirror_files` or `decisions/request-*` pages. **Re-run understanding is unchanged.**
- Admin-only controls follow the existing admin gate on `POST /api/products/{id}/understand` (`_app.py:3429`) and
  the consumers route; check both before wiring.
- Verify the SPA on a local stack (scratch SQLite, `agent-cli serve`, built SPA, Playwright), screenshots into the
  log, labelled "local — not the owner's watch".
- No new test (K7). No commit (K8).

## Steps

1. `PartsTree.tsx`: when labelling a node with a labelled ancestor in the same repo, show
   "folds into `<ancestor>` — remove that label to make two parts" (reuse the `hasLabelledDescendant` walk in the
   other direction). Replace the hint's second sentence (spec 42 VD10) with its 2026-10-02 note's text: "Labels also
   decide which folders are read in full; the rest of the repository is still read." `docs/help/connect-your-repo-and-cloud.md:207`
   says the same in `tasks/07`.
2. Product parts list: a block whose part is folded shows "folded into `<outer>`".
3. `connections.tsx`: VD7 dropdown + "Add caller" for admins; `_app.py` consumers route removes the `unknown` row
   when a `declared` one is added (same transaction, both backends).
4. `api_understand_product`: VD9 `fresh` / `confirm` body; `clear_product_roster` in `db.py`, `db_sqlite.py`,
   `db_postgres.py`; `agent_core/cli` `understand-product --fresh` per VD10.
5. Product page: the Start fresh button + confirm box with the three counts.
6. Reconcile hook-named docs; append the implementation-log entry.

## Evaluation Criteria

1. **(A10)** Local stack: labelling `android/app` under a labelled `android` shows the fold hint (screenshot).
2. **(A10)** An admin adds caller `agentwhatsappinterface--app` to `POST /v1/ask`: the seam then has exactly one
   consumer row, `declared`; a member sees no control (screenshots + row dump).
3. **(A11)** `POST /api/products/{id}/understand {"fresh": true}` returns `needs_confirm` with the counts and creates
   0 jobs; with `"confirm": true` it creates exactly 1 `understand-product … --fresh` job; a member gets 403.
4. **(A11)** On a scratch DB with sections, approvals, claim checks and a `decisions/request-xxxx` page:
   `understand-product --fresh` (stub models) leaves those rows byte-identical (hash dump before/after), empties then
   rebuilds blocks/seams, and leaves no `android-app` block.
5. The plain Re-run understanding job deletes no `product_blocks`/`product_seams` row (counts before/after).
6. `npm run build` (in `agent_monitoring/frontend`) exits 0; `py_compile` exits 0 on edited Python.
