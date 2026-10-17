# Task 03 — Help, map rows, and the owner's demo

**Spec:** [phase-b/100](../spec-plan.md) · ADR 0270 Consequences · session A (last task) · no migration · docs only
**Contract:** acceptance A7, A8

## ⚠️ Before you start

- Task 02's criteria are verified and logged.
- Every section the `docs_sync` hook named during tasks 01–02 is in this task's reconcile set.
- Do not hand-edit anything between `<!-- BEGIN/END GENERATED -->` markers, nor `helpContent.generated.ts`.

## Steps

1. `docs/help/connect-your-repo-and-cloud.md:105-115`: "across six tabs" → "across seven tabs"; add after the
   Repositories bullet: "- **Repo docs** — pick a repository and read what we wrote about its code: a tree of
   pages under the folders they describe, with the files each page links to." Change the Repositories bullet
   only if it still says the reader opens inside the card.
2. `uv run python scripts/render_help_docs.py` (writes `helpContent.generated.ts`), then `--check`.
3. `docs/constitution/product/map/01-feature-map.md` F23 "The reader" row: "Product → **Repo docs** tab
   (`?tab=repo-docs&repo=&page=`); each repo card's **Repo docs** button opens it · `RepoDocs.tsx::RepoDocsTab`
   → the same two routes … · tree derived in the SPA (ADR 0270)".
4. `docs/constitution/product/map/05-surface-map.md` rows for the two repo-docs routes (`:202-203`): name the
   tab as the caller; the Product SPA paragraph (`:290`) lists `repo-docs` among Product's tabs if it lists them.
5. Spec phase-b/84 VD13: confirm the dated note of 2026-10-18 says the reader now lives in the tab.
6. Request 13 `request.md` Steps row → this spec's state. Spec Status → `partial` with what is not verified,
   until the owner's demo. Append the implementation-log entry (`docs/status/phase-b-implementation-log.md`,
   stream `frontend-ux`).

## Evaluation Criteria

1. **(A7)** `grep -c "seven tabs" docs/help/connect-your-repo-and-cloud.md` = 1 and `grep -c "six tabs"` = 0;
   `uv run python scripts/render_help_docs.py --check` exits 0; `grep -c "repo-docs" docs/constitution/product/map/01-feature-map.md` ≥ 1
   and the F23 row no longer says "each repo card's **Repo docs**" opens the reader in the card;
   `grep -c "Repo docs tab\|tab=repo-docs" docs/constitution/product/map/05-surface-map.md` ≥ 1;
   VD13 in phase-b/84 carries "2026-10-18"; `uv run python scripts/spec_status_rollup.py --check` exits 0.
2. `npx vitest run src/pages/Help.test.tsx` in `agent_monitoring/frontend`: record the result; a failure caused
   by the new help text is fixed in the text, not by editing the test (K7).
3. **(A8)** The owner's demo on app.vyomgrid.com, covering request 13's **Walk**, after a deploy the owner asks
   for. Not done in this session unless the owner deploys; record it as open in the log and the Status line.
