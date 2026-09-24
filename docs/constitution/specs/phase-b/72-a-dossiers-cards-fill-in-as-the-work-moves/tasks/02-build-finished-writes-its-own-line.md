# Task 02 — Build finished writes its own line, independent of the QE side effect

**Spec:** [phase-b/72](../spec-plan.md) · **ADR:** [0210](../../../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)
§4 (build-finished half) · **Session:** A (stream `agent-context`) · **Depends on:** nothing (can
run before or after `tasks/01`) · **Migration:** none · **Server only**

## ⚠️ Before you start

1. **Read ADR 0210 §4's build-finished paragraph.** Decided, not open for this session:
   - the append is **independent** of the existing `qa_test_owner`/`qe-draft` enqueue — it runs
     whenever the run is a terminal `build`/`feature-build` report with a `dossier_id`, whether or
     not it ratifies anything;
   - no new call, no new route — this rides inside `api_ingest_run`'s existing terminal-report
     handling;
   - the text is composed deterministically from the report body already on hand — no LLM call.
2. Read `agent_monitoring/api/_app.py`'s `api_ingest_run` (the U18 side effect block, ~lines
   2356–2447) and `_helpers.py::_append_gate_question_brief` (~4841–4866) as the shape to mirror:
   best-effort, try/except, logged and swallowed.
3. **Baseline:** record `uv run pytest`'s passing count before your first edit.

## Steps

1. In `api_ingest_run`, immediately after the existing `dossier_id`/`packet_id` org-ownership check
   already resolves the dossier for a `build`/`feature-build` action, add one best-effort call:
   `db.append_dossier_feature_brief(conn, org_id, dossier_id, {"gate": "build_finished", "text":
   f"Build {status} for PR #{pr_number}." if pr_number else f"Build {status}."})`, wrapped in
   `try/except Exception` that logs a warning and never raises — this must run for both
   `succeeded` and `failed` terminal statuses, not only `succeeded`.
2. This call must **not** be conditioned on whether the run ratifies `qa_test_owner` or on whether
   the existing `qe-draft` enqueue succeeds — it is its own moment, and both may fire independently
   on the same request.
3. Do not touch the existing `qe_draft_job_id`/`qe_draft` response fields or the enqueue logic
   itself.

## Evaluation Criteria

1. **The append fires on both outcomes.** A test (or a manual `POST /api/runs` against a local
   server) with `action=build`, `status=succeeded`, a `dossier_id`, and a `pr_number` results in a
   `build_finished` entry in that dossier's `feature_brief_log`; repeating with `status=failed`
   also results in a `build_finished` entry.
2. **It fires independently of `qa_test_owner`.** A dossier whose `qa_test_owner` gate is not the
   live step still receives the `build_finished` append (verified by inspecting
   `feature_brief_json` directly, not only the response body).
3. **No LLM client is touched.** `git diff agent_monitoring/api/_app.py agent_monitoring/api/_helpers.py`
   for this task introduces no import of, or call into, any `LLMClient`.
4. **Best-effort.** A forced exception from `append_dossier_feature_brief` (e.g. a temporarily
   broken `dossier_id`) does not change `api_ingest_run`'s response status or its existing
   `qe_draft`/`qe_draft_job_id` fields.
5. **`uv run pytest`** passes at the baseline count recorded above, or higher if a test was added
   (K7: none required by this task).
6. **`git status` shows no migration file** and no change outside `agent_monitoring/api/`.
