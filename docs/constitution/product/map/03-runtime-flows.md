# Runtime Flows — numbered call chains

What actually executes, step by step, with the real symbol at each step. Use these when
debugging: find the step whose output is wrong, and you have the file.

Pictures of the same flows: [docs/diagrams/](../../../diagrams/README.md). Narrative:
[architecture/06-runtime-view.md](../../../architecture/06-runtime-view.md).

---

## R1 — `agent-cli impact` (pre-merge report) ✅

The canonical read-only flow. Nothing is written to the target repo.

1. `cli.py::main` → argparse → `cmd_impact(args)`
2. `git_context.resolve_impact_diff(repo_root, base, local, head, pr)` → `(diff, modified_files, diff_meta)`
   — `diff_meta` carries `diff_source`, `repo`, `number`, `fork_parent`, `auto_selected_head`
3. No files changed → `git_context.format_no_diff_help(diff_meta)`, exit 0
4. `cli_config.truncate_diff(diff)` (50k default) → construct `ContextBus(git_diff, modified_files, metadata={repo_root, diff})`
5. `cli_config.load_config(repo_root)` — root config, for the credential check
6. **F1** `ProductUnderstandingAgent(build_llm_client(load_config(repo_root, agent="product_understanding"))).execute(context)`
   → loads `codebase-map.json` → `CodebaseMap.trace_dependencies` (depth 2), `get_relevant_{endpoints,entities,edges}`, `compute_degrees`, `get_keystones` → `ProductRules.extract_rules_for_files` → writes `context.product_understanding` **incl. the deterministic `BlastRadiusScore`**
7. **F2** `IncidentLearningAgent().execute(context)` — no LLM: globs `<repo>/incidents/*.md`, parses frontmatter, matches by path and basename → `context.past_incidents`
8. `--dry-run` → print files + incident titles, exit 0 (**still no LLM call**)
9. `cli_config.config_has_credentials(config)` false → error, exit 1
10. `instrumentation.start_run_record(tenant_id="local", repo, pr_number, action="impact")` → `runs` row + JSONL start
11. **F3** `ChangeImpactAnalysisAgent(client, detection_mode).execute(context)` → prompt files if present → `LLMClient.call(system, user)` → narrative → `format_deterministic_section(score, blind_spots)` appended → `context.change_impact_report`
12. `_write_report(report, args.output, repo_root)`
13. `instrumentation.finish_run_record(run_id, status, context, report)` → JSONL complete + `runs` update + `context_snapshots` row

**Failure edge:** any exception between 10 and 12 → `finish_run_record(status="failed", error=...)`, then re-raise.

---

## R2 — `agent-cli correct` (safeguard patch, no gate) ✅

1–7 as R1, then:

8. **F3** Change Impact runs (Code Correction reads its report)
9. **F4** `CodeCorrectionAgent.execute(context)` — if `context.past_incidents` is empty → status `skipped_no_incident`, stop
10. LLM proposes patch + explanation + test command
11. `apply_and_propose_patch(...)` → `RepoLock(repo_root)` acquired → `_apply_and_propose_patch_locked`:
    a. create branch `code-correction/<…>` · b. apply patch · c. `sandbox.run_test_command` (docker or rlimit subprocess, `network=none`) · d. tests fail → status `tests_failed`, no PR · e. tests pass → push + `gh pr create` → `pr_url`
12. `context.code_correction: CodeCorrectionResult` → `finish_run_record`
13. The PR is the artifact; a human still merges it (an `approvals` row of type `code_correction_pr` when the dashboard path is used)

---

## R3 — Pre-apply HITL gate (`--require-patch-approval`) ✅

The flow deliberately **stops mid-feature** and resumes inside the web app.

1. R2 steps 1–10, then the agent calls the sink built by `cli.py::_patch_approval_sink(run_id)`
2. Sink → `db.create_patch_approval(conn, run_id, json.dumps(patch_data))` where `patch_data` =
   `{repo_root, patch, explanation, test_command, incident_titles, change_impact_report, branch_prefix}`
