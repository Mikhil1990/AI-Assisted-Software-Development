# Task 01 — Pending questions per request, and the build record on the server and in the digest

**Spec:** [phase-b/93](../spec-plan.md) · VD2, VD3, VD4, VD7 · session A · no migration

## ⚠️ Before you start

- Read the spec's Start here, VD1–VD4, VD7, *What stays unchanged* and Review Notes 1–4, 8, 9.
- Read [ADR 0252](../../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §5 and §7, and ADR 0188's Decision section.
- Read the last two `direction-wedge.md` entries and the `phase-b-implementation-log.md` index. Spec 92 should be
  logged done; this task does not need it to run.
- `uv` PATH workaround if needed: `export PATH=/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin:$PATH`.
- Graph first (`search_graph` with `limit`, `get_code_snippet`, `trace_path`). No CLI re-index (N2).
- Every store read must work on both backends (`db_sqlite.py` and `db_postgres.py`). No new test (K7). No commit (K8).

## Steps

1. `agent_monitoring/plan_submissions.py::ready_work` (`:704-850`): add `asked_pending` per VD2. Reuse the
   `asked_by` match of `answered_questions` (`:823-841`). Fix the docstring of `waiting_on_questions` (`:719-720`)
   to say what the code does (filters on `assigned_to`). Do not change that key's behaviour.
2. `agent_monitoring/api/_helpers.py`: add the `BuildRecord` pydantic model with VD3's fields and bounds, and an
   optional `build_record: Optional[BuildRecord]` on `RunIngestRequest` (`:675-702`).
3. `agent_monitoring/api/_app.py` runs ingest (`:2557-2569`): when `action` is in `FEATURE_BUILD_ACTIONS` and
   `build_record` is set, store it at `snapshot["feature_build"]["build_record"]`. Validate `code_ref` present for
   `wrong` (422 naming `evidence_results[i].code_ref`).
4. `_assemble_decision_record` (`_helpers.py:8024`): add `build_records` per VD4 (latest `succeeded` feature-build
   run per repo for the dossier, read through the existing context-snapshot read used by `_build_run_report_text`,
   `:5351`). Add the evidence quotes from the dossier's signed `feature_spec` payload `evidence.items` by id.
5. `agent_core/agents/session_digest.py::_decision_record_section` (`:159`): render `### Build record — <repo>`
   per VD4. Nothing when `build_records` is empty.
6. `agent_core/cli/reporting.py` and `agent_core/cli/_main.py` (`:919-964`): `report-run --build-record <path>`
   per VD7.
7. Reconcile the `docs_sync` sections: map/04 (`POST /api/runs` body, `ready-work` response, the digest decision
   record) and map/05 (the CLI flag).
8. Append the implementation-log entry.

## Evaluation Criteria

1. **Pending.** On a scratch SQLite DB with one open `planning_question` asked by user A on dossier D (assigned to
   B) and one answered one, `ready_work` for A returns `asked_pending` with exactly 1 entry (dossier D, assignee B).
   For B, `asked_pending` is `[]`. Paste both.
2. **Old keys unchanged (Review Note 1).** On the same DB, the five existing keys of `ready_work` for A and B are
   equal before and after the change (dump `json.dumps(sorted-key)` before/after; `diff` is empty).
3. **Ingest.** `TestClient` `POST /api/runs` with action `feature-build`, `dossier_id` D, and a build record (2
   answers, 3 results incl. one `wrong` with `code_ref`, 2 changes) → 202/200. The snapshot holds
   `feature_build.build_record` equal to the sent object.
4. **Bounds (Review Note 9).** A `wrong` result without `code_ref` → 422 naming the field. 201 `changed` items → 422.
5. **No record, same as before.** A body without `build_record` stores the same snapshot as on `HEAD` for the same
   input.
6. **Digest.** A Stage 1 digest for D (scratch DB, two repos with one build run each) has two
   `### Build record — <repo>` headings, the `wrong` line shows its id, quote, `code_ref` and note. Paste the
   section.
7. **No build, no change.** A dossier with no native build: digest markdown byte-identical before/after (compare
   the hashes).
8. **CLI.** `agent-cli report-run ... --build-record bad.json` (a JSON list) exits 2 and sends nothing (spool file
   size unchanged). A valid file reaches the server (stubbed `hosted_client`).
9. **Scope.** `git diff --stat` lists none of: `agent_monitoring/frontend/`, `agent_core/cli/close_update.py`,
   `agent_core/close_proposals.py`.
10. `uv run python -m py_compile` on every changed `.py` file exits 0.
11. Targeted existing tests, end of session: run `grep -rl "ready_work\|session_digest\|report_run\|RunIngestRequest\|api/runs" tests`
    and then `uv run pytest <those files> -q`. All pass; record the line.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (stream `agent-context`).
- map/04 and map/05 rows updated.
