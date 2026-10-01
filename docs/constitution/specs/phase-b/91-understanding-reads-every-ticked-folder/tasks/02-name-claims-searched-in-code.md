# Task 02 — A name the repo docs never link is searched for in the code

**Spec:** [phase-b/91](../spec-plan.md) · VD8 · contract row A4 · session A · no migration

## ⚠️ Before you start

- Confirm `tasks/01` is logged with every criterion verified (VD13 may be "waiting on the owner's deploy"). If any
  other criterion is open, stop and say which.
- Read VD8, spec 85 VD3 (with its 2026-09-30 note) and Review Note 5.
- **Markdown never counts.** `GoogleWorkspaceProvider`, `canonical_key` and `whatsapp-cloud-api` exist only in
  markdown plans in the local checkouts — they must stay `not_found`.
- The clone is `per_run_checkout` (`agent_core/cli/_clone.py:327`); it `rmtree`s on exit. Nothing from the clone
  is stored except the mark's reason.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/brain_claims.py::check_brain_claims` (`:562`): after the existing marks, collect `name` claims with
   mark `not_found`; if any, for each connection of the product open one `per_run_checkout` and search per VD8's
   file rule and regex; set `found` with reason `text match in <repo>/<path>:<line>` on the first hit (sorted by
   path, then line).
2. A clone failure turns that connection's still-unresolved claims into `not_checked` with reason
   `code search failed for <repo>: <error>`; the command exits 1 as a failed check does.
3. Make the clone hook injectable the way the client is (a parameter defaulting to `per_run_checkout`) so a
   scratch run can point it at the local checkouts.
4. Reconcile the doc sections the hook names (map/03 the U42 flow row). Spec 85 VD3 already carries the
   2026-10-02 note pointing to ADR 0244 §6 — do not rewrite it.
5. Append the implementation-log entry.

## Evaluation Criteria

1. **(A4)** Scratch run of `check_brain_claims` on a scratch DB with personalAgent's §03 claims and the clone
   hook pointed at `../personalAgent` / `../agentWhatsAppInterface`:
   - `personal-agent-vyomgrid` → `found`, reason ends in a `deploy/…\.sh:<n>` location;
   - `GoogleWorkspaceProvider`, `canonical_key`, `whatsapp-cloud-api` → `not_found`;
   - a name present only in a `.md` file of the checkout → `not_found`.
   Paste the mark list.
2. A hook that raises → those claims `not_checked` with the "code search failed" reason; the function signals
   failure (exit 1 path); no claim is `found` by it.
3. No clone is opened when no name claim is `not_found` (count the hook calls: 0).
4. Section rows and approvals are byte-identical before/after the check (same check as spec 85 contract row 5).
5. `py_compile` on `agent_core/brain_claims.py` exits 0; at session end `uv run pytest tests/test_brain_claims_leave_sections_alone.py -q` → `1 passed`.