3. `notifications.notify_approval_created("code_correction_patch", run_id, detail=...)` → Slack if configured
4. `context.code_correction.status = "pending_patch_approval"`; the CLI exits. **Nothing has touched the repo.**
5. Human opens `/approvals` (or `GET /api/approvals?status=pending`)
6. **Approve** → `api.py::approve_approval` → type is `code_correction_patch` → `_approve_patch_approval`:
   - `apply_and_propose_patch(**patch_data)` — the same function R2 step 11 calls
   - success + `pr_url` → `db.resolve_approval(status="approved")` → `db.create_approval(run_id, "code_correction_pr", pr_url)` → `db.record_run_complete(status="succeeded")` → notify
   - failure → `db.resolve_approval(status="apply_failed", reason=result.detail)` → `record_run_complete(status="failed")`
     **(deliberately not "approved" — the human's approval didn't produce a PR)**
7. **Reject** → reason required → no branch/PR exists yet, so nothing to close on GitHub → `resolve_approval(status="rejected", reason)` → `record_run_complete(status="rejected")`
8. Second gate: approving a `code_correction_pr` runs `gh pr merge`; rejecting runs `gh pr close --comment <reason>` ([ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md))

**Invariant:** an approval must be `pending` — otherwise `ValueError` → HTTP 409 (approve) / 400 (reject); missing → `LookupError` → 404; `gh` failure → `RuntimeError` → 502.

---

## R4 — Feature request → draft PR (`plan` then `build`) ✅

1. `cmd_plan` → `ContextBus(feature_request=...)` → **F1** Product Understanding → **F5** `FeaturePlanningAgent`
2. `status == "needs_clarification"` → questions printed, **loop stops**; answers come back via `metadata["clarifying_answers"]`
3. `status == "planned"` → spec plan + task file written
4. `cmd_build` → `task_file_content` loaded → **F1**, **F2**, optionally **F3** for context → **F6** `FeatureBuildAgent`
5. Build produces patch + `self_check_report` → same apply/test/PR path as R2 step 11
6. `context.feature_build: FeatureBuildResult` → `finish_run_record`

**Native (plugin) variant:** `agent-cli plan-context` emits the same context as JSON with **no LLM
call**; the calling Claude Code session does the reasoning and calls `agent-cli apply-patch`. This
is the whole point of [ADR 0008](../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md) — no nested `claude` subprocess.

---

## R5 — Native skill invocation (plugin path) ✅

1. User asks something matching a `SKILL.md` `description` → Claude Code loads that skill
2. Skill runs a **deterministic** helper: `agent-cli context --local|--base|--pr … --output x.json`
   (git + `codebase-map.json` + `product-rules.md` only — no LLM, no network)
3. The **calling session** reads the JSON and does the reasoning itself, with the whole conversation in context
4. Code-changing skills end at `agent-cli apply-patch`, which applies on a branch and runs tests

**Contract:** the JSON shape of `context` / `plan-context` / `apply-patch` is public API for every
installed plugin copy. Change it and old installs break silently.

---

## R6 — Hosted webhook path ⚠️

1. GitHub PR event → cloud function → `adapters/{azure_functions,gcp_functions,aws_lambda}.py`
2. Adapter normalizes the provider request → `GitHubWebhookHandler` (signature check against `GITHUB_WEBHOOK_SECRET`)
3. `pipeline.prepare_tenant_artifacts(...)` — resolve tenant via `tenant_registry.TenantRegistry`, `fetch_artifact` pulls that tenant's `codebase-map.json` / rules
4. `pipeline.build_context_from_pr(...)` → `ContextBus`
5. `pipeline.run_change_impact_pipeline(...)` → F1 → F2 → F3
6. Report posted to the PR via `integrations/github_api.py` / `github_app.py` (App JWT → installation token)
7. Anything code-changing still lands in the dashboard approval inbox ([ADR 0012](../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md))

---

## R7 — Job queue ⚠️

1. `agent-cli enqueue <action> -- <argv…>` → `orchestrator.enqueue_job` → `db.create_job(action, args_json={"argv": [...]}, priority, timeout_seconds)` → status `queued`
2. `agent-cli worker` → `JobWorkerPool.run_forever` → `_dispatch_loop` → `db.claim_next_job` (respects `AGENT_ORCHESTRATOR_MAX_WORKERS`, `MAX_PER_TENANT`)
3. `_run_job` → `shlex.split(AGENT_ORCHESTRATOR_CLI_COMMAND) + [action] + argv` → `subprocess.Popen` → `db.set_job_pid`
4. Exit 0 → `db.complete_job(status="succeeded")`; non-zero → `failed` + stderr captured; timeout → `_terminate_process`
5. `pause`/`resume` act on **queued** jobs; `cancel` also terminates a **running** one by pid
6. `retry_with_backoff` wraps transient external calls

