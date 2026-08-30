# Task 01 — the gate: worker parks, decision publishes

**Spec:** [phase-b/28](../spec-plan.md) · **Unit:** R11 · **Stream:** `deployment` · **Mode B**
**State:** ✅ built 2026-08-31 · pytest 272 → 280

---

## ⚠️ Before you start

- Read the spec plan's **§Start here**, **§Review Notes** (all 8), and **§Functional Behavior** in
  full. The Review Notes each pass a naive reading of the criteria.
- The product shape is **closed** by [ADR 0064](../../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md).
  Do **not** re-open: comment-vs-check (comment only), assigned-vs-unassigned (unassigned),
  block-merge-or-not (never), post-before-or-after-decision (after only).
- Record the baseline first: `uv sync --extra dev --extra monitoring && uv run pytest` → expect
  **272 passed**. Say so if it differs.
- **No Alembic migration.** New `approvals.type` value only; assessment in the existing
  `patch_data` column. If you think you need a column — **stop and raise it** (it changes the
  D2/D3 collision picture).
- **Scope is `run_model_b_pr_pipeline` only.** Do not touch `cmd_plan`, the ADO path, the push
  fan-out, `agent-cli review`, or `PRReviewAgent`.
- The template for step 4 is `agent_monitoring/api.py::_approve_feature_spec_build_approval` —
  read it before writing `_approve_pr_review`.
- The template for step 2's approval creation is `agent_core/cli.py::_patch_approval_sink`
  (`monitoring_db.get_connection()` → `create_*_approval` → `notify_approval_created`).
- K7: the test additions in step 7 are **approved at synthesis** — write them, don't ask again.

---

## Steps

1. **`db_sqlite.py` + `db_postgres.py` — `create_pr_review_approval`.** Copy `create_patch_approval`
   exactly, changing the `type` literal to `'pr_review'` and adding a `pr_url` parameter:
   ```python
   def create_pr_review_approval(conn, run_id: str, pr_url: str, review_data_json: str) -> str:
       approval_id = str(uuid.uuid4())
       conn.execute(
           """INSERT INTO approvals (id, run_id, type, status, pr_url, reason, patch_data,
                created_at, resolved_at, tenant_id, persona, assigned_to)
              VALUES (?, ?, 'pr_review', 'pending', ?, NULL, ?, ?, NULL, ?, NULL, NULL)""",
           (approval_id, run_id, pr_url, review_data_json, _now(), _run_tenant_id(conn, run_id)),
       )
       conn.commit()
       return approval_id
   ```
   Postgres: `%s` placeholders, `with conn.cursor()`. Re-export `create_pr_review_approval` from
   **both** blocks in `db.py` (alphabetical — after `create_patch_approval`).

2. **`agent_core/pipeline.py::run_model_b_pr_pipeline` — replace the comment tail.** After
   `report = run_change_impact_pipeline(...)` and the `with temp_dir:` block, **delete**
   `upsert_sticky_pr_comment(...)` + `comment_action` + the `comment_action=` kwarg on
   `complete_run`. Instead:
   ```python
   from agent_monitoring import db as monitoring_db
   payload = json.dumps({
       "repo_full_name": repo_full_name, "pr_number": pr_number,
       "tenant_id": tenant_config.tenant_id, "action": action,
       "run_id": run_record.run_id, "report": report,
   })
   pr_url = f"https://github.com/{repo_full_name}/pull/{pr_number}"
   conn = monitoring_db.get_connection()
   try:
       approval_id = monitoring_db.create_pr_review_approval(conn, run_record.run_id, pr_url, payload)
   finally:
       conn.close()
   from agent_monitoring.notifications import notify_approval_created
   notify_approval_created("pr_review", run_record.run_id, detail=f"Approval ID: {approval_id}")
   history_engine.complete_run(run_record.run_id, status="success", report=report)
   return {"status": "queued_for_review", "approval_id": approval_id,
           "run_id": run_record.run_id, "message": f"Change Impact posted for review — {repo_full_name} PR #{pr_number}"}
   ```
   The `if not modified_files:` short-circuit (run `skipped`, `{"status": "ignored"}`) is
   **unchanged** — no approval for an empty PR.

