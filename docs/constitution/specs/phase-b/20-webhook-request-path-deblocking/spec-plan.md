# Spec Plan — Webhook Request-Path De-blocking

**Unit:** [R3](../../../../roadmap/unit-catalog.md#r3--webhook-queue-management-no-blocking-work-in-the-request-path) · **Track R — Runtime & reach** · **Stream:** `deployment`
**Status:** `built` · 2026-08-30 · unit R3 · tests 152 → 161 · Mode A + Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) (builds on [0024](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) / [0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md) / [0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)). Shared `adapters/_webhook_queue.py::enqueue_webhook_job` + `WEBHOOK_FANOUT_ORG`; GitHub PR path routed through it; `_handle_push` enqueues one `reindex-push` fan-out job (new `agent-cli reindex-push` worker command) instead of doing the `repo_connections` lookup; ADO handler enqueues `plan --from-ticket` and `cmd_plan` does the `get_ticket` fetch worker-side (thin-signal prefix moved into `cli._ticket_to_request_text`). No migration, no new `jobs` status, no new agent/adapter. Unverified: a live cloud webhook delivery end-to-end (no deployed HTTP entrypoint yet — unit R1). **2026-09-28 ([ADR 0226](../../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)):** the ADO half (worker-side `get_ticket` in `plan --from-ticket`) is retired with the ticket chain; the shared enqueue seam and the push fan-out stand.
**Inherits:** [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md), [phase-b/09](../09-orchestrator-job-queue/spec-plan.md)

---

## Start here

**What this spec does.** Moves every blocking call (external API fetch, DB query/write) out of
the webhook handlers' synchronous request path. The handlers already *enqueue* the pipeline
(ADRs 0024/0026); this closes the remaining gap — enrichment I/O still running before the
enqueue — and reconciles the docs that still say "runs inline".

1. Adds the shared `enqueue_webhook_job` helper + `WEBHOOK_FANOUT_ORG` sentinel, routes the
   already-compliant GitHub **PR** path through it, and moves the GitHub **push** path's
   connection lookup + fan-out into a new `agent-cli reindex-push` worker command (`tasks/01`).
2. Moves the **ADO** handler's `get_ticket` REST call into `cmd_plan` behind a new
   `--from-ticket` branch (the D5 thin-signal logic moves with it), and reconciles every doc
   that still says the request path does blocking work (`tasks/02`).

**Why it exists.** [ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md).
A slow ADO board or a slow monitoring DB holds a function invocation open past the sender's
delivery timeout; GitHub/ADO then retry and we do the work twice.

**The decisions are all closed** (§ Verified Decisions + ADR 0059). In particular: **no new
`jobs` status** for enrichment failure (fail the job, capture stderr); the push fan-out is a
**new `reindex-push` command**, not a change to `onboard-repo`'s contract; `cmd_plan`'s
existing `--request` / `--request-file` callers are **not** touched.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — shared enqueue helper + PR routing + push fan-out command](tasks/01-shared-helper-and-push-fanout.md) | `_webhook_queue.py` with `enqueue_webhook_job` + `WEBHOOK_FANOUT_ORG`; `GitHubWebhookHandler.handle_request` (PR) routes through it; `_handle_push` enqueues exactly one `reindex-push` job under the sentinel and opens no DB connection; `agent-cli reindex-push --repo-full-name …` does the lookup + per-connection fan-out and exits 0 on no match; `test_github_webhook.py` added. `uv run pytest` ≥ baseline. | `deployment` |
| [02 — ADO ticket fetch moves to the worker + doc reconciliation](tasks/02-ado-worker-fetch-and-doc-reconcile.md) | `cmd_plan` has a `--from-ticket` branch that calls `get_ticket` + builds the request text (thin prefix included); `AdoBoardsWebhookHandler.handle_request` makes no `get_ticket` call and enqueues the work-item reference only; `test_ado_boards_webhook.py` updated to the payload-only contract; `phase-1/07` scope row 12 + Functional Behavior, `map/03` R6, `map/05`, `map/01` all reconciled. `uv run pytest` ≥ baseline. | `deployment` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
first edit. Recorded **152 passed** (2026-08-30, this session). New handler tests are in scope
(K7 asked and granted, this session) — the count rises; surface it, do not absorb it.

---

## Review Notes

Read these now, not at review time.

1. **The PR path is already compliant.** `GitHubWebhookHandler.handle_request` resolves the
   tenant from an in-memory list (`TenantRegistry._load()` runs in `__init__`) and enqueues
   `impact-pr` with identifiers only. `tasks/01` routes its existing `enqueue_job` call through
   `enqueue_webhook_job` and adds a regression test — it does **not** restructure the PR path.
2. **The queue insert is the one allowed request-path write.** "No DB write in the response
   path" means no *enrichment* write. `enqueue_job` → `db.create_job` is the enqueue itself and
   stays. The push handler must stop opening its *own* connection for
   `find_repo_connections_by_remote_url` / `record_repo_connection_push_seen`.
3. **`reindex-push` is worker-facing.** No operator ergonomics, no `--org-id`, no credentials.
   It reuses `_enqueue_reindex_job`'s exact job shape (or an equivalent that produces the same
   `onboard-repo` argv) so `cmd_onboard_repo`'s persistence path never learns its trigger
   changed. A no-match run prints a "nothing to reindex" line and exits 0.
