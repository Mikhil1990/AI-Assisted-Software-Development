# tasks/05 (session C) — pr_review / feature_build_pr evidence, and the gate table as a rule

**Stream `frontend-ux`. SPA + docs only, stored data.** Touches `Approvals.tsx`,
`docs/product/approval-model.md`.

## ⚠️ Before you start

- Read ADR 0212 §1's full table — the `pr_review` and `feature_build_pr` rows.
- Grep `patch_data` writers for `pr_review` (the PR review agent) and `feature_build_pr` (the merge
  gate) to confirm what is already stored (the Model B review report; the merge-gate ledger, diff
  summary, `ui_review` outcome) — render only, no producer change on either.
- Read `docs/product/approval-model.md` § Rules for adding a gate, rules 1–6 (`:125-139`), to match
  its voice and format for the new rule 7.
- Record the test baseline. Do not add tests (K7).

## Steps

1. `pr_review`: new card branch rendering the stored review report.
2. `feature_build_pr`: new card branch rendering the merge-gate ledger, diff summary and `ui_review`
   outcome — all already stored on the run/approval.
3. Add rule 7 to `approval-model.md` § Rules for adding a gate, quoting ADR 0212 §1's table (or
   linking it verbatim) — "a new gate ships only with its row in that table."

## Evaluation Criteria

1. `uv run pytest` identical before/after.
2. `pr_review`/`feature_build_pr` cards render real stored content on a scratch/local gate of each
   type; no other card's rendering changed.
3. `grep -c '^7\.' docs/product/approval-model.md` → `1` in the § Rules for adding a gate section.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (steps, criteria + signals,
test counts, files, where tasks/06 starts). Do not flip the spec Status line.