3. **`agent_core/pipeline.py::run_model_b_pr_publish` + `agent_core/cli.py::cmd_impact_pr_publish`.**
   - `run_model_b_pr_publish(tenant_config, *, repo_full_name, pr_number, decision, report, reason=None, github_app_id, github_app_private_key)` — the token-exchange block lifted verbatim from
     `run_model_b_pr_pipeline` (steps up to `get_installation_token`), then build the body and
     `upsert_sticky_pr_comment(token, owner, repo_name, pr_number, body)` **once**.
     - `decision == "approve"`: `body = "## ✅ Change Impact — reviewed and approved\n\n" + report`
     - `decision == "reject"`: `body = "\n".join([...ADR 0013 blocking lines..., f"**Reason:** {reason}", "", "---", "", report])` — copy the blocking-comment lines from
       `agent_monitoring/api.py::reject_approval` (~L908–915) so the wording matches.
   - `cmd_impact_pr_publish(args)`: `monitoring_db.get_connection()`; the approval must be looked up
     org-scoped — read `tenant_id` from the approval's `patch_data` after an unscoped
     `SELECT ... WHERE id = ?` **or** pass `--tenant-id` through (prefer reading `patch_data`, one
     arg fewer). `TenantRegistry.lookup_by_tenant_id(tenant_id)` (as `cmd_impact_pr` does), then
     `run_model_b_pr_publish(...)`. Non-zero exit on any exception (visible failed job).
   - `add_parser("impact-pr-publish", ...)`: `--approval-id` (required),
     `--decision` (`choices=["approve", "reject"]`, required). No other args, no credentials.

4. **`agent_monitoring/api.py::approve_approval` — `pr_review` branch.** Add, next to the other
   `if approval["type"] == ...` checks (~L840):
   ```python
   if approval["type"] == "pr_review":
       return _approve_pr_review(conn, approval, org_id, resolved_by)
   ```
   `_approve_pr_review` mirrors `_approve_feature_spec_build_approval`:
   ```python
   def _approve_pr_review(conn, approval, org_id, resolved_by):
       from agent_core.orchestrator import enqueue_job
       try:
           job_id = enqueue_job("impact-pr-publish",
                                ["--approval-id", approval["id"], "--decision", "approve"], org_id)
       except Exception as exc:
           db.resolve_approval(conn, approval["id"], status="enqueue_failed",
                               reason=str(exc), resolved_by=resolved_by)
           if approval["run_id"]:
               db.record_run_complete(conn, approval["run_id"], status="failed", error=str(exc))
           return db.get_approval(conn, org_id, approval["id"])
       db.resolve_approval(conn, approval["id"], status="approved",
                           resolved_by=resolved_by, job_id=job_id)
       return db.get_approval(conn, org_id, approval["id"])
   ```

5. **`agent_monitoring/api.py::reject_approval` — `pr_review` branch.** Add a dedicated branch
   **before** the generic `gh pr comment` fallthrough (~L873, alongside the
   `code_correction_patch` group or as its own `if`):
   ```python
   if approval["type"] == "pr_review":
       from agent_core.orchestrator import enqueue_job
       db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by)
       if approval["run_id"]:
           db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
       try:
           enqueue_job("impact-pr-publish",
                       ["--approval-id", approval_id, "--decision", "reject"], org_id)
       except Exception:
           logger.exception("impact-pr-publish enqueue failed for rejected pr_review %s", approval_id)
       return db.get_approval(conn, org_id, approval_id)
   ```
   The empty-reason `400` is already enforced at the top of `reject_approval` — do not duplicate.
   **Do not** send `pr_review` down the `_run_gh(["pr", "comment", ...])` path.

6. **`agent_monitoring/notifications.py` — accept `"pr_review"`.** Find the type→copy map
   `notify_approval_created` keys on (the one that already lists `code_correction_patch`,
   `feature_spec_build`, …) and add a `"pr_review"` entry: subject/summary along the lines of
   *"Change Impact review ready — approve to post to the PR"*. If the function tolerates an
   unknown type gracefully, still add the entry so the inbox copy reads well.

7. **Tests** (`tests/` — new file `tests/agent_monitoring/test_pr_review_gate.py` and/or additions
   to `tests/agent_core/test_pipeline*.py`; K7 granted):
   - **`run_model_b_pr_pipeline` parks, posts nothing.** Stub `get_installation_token`,
     `fetch_pr_diff_via_api` (return a non-empty diff + modified files), the PU/CIA agents (return
     a canned `report`), and `upsert_sticky_pr_comment` (a `MagicMock`). Call the pipeline against
     a real SQLite monitoring DB. Assert: `upsert_sticky_pr_comment` **not called**; one
     `approvals` row `type="pr_review"`, `status="pending"`, `persona is None`,
     `assigned_to is None`, `json.loads(patch_data)["report"] == report`; the run row
     `status="success"`.
   - **approve → publish job.** Seed that approval, mint an org-member PAT, `POST
     /api/approvals/{id}/approve` → `200`; approval `approved`; exactly one `jobs` row
     `action="impact-pr-publish"` with `--decision approve` in its argv.
   - **reject with reason → publish job.** `POST .../reject` `{reason: "regression risk"}` →
     approval `rejected`, run `rejected`, one `impact-pr-publish` job with `--decision reject`.
   - **reject without reason → `400`** (existing guard, assert it still holds for `pr_review`).
   - **`run_model_b_pr_publish` bodies.** With `upsert_sticky_pr_comment` stubbed: `decision="approve"`
     → called once, body starts with the approved header and contains `report`; `decision="reject"`
     with `reason="x"` → body contains the blocking header, `**Reason:** x`, and `report`.
   - **`enqueue_failed`.** Monkeypatch `enqueue_job` to raise → approval `enqueue_failed`, run `failed`.

