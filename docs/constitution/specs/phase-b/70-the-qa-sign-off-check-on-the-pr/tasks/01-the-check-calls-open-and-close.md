# Task 01 — The check calls, opened by the draft, closed by signing or sending back

**Spec:** [phase-b/70](../spec-plan.md) · **ADR:** [0207](../../../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) · **Session:** A (first of two) · **Depends on:** U18 (phase-b/68) built · **Migration:** none

## ⚠️ Before you start

1. **U18 is built.** `agent_core/cli/qe_draft.py::cmd_qe_draft` exists, and its log entry says
   so. If it does not exist, stop: this task has nothing to open the check from.
2. **Read ADR 0207 in full.** These points are decided and not open for a build session:
   - **The block is a GitHub check run named exactly `VyomGrid · QA sign-off`.** Not a commit
     status, and not an app-only marker.
   - **No GitHub call in a request path.** The sign route and the decision path only enqueue a
     `qa-check` job (VD4).
   - **Only QA dossiers get a check**, and the check opens even when the draft fails.
   - **A `403` never fails the draft**, and there is no fallback credential.
3. Read this spec's VD1–VD7 and Review Notes 1–4.
4. Read the code this task changes:
   - `agent_core/integrations/github_api.py` (all of it; it is short);
   - `agent_core/cli/qe_draft.py` (U18);
   - `agent_core/cli/impact.py`, which shows a hosted job minting a token;
   - `_app.py::api_sign_packet` (~line 4834);
   - `_helpers.py`: `resolve_approval_decision` (~line 5563), `enqueue_audit_job` (~line 3268),
     `merge_dossier_meta` (~line 1676) and `dossier_required_personas` (~line 1595).
5. **Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. Record the count.
   Add no new tests (K7).

## Steps

1. **The GitHub calls** (VD1, VD2). Add `QA_CHECK_NAME`, `GitHubPermissionMissing`,
   `create_check_run` and `update_check_run` to `github_api.py`, using `_api_headers`.
2. **Open in `qe-draft`** (VD3). At the end of `cmd_qe_draft`, on success or failure, when the
   dossier ratifies `qa_test_owner`: mint the token, get the PR head sha, open the check, and merge
   the id into `qa_check_runs`. Catch `GitHubPermissionMissing` and write `qa_check_error` (VD7).
   Catch any other exception the same way. The draft's own outcome and exit code are unchanged.
3. **The `qa-check` job** (VD4). Add `agent_core/cli/qa_check.py::cmd_qa_check`, registered in
   `_main.py` with `--org-id`, `--dossier-id`, `--outcome {success,action_required}` and
   `--reason` (optional). It records a run with `action="qa-check"`. Add
   `_helpers.enqueue_qa_check_job`.
4. **The close points** (VD5). Enqueue `success` from `api_sign_packet` for a dossier
   `test_plan`. Enqueue `action_required` from `resolve_approval_decision` for a `test_coverage`
   gate on reject, kill or recycle. Wrap both in `try/except`.
5. **§10 shows the failure.** Where `_test_coverage_test_plan`'s result is attached to §10, also
   attach `qa_check_error` from dossier meta when it is present.
6. **Map rows.** `map/03`: the open and close flow. `map/05`: the new side effects of
   `POST /api/packets/{id}/sign` and of the decision route. `map/02`: the new `cli/qa_check.py`
   module and any lazy import.

## Evaluation Criteria

1. **The route stays fast.** `grep -rn "create_check_run\|update_check_run" agent_monitoring/`
   returns 0 matches.
2. **Opened by the draft.** Run `uv run agent-cli qe-draft …` against a temp DB with the LLM and
   the GitHub client stubbed (record the calls). For a QA dossier, paste the recorded
   `create_check_run` call with `name == "VyomGrid · QA sign-off"` and `status ==
   "in_progress"`, and the dossier meta holding `qa_check_runs`. Repeat with the LLM stub raising
   an exception: the check still opens, with the error text as its summary. For a non-QA dossier,
   no check call is made (paste the empty call log).
3. **A 403 does not fail the draft.** With the GitHub stub raising a 403 on check creation, the
   draft run is `succeeded`, a draft `test_plan` exists, and the meta carries `qa_check_error`
   containing `Checks: write` (paste all three).
4. **Closed by signing.** Sign the draft through `POST /api/packets/{id}/sign` on a local `serve`.
   The response is 200 and one `qa-check` job is queued with `--outcome success`. Running it with
   the stub records one `update_check_run` call with `conclusion == "success"` on the current head
   sha. A second sign attempt does not queue a second job while the first is queued.
5. **Closed by a send-back.** Reject the `test_coverage` gate with a reason. One `qa-check` job
   is queued with `--outcome action_required`, and running it records `conclusion ==
   "action_required"` with the reason in the summary.
6. **A new head re-creates.** With the stub returning a head sha different from the stored run's,
   `update_check_run` records a `create_check_run` on the new sha (paste it).
7. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file.
