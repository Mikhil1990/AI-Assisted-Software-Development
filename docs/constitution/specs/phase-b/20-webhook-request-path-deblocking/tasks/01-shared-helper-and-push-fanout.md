# Task 01 — Shared enqueue helper + PR routing + push fan-out command

**Spec:** [phase-b/20](../spec-plan.md) · unit R3 · stream `deployment`
**Decisions:** [ADR 0059](../../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) §1, §3, §4

## ⚠️ Before you start

- Read the spec-plan's **Start here** + **Review Notes** and ADR 0059 in full.
- Record the baseline: `uv sync --extra dev --extra monitoring && uv run pytest` → expect
  **152 passed** (2026-08-30).
- Read: `cloud_deployment/agent_serverless/adapters/azure_functions.py`
  (`GitHubWebhookHandler.handle_request` + `_handle_push`), `agent_core/orchestrator.py`
  (`enqueue_job`), `agent_monitoring/api.py:1482` (`_enqueue_reindex_job` — the job shape to
  reuse), `agent_monitoring/db_sqlite.py:1027` (`find_repo_connections_by_remote_url`,
  `record_repo_connection_push_seen`), `tests/cloud_deployment/test_ado_boards_webhook.py`
  (the fixture pattern for a new GitHub test).
- **The PR path is already compliant** (Review Note 1). This task routes its enqueue through a
  shared helper and adds a test; it does not restructure it.
- **Do not** add a `jobs` status, a migration, or an `onboard-repo` flag. `reindex-push` is a
  new subcommand. The per-connection reindex job it emits is byte-identical to today's.

## Steps

1. **Shared helper.** New `cloud_deployment/agent_serverless/adapters/_webhook_queue.py`:
   ```python
   WEBHOOK_FANOUT_ORG = "_webhook"

   def enqueue_webhook_job(action: str, argv: list[str], *, org_id: str) -> str:
       """Single enqueue path for every webhook handler (unit R3 / ADR 0059).
       The handler passes ONLY identifiers taken from the validated payload; all
       enrichment (API fetches, DB lookups) happens in the dispatched `agent-cli
       <action>` worker, never in the request path."""
       from agent_core.orchestrator import enqueue_job
       return enqueue_job(action, argv, org_id=org_id)
   ```
   Keep the `enqueue_job` import lazy (module stays importable without a DB configured).

2. **PR path.** In `GitHubWebhookHandler.handle_request`, replace the
   `from agent_core.orchestrator import enqueue_job` / `enqueue_job("impact-pr", argv, org_id=…)`
   block with `enqueue_webhook_job("impact-pr", argv, org_id=tenant_config.tenant_id)`. The
   `argv` list is unchanged. Add the module-level import
   `from agent_serverless.adapters._webhook_queue import enqueue_webhook_job, WEBHOOK_FANOUT_ORG`.

3. **`reindex-push` command.** New `cmd_reindex_push(args)` in `agent_core/cli.py`:
   - arg: `--repo-full-name` (required).
   - Build the same `candidates` URL list `_handle_push` builds today
     (`https://github.com/<full>`, `…​.git`, `git@github.com:<full>.git`).
   - Open one monitoring-DB connection; `find_repo_connections_by_remote_url(conn, candidates)`.
   - For each match: `record_repo_connection_push_seen(conn, org_id, connection_id)` then enqueue
     the reindex job with the **exact** argv `_enqueue_reindex_job` / `_handle_push` produce
     (`--repo-url <remote_url> --scan-root src --org-id <org> --connection-id <id>`,
     `action="onboard-repo"`, `initiated_by="github-webhook"`). Reuse `db.create_job` directly on
     the open connection (same as `_handle_push` does now) — this is the worker, DB access here
     is fine.
   - No match → print `nothing to reindex: <full-name> matches no repo_connections` and
     `return 0`.
   - Print a JSON summary of what was enqueued (mirror `_handle_push`'s old `details.reindexed`).
   - Register the subparser near the other worker subcommands; add it to `map/05` + `map/01` in
     `tasks/02`'s doc pass (note it here, do it there).

4. **Push path.** Replace `GitHubWebhookHandler._handle_push`'s body with:
   - validate `repo_full_name` present (keep the existing early error);
   - `job_id = enqueue_webhook_job("reindex-push", ["--repo-full-name", repo_full_name], org_id=WEBHOOK_FANOUT_ORG)`;
   - `return {"status": "success", "message": f"Reindex fan-out queued for {repo_full_name}", "details": {"job_id": job_id}}`.
   - Delete the `from agent_monitoring import db as monitoring_db` import and all connection /
     lookup / per-connection loop code from the method. `json` is still used elsewhere in the
     module; leave it.

5. **Test** — `tests/cloud_deployment/test_github_webhook.py` (new). Mirror
   `test_ado_boards_webhook.py`'s `sys.path` shim + `monkeypatch` fixture. Cover:
   - `test_pr_opened_enqueues_impact_pr_without_io`: patch `_webhook_queue.enqueue_webhook_job`
     to a recorder; patch `agent_monitoring.db` module functions used in enrichment to raise if
     called; valid signature + `opened` payload → `status == "success"`, one recorded call
     `("impact-pr", argv, org_id=<tenant>)`, no DB function called.
   - `test_push_enqueues_single_reindex_push_under_sentinel`: patch `enqueue_webhook_job`
     recorder; patch `find_repo_connections_by_remote_url` to `AssertionError`; push payload →
     `status == "success"`, exactly one recorded call
     `("reindex-push", ["--repo-full-name", "dotnet/eShop"], org_id="_webhook")`, the patched
     lookup never invoked.
   - `test_push_returns_fast_when_lookup_would_hang`: patch `find_repo_connections_by_remote_url`
     to `time.sleep(30)`; assert `handle_request` returns in < 1 s (wall-clock around the call).
   - `test_invalid_signature_rejected_before_enqueue`: bad signature → error, recorder empty.
   - `test_reindex_push_no_match_exits_zero`: call `cmd_reindex_push` with an args namespace,
     `find_repo_connections_by_remote_url` patched to `[]` → returns `0`, nothing enqueued.

6. `uv run pytest` — expect **152 + new tests** passing. State the number.

## Evaluation Criteria

- `_webhook_queue.py` exists with `enqueue_webhook_job` + `WEBHOOK_FANOUT_ORG`; `python -c
  "import agent_serverless.adapters._webhook_queue"` (from `cloud_deployment/`) succeeds with no
  DB configured.
- `grep -n "monitoring_db\|from agent_monitoring" cloud_deployment/agent_serverless/adapters/azure_functions.py`
  → **no match** (the push handler no longer imports the DB).
- `grep -n "enqueue_webhook_job" cloud_deployment/agent_serverless/adapters/azure_functions.py`
  → both the PR path and the push path.
- `agent-cli reindex-push --help` lists `--repo-full-name`.
- New `tests/cloud_deployment/test_github_webhook.py`; `uv run pytest tests/cloud_deployment/`
  green; the hang test proves a < 1 s return.
- `uv run pytest` ≥ 152 + the new tests; report the exact count.

## Not in this task

ADO handler (`tasks/02`). Doc reconciliation of `phase-1/07` / `map/` (`tasks/02`, but register
`reindex-push` in `map/05` + `map/01` there).