**Gap:** ⬜ nothing auto-submits — R6 does not currently enqueue.

---

## R8 — Docs↔code bridge ✅

1. **Stop hook** `scripts/hooks/docs_bridge_refresh.py` → `docs_bridge.build_index(repo_root, DEFAULT_DOC_ROOTS)`
   → `parse_sections` (heading + line span) → `resolve_file_mentions` (frontmatter `files:` + literal paths validated against `codebase-map.json`) → `.agent-docs-bridge.db`
2. **PostToolUse hook** `scripts/hooks/docs_sync_nudge.py` → `docs_relevant_to_files({edited files})` → prints the governing doc sections
3. That printed list **is the reconcile set** for the `/tech-change` loop ([../guardrails.md](../guardrails.md) A4)

## R8b — Spec-status rollup ✅

1. **Stop hook** `scripts/spec_status_rollup.py --write` (stdlib only, no repo imports) parses the
   `**Status:**` line of every `docs/constitution/specs/*/*/spec-plan.md`
2. Regenerates, between `<!-- BEGIN/END GENERATED: spec-status -->` markers: `specs/README.md`'s
   status columns, `status/not-built.md`, `roadmap/unit-catalog.md`'s unit table, `CLAUDE.md` §8
3. Regenerates the newest-first **entry index** (`<!-- BEGIN/END GENERATED: log-index -->`, with
   per-entry line ranges) at the top of every `docs/status/*-implementation-log.md` and
   `direction-wedge.md` — additive only, no entry is moved or deleted (guardrail N12)
4. `--check` exits non-zero on drift; `--migrate` was the one-off seeding pass.
   **The spec-plan Status line is the only authored source** ([ADR 0051](../../../decisions/0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md))

---

## R9 — Digest scheduler + rejection write-back ✅

1. `notify_approval_created(..., conn, org_id, approval_id)` resolves each org member's `frequency`
   for `event_type="approval"`/`channel="email"`: `"off"` → nothing recorded; `"immediate"` → sent now;
   otherwise → `db.record_notification_delivery(status="queued")` and no send yet (D4 default: digest
   for anything but approvals)
2. `agent_core/orchestrator.py::DigestScheduler` — a daemon thread started/stopped from
   `agent_monitoring/api.py::create_app`'s lifespan alongside `JobWorkerPool`
   (`AGENT_DIGEST_INTERVAL_SECONDS`, default 3600) — wakes on interval → `notifications.run_digest_pass(conn)`
3. `run_digest_pass` → `db.list_queued_notification_deliveries` (join to `users`/`approvals` for email +
   label/link) → groups by `user_id` → one email per user via `email_client_from_env().send(...)` →
   `db.mark_notification_delivery_status(id, "sent"|"failed")` per bundled row — a "queued" row *is* the
   digest cursor, so no separate last-sent timestamp is needed
