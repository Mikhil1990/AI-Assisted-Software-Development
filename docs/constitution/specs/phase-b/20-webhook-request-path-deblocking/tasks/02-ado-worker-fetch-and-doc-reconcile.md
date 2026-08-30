# Task 02 — ADO ticket fetch moves to the worker + doc reconciliation

**Spec:** [phase-b/20](../spec-plan.md) · unit R3 · stream `deployment`
**Decisions:** [ADR 0059](../../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) §2, §4
**Depends on:** `tasks/01` (the `_webhook_queue` helper must exist).

## ⚠️ Before you start

- `tasks/01` merged and `uv run pytest` green.
- Read: `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py`,
  `agent_core/cli.py` (`cmd_plan` ~L1211 + the `plan` subparser ~L2671),
  `agent_core/integrations/ado_boards.py` (`get_ticket`),
  `tests/cloud_deployment/test_ado_boards_webhook.py`.
- **Keep `--request` / `--request-file` byte-identical** (Review Note 4). The thin
  low-confidence prefix string moves verbatim from the handler into `cmd_plan`.
- **No new `jobs` status** (Review Note 5). `get_ticket` raising → `cmd_plan` `return 1` →
  job `failed` with captured stderr, which is already what `_run_job` does.

## Steps

1. **`plan` subparser.** In `agent_core/cli.py`:
   - Change `plan_request_group = plan_parser.add_mutually_exclusive_group(required=True)` →
     `required=False`.
   - Add to the group: `--from-ticket` (`action="store_true"`, help: "fetch the request text
     from the ticket named by --ticket-key/--ticket-provider (webhook worker path, ADR 0059)").
   - Add `--ado-organization` and `--ado-project` (plain optional strings; needed by
     `get_ticket` when `--ticket-key` is a bare id).

2. **`cmd_plan` request resolution.** Replace the current
   `if args.request_file: … else: feature_request = args.request` block with:
   ```python
   if args.from_ticket:
       if not args.ticket_key or args.ticket_provider != "ado":
           print("Error: --from-ticket requires --ticket-key and --ticket-provider ado", file=sys.stderr)
           return 1
       from agent_core.integrations.ado_boards import get_ticket
       ticket = get_ticket(args.ticket_key, organization=args.ado_organization, project=args.ado_project)
       feature_request = _ticket_to_request_text(ticket)      # new helper, see step 3
       # keep the parser-provided ticket fields aligned with what we fetched
       args.ticket_url = args.ticket_url or ticket.url
       args.ticket_thin = args.ticket_thin or ticket.is_thin
   elif args.request_file:
       ... (unchanged)
   elif args.request:
       feature_request = args.request
   else:
       print("Error: one of --request, --request-file, --from-ticket is required", file=sys.stderr)
       return 1
   ```

3. **`_ticket_to_request_text(ticket)` helper** in `cli.py` — the logic lifted verbatim from
   `AdoBoardsWebhookHandler.handle_request` steps 5:
   ```python
   def _ticket_to_request_text(ticket) -> str:
       request_text = f"{ticket.title}\n\n{ticket.body}".strip()
       if ticket.acceptance_criteria:
           request_text += "\n\nAcceptance Criteria:\n" + "\n".join(f"- {i}" for i in ticket.acceptance_criteria)
       if ticket.is_thin:
           request_text = ("[low-confidence: ticket has little description and no acceptance "
                           "criteria — plan from what is available]\n\n" + request_text)
       return request_text
   ```

4. **ADO handler.** In `AdoBoardsWebhookHandler.handle_request`, after tenant resolution
   (step 4), replace steps 5–6 (the `get_ticket` call, `request_text` assembly, the
   `from agent_core.orchestrator import enqueue_job` block) with a payload-only enqueue:
   ```python
   from agent_serverless.adapters._webhook_queue import enqueue_webhook_job
   argv = [
       "--from-ticket",
       "--ticket-key", str(work_item_id),
       "--ticket-provider", "ado",
       "--ado-organization", tenant_config.ado_organization or "",
       "--ado-project", project,
       "--initiated-by", "ado-boards-webhook",
   ]
   job_id = enqueue_webhook_job("plan", argv, org_id=tenant_config.tenant_id)
   return {"status": "success", "message": f"Enqueued plan job for work item {work_item_id}",
           "details": {"tenant_id": tenant_config.tenant_id, "work_item_id": work_item_id, "job_id": job_id}}
   ```
   Delete the `from agent_core.integrations.ado_boards import get_ticket` import and the
   `try/except` around the fetch. The `is_thin` signal is no longer known at handler time —
   `cmd_plan` derives it from the fetched ticket (step 2). Drop `--ticket-url` from the argv
   (the worker fills it from the fetched ticket); keep `--ticket-key` as the id.
   > Note: the handler no longer needs `DEFAULT_TRIGGER_STATE` changes — the trigger-state
   > filter (step 3) stays exactly as is; only the post-resolution enrichment moves.

5. **Update `test_ado_boards_webhook.py`** to the payload-only contract:
   - `_handler` no longer needs a `ticket=` param; drop the `get_ticket` monkeypatch.
   - `test_trigger_transition_enqueues_exactly_one_job`: assert argv contains `--from-ticket`
     and `--ticket-key 412`, `action == "plan"`, `org_id == "tenant-demo"`.
   - Replace `test_thin_ticket_still_enqueues_with_low_confidence_signal` with
     `test_thin_signal_is_not_resolved_in_the_request_path` — assert no `--request` in argv and
     `get_ticket` (patched to raise) is never called.
   - Keep `test_no_provider_specific_field_reaches_argv` but assert against the id-only argv.
   - Add `test_returns_fast_when_get_ticket_would_hang`: monkeypatch
     `agent_core.integrations.ado_boards.get_ticket` to `time.sleep(30)`; assert the handler
     returns in < 1 s.
   - Add a `cmd_plan` unit test in the main suite (e.g. `tests/test_cli_plan_from_ticket.py`):
     patch `get_ticket` → a fake `Ticket`, patch the planning agent to a stub producing a spec,
     run `cmd_plan` with `--from-ticket --ticket-key 1 --ticket-provider ado` → spec/task
     written, `feature_spec_build` approval created — same as the `--request` path.
   - `simulate_ado_webhook` in `local_runner.py`: update the comment (no `get_ticket` in the
     handler now) — it will enqueue (or fail to reach a DB) rather than error on the fetch.

6. **Doc reconciliation** — remove every "runs inline / blocking in the request path" claim:
   - `docs/constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md`
     - scope **row 12**: flip `🟡 Partial` → `✅ Built`; rewrite the "Remaining" clause to
       "blocking enrichment I/O (ADO `get_ticket`, push-handler DB queries) moved to the worker
       — unit R3 / [ADR 0059], spec phase-b/20".
     - **Functional Behavior** block: the 7-step list still shows `5. run Product Understanding
       → Change Impact` as synchronous — replace the block with the enqueue-only sequence
       (validate → filter → resolve tenant from payload → `enqueue_webhook_job`), and note the
       pipeline + all enrichment run in the worker.
     - **Risks & Open Questions**: strike "Synchronous per-request execution means a slow LLM
       call holds a function invocation open — the queue exists but nothing submits to it"
       (both halves are now false).
     - Update the **Status** line's trailing clause.
   - `docs/constitution/product/map/03-runtime-flows.md` R6:
     - the table's "Enqueues" column and the prose are mostly right; **delete** the
       "**Still synchronous in the request path (unit R3 closes this):**" paragraph (lines
       ~124–125) and replace with one line: "Every handler's request path is
       authenticate → filter → resolve tenant (in-memory) → one `enqueue_webhook_job` call;
       enrichment (ADO `get_ticket`, push→connection fan-out) runs in the worker (ADR 0059)."
     - push row: "Enqueues" → `reindex-push` job (fan-out) → per-connection `onboard-repo`.
     - ADO row: "Enqueues" → `plan --from-ticket` job.
   - `docs/constitution/product/map/05-surface-map.md`: add `agent-cli reindex-push` and the
     `plan --from-ticket` mode as CLI surfaces (worker-facing); if a webhook adapter/trigger
     contract table exists there (ADR 0058 R1 work), align the "enqueued job argv" cells.
   - `docs/constitution/product/map/01-feature-map.md`: add `reindex-push` / `_webhook_queue.py`
     to the webhook-receiver feature row's file list.
   - `docs/roadmap/unit-catalog.md`: the R3 entry stays (it is generated status vs prose) — but
     under "Cross-cutting gaps" flip **"Blocking I/O in the webhook request path → R3"** to
     `Closed — phase-b/20, 2026-08-30`. Do **not** hand-edit the generated spec-status block;
     add the phase-b/20 Status line and let the Stop hook roll it up.
   - `docs/constitution/specs/README.md`: add the phase-b/20 row (or let the rollup do it).

7. `uv run pytest` — expect ≥ 152 + new tests. State the number. Run
   `uv run python scripts/spec_status_rollup.py --check` (or `--write`) so the generated tables
   pick up phase-b/20.

## Evaluation Criteria

- `grep -n "get_ticket" cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py` →
  **no match**.
- `agent-cli plan --help` shows `--from-ticket`, `--ado-organization`, `--ado-project`;
  `agent-cli plan --from-ticket --ticket-key X --ticket-provider ado` with `get_ticket` stubbed
  produces spec + task + approval.
- `agent-cli plan --request "..."` output is unchanged from baseline (diff a captured run).
- `test_ado_boards_webhook.py` asserts the id-only argv + the < 1 s hang return; the new
  `cmd_plan` test is green.
- `grep -rn "runs inline\|synchronously inside the webhook\|nothing submits to it" docs/constitution/specs/phase-1/07*` → no match.
- `grep -n "Still synchronous in the request path" docs/constitution/product/map/03-runtime-flows.md` → no match.
- `uv run python scripts/spec_status_rollup.py --check` exits 0.
- `uv run pytest` ≥ 152 + new tests; report the exact count.

## Not in this task

The R1 packaging manifest (phase-b/19). Track C. Any cloud-credential work.
