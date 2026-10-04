# Task 01 — Remove the claim check from the agent, the close, setup, routes and store; drop the table

**Spec:** [phase-b/94](../spec-plan.md) · VD1–VD5 · session A (first half) · migration `0071`

## ⚠️ Before you start

- Read the spec's Problem table, VD1–VD5, *What stays unchanged* and Review Notes 2–7.
- Read [ADR 0254](../../../../../decisions/0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md). Do not re-open it.
- Read the `phase-b-implementation-log.md` index; spec 93 session A should be logged done.
- Use `trace_path(function_name="check_brain_claims", mode="calls")` and `search_code("brain_claims")` to confirm
  the caller list before deleting. The spec's table is the floor, not the ceiling.
- `tasks/02` follows in the same session. **Do not deploy between them.**
- No new test (K7). No commit (K8).

## Steps

1. Delete `agent_core/brain_claims.py` and `agent_core/prompts/brain_claims/`.
2. `agent_core/cli/onboard.py`: remove the `brain_claims` step at `:508-520` and at `:1090-1100`, and the error
   handling at `:532-535`. Make the exit code depend on `repo_docs_error` only (`:542`).
3. `agent_core/close_proposals.py`: remove the import (`:13`), `_CHECKED_SECTIONS` (`:21`) and the check
   (`:124-134`). Proposals no longer carry `claim_checks`. `agent_core/cli/close_update.py:318`: stop writing
   `claim_checks` into the card. `agent_core/cli/audit.py:200`: fix the docstring.
4. `agent_monitoring/api/_app.py`: remove `claim_checks` from the section read (`:2950-2978`) and delete the
   claim-actions route (`:2980-3093`). `agent_monitoring/api/_helpers.py:5277-5289`: stop copying marks on close
   approve.
5. Remove the four store functions from `db_sqlite.py`, `db_postgres.py` and their exports in `db.py`.
6. Add `agent_monitoring/migrations/versions/0071_drop_section_claim_checks.py` per VD2.
7. Remove the `brain_claims` key from `config/local.json` and `config/config.example.json`.
8. Delete `tests/test_brain_claims_leave_sections_alone.py`.
9. Append a short implementation-log entry for this half (criteria results).

## Evaluation Criteria

1. `grep -rn "brain_claims\|claim_checks\|section_claim_check\|claim-actions" agent_core agent_monitoring/api agent_monitoring/db*.py config tests`
   prints nothing (Review Note 6).
2. Migration round trip on a scratch SQLite DB: `upgrade head` leaves no `section_claim_checks` table
   (`sqlite3 db ".tables"`); `downgrade -1` brings back the table with 0069's columns (`PRAGMA table_info`);
   `upgrade head` again succeeds. Paste the three outputs.
3. **No stale signatures (VD4).** On a scratch DB with 3 ratified sections and claim-check rows, the count of
   `status = 'ratified'` sections is equal before and after `upgrade head`.
4. **Setup still works (Review Note 3).** `agent-cli onboard-repo` on a scratch copy of a fixture checkout with a
   stub model exits 0. Its progress output has no `brain_claims` step and repo docs pages are written.
5. `python3 -c "from agent_core.close_proposals import CANDIDATE_SECTIONS;print(CANDIDATE_SECTIONS)"` prints
   `('01', '03', '12', '02', '04', '06', '08')`.
6. `TestClient` `GET /api/products/{id}/baseline/03` → 200, keys equal to before minus `claim_checks`.
   `POST …/baseline/03/claim-actions` → 404 or 405.
7. A stub close-update run opens a card whose `close_proposal` has no `claim_checks` key (Review Note 2).
8. `uv run python -m py_compile` on every changed `.py` file exits 0.
9. Targeted existing tests, end of session: run `grep -rl "close_proposals\|close_update\|onboard\|baseline" tests`
   and then `uv run pytest <those files> -q`. All pass; record the line.

## Close the loop

- `tasks/02` reconciles map rows and help. This half's log entry records the criteria only.