4. **`cmd_plan` keeps `--request` / `--request-file` working unchanged.** Relax `required=True`
   on the mutually-exclusive group; add `--from-ticket` (+ `--ado-organization`,
   `--ado-project`); reject "no request source" in the function with `return 1`. A caller that
   passes `--request` sees identical behavior. The thin low-confidence prefix
   (`"[low-confidence: ticket has little description …]"`) moves verbatim from the ADO handler
   into `cmd_plan`'s `--from-ticket` branch.
5. **Enrichment failure = job `failed` with captured stderr.** Do not add an `enrich_failed`
   status, do not swallow the error into a `succeeded` job. A hung ADO call is bounded by the
   job's existing `timeout_seconds`. The push "no connection" case is `succeeded` (exit 0), not
   a failure — it is not an error for a push to arrive for an unconnected repo.
6. **No `agent_monitoring` schema change, no migration, no new agent, no new adapter.** Two new
   `agent-cli` subcommand *branches* (`reindex-push` is new; `plan --from-ticket` is a branch)
   are the only new surface — both go in `map/05` and `map/01`.
7. **Do not touch the enqueued job's downstream contract.** `impact-pr` argv is unchanged; the
   per-connection reindex job `reindex-push` emits is byte-identical to what `_handle_push` /
   `_enqueue_reindex_job` emit today. Model A CI and `SchedulerLoop` call `plan` / `impact` /
   `correct` / `build` — none of those contracts move.

---

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D1 | One shared enqueue path: `enqueue_webhook_job(action, argv, *, org_id)` in `adapters/_webhook_queue.py`, over `orchestrator.enqueue_job`. All handlers (incl. future Track C / A1 / A2) use it. | ADR 0059 §1 |
| D2 | Push fan-out is a new `agent-cli reindex-push --repo-full-name <owner/repo>` command; the handler enqueues one such job under `WEBHOOK_FANOUT_ORG = "_webhook"`; the worker resolves connections + stamps `last_push_seen_at` + enqueues per-connection reindex jobs; no match → exit 0. | ADR 0059 §3 |
| D3 | ADO ticket fetch moves to `cmd_plan` via a `--from-ticket` branch (+ `--ado-organization` / `--ado-project`); the D5 thin-signal prefix moves with it; `--request` / `--request-file` callers unaffected; the mutually-exclusive group's `required=True` relaxed, "no source" rejected in-function. | ADR 0059 §2 |
| D4 | Enrichment failure → job `failed` with captured stderr (existing `_run_job` behavior); hung call bounded by existing `timeout_seconds`; **no** new `jobs` status. | ADR 0059 §4 |
| D5 | New handler tests are in scope (K7 asked + granted this session): update `test_ado_boards_webhook.py` to the payload-only contract; add `tests/cloud_deployment/test_github_webhook.py` (PR + push, hanging-dependency stub → fast return, `queued` row, no request-path enrichment I/O). | this spec, § Start here |

---

## Success Criteria

- [x] PR payload, DB enrichment stubbed to raise → handler `success`; one recorded
      `enqueue_webhook_job("impact-pr", …)`; no DB function invoked
      (`test_github_webhook.py::test_pr_opened_enqueues_impact_pr_without_io`).
- [x] Push payload, `find_repo_connections_by_remote_url` stubbed to raise → handler `success`
      in < 1 s; exactly one `enqueue_webhook_job("reindex-push", ["--repo-full-name", …], org_id="_webhook")`
      (`test_push_enqueues_single_reindex_push_under_sentinel`, `test_push_returns_fast_when_lookup_would_hang`).
- [x] ADO trigger payload, `get_ticket` stubbed to hang 30 s → handler `success` in < 1 s; argv
      carries `--from-ticket` + `--ticket-key 412`, no `--request`
      (`test_ado_boards_webhook.py::test_returns_fast_when_get_ticket_would_hang`,
      `test_trigger_transition_enqueues_reference_only`,
      `test_get_ticket_is_never_called_in_the_request_path`).
- [x] `cmd_reindex_push` fans out one reindex job per connection + stamps `last_push_seen_at`
      (`test_reindex_push_fans_out_per_connection`); no match → exit 0
      (`test_reindex_push_no_match_exits_zero`).
- [x] `_ticket_to_request_text` carries the thin low-confidence prefix
      (`test_ticket_to_request_text_carries_thin_prefix`); `plan --from-ticket` without
      `--ticket-key` exits 1 (`test_plan_from_ticket_requires_ticket_key`). *Full
      `plan --from-ticket` → spec + `feature_spec_build` approval not exercised end-to-end
      (needs LLM creds); the request-resolution branch is unit-tested.*
- [x] `agent-cli plan --request …` unchanged — the `elif args.request` branch is byte-identical;
      all pre-existing `plan` tests still pass.
- [x] `phase-1/07` row 12 (→ ✅) + Functional Behavior + Risks, `map/03` R6, `map/05` §1/§6/§6.1,
      `map/01` F10/F11 reconciled.
- [x] `uv run pytest` → **161 passed** (was 152; +9 with the new `test_github_webhook.py` and the
      reworked `test_ado_boards_webhook.py`).
- [ ] A live cloud webhook delivery end-to-end — **not verifiable**: no deployed HTTP entrypoint
      exists yet (unit R1 / phase-b/19).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Repo Fit / anti-fork** | One shared `enqueue_webhook_job`; the webhook seam (validate → filter → resolve → enqueue) is unchanged, only tightened. |
| **Simplicity** | No new queue tech, no new job status, no migration; two `agent-cli` branches reuse existing entry points. |
| **Agent proposes, human disposes** | Untouched — this is Role A plumbing; no cloud credential, no mutation. |