4. `reject_approval`'s generic (non-patch, non-dossier-gate) branch: `_run_gh(["pr", "comment", pr_url,
   "--body", <blocker text + reason + app link only>])` — [ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md);
   does not call `gh pr close` (a prior over-reach fixed 2026-08-24), no approve/reject link (D6)
5. `GET`/`PUT /api/me/notification-preferences` → `db.list_notification_preferences` /
   `db.upsert_notification_preference` — thin wrappers, no approval logic; surfaced as the
   `Notifications` section on the Settings screen

---

## R10 — Scheduled audit runner ⚠️

1. `db.create_schedule(name, cron, action, args_json, tenant_id, overlap_policy, timeout_seconds)` writes
   a `schedules` row (Phase 4 spec 03, task 01) — the shared trigger Case 6 (Compliance & Architecture
   Audit) and Case 7 (Infra & Messaging Digest) both depend on; neither consumer is built yet (both
   `❌ Not built`, own Mode A pending), so today only a trivial/no-op action can be scheduled end-to-end.
2. `agent_core/scheduler.py::SchedulerLoop` — a third daemon thread started/stopped from
   `agent_monitoring/api.py::create_app`'s lifespan alongside `JobWorkerPool`/`DigestScheduler`
   (`AGENT_SCHEDULER_POLL_INTERVAL_SECONDS`, default 60) and from `agent-cli worker` (unless
   `--no-scheduler`) — wakes on `poll_interval` → `scheduler.run_scheduler_pass(conn, now)`
3. `run_scheduler_pass` → `db.due_schedules(conn, now)` (all `enabled=1` rows) → for each, computes the
   next cron slot via `croniter(cron, last_fired_at or created_at).get_next()`; due only if that slot is
   `<= now` — a schedule missed while the process was down resumes at its next future slot, never
   backfilled (Verified Decision 2, [spec-plan.md](../../specs/phase-4/03-scheduled-audit-runner/spec-plan.md))
4. Overlap policy (against `last_job_id`'s current status): `skip` (default) — don't enqueue if still
   `queued`/`running`; `queue` — enqueue anyway, `claim_next_job`'s per-tenant caps still throttle
   execution; `cancel_previous` — `db.cancel_job(last_job_id)` then enqueue
5. `orchestrator.enqueue_job(action, argv, tenant_id, timeout_seconds)` → `db.create_job(...)` — the same
   queue every other job source uses; a tick never executes a job directly
6. `db.mark_schedule_fired(schedule_id, job_id, fired_at)` on successful enqueue

---

## R11 — Admin-enabled auto persona coverage ✅

phase-b/17 unit S6 / [ADR 0053](../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md).
Tier 3 of ADR 0038's coverage fallback: an admin turns a covered persona to *auto* for one Feature
Dossier and a model recommendation resolves its gates under the standing delegation the admin signed.

1. Admin `POST /api/dossiers/{id}/auto-delegations {persona, model_ref?}` (`_require_org_admin`) →
   `db.set_persona_delegation` writes one `dossier_persona_delegations` row. `422` for
   `tech_lead`/`domain_expert` (no `approvals` row to carry the payload). No precondition (ADR 0053 §6).
2. **Trigger 1 (on enable):** for each already-`pending` covered gate of that persona on the dossier's
   `primary_run_id`, `db.create_job(action="auto-persona-decision", …)`.
3. **Trigger 2 (on gate creation):** `_enqueue_auto_persona_decision` (api.py) /
   `_enqueue_auto_decision_if_delegated` (cli.py) fires after every dossier-gate `create_approval` —
   `_open_dossier_scope_and_spec_gates`, the `test_coverage` gate in `cmd_build`, and
   `_maybe_open_closing_gate` (the closing go/no-go, Review Note 12) — enqueuing the job iff a
   delegation exists for that persona.
4. `JobWorkerPool` runs `agent-cli auto-persona-decision --dossier-id --persona --org-id --approval-id`
   (`cmd_auto_persona_decision`). It loads the gate's arc42-section context, asks the configured
   `LLMClient` (`load_config(agent="auto_persona_decision")` → `build_llm_client` — provider is config,
   ADR 0005) for a `VERDICT: APPROVE|REJECT` + rationale. An unparseable/hedged reply **raises**.
5. It writes the `{auto, enabled_by, model, verdict, rationale, recommended_at}` payload to
   `approvals.patch_data` (`db.update_approval_patch_data`) **then** resolves through
   `approve_approval` / `reject_approval` with a synthetic `Identity(user_id=enabled_by, org_id=…)` —
   so `_approve_dossier_gate`'s section-flip and `_maybe_open_closing_gate` behave exactly as for a
   human. `resolved_by = enabled_by`.
6. **Fail-closed:** any exception in step 4 → the job logs, prints `{"failed": …}`, exits `1`; the
   approval stays `pending`. Never approve/reject on error (contrast R9's fail-open telemetry spool).
7. `Dossier.tsx` renders a gate with `patch_data.auto === true` as "⚙️ Decided by auto — delegated by
   ‹admin› · ‹model›" + the rationale in a `<details>` — distinct from "(substitute)" and a plain
   "Resolved by". `DELETE …/auto-delegations/{persona}` removes the standing delegation only; past
   auto decisions stand.
