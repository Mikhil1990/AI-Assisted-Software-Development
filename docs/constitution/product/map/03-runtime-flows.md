# Runtime Flows — numbered call chains

What actually executes, step by step, with the real symbol at each step. Use these when
debugging: find the step whose output is wrong, and you have the file.

**`R1`–`R8b` here are *runtime-flow* labels, unrelated to the unit-catalog's `R1`–`R9` *units*.**
Same letter, different namespace.

Pictures of the same flows: [docs/diagrams/](../../../diagrams/README.md). Narrative:
[architecture/06-runtime-view.md](../../../architecture/06-runtime-view.md).

---

## R1 — `agent-cli impact` (pre-merge report) ✅

The canonical read-only flow. Nothing is written to the target repo.

1. `agent_core/cli/_main.py::main` → argparse → `cmd_impact(args)`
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

1. R2 steps 1–10, then the agent calls the sink built by `agent_core/cli/_common.py::_patch_approval_sink(run_id)`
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

**Two handler classes, three trigger roles — this is the "receiver" half only (unit R1). The
"reach the org's cloud" half is Track C / [ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
+ [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
(units R6–R10, specs `phase-b/21`–`25`). The read/propose flows are **§R12** below — R12a
(Infrastructure read) is built.**

The three cloud entry points (`adapters/{azure_functions,gcp_functions,aws_lambda}.py`) are thin
request/response shims. Each unwraps the provider request and calls one shared handler. **Deploy
shape (unit R1 / [ADR 0058](../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)):**
one function per cloud, `POST /github-webhook` + `POST /ado-webhook` as routes on it. Both routes
exist on all three entry points (phase-b/19 `tasks/02`, 2026-08-30 — Azure two `@app.route`s;
GCP/AWS path dispatch inside the single entry point); `agent-cli package-webhook --cloud <c>`
emits the per-cloud deploy bundle. `tasks/03` is the live deploy. **Full per-trigger contract
(auth, filter predicate, resolution key, job
argv): [`map/05` §6.1 Adapter / trigger contract](05-surface-map.md#61-adapter--trigger-contract).**
The summary:

| Trigger | Handler | Auth | Resolved by | Enqueues | Runtime flow |
|---|---|---|---|---|---|
| GitHub PR `opened`/`synchronize`/`reopened` | `GitHubWebhookHandler` | GitHub HMAC `X-Hub-Signature-256` | repo full-name / installation id (`TenantRegistry`, in-memory) | `impact-pr` job | ↓ (below) |
| GitHub `push` to a branch | `GitHubWebhookHandler._handle_push` | same | *(deferred to worker)* — enqueues under `_webhook` sentinel | one `reindex-push` fan-out job → per-connection `onboard-repo` reindex **for a `hosted` connection**; for a `local` connection (default, unit X3 / ADR 0070 §4) no job — `onboarding_state.awaiting_runtime=true` instead, surfaced by `GET .../onboarding` | R8 reindex |
| ADO Boards work-item → trigger state | `AdoBoardsWebhookHandler` | HTTP Basic header | ADO project (`lookup_by_ado_project`, in-memory) | `plan --from-ticket` job (work-item ref, not body) | Feature Planning |

All three call `adapters/_webhook_queue.py::enqueue_webhook_job` (unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)).
When `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT` are set (catcher standalone in a customer's
cloud) that is **one `POST /api/jobs` to the hosted API**, bearer PAT, no DB
([ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md),
phase-b/19 `tasks/02`); unset ⇒ a local `orchestrator.enqueue_job` write.

**PR path, after the enqueue** (runs out-of-request in the job worker, [ADR 0026](../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)):

1. Worker dispatches `agent-cli impact-pr --tenant-id … --repo-full-name … --pr …`
2. `pipeline.run_model_b_pr_pipeline(...)` → `prepare_tenant_artifacts` (tenant via `TenantRegistry`, `fetch_artifact` pulls that tenant's `codebase-map.json` / rules)
3. `build_context_from_pr(...)` → `ContextBus` → `run_change_impact_pipeline(...)` → F1 → F2 → F3
4. **Unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md):** the pipeline returns the assessment; `cli.cmd_impact_pr` opens a pending **`pr_review`** `approvals` row (unassigned) and completes the run `success` — **no PR comment yet**
5. A member approves/rejects it in the dashboard inbox → `_approve_pr_review` / the reject handler enqueue `agent-cli impact-pr-publish --decision {approve,reject}` → `pipeline.run_model_b_pr_publish` posts **one** sticky comment via `integrations/github_api.py` / `github_app.py` (App JWT → installation token): approve = the assessment; reject = the [ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) blocking comment + reason. Advisory — no Check Run, no merge block ([ADR 0012](../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) is satisfied by ADR 0064)

**Request path is bounded (unit R3 / ADR 0059, 2026-08-30):** every handler does
authenticate → filter → resolve tenant in-memory → one `enqueue_webhook_job` call. All
enrichment I/O runs in the worker — the ADO `get_ticket` fetch in `agent-cli plan --from-ticket`,
the push→`repo_connections` lookup + fan-out in `agent-cli reindex-push`. An enrichment failure
fails that job with captured stderr; no new `jobs` status.

---

## R7 — Job queue ⚠️

1. `agent-cli enqueue <action> -- <argv…>` → `orchestrator.enqueue_job` → `db.create_job(action, args_json={"argv": [...]}, priority, timeout_seconds)` → status `queued`
2. `agent-cli worker` → `JobWorkerPool.run_forever` → `_dispatch_loop` → `db.claim_next_job` (respects `AGENT_ORCHESTRATOR_MAX_WORKERS`, `MAX_PER_TENANT`)
3. `_run_job` → `shlex.split(AGENT_ORCHESTRATOR_CLI_COMMAND) + [action] + argv` → `subprocess.Popen` → `db.set_job_pid`
4. Exit 0 → `db.complete_job(status="succeeded")`; non-zero → `failed` + stderr captured; timeout → `_terminate_process`
5. `pause`/`resume` act on **queued** jobs; `cancel` also terminates a **running** one by pid
6. `retry_with_backoff` wraps transient external calls

**Note:** R6's three handlers now all call `enqueue_job` (ADRs 0024/0026); `SchedulerLoop` and
`agent-cli enqueue` also submit. What is *not* auto-submitted: Model A CI results and the
customer-driven triggers (A1/A2).

---

## R8 — Docs↔code bridge ✅

1. **Stop hook** `scripts/hooks/docs_bridge_refresh.py` → `docs_bridge.build_index(repo_root, DEFAULT_DOC_ROOTS)`
   → `parse_sections` (heading + line span) → `resolve_file_mentions` (frontmatter `files:` + literal paths validated against `codebase-map.json`) → `.agent-docs-bridge.db`
   - **`EXCLUDED_DOC_DIRS = ("archive",)`** — nothing under `docs/archive/` is indexed, so the hook
     can never name superseded material as a reconcile target
     ([ADR 0066](../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md))
   - **Prunes** rows whose `doc_path` no longer exists (rows are otherwise only replaced per-doc, so
     a moved or deleted doc lingered forever); `build_index` returns `docs_pruned` alongside
     `docs_indexed` / `sections_indexed` / `mentions_indexed`
2. **PostToolUse hook** `scripts/hooks/docs_sync_nudge.py` → `docs_relevant_to_files({edited files})` → prints the governing doc sections
3. That printed list **is the reconcile set** for the `/tech-change` loop ([../guardrails.md](../guardrails.md) A4)

## R8b — Spec-status rollup ✅

1. **Stop hook** `scripts/spec_status_rollup.py --write` (stdlib only, no repo imports) parses the
   `**Status:**` line of every `docs/constitution/specs/*/*/spec-plan.md`
2. Regenerates, between `<!-- BEGIN/END GENERATED: spec-status -->` markers: `specs/README.md`'s
   status columns, `status/not-built.md`, `roadmap/unit-catalog.md`'s unit table, `CLAUDE.md` §8.
   The per-spec `tests N` field accepts the before/after form `tests 189 → 212` (last number
   wins); the single **test baseline** figure in §8 is the highest verified `N passed` found in
   any `docs/status/*-implementation-log.md` (the Status-line `tests` field is too sparse to rely
   on — most specs never carried one)
2b. Regenerates `architecture/09-architecture-decisions.md`'s ADR table between
   `<!-- BEGIN/END GENERATED: adr-index -->` markers — **a second authored source**: each ADR's own
   `# NNNN. Title` heading and `**Status:**` line (`render_adrs`, `DECISIONS`). The hand table it
   replaced had drifted to 39 rows topping out at 0050 while 66 ADRs existed
   ([ADR 0066](../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
   Sibling links inside an ADR Status line (a bare `0030-slug.md` target) are rewritten to point at
   `../decisions/` because the table renders one directory across from where they were authored
3. Regenerates the newest-first **entry index** (`<!-- BEGIN/END GENERATED: log-index -->`, with
   per-entry line ranges) at the top of every `docs/status/*-implementation-log.md` and
   `direction-wedge.md` — additive only, no entry is moved or deleted (guardrail N12)
4. `--check` exits non-zero on drift; `--migrate` was the one-off seeding pass.
   **The spec-plan Status line is the only authored source of build status**
   ([ADR 0051](../../../decisions/0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md));
   **each ADR's own Status line is the only authored source of the ADR index** (ADR 0066)

---

## R9 — Digest scheduler + rejection write-back ✅

1. `notify_approval_created(..., conn, org_id, approval_id)` resolves each org member's `frequency`
   for `event_type="approval"`/`channel="email"`: `"off"` → nothing recorded; `"immediate"` → sent now;
   otherwise → `db.record_notification_delivery(status="queued")` and no send yet (D4 default: digest
   for anything but approvals)
2. `agent_core/orchestrator.py::DigestScheduler` — a daemon thread started/stopped from
   `agent_monitoring/api/_app.py::create_app`'s lifespan alongside `JobWorkerPool`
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
   `agent_monitoring/api/_app.py::create_app`'s lifespan alongside `JobWorkerPool`/`DigestScheduler`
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
   `_enqueue_auto_decision_if_delegated` (cli/dossier.py) fires after every dossier-gate `create_approval` —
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

---

## R12 — Track C: cloud operations (read + propose) — [ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) + [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)

Read-only cloud/CI access in the execution runtime; the runtime never issues a mutating cloud,
pipeline, or deploy call. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

### R12a — Infrastructure live inventory + drift Q&A ✅ (spec phase-b/21 unit R6, 2026-08-30, stub-verified)

1. `agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--live]` →
   `agent_core/cli/infra.py::_cmd_infra_audit_inventory` builds a `TenantEnvironment` (binding only — credentials
   resolve inside the adapter via `SecretResolver`, VD3).
2. `infra_audit.run_live_inventory(tenant_env)` → `integrations/cloud_query.query_live_resources`
   dispatches on `cloud_provider` to the Azure / AWS / GCP adapter — **one** `list`/`get`/`describe`
   call, normalized to `LiveResource(symbolic_name, resource_type)`. Read-only by construction.
3. `--live` + Azure + a Bicep template present → `run_live_drift_check` adds presence/absence drift.
4. `agents/infrastructure.py::InfrastructureAgent.execute` narrates the structured lists and answers
   `--question`, grounded — it names no resource absent from the lists. Pure scheduled-drift path
   (no inventory, no question) delegates to `InfraDigestAgent` unchanged.
5. `create_audit_report(kind="infra")` → visible in **Activity**. No gate, no proposal, no command.

### R12b — Infrastructure change proposal + SRE/Ops gate ✅ (spec phase-b/22 unit R7, 2026-08-30, stub-verified)

1. `agent-cli infra-propose --cloud {azure,gcp,aws} --change "<intent>" [--repo-path .] [--open-pr]
   [--dry-run]` → `agent_core/cli/infra.py::cmd_infra_propose`. Read-only pre-read (`run_live_inventory`, best-effort).
2. `agents/infrastructure.py::InfrastructureAgent.propose_change` → one LLM call → a `ChangeProposal`
   (`cloud_ops/proposal.py`, VD1): `summary` / `rationale` / `risk` / `risk_level`, `commands`
   (literal `az`/`gcloud`/`aws` argv lists **for a human**), `iac_patch`|null, `rollback`,
   `expected_check` (read-only). `validate()` rejects a shell-string command, a non-CLI first token,
   and commands with no `expected_check`.
3. `cloud_ops/iac.find_declaring_template` (Bicep discovery + shallow `*.tf` grep) → declared ⇒
   `iac_patch` populated; `--open-pr` ⇒ `github_pr.open_draft_pr` opens a **draft** PR on a fresh
   branch (`--draft`, never a push to `main`/an existing branch). Not declared ⇒ commands only.
4. `--dry-run` prints `ChangeProposal.to_markdown()` and stops. Otherwise
   `hosted_client.post_cloud_proposal` → `POST /api/cloud-proposals` (bearer PAT) → the hosted app
   records a `pending_approval` run + one `approvals` row `type="cloud_change"`,
   `assigned_to` = the org's `org_personas['sre_ops']` user (earliest org admin as substitute,
   [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)),
   proposal JSON in `patch_data`. Fail-open spool (`~/.agent-platform/spool/cloud-proposals.jsonl`)
   if the hosted API is unreachable.
5. **STOP.** The human runs the `commands[]` in the coding tool's terminal.
6. `agent-cli infra-verify --proposal <id>` → `hosted_client.get_cloud_proposal` →
   `cloud_ops/verify.run_expected_checks` (read-only, via an injected reader — no shell-out;
   `unverified` unless a comparable observation exists, never a silent `pass`) →
   `POST /api/cloud-proposals/{id}/verification` records the `CheckResult` under
   `patch_data.verification`. Recording never resolves the gate.
7. Approve/reject: `_require_cloud_change_approver` (the assigned SRE/Ops user or any org admin).
   Approving records the plan is **sanctioned to run** — no on-approve hook, nothing executes
   ([ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).

### R12c — DevOps pipeline read + re-run proposal ✅ (spec phase-b/23 unit R8, 2026-08-30, stub-verified)

```
agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]
1. cli.cmd_pipeline_audit → _pipeline_ctx (repo slug from git remote; ADO org/project or AWS
   tenant_env per system) → pipeline_query.list_pipelines(system, ctx)  [GET workflows / build
   definitions / codepipeline list_pipelines — read-only, per-system adapter]
2. pipeline_query.recent_runs(system, pipeline.id, ctx) per pipeline  [GET runs — read-only]
3. ContextBus(pipelines=[…], pipeline_runs=[…], pipeline_question=--question) →
   agents/devops.py::DevOpsAgent.execute → narration (## Summary / ## Pipelines / ## Recent runs
   / ## Answer), grounded only in the two lists
4. --dry-run: print, stop.  else: create_audit_report(kind="pipeline") + a run record → Activity.
   No gate.

agent-cli pipeline-rerun-proposal --system <s> --run <id> [--pipeline <id>] [--dry-run]
1. cli.cmd_pipeline_rerun_proposal → _locate_run (frozen interface only: list_pipelines +
   recent_runs; a minimal PipelineRun stand-in if the read can't find it)
2. DevOpsAgent.propose_rerun(run, system) → ChangeProposal (deterministic, no LLM): commands =
   [["gh","run","rerun","<id>"]] / [["az","pipelines","run","--id","<id>"]] /
   [["aws","codepipeline","start-pipeline-execution","--name","<p>"]] — literal text FOR A HUMAN;
   expected_check = a read-only `gh run view` / `az pipelines runs show` / `get-pipeline-state`
3. proposal.validate() (`gh` is now an allowed first token, cloud_ops/proposal.py::_CLOUD_CLIS)
4. --dry-run: print, stop.  else: hosted_client.post_cloud_proposal → POST /api/cloud-proposals →
   one `cloud_change` approval assigned to the org's SRE/Ops slot (R12b's mechanism, ADR 0063).
   Spool on failure. The runtime NEVER calls a CI trigger API; there is no --trigger/--now flag.
```

### R12d — DevOps new-pipeline authoring ✅ (spec phase-b/24 unit R9, 2026-08-30, stub-verified)

```
agent-cli pipeline-author --system {github,azure,aws} [--section-07 <path>] [--open-pr] [--dry-run]
1. pipeline_query.list_pipelines(system, ctx) — warn if a pipeline already exists (read-only)
2. DevOpsAgent.author_pipeline(repo_root, system, section_07): inspect the repo's REAL build
   (pyproject/pytest, package.json scripts.test, Dockerfile, lint) + §07 text if given → LLM →
   a pipeline definition that runs the repo's actual test command (VD2 — never a template)
3. yaml.safe_load validity check; re-prompt once, else emit with an "INVALID — needs hand-fixing"
   banner
4. ChangeProposal: iac_patch = the new file (`.github/workflows/*.yml` / `azure-pipelines.yml` /
   `buildspec.yml` + CodePipeline note), commands = the human enable step. No expected_check that
   runs the pipeline.
5. --open-pr → github_pr.open_draft_pr (draft, fresh branch, never a merge).  Non-dry-run →
   post_cloud_proposal → SRE/Ops gate.  No --deploy/--apply flag — authoring only.
```

### R12e — SRE reliability-posture digest ✅ (spec phase-b/25 unit R10, 2026-08-30, stub-verified)

```
agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}] [--repo-path .] [--dry-run]
1. cli.cmd_sre_digest → agent_core/sre_digest.py::collect_signals(repo_root, tenant_env, ci_system,
   pipeline_ctx) — DETERMINISTIC, no LLM. Five SubSignals, each present|absent (VD3, never fatal):
     - cloud inventory + drift : R6 run_live_inventory / run_live_drift_check   (skip if no --cloud)
     - pipeline runs           : R8 pipeline_query.list_pipelines + recent_runs (skip if no --system)
     - architecture audit      : monitoring_db.get_latest_audit_report(kind="compliance") — the
                                 phase-4/01 row, CONSUMED not re-run
     - incidents               : <repo>/incidents/*.md via incident_learning._parse_postmortem
2. ContextBus(sre_signal_bundle=bundle.to_dict()) → agents/sre.py::SREAgent.execute →
   ## Reliability Posture / ## Risks (source + low|medium|high severity) / ## Check Before Release,
   grounded only in the bundle. Proposes NOTHING — no commands, no ChangeProposal, no gate.
3. --dry-run: print, stop.  else: create_audit_report(kind="reliability") + a run record → Activity.
   The approvals table is never touched (asserted).
── the §11 Deployment-View sign-off that ratifies this digest is unit D4's, not built (VD4) ──
```

All five Track C runtime flows now built: **R12a** infra Q&A, **R12b** infra propose + gate,
**R12c** pipeline read + re-run proposal, **R12d** pipeline authoring, **R12e** SRE digest. Every one
is read-and-propose only; the runtime issues no mutating cloud / pipeline / deploy call
(grep-enforced, `tests/agent_core/test_cloud_query_readonly.py` — the consolidated Track C scan).

---

## R13 — Customer-granted cloud access: connect, then resolve per run ✅ — [ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) + [ADR 0079](../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) + [ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)

Unit R12 · spec [phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md).
**Two flows, and the split is the point.** The connect flow runs once, in the browser, driven by a
human; the resolve flow runs on every read, in the execution runtime, with no human and no stored
credential. Nothing here is a loop — there is no background sweep, no drift cron, and no scheduled
re-validation (VD4, [ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).

### R13a — Connect (once, per cloud, by an org admin)

```
Settings → Connect cloud   (components/ConnectCloud/index.tsx::ConnectCloudSection → CloudGrantCard, one
                            per cloud; extracted from Settings/ in unit R14 tasks/01)
1. step "none"    — OUTCOME-FIRST copy leads ("...read the names and configuration of your
                    resources, and nothing else"); the playbook §5 "what stops you reading
                    everything?" answer is one <details> click away, not buried (ADR 0082 §4).
                    tick feature scopes. pipeline_read renders on AWS ONLY (ADR 0078 §5) — on the
                    other two it is ABSENT, not disabled: neither Azure Pipelines (ADO PAT) nor
                    GitHub Actions (App token) is on a cloud IAM plane, so a greyed box would
                    promise a capability that cannot exist.
                    AZURE ALSO COLLECTS tenant + subscription + resource group HERE, before the
                    artifact renders — the role assignment is scoped to that resource group, and a
                    hand-edited --scope is exactly where an over-grant sneaks in (Azure §6.3).
                    AWS: a forward note that region selection comes on the next step (the grant
                    must exist before aws_regions can be PATCHed).
                    PRE-FLIGHT (unit R14, ADR 0082 §2): before the grant is minted the admin is
                    asked, in plain terms, whether they can create the identity this cloud needs —
                    "I don't know" is a first-class answer. We CANNOT verify it (no cloud access
                    yet, by design) and the copy says so; it routes self-serve vs delegated
                    (tasks/02), it does not gate. Stored on the grant as
                    preflight_can_create_identity (yes|no|unknown), mutable by a later PATCH.
     → POST /api/orgs/{id}/cloud-grants   (admin only; body carries preflight_can_create_identity)
         → mints an opaque audience + external id … EXCEPT on azure, where both are NULL (VD6a):
           that leg rides Entra's fixed api://AzureADTokenExchange audience and carries no per-org
           claim at all, so there is no minted value to show and none to paste back.
         → row stored `pending`. Only a passing validate ever sets `active`.
     → (azure) PATCH .../cloud-grants/azure with the three references
2. step "deploy"  — GET .../cloud-grants/{cloud}/template
                    aws   : FIRST the panel asks one branching question (unit R17, ADR 0090 §1):
                            "has this AWS account already been connected to VyomGrid before — by
                            this org or another?" — answered by the admin, never inferred (no
                            credential, no read access before `active`). The answer is sent as
                            ?account_state=new|existing, with NO silent default (a 400 if omitted).
                            account_state=new → render_aws_combined_template: today's single-stack
                            CloudFormation template — IAM OIDC provider + a role whose trust policy
                            pins BOTH audience and subject with StringEquals, plus an inline policy
                            holding exactly the granted scopes' actions. Never ReadOnlyAccess.
                            Role + stack are named VyomGridFederatedReadRole-<first 8 of external_id>
                            (per grant, ADR 0084 — never a lookup key). The response also carries a
                            quick_create.console_url backed by a short-lived signed public URL
                            (GET /api/cloud-grant-templates/aws?token=…, no audience in it, and only
                            ever the combined template); download-and-upload stays the primary path.
                            account_state=existing → render_aws_role_template: the role alone,
                            taking the account's existing OIDC provider ARN as a template Parameter
                            (never a same-stack {Ref}) — IAM permits exactly one provider per URL
                            per account, so a second combined stack would fail EntityAlreadyExists
                            and roll back. The response carries add_client_id_command /
                            list_providers_command instead of quick_create — the admin runs
                            `aws iam list-open-id-connect-providers` to find the ARN, extends its
                            trust with `aws iam add-client-id-to-open-id-connect-provider`, then
                            uploads the role-only template passing that ARN as the parameter.
                    gcp   : a gcloud sequence AND equivalent Terraform — WIF pool + provider pinning
                            audience and subject, a service account with only the scoped roles, one
                            principal:// impersonation binding. Never roles/viewer, never a
                            principalSet://…/* binding.
                    azure : a shell block (az ad sp create, then role assignments). NO browser step,
                            and none is possible — /adminconsent consents to API permissions and
                            this app requests none, so it returns AADSTS1003031 (VD11). The
                            admin-consent URL key is removed from the client type entirely and
                            never renders (unit R14, Review Note 2).
                    → THE ARTIFACT ITSELF is behind an always-present "show me exactly what this
                      runs" <details>, closed by default so plain language leads, one click for the
                      security reviewer — never hidden, never flagged (unit R14, ADR 0082 §4). GCP
                      also exposes the Terraform equivalent there ("run one, not both").
                    → THE ADMIN RUNS IT IN THEIR OWN CONSOLE. This platform never executes it, never
                      asks for a credential, and never holds one. Rendering text is not execution,
                      so ADR 0015 is not in tension.
3. step "verify"  — the admin pastes back what THEIR console produced, format-checked client-side
                    before the button enables (a typo otherwise fails minutes later with a message
                    from the cloud vendor, not from us):
                    aws   : PATCH aws_role_arn                    ^arn:aws:iam::\d{12}:role/.+$
                            AND a region multi-select (unit R16, ADR 0087 §2) — a short closed
                            list, starts empty, PATCH aws_regions. grantStep holds at "deploy"
                            until BOTH the ARN and ≥1 region are saved, so the Verify button
                            cannot appear on a region-less grant (VD2 — no default, ever).
                    gcp   : ONE paste box (unit R14, VD10) — the admin pastes the script's last two
                            echo lines; the client parses the provider resource name AND the
                            service-account email out of it and cross-checks project number vs id
                            BEFORE any call, then PATCHes both.
                    azure : already carried from step 1
     → POST .../cloud-grants/{cloud}/validate    — ON DEMAND ONLY, the only path to `active`
         → VD5's four checks: (a) a live exchange, (b) a live read per granted scope,
           (c) trust pinned to THIS grant, (d) not over-privileged.
         → (aws, unit R16 / ADR 0087 §3) check (b) runs once per (scope, region) — one
           `validation_checks` entry per pair, each carrying a `region` key; the grant reaches
           `active` once every scope has passed in ≥1 region, a failing region is a non-blocking
           `ok:false` row. (a)/(c)/(d) are role properties, NOT regional — single rows always.
           The panel (`ValidationReport`) groups the AWS check list by region; GCP/Azure and a
           pre-R16 grant carry no region and render the flat list unchanged.
         → (c)/(d) commonly report `checked: false` — they need an IAM read the closed role list
           deliberately does not grant, so on a CORRECT least-privilege grant they cannot run. That
           is the expected, good outcome; the panel renders THREE states, never two.
         → over-privileged ⇒ still `active`, with the warning ranked first and the roles repeated
           in `write_capable_roles` so the UI finds them without parsing prose (VD5(d)). The
           customer's own IAM is the authority on what they choose to grant.
         → every FAILING check resolves to one of ten connector-generic classes (unit R13
           tasks/02, agent_core/connector_failures.py) BEFORE it reaches the panel; the outcome
           carries a top-level `failure_class`, stored in `validation_failure_class`. The panel
           keys its message on the class, not on vendor prose. `service_disabled` ≠
           `permission_denied` even though both are HTTP 403 — only `permission_denied` is
           evidence of least privilege (`is_evidence_of_least_privilege`, ADR 0081 §5), and
           `service_disabled` ships the exact `gcloud services enable …` fix.
         → a first FAILING validate with class `not_propagated` (or unclassified) is presented as
           provisional: ARM/IAM propagation takes ~45–90s, and an admin shown `invalid` inside
           that window hunts a mistake that does not exist. A `permission_denied` is shown as-is.
         → the whole outcome is DURABLE (unit R13 tasks/01): the panel renders the stored grant,
           so the warning above survives a page reload. A platform-side failure is `check_failed`
           (not in the taxonomy) and never clears prior evidence.
3b. T1 Guide — the connector remediation pass (unit R15 tasks/01, ADR 0083). For a NON-`active`,
                    non-`check_failed` validate outcome ONLY (an `active`/over-privileged grant has
                    nothing to guide):
                    api.py::_attach_connector_remediation → agent_core.connector_remediation.guide(
                      failure_class = outcome's stored class (R13 — NEVER re-derived),
                      provider_raw_text = last_error, grant's NON-SECRET reference fields (no
                      audience/external_id), requested scopes, the rendered artifact (best-effort),
                      the pre-flight declaration, the curated KB)
                    → THE FIRST LLM CALL REACHABLE FROM THE HOSTED PLATFORM. Runs in agent_core
                      behind the LLMClient protocol; api.py holds no prompt text / provider name /
                      model import. Input-gated to ADR 0083 §2's six fields (a module guard fails
                      import on drift); no DB handle, no cloud credential, no tool loop, no egress
                      (tasks/02), nothing scheduled (ADR 0068).
                    → KB signature match → explanation + the exact command from the KB (GCP
                      `service_disabled` reuses R13's `gcp_service_disabled_remediation` so the
                      command is byte-identical to the failing check's stored `remediation`); model
                      narrows to phrasing. No match → the model reads the error and PROPOSES a
                      one-line step, marked as a proposal. `unclassified` → the provider's exact
                      text, byte-equal, + "we do not recognise it" (no model call).
                    → the model fills ONLY `explanation` and (no-KB) `command`; it CANNOT set the
                      class, emit a template/policy (dropped by `_sanitise_command`), or stream —
                      `steps` are a deterministic per-class list. The typed `RemediationResult` is
                      returned in the validate response under `remediation` (NOT persisted — a
                      per-attempt aid; R13's evidence is what persists). `ConnectCloud/Remediation.tsx::
                      RemediationGuide` renders it beneath `ValidationReport`, silent while a first
                      `not_propagated` failure is still provisional.
                    → FAIL OPEN: model unreachable / timed out (20s) / off-contract ⇒ R13's class +
                      the KB answer, never a blocked connect.
                    → telemetry: one `model_pass_telemetry` row (migration 0036) per pass —
                      `pass_version` + `disposition` (kb_hit|model_proposal|failed_open|unclassified)
                      + `cost_usd`/tokens (NULL on a KB hit, never 0). Written by api.py via
                      `db.record_model_pass_telemetry` — the pass has no DB handle (P6 keys on
                      `runs`; this is the first LLM call outside one — Review Note 10).
3c. T2 re-render + T3 escalation (unit R15 tasks/03, ADR 0083 §1/§3/§5). Same gate as 3b — only a
                    NON-`active`, non-`check_failed` outcome.
                    → T2 (`api.py::_t2_render_correction` →
                      `agent_core.connector_escalation.render_correction`) fires DETERMINISTICALLY
                      for `scope_mismatch` / `resource_conflict` / `input_invalid` — no model call —
                      by re-invoking THE SAME renderer (`render_aws_combined_template` /
                      `render_gcp_grant_template` / `render_azure_grant_template`) the artifact
                      already used, from the grant's CURRENT structured values. The corrected
                      artifact + a diff + a fixed "nothing changes until you re-run it" statement
                      ride in the validate response's `t2`; the grant drops to `pending`
                      (`db.set_org_cloud_grant_status`) — `audience`/`external_id` NEVER re-minted.
                    → for every OTHER class, one bounded judgment call
                      (`agent_core.connector_escalation.judge_escalation`, its own prompt pair)
                      decides `verdict`: `"rerender"` re-runs the same T2 path (`force=True`);
                      `"renderer_bug"` triggers T3; `"none"` (incl. any model failure/timeout — fail
                      open) does neither. The model never sets a `FailureClass` and never authors a
                      template — `evidence` is sanitised prose only.
                    → T3 (`api.py::_maybe_escalate_connector_failure`): dedups by a signature —
                      `connector_remediation.cache_signature_and_redacted_text` (the SAME function
                      T1's cache lookup uses) — across EVERY org via a cross-org `patch_data` scan
                      (`db.find_open_connector_escalation`); rate-limits via
                      `db.count_recent_connector_escalations`; then — ONLY if
                      `AGENT_PLATFORM_ESCALATION_PUBLISH` is set (ADR 0089; else `t3.status ==
                      "disabled"`, no push, no approval row) — opens a branch + ONE evidence-only
                      commit (never a renderer code diff) + `gh pr create` against THIS repository
                      via `api.py::ConnectorEscalationPublisher` (enabled form works in a throwaway
                      `git worktree`, never this checkout's own HEAD/index), and reuses R11's
                      `pr_review` type —
                      `db.create_pr_review_approval(..., persona="sre_ops", assigned_to=<resolved>)`
                      — a SECOND producer of the same gate, never a new one. No migration.
                    → resolution: `approve_approval`/`reject_approval` branch on
                      `approval["persona"] == "sre_ops"` BEFORE reaching R11's own (unassigned)
                      `_approve_pr_review` path — gated by `_require_pr_review_escalation_approver`
                      (assignee-or-admin, mirrors `_require_section_ratification_approver`'s
                      `sre_ops` branch, ADR 0074's pattern). Approve grows the shared
                      `connector_remediation_cache` (tasks/02) so the next org with the same
                      signature is answered with NO lookup — never merges or deploys the PR (ADR
                      0064); reject just records the decision. `agent_core/connector_escalation.py`
                      makes no git/`gh`/cloud-SDK call at all — every write lives in `api.py`.
3a. step "connected" — the EVIDENCE PANEL (unit R14 tasks/03, ADR 0082 §5). Renders from the stored
                    grant only — NO probe runs on view (ADR 0068), evidence is shown with its
                    gathered-at date.
                    → OverPrivilegeBanner sits beside the badge, a plain <div> (never collapsible),
                      on every load until the grant is narrowed — keyed on the STORED
                      `over_privileged` class so an AWS ReadOnlyAccess / GCP roles/viewer signal
                      (prose in `warnings`, no `write_capable_roles`) is not missed (Criterion 6).
                    → "what this connection cannot do": scopes NOT granted → not readable (derived
                      from the grant's closed scope set); a read the cloud EVALUATED AND REFUSED →
                      "verified boundary" ONLY when `denial_is_evidence` (api.py derives it +
                      per-check `denial_is_evidence` from `connector_failures.is_evidence_of_least_privilege`,
                      permission_denied only). A `service_disabled` denial → "inconclusive", in
                      those words — identical on an over-privileged account, proves nothing.
                    → the pinning/least-privilege checks state the inversion inline: `checked: true`
                      there means the role is over-privileged.
                    → each cloud links its OWN audit trail (CloudTrail / Cloud Audit Logs / Activity
                      Log); the AWS text names the assumed-role identity shape carrying the
                      external_id prefix. GCP: a note that the connect script already printed the
                      least-privilege proof.
4. disconnect     — DELETE .../cloud-grants/{cloud} removes OUR RECORD AND REVOKES NOTHING (VD7).
                    The confirm dialog names the customer-side action per cloud BEFORE it fires —
                    delete the IAM role + OIDC provider / the WIF pool + service account / the
                    enterprise application. Saying "disconnected" without that leaves a live trust
                    relationship the admin believes they removed.
                    → AWS's command is `cloudRevocationCommand(cloud, grant)`, interpolating the
                      grant's own `aws_stack_name` (ADR 0084 §1). It was a FIXED stack name until
                      2026-09-05 and named a stack that does not exist — the one instruction that
                      cuts our access, broken.
                    → on an `active` grant the dialog ALSO states what reconnecting costs
                      (`CLOUD_RECONNECT_COST`): a new audience is minted on the next POST (VD6, the
                      409), so AWS/GCP console work must be redone. Azure says the opposite, and
                      structurally — VD6a mints NO per-grant value, so reconnecting is re-pasting
                      three GUIDs. The DELETE response carries the same warning, but `run()`
                      discards the body: after the irreversible click it is a receipt, not a warning.
── the panel reads its step from the GRANT ROW, never from local UI state, so a customer who closes
   the tab mid-handshake (the normal case: deploying a stack takes minutes and often a different
   person) returns to where they were — and re-entry NEVER re-mints an audience, which would
   invalidate the stack they already deployed ──
```

### R13a′ — Delegate the cloud step (unit R14 `tasks/02`, ADR 0082 §3)

```
When the org admin cannot create the identity themselves (pre-flight "no"/"I don't know"), or
cloud access sits with a separate team on a change-ticket schedule:

1. Admin, on the CloudGrantCard → DelegationPanel: types who will finish it (name/email, shown
   back as the wait state — NOT mailed) →
     POST /api/orgs/{id}/cloud-grants/{cloud}/delegation   (admin only + CSRF; 409 if already active)
   → mints a signed single-purpose JWT (auth.create_cloud_delegation_token: HS256/session_secret,
     purpose "cloud-grant-delegation", {org_id, cloud, jti}, 14-day exp) + writes migration-0035
     columns via db.set_org_cloud_grant_delegation (fresh jti; audience/external_id UNTOUCHED, VD2)
   → returns a copy-me link  {base}/app/?delegation_token=…&org=…&cloud=…   shown ONCE.
2. The admin copies it and sends it however they already talk to that person.
3. Recipient opens the link (NO account). App.tsx sees delegation_token in the URL and renders
   ConnectCloud/index.tsx::DelegatedConnect INSTEAD of the authed shell, BEFORE fetchMe — so no sign-in
   screen (Step 5: no login funnel). First GET .../cloud-grants/{cloud} under the capability stamps
   delegation_opened_at → the admin's wait state flips "sent" → "opened".
4. The recipient sees the SAME CloudGrantCard flow (minus scope choice / pre-flight / disconnect /
   the delegation panel itself), runs the artifact in THEIR console, PATCHes the paste-back, and
   POSTs validate — every call carrying the capability as a bearer token.
   → api.py::_authorize_cloud_grant_action enforces server-side: the token reaches EXACTLY the
     single-grant read, …/template, paste-back PATCH (a body with feature_scopes or
     preflight_can_create_identity → 403), and …/validate, for its own (org, cloud) only. The jti is
     re-checked against the row every request, so a revoke or re-issue lands in the same cycle — no
     cached allow. Any other route → 401 (the JWT is not a PAT hash). Paste-back / validate done
     this way store updated_by / validated_by = "delegation:<jti>" — attributed to the link.
5. Admin can DELETE .../cloud-grants/{cloud}/delegation any time → immediate; clears the jti.
   An expired / revoked / tampered link shows DelegatedConnect's self-explaining dead end — no org
   data, no member data, no login prompt.
── re-issuing a link mints a new jti (killing the previous link) and NEVER re-mints the grant's
   audience, so a stack the recipient already deployed keeps working ──
```

### R13b — Resolve (every run that reads a customer's cloud)

```
any Track C read (F20a/F20c) or A6 observability read
1. adapter → cloud_credentials.resolve_cloud_credential(cloud, org_id, feature, conn)
2.   → org_cloud_grants row for (org_id, cloud); not `active` ⇒ None
3.   → aws : mint a signed JWT (aud = the grant's audience, sub = org:<org_id>) via cloud_issuer
             → sts:AssumeRoleWithWebIdentity
       gcp : the same assertion → STS token exchange → service-account impersonation
       azure: NO assertion from our issuer at all (ADR 0080) — ManagedIdentityCredential in OUR
             tenant → ClientAssertionCredential(customer_tenant, app_client_id) → an app-only token
             for the consented service principal in the customer's tenant
4.   → CloudCredential(credential object, expiry)   … or None
5. None IS A SUPPORTED OUTCOME, NOT AN ERROR — it is the execution_mode=local / self-hosted path,
   and on Azure also the off-Azure-compute case (a managed-identity token is unobtainable there).
   The adapter falls back to its pre-existing SecretResolver path unchanged, and the failure
   message names BOTH remediations — connect a cloud grant, OR configure the secret store.
6. the adapter's ONE existing read call, unchanged. Read-only by construction, grep-enforced.
```

**The customer's own cloud is the enforcement point, not our code.** The whole unit exists so that
what we hold is a reference, revocable unilaterally by the customer, with nothing to leak: no
credential of theirs exists anywhere in this system.

## R14 — The ordered first import that populates the product roster ✅ — [ADR 0093](../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) + [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/04-first-import.md) `tasks/04`. Sequences the existing, **unmodified** `RepoOnboarder.run` once per
repository named in the org's `repositories` ontology answer — it does not replace that path, only
orders calls to it. Entirely stateless across HTTP/CLI calls: the suggested order, the order used,
and any conflict are computed fresh every time and returned in the response — no new table holds
"the import" between calls.

```
agent-cli import-product --org-id <id> [--order u1,u2,...] [--resolutions '{...}']
  POST /api/products/{product_id}/import   {order?, resolutions?}
    → agent_core.agents.product_import.run_product_import
1. read the `repositories` answer (agent_core.ontology.loader — skips a `produced_by="auto"`
   unconfirmed row, same rule compute_completeness uses)
2. derive_repo_import_order(repositories)  →  suggested_order   (agent_core/ontology/import_order.py,
   tasks/02 — backends, then database, then frontend, then other)
3. used_order = caller's `order` verbatim, else suggested_order   (never validated against the
   suggestion — ADR 0095 §2, a human may always reorder)
4. for each url in used_order, IN ORDER:
   a. find-or-create its repo_connections row (matched by remote_url within the org)
   b. RepoOnboarder().run(repo_url=url)   — UNCHANGED, the same call single-repo onboarding uses;
      its return already carries the freshly materialized codebase_map, so there is no second read
      and no read of any OTHER repo's map (Review Note 9)
   c. import_repo_proposal(...) derives from THIS repo's map only:
        propose_block(url, role)          → one product_blocks row, "one deployable thing" grain
                                             (ADR 0093 §2), block_key = a deterministic slug of the
                                             URL (same URL ⇒ same key, every run)
        propose_seams(block_key, map)     → one product_seams row per HTTP endpoint the map
                                             reports, contract_kind="http"
      – identical to what's already stored ⇒ writes nothing (idempotence)
      – new block_key ⇒ insert
      – existing block_key, kind/name/owner_persona differ ⇒ CONFLICT (no auto-match, ever —
        Review Note 4): halt before writing anything for this repository, return the existing block
        list beside the proposal and named options (keep_existing / take_proposed / merge /
        new_block)
      – every proposed seam's consumer is recorded `unknown` (never zero rows — ADR 0093 §5); level
        1 cannot see who calls it without reading a second repo, so it says so
   d. on conflict: STOP the whole import here — repositories already imported earlier in this call
      keep their writes; repositories after the stopped one are not attempted
5. no conflict ⇒ §05 is derived ONCE, after the loop (tasks/05's deriver; tolerated absent until
   then — Step 6, never per repository)
6. resume: call again with `resolutions = {block_key: {"action", "target_block_key"?}}` — the
   already-imported repositories re-propose identically and write nothing; the previously
   conflicting one applies the resolution and the loop continues past it
```

**Why no import-state table.** This task's one-migration budget was spent on `tasks/03`'s roster
tables. Persisting "the import" would need a fifth table this unit did not spend on — instead the
whole operation recomputes from the ground truth (the `repositories` answer + the roster's current
rows) on every call, which is also what makes idempotence free: an unchanged repository always
re-proposes byte-identical rows.

**Not verified:** a live multi-repo import over real network clones within one HTTP request — the
same "exceeds any sane HTTP timeout" caveat `POST .../onboard` job-queues around applies here too,
and this route does not yet queue it (a production hardening pass should, exactly the way `POST
.../onboard` does for a single repo). Tests substitute `onboard_repo` with a fake that skips the
network entirely.

## R15 — The level-1 decision gate and the version-stamped per-repo hand-off ✅ — [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/07-level-1-gate-and-handoff.md)
`tasks/07`. The **first of the two mandatory human touchpoints** per feature (ADR 0094 §7; the
second is `tasks/09`'s close-time drift check). A gate on the **front** of the existing dossier
flow — not a new session kind, not one of `DOSSIER_GATE_TYPES`, and it never touches
`DOSSIER_GATE_SECTION` / `_maybe_open_closing_gate`.

```
POST /api/dossiers/{id}/level-1   {feature_description}
  → agent_monitoring.level_1.compute_level_1_dispatch(conn, org_id, product_id, feature_description)
      a PURE JOIN over product_blocks / product_seams / seam_consumers / block_realizations —
      no LLMClient, no scoring, NO codebase map, NO repo file path (Review Notes 8/9); bounded
      by block count
    1. tokens = words (len ≥ 3) of the description
    2. matched = blocks whose block_key/name/purpose/kind contains any token
    3. matched empty        ⇒ touched = ALL blocks  ("matched nothing — full roster, level 2 filters")
       matched non-empty    ⇒ touched = matched ∪ every block on the other end of a seam a
                              matched block touches   (seam closure — over-inclusive by design)
    4. touched seams   = seams whose provider or any consumer is in the touched set
       a seam with an evidence='unknown' consumer carries `unknown consumers — human check`
       (db.list_seams_with_consumers — the single implementation of ADR 0093 §5) and is NEVER
       rendered as "no consumers"
    5. touched sections = distinct describing_section of touched blocks + seams, each with its
       SECTION_ACCOUNTABLE_PERSONA
    6. repos = distinct repo_connection_id of block_realizations for the touched blocks
  → db.create_level_1_decision_approval(...)  — a `level_1_decision` approval, run_id NULL,
    tenant_id = org, patch_data.dispatch = the computed dispatch, persona `architect`,
    assigned_to = dossiers.claims_json["architect"].  ALWAYS opened — no confidence branch,
    no auto-approve, no "simple feature" shortcut (ADR 0094 §2).  Re-runnable: a second call
    opens a second gate.

POST /api/approvals/{id}/approve   (approval.type == level_1_decision)
  → _helpers._approve_level_1_decision  (assignee or org-admin substitute, same gate as every
    dossier gate)
    1. db.add_dossier_touches(kind="predicted", source="level_1_decision") — one row per touched
       block, seam and section; idempotent on UNIQUE(dossier_id, target_type, target_key, kind),
       so a second resolve inserts nothing.  `predicted` is NEVER overwritten by `tasks/09`'s
       `actual` rows — separate rows, and the gap between them is the benchmark (ADR 0094 §5)
    2. read baseline_sections version of "05" (0 if no §05 row yet)
    3. for each repo in dispatch.repos: if it has no hand-off yet, cut one via
       db.put_dossier_handoff — level_1.build_repo_handoff(dispatch, repo) = this repo's slice
       (its blocks + their realization paths), the seam contracts it must honour with owners
       and consumer states (a seam with unknown consumers is in EVERY affected repo's hand-off),
       and section_05_version.  Written ONCE — put_dossier_handoff refuses to overwrite
       (ADR 0094 §3), so a re-opened gate skips a repo that already has one

POST /api/approvals/{id}/reject   → records the scoping is not sanctioned; no touches, no
  hand-off; the dossier stays open for a fresh level-1 pass

GET /api/dossiers/{id}/handoffs/{connection_id}  → the stored document VERBATIM, including its
  §05 version stamp.  404 until the gate resolves.  Never regenerated on read (ADR 0094 §3) —
  if it were, the version stamp would be meaningless and `tasks/09`'s callback count
  unfalsifiable.
GET /api/dossiers/{id}  → gains `level_1` (the newest gate, or null) and `handoffs` (the stored
  documents) so the SPA renders both with no extra fetch.
```

**Why the hand-off is stored, not a message.** The §05 version it was cut from must stay
resolvable after §05 moves on, so that a later disagreement is attributable to a specific picture
of the product (ADR 0094 §3). `dossier_handoffs` was created by `tasks/06`'s migration `0042` —
`tasks/07` only writes the row.

**Not verified:** live SPA rendering of the panel and hand-offs against a real backend (no
browser run this session — backend criteria verified via a throwaway `TestClient` test, deleted
after, K7); Postgres (same pre-existing `alembic_version` wall as `0040`–`0042`).

## R16 — The `seam_change` callback and the callback benchmark ✅ — [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4/§5/§6/§7

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/08-seam-change-approval.md)
`tasks/08`+`tasks/09` (session B5, **built 2026-09-06**). `tasks/08` is the mid-flight callback;
`tasks/09` is the close-time drift check — the **second and last** mandatory human touchpoint
(ADR 0094 §7; the first is R15's level-1 gate). No migration in either task: `seam_change` and
`drift_check` are new `type` values on the existing `approvals` table.

```
POST /api/seams/{seam_key}/changes   {product_id, dossier_id, repo_connection_id?,
                                       breaks_existing_callers, proposed_change?,
                                       caused_by_unknown_consumer?}
  breaks_existing_callers is REQUIRED (422 if omitted) and taken VERBATIM — the platform holds
  no seam schema (ADR 0093 §1) and computes nothing here (grep for infer/predict/auto-detect
  over this path returns nothing, Review Note 6)
  → db.create_seam_change_approval(...)  — type='seam_change', run_id NULL, tenant_id = org,
    persona/assigned_to from the seam's owner_persona through dossiers.claims_json.
    patch_data = {product_id, seam_key, dossier_id, proposed_change, consumers (with each
    evidence), consumers_state, consumers_message, breaks_existing_callers,
    unknown_consumer_caused, notified_connections: [], notification_incomplete, landed: false}
  → IF breaks_existing_callers: notifications.notify_seam_change_consumers(...) — every
    connection holding a block_realizations row for a consuming block, ONE call per connection,
    through P4's notify_approval_created (no second notifier) — fires BEFORE the approval
    resolves. An evidence='unknown' consumer contributes no connection (it has no block to
    realize) and the payload is marked notification_incomplete=true; the platform NEVER
    renders "no consumers" for that case (ADR 0093 §5)
  → unticked: zero notifications, approval still opens

POST /api/approvals/{id}/approve   (type == seam_change)
  → _helpers._approve_seam_change  (assignee-or-admin substitute against the raising dossier)
    1. apply proposed_change.fields to product_seams (db.upsert_product_seam) and
       proposed_change.consumers to seam_consumers (db.upsert_seam_consumer)
    2. resolve_approval(approved)
    3. agent_core.agents.product_import.derive_section_05_from_roster(...) — the UNMODIFIED
       ADR 0048 input gate; bumps baseline_sections."05".version and stales its signer via D3's
       untouched recompute_section_staleness (best-effort — a missing model logs and never
       fails the approval)
    4. IF breaks_existing_callers: re-notify every consuming connection that it LANDED;
       patch_data.landed = true

POST /api/approvals/{id}/reject   (type == seam_change)   → writes NOTHING — seam and consumers
  untouched, no §05 re-derivation, no landed notification (assert seam.updated_at unchanged)

--- dossier close (no new route; hooked into the existing closing feature_scope approve) ---
  → benchmark.write_actual_touches(conn, org, dossier)
      actual = seams named by this dossier's seam_change approvals + their provider/consumer
      blocks + describing_section, UNION sections this dossier actually ratified — real
      signals, NEVER copied from `predicted` (task 09 Step 1)
  → benchmark.open_drift_checks(conn, org, dossier)
      diff = predicted ^ actual (symmetric — either direction).  no diff ⇒ nothing opens.
      diff ⇒ one drift_check approval PER AFFECTED SECTION (not per block/seam), assigned to
      whoever signed that section (section_ratification.resolved_by, else claims_json's
      accountable persona, else the org admin).  patch_data = {dossier_id, arc42_section,
      predicted, actual, classification: null}.  Idempotent — a section already carrying a
      drift_check for this dossier is skipped

POST /api/approvals/{id}/approve   (type == drift_check)  → classification="fine" — no miss.
POST /api/approvals/{id}/reject    (type == drift_check)  → classification="something_wrong" —
  a miss; the reject reason is the note.  NEITHER writes section text — the section's derived
  text already followed reality through the ordinary re-derivation path (ADR 0094 §6); an
  unresolved drift_check reports "pending" — neither a miss nor a success

GET /api/products/{id}/benchmark   → agent_monitoring.benchmark.compute_benchmark — COMPUTED AT
  REQUEST TIME from approvals + dossier_touches, no cache, no stored score:
    - callbacks per feature = seam_change approvals grouped by raising dossier_id
    - unknown_consumer_callbacks = the subset whose patch_data.unknown_consumer_caused is true
    - matched / unpredicted / unreached predicted-vs-actual counts, human_classification
      (fine｜something_wrong｜pending) from the section's drift_check approval(s)
    - joint_reading: low callbacks + predicted≈actual = success; low callbacks + predicted≠actual
      = silent drift — the two signals are reported side by side, never one collapsed score
  It gates NOTHING — no threshold, no warning banner, no blocked dossier anywhere in this path
```

**Why the benchmark reads `approvals` + `dossier_touches` directly instead of a stored
aggregate.** A cached number is exactly the "collapsed score" ADR 0094 §5 warns against, and a
periodic recompute job would be the poller ADR 0068 forbids. Two consecutive calls after a new
`seam_change` row reflect it immediately — no invalidation step exists because nothing is cached.

**Not verified this session:** Postgres (same pre-existing `alembic_version` wall as
`0040`–`0042` — no migration in this pair of tasks, so the wall is unchanged, not widened); a
real LLM call for the seam-change approve path's §05 re-derivation (a stubbed `BaselineDeriver`
and a stubbed LLM-client factory were used — the version-bump and staleness behaviour are
model-independent, same posture as R15); live email/Slack delivery for
`notify_seam_change_consumers` (P4's own channels are best-effort and already unverified live —
this session verified the call count, not delivery); live SPA rendering of the `seam_change` /
`drift_check` panels and the benchmark table against a running backend (`tsc -b` and
`npx vitest run` — 47 passed, unchanged — are the signals; no browser this session).
