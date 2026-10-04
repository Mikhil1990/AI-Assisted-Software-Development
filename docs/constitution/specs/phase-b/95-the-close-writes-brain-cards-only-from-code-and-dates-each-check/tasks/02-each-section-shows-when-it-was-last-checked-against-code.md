# Task 02 — Each brain section shows when it was last checked against code

**Spec:** [phase-b/95](../spec-plan.md) · VD5–VD7 · session B · migration `0072`

## ⚠️ Before you start

- `tasks/01` must be logged done with every criterion verified.
- Read the spec's VD5–VD7 and Review Notes 5, 6.
- The date is metadata. Setting it must not change text, version, hash, status, signature or `updated_at`.
- Both backends. No new test (K7). No commit, no deploy (K8).

## Steps

1. Add `agent_monitoring/migrations/versions/0072_section_code_checked_at.py`: add nullable
   `baseline_sections.code_checked_at`; the downgrade drops it. `down_revision = "0071_drop_section_claim_checks"`.
2. Add `set_section_code_checked_at` to `db_sqlite.py` and `db_postgres.py`, export it from `db.py` (VD6). Make
   the section read functions return the column.
3. `agent_core/cli/close_update.py`: at a shipped close, set the date for every section that is a `ref` of any
   `evidence_results` entry (VD6). Print `code_checked: [<sections>]`.
4. The section read routes (`agent_monitoring/api/_app.py:2917` region, and the product sections list the SPA
   uses) return `code_checked_at`.
5. `pages/product/sections.tsx` and the section sign-off card in `Approvals.tsx`: show VD7's two strings
   (`copy.ts`).
6. Help: in the doc that explains brain sections (find it with `grep -rln "product brain" docs/help/*.md`), add one
   paragraph on what "Not checked against code since <date>" means and what sets it. Run
   `uv run python scripts/render_help_docs.py`.
7. map/04 (`baseline_sections` row) and map/05 (section surfaces).
8. Flip the spec-plan `**Status:**` line (`partial` with the not-verified list, or `built`). Run
   `uv run python scripts/spec_status_rollup.py`.
9. Append the implementation-log entry.

## Evaluation Criteria

1. Migration round trip on a scratch SQLite DB: `upgrade head` adds the column (`PRAGMA table_info(baseline_sections)`),
   `downgrade -1` removes it, `upgrade head` adds it again. Paste the outputs.
2. **Set at close.** A stub close whose build record has results for E1 (§03, confirmed) and E2 (§12, wrong) sets
   `code_checked_at` on §03 and §12 only (Review Note 6). The job output prints `code_checked: ['03', '12']`.
3. **Metadata only (Review Note 5).** For §03, `version`, `content_hash`, `status`, `ratified_against_version`,
   `ratified_by`, `ratified_at` and `updated_at` are byte-equal before and after. Paste both rows.
4. `TestClient` section read returns `code_checked_at` (string for §03, `null` for §01).
5. `npm run build` exits 0. On a local stack, the Product page shows "Not checked against code since <date>" on §03
   and "Never checked against code" on §01 (Playwright or a screenshot).
6. The Inbox still shows one row per request (ADR 0211): open the Inbox on the same local stack, with the §12 card
   open, and count one row for the request.
7. `uv run python scripts/render_help_docs.py --check` and `uv run python scripts/spec_status_rollup.py --check`
   exit 0.
8. Targeted existing tests, end of session: run `grep -rl "baseline_section\|close_update" tests` and then
   `uv run pytest <those files> -q`. All pass; record the line.
9. **Owner demo.** After the owner's deploy and plugin release: a real request built with the skill and closed.
   Its brain cards are labelled, and the tested sections show the date. Waits for the owner; record as not
   verified until then.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md`.
- map/04 and map/05 updated; help re-rendered.
- Spec Status flipped and the rollup run.