8. **Sanity:** `grep -rn "Check Run\|check-run\|commit status\|create_check\|/statuses/" agent_core/ agent_monitoring/` over the diff → nothing new. `alembic heads` unchanged from baseline.

---

## Evaluation Criteria (measured)

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` → `272 passed` before first edit (or the real number, stated) |
| 2 | Worker parks, no comment | test: `upsert_sticky_pr_comment` asserted **0 calls**; one `pr_review` `pending` approval with the assessment in `patch_data`; run `success` |
| 3 | Unassigned | that approval row has `persona IS NULL` and `assigned_to IS NULL`; `GET /api/approvals` as any org member returns it |
| 4 | Approve enqueues publish | `POST /approve` → approval `approved`; exactly one `jobs` row `action="impact-pr-publish"`, argv contains `--decision`, `approve` |
| 5 | Reject enqueues publish | `POST /reject {reason}` → approval `rejected`, run `rejected`, one `impact-pr-publish` job `--decision reject`; `POST /reject` empty reason → `400` |
| 6 | Publish bodies | `run_model_b_pr_publish` calls `upsert_sticky_pr_comment` once; approve body = approved header + report; reject body = ADR 0013 blocking lines + `**Reason:**` + report |
| 7 | No migration | `alembic heads` identical to baseline; no file under `agent_monitoring/migrations/versions/` added |
| 8 | No merge-block surface | grep for Check Run / commit-status / statuses API in the diff → nothing |
| 9 | Suite | `uv run pytest` ≥ baseline + the new tests, 0 failed; report before/after |

---

## Result (2026-08-31)

All 9 criteria met. `pytest 272 → 280` (`tests/agent_monitoring/test_pr_review_gate.py`, 8 tests).

**Deviation from the plan (step 2), agreed by construction, not a scope change:** the `pr_review`
approval is **not** created inside `pipeline.run_model_b_pr_pipeline` — that would add a
`agent_core/pipeline.py → agent_monitoring` import edge not in `map/02` (a K1 seam). Instead the
pipeline returns `{"status": "queued_for_review", "report": …, "details": {...}}` and
`cli.cmd_impact_pr` opens the approval via `monitoring_db.create_pr_review_approval` +
`notify_approval_created` — `cli.py` already owns the monitoring-DB dependency for this flow
(`_patch_approval_sink`, `cmd_auto_persona_decision`). No new module edge; no ADR needed. The
pipeline test drives `cmd_impact_pr` end-to-end rather than the pipeline function directly.

- `create_pr_review_approval(conn, run_id, pr_url, review_data_json)` — `db_sqlite.py` +
  `db_postgres.py` (copy of `create_patch_approval`, `type='pr_review'`, `persona`/`assigned_to`
  NULL), re-exported from both `db.py` blocks.
- `pipeline.run_model_b_pr_pipeline` tail: `upsert_sticky_pr_comment` + `comment_action` removed;
  returns `queued_for_review` + `report`. `_model_b_installation_token` extracted (shared with the
  publish path). `run_model_b_pr_publish` + `_pr_review_comment_body` + `_PR_REVIEW_APPROVED_HEADER`
  added.
- `cli.cmd_impact_pr` opens the gate on `queued_for_review`; `cmd_impact_pr_publish` +
  `add_parser("impact-pr-publish")` (`--approval-id`, `--decision {approve,reject}`, `--tenant-id`).
- `api._approve_pr_review` (mirrors `_approve_feature_spec_build_approval`, `enqueue_failed`
  handled) + `reject_approval` `pr_review` branch (records `rejected`, marks run `rejected`,
  enqueues `impact-pr-publish --decision reject`; **not** the `_run_gh` path). `notifications._LABELS`
  gains `pr_review`.
- **No migration** — `alembic heads` still `0025_approval_staleness`.

**Not verified:** a live cloud webhook → deployed catcher → hosted worker → real GitHub PR comment
(no deployed receiver — unit R1 `tasks/03`). The GitHub App token exchange + `upsert_sticky_pr_comment`
path in `run_model_b_pr_publish` is exercised only with stubs.
