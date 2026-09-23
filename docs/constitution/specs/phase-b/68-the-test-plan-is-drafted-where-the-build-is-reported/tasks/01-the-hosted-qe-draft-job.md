# Task 01 — The hosted `qe-draft` job, triggered by the build report

**Spec:** [phase-b/68](../spec-plan.md) · **ADR:** [0202](../../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md) §1–§4 · **Depends on:** U17 built · **Migration:** none

## ⚠️ Before you start

1. **Read ADR 0202 in full.** These points are decided and not open for a build session:
   - **The only place the draft is written is the hosted job.** Delete the QE block from
     `cmd_build`. Do not keep it behind a flag, and do not add "local mode".
   - **The ingest route only enqueues.** No GitHub call, no clone and no model call runs in the
     request path (ADR 0059).
   - **Every write uses the job's `--org-id`.** Nothing may read `tenant_id` from a packet, and
     nothing may use `"local"`.
2. Read the spec's Verified Decisions VD1–VD7 and Review Notes 1–4.
3. Read the code this task changes:
   - `_app.py::api_ingest_run`;
   - `_helpers.py::enqueue_audit_job`, which is the shape to copy;
   - `agent_core/cli/audit.py::cmd_audit`, the pattern for the hosted clone
     (`per_run_checkout`);
   - `agent_core/cli/plan_build.py`, the QE block from about line 850 to 950, which moves out;
   - `agent_core/cli/impact.py`, which shows how a hosted job mints a GitHub token and reads a PR
     diff;
   - `_helpers.py::_test_coverage_test_plan`, which is the marker reader.
4. **Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. Record the count
   and state any difference before your first edit. Add no new tests (K7).

## Steps

1. **`agent-cli qe-draft`.** Add a new module `agent_core/cli/qe_draft.py` with
   `cmd_qe_draft(args)`, registered in `_main.py` with the flags `--org-id`, `--dossier-id` and
   `--run-id`, all required. It runs these steps:
   1. Load the reporting run and the dossier, both scoped to the org. Pick the repo connection
      as described in VD4.
   2. Mint the token through `git_credentials.resolve_git_credential`, then call
      `fetch_pr_diff_via_api(token, owner, repo, run.pr_number)`.
   3. Read the dossier's admitted `feature_spec` payload, which is the signed packet for the
      dossier. Read the brief and `_compose_feature_brief_log` (VD3), and pass them as
      `{"brief", "log"}`.
   4. Inside `per_run_checkout(org_id, connection_id)`, compute `list_test_layout(clone)`.
   5. Apply the skip-if-exists guard: skip when a draft `test_plan` already exists for the
      dossier and none of its versions was sent back. Print `{"skipped": "..."}` and exit with
      code 0.
   6. Make one call, `QeAgent(build_llm_client(load_config(clone, agent="qa_engineering"))).draft(...)`.
   7. Write the packet (`producer="agent"`, `produced_by="qe"`, payload `cases`,
      `coverage_notes`, `plain_summary`) with `create_packet`, or `supersede_packet` when a
      draft was sent back. Append to the brief with `append_dossier_feature_brief(conn, org_id,
      dossier_id, {"gate": "test_coverage", "text": ...})`.
   8. Record a start and a finish with `start_run_record` / `finish_run_record`, as in VD6. Any
      exception during steps 2–7 marks the run failed with the error text, writes no packet and
      exits with code 1 (fail open, ADR 0201 §1).
2. **Enqueue.** Add `_helpers.enqueue_qe_draft_job` as specified in VD2, and call it from
   `api_ingest_run` under the VD1 condition. Wrap the call in `try/except`: if the enqueue
   fails, log it and set `"qe_draft": "enqueue failed: …"` in the response. The ingest itself
   never fails because of it.
3. **Remove the QE block from `cmd_build`** (VD5). Delete the `will_write` check, the draft, the
   packet write, the brief append, the PR-body note and `FeatureBuildResult.test_plan_error`
   (`context_bus.py:237`). Keep the `qa_ratified` backstop at the merge gate. Drop the `QeAgent`
   import from `plan_build.py`. Update the `qa_engineering.py` module docstring, which says
   "the caller (`cmd_build`) decides fail-open", so that it names `cmd_qe_draft`.
4. **The marker reader.** In `_test_coverage_test_plan`, when there is no packet, read the
   newest `qe-draft` run for the dossier (`list_runs(conn, org_id, limit=…)` filtered by
   `action == "qe-draft" and dossier_id == dossier["id"]`). If it `failed`, return
   `{"test_plan_error": run["error"]}`. Remove the old join that matched a `build` run by PR
   number (F7).
5. **Docs reconcile.** Update these five places:
   - `map/03`: R4 rows 7a/7b move from `cmd_build` to the `qe-draft` job;
   - `map/02`: a row for `cli/qe_draft.py`, with the lazy `_helpers` import listed as sanctioned;
   - `map/05`: the `POST /api/runs` side effect;
   - `docs/architecture/blocks/`: the QE row's call site;
   - `feature-build/SKILL.md`: one sentence (VD7), then run `uv run python
     scripts/render_agent_rules.py --check`.

## Evaluation Criteria

1. **One drafting path.** `grep -rn "QeAgent" agent_core/ agent_monitoring/ | grep -v tests/`
   matches only `agents/qa_engineering.py` and `cli/qe_draft.py`.
   `grep -n "test_plan_error" agent_core/cli/plan_build.py agent_core/context/context_bus.py`
   returns 0 matches.
2. **The trigger.** Run a local `serve` with a seeded dossier that ratifies `qa_test_owner`.
   `curl -X POST /api/runs` with `{"action":"feature-build","status":"succeeded","pr_number":N,
   "dossier_id":D,...}` returns 201 with a `qe_draft_job_id`, and `db.list_jobs(conn, org,
   status="queued")` holds exactly one `qe-draft` job whose argv carries `--dossier-id D`.
   Posting the same body again returns the same job id (paste both responses). A dossier without
   QA returns `"qe_draft": "<reason>"` and queues no job.
3. **The job writes under the job's org.** Run `uv run agent-cli qe-draft --org-id <org>
   --dossier-id D --run-id R` against a stub LLM (the U17 scratch harness, a temp DB) with the
   diff fetch stubbed. Paste the DB rows showing one draft `test_plan` with `tenant_id == <org>`
   and `produced_by == "qe"`, one brief append, and a `qe-draft` run with status `succeeded`.
   Paste `SELECT count(*) FROM packets WHERE tenant_id='local'` returning 0.
4. **Fail open, and the marker is visible.** Run the same with the LLM stub raising an
   exception. The exit code is 1, no packet exists, and the `qe-draft` run is `failed` with the
   error text. `_test_coverage_test_plan(conn, org, dossier)` returns that text as
   `test_plan_error` (paste it).
5. **The route stays fast.** `api_ingest_run` imports nothing from
   `agent_core.integrations.github_api` or `agent_core.agents`.
   `grep -n "fetch_pr_diff\|QeAgent\|per_run_checkout" agent_monitoring/api/_app.py` returns 0
   matches.
6. **Nothing else moved.** The `uv run pytest` count equals the baseline. If a U17 `cmd_build`
   test asserted the removed block, record that test's name and update its expectation only
   (K7: no new tests). `git status` shows no migration file.
