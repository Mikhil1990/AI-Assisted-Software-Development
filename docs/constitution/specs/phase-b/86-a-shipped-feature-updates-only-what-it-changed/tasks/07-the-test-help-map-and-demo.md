# Task 07 — the one test, help, map, and the demo (closes the spec)

**Spec:** [phase-b/86](../spec-plan.md) · VD16, VD17 · contract rows 10–11 · session D · no migration

## ⚠️ Before you start

- Sessions A–C are verified and logged.
- The one test is owner-approved (#47). No other test (K7).
- The demo is on app.vyomgrid.com after a deploy **the owner asks for** (K8). Do not push to deploy
  on your own. The owner picks the personalAgent request with a merged PR, and a second request to
  close without shipping.
- CLAUDE.md's generated tables are not hand-edited; the Stop hook regenerates them from the Status line.
- No commit or push (K8).

## Steps

1. Write `tests/test_close_update_leaves_other_closes_alone.py` (VD16): temp SQLite DB, stubbed
   model, a seeded product with 01/03/12 signed, repo-docs pages, and four dossiers. Assert VD16's two
   facts.
2. Help (VD17): add the FAQ to `docs/help/roles-and-reviews.md` after `:263`; run
   `uv run python scripts/render_help_docs.py --write`.
3. `map/`:
   - `01-feature-map.md`: add **F25** after F24 (`:403`), with ADRs 0154/0235/0237, the files touched
     and the spec link.
   - `03-runtime-flows.md`: add the close-update flow after the U42 block (`:1572`) and one line at the
     closing-gate row (`:1304`): "→ `close-update` job (shipped only)". The flow names Review Note 16's two couplings.
   - `04-data-contracts.md`: `approvals.patch_data.close_proposal`; `repo_docs_pages` `origin=close` /
     `decisions/request-*`; `section_claim_checks` `arc42_section=09`.
   - `05-surface-map.md`: the `agent-cli close-update` job.
4. Flip the spec's Status line to `built` only if every criterion of `tasks/01`–`07` is recorded
   verified in the implementation log; otherwise name the unverified ones in it.

## Evaluation Criteria

1. `uv run pytest tests/test_close_update_leaves_other_closes_alone.py -q` prints `1 passed`.
2. `uv run python scripts/render_help_docs.py --check` exits 0, and the rendered page holds the new FAQ
   heading.
3. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Stop hook.
4. `grep -n "F25" docs/constitution/product/map/01-feature-map.md` returns the new row, and
   `grep -n "close-update" docs/constitution/product/map/0[345]-*.md` returns at least one line in each
   of the three files.
5. **Demo, watched by the owner** (contract row 11; Shown on app.vyomgrid.com, personalAgent; Walk:
   admin, one closed request).
   - The owner approves the closing go/no-go of a personalAgent request whose PR is merged.
   - After the `close-update` job finishes, Repo docs shows new versions only on the pages the job's
     printed `pages_rewritten` names, and every other page's version is unchanged.
   - A Decisions page for that request lists its design decisions.
   - The Inbox shows one sign-off card per brain section the job proposed, each with Before → After
     (and claim flags for 01/03/12).
   - The admin then closes a second request without shipping. No `close-update` job is created, and no
     repo-docs page, section or card changes.
   - Recorded as a row in request 05's **Checks and corrections** with the owner's words.
6. The owner runs `uv run pytest` once at the end and the count is recorded in the log (baseline 691;
   say so if it differs).

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| New test | `tests/test_close_update_leaves_other_closes_alone.py` | the suite | Criterion 1 |
| Help page | `docs/help/roles-and-reviews.md` | in-app Help | Criterion 2 |
| `map/` rows | `docs/constitution/product/map/01`–`05` | every session's reconcile | Criterion 4 |

**Failure:** a demo that shows a page changed outside `pages_rewritten`, or any change after the second
close, is a correction row (kind → the task that owns it), not a pass. **Docs to reconcile:** `docs/help/`,
`map/`, request 05's Steps table and Checks table, and the spec Status line.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Request 05 is accepted only by the
owner, after this demo and the U41/U42 parts of the Walk.
