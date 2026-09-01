# Feature → File Map

One row per feature: what invokes it, which files implement it, what it persists, which doc
governs it, and which test covers it. **A file appearing in two features means those features
share fate** — the reverse index at the bottom makes that explicit.

Status legend: ✅ implemented & runnable · ⚠️ code-complete, needs live env · ⬜ not started.

---

## F1 — Product Understanding ✅

| | |
|---|---|
| **Invoked by** | `agent-cli impact\|correct\|plan\|build` (in-process, first stage); plugin skill `product-understanding` via `skills/product-understanding/scripts/run_pu.py` |
| **Core** | `agent_core/agents/product_understanding.py::ProductUnderstandingAgent` |
| **Depends on** | `agent_core/context/codebase_map.py` (`CodebaseMap`, `ProductRules`), `codebase-map.json`, target repo's `constitution/product/product-rules.md`, `agent_core/context/docs_bridge.py` (synced docs; session digests under `<repo>/session-digests/`, phase-d/09 task 02, D5 — the only agent that retrieves them) |
| **Writes** | `ContextBus.product_understanding` (`ProductUnderstandingContext`, incl. deterministic `BlastRadiusScore` and `session_digests: List[Dict]`, each carrying `reviewed: bool`) |
| **Docs** | [blocks/product-understanding.md](../../../architecture/blocks/product-understanding.md) |
| **Tests** | `tests/agent_core/test_product_understanding_synced_docs.py` |
| **Note** | The blast-radius score comes from graph degrees, **not** the LLM ([ADR 0006](../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)) |

## F2 — Incident Learning ✅

| | |
|---|---|
| **Invoked by** | `agent-cli impact\|correct\|build`; skill `incident-learning` via `scripts/run_incident_learning.py` |
| **Core** | `agent_core/agents/incident_learning.py::IncidentLearningAgent` (+ `_parse_postmortem`) |
| **Reads** | `<target-repo>/incidents/*.md` — markdown with YAML frontmatter (`title`, `date`, `severity`, `files`, `commit`) |
| **Matches on** | `ContextBus.modified_files` ∪ `product_understanding.related_files`, by full path **and** basename |
| **Writes** | `ContextBus.past_incidents: List[IncidentRecord]`; blind spots → `metadata["incident_blind_spots"]` |
| **Docs** | [blocks/incident-learning.md](../../../architecture/blocks/incident-learning.md) |
| **Note** | No LLM call. Live feeds (PagerDuty/Sentry) ⬜ not built |

## F2b — Policy Guardrail Proposal ✅ (phase-3/05 tasks 01–02 done 2026-08-24)

| | |
|---|---|
| **Invoked by** | `agent-cli propose-guardrail` — native, session-authored: a Claude Code session reasons about an RCA (no separate report artifact, same as F2 above) during/after an `incident-learning` skill run, then calls this command with the rule it concluded |
| **Core** | `agent_core/cli.py::cmd_propose_guardrail` (no LLM call — mirrors `cmd_apply_patch`'s "produced elsewhere" pattern) |
| **Writes** | `agent_core.context.context_bus.PolicyGuardrailCandidate` serialized into a `type='policy_guardrail'` approval (`agent_monitoring/db_sqlite.py` / `db_postgres.py::create_guardrail_approval`) |
| **Approve handler** | `agent_monitoring/api.py::_approve_guardrail_approval`, dispatched from `approve_approval`. Its guarded write path — `_write_guardrail_rule` (re-verifies the approval is a *pending* `policy_guardrail` row before touching anything, independent of `approve_approval`'s own check) → `_write_guardrail_rule_locked` (RepoLock-serialized: branch → append the rule under its category heading via `_append_guardrail_entry` → `ProductRules(rules_path)` parse check in place of a test command → abort-before-commit on failure, else commit/push/`gh pr create`) — is the **only** function that may write `product-rules.md` for a guardrail |
| **On success** | Resolves `approved`, chains a `type='policy_guardrail_pr'` approval (`persona="tech_lead"`, same as `code_correction_pr`) carrying the PR URL, notifies |
| **On failure** | Resolves `write_failed` (parse check, apply, push, or PR-creation failure — never `approved` when nothing was written) |
| **Docs** | [phase-3/05 spec-plan](../../specs/phase-3/05-policy-guardrail-flow/spec-plan.md) |
| **Note** | No retroactive re-evaluation (Verified Decision 4): an approved rule applies to future Product Understanding runs only, which already re-read `product-rules.md` every run with no further wiring needed |

## F3 — Change Impact Analysis ✅

| | |
|---|---|
| **Invoked by** | `agent-cli impact`; skill `change-impact` (native — `agent-cli context` gathers, the session writes) |
| **Core** | `agent_core/agents/change_impact.py::ChangeImpactAnalysisAgent` + `format_deterministic_section` |
| **Reads** | `ContextBus.git_diff`, `.product_understanding`, `.past_incidents` |
| **Prompts** | `DEFAULT_SYSTEM_PROMPT` in-module, overridable by `agent_core/prompts/change_impact/{system.md,user_template.md}`; detection mode appends instructions |
| **Writes** | `ContextBus.change_impact_report` (markdown) |
| **Docs** | [blocks/change-impact-analysis.md](../../../architecture/blocks/change-impact-analysis.md) |
| **Note** | The deterministic section is **appended after** the narrative, never folded into the prompt |

## F4 — Code Correction ✅

| | |
|---|---|
| **Invoked by** | `agent-cli correct`; skill `code-correction`; resumed by an approval (`api.py::_approve_patch_approval`) |
| **Core** | `agent_core/agents/code_correction.py` — `CodeCorrectionAgent`, `apply_and_propose_patch`, `_apply_and_propose_patch_locked` |
| **Depends on** | `agent_core/sandbox.py` (test run), `agent_core/orchestrator.py::RepoLock`, `agent_core/integrations/github_pr.py` |
| **Writes** | `ContextBus.code_correction: CodeCorrectionResult`; optionally an `approvals` row of type `code_correction_patch` via the `_patch_approval_sink` callback in `cli.py` |
| **Statuses** | `skipped_no_incident \| no_patch_proposed \| dry_run \| pending_patch_approval \| apply_failed \| tests_failed \| proposed` |
| **Docs** | [blocks/code-correction.md](../../../architecture/blocks/code-correction.md), [product/approval-model.md](../../../product/approval-model.md) |
| **Note** | `--require-patch-approval` splits this feature across a human decision — see flow R3. `apply_and_propose_patch()` takes optional `ticket_key`/`ticket_url` (phase-2/03 task 03, D6) — if set, they're sanitized into the branch name and referenced in the PR title/body. `CodeCorrectionAgent` never sets them today (no ticket-triggered path into `agent-cli correct` exists yet); the plumbing is shared with F6 below since both call the same function. |

## F5 — Feature Planning ✅

| | |
|---|---|
| **Invoked by** | `agent-cli plan`; skill `feature-planning` (uses `agent-cli plan-context`) |
| **Core** | `agent_core/agents/feature_planning.py::FeaturePlanningAgent` |
| **Reads** | `ContextBus.feature_request`, `.product_understanding`, `metadata["clarifying_answers"]` |
| **Writes** | `ContextBus.feature_plan: FeaturePlanResult` (`needs_clarification \| planned`, spec plan + task file) |
| **Docs** | [blocks/feature-planning.md](../../../architecture/blocks/feature-planning.md) |
| **Ticketing intake (phase-2/03 task 03, D3/D6, 2026-08-24)** | `cmd_plan --ticket-key/--ticket-url/--ticket-provider/--ticket-thin`: after writing `spec.md`/`task.md`, calls `agent_core/integrations/ado_boards.py::post_spec(ticket, spec_plan, thin=...)` to write the spec back as a work-item comment (`AGENT_COMMENT_MARKER` prefix, non-fatal — a write-back failure never fails the run) and appends a `<!-- agent-platform:ticket key=... url=... -->` marker to `task.md` so `agent-cli build` can recover the ticket without a second flag. See F6/F4 for the PR-linkage half. |

## F6 — Feature Build ✅

| | |
|---|---|
| **Invoked by** | `agent-cli build`; skill `feature-build` (uses `agent-cli plan-context` + `apply-patch`) |
| **Core** | `agent_core/agents/feature_build.py::FeatureBuildAgent` |
| **Reads** | `ContextBus.task_file_content`, `.product_understanding`, `.past_incidents`, `.change_impact_report` |
| **Writes** | `ContextBus.feature_build: FeatureBuildResult` (incl. `self_check_report`) |
| **Shares with F4** | sandbox test run, `RepoLock`, PR creation path |
| **Docs** | [blocks/feature-build.md](../../../architecture/blocks/feature-build.md) |
| **Ticketing intake (phase-2/03 task 03, D6, 2026-08-24)** | `cmd_build` extracts the `<!-- agent-platform:ticket key=... url=... -->` marker (if any) from `--task-file`'s content and passes `ticket_key`/`ticket_url` into `FeatureBuildAgent`, which threads them into its `apply_and_propose_patch()` call — sanitized into the branch name (e.g. `feature-build/ADO-412-<ts>`) and referenced in the PR title/body. |

## F7 — Dev sandbox: guinea-pig repo setup ✅ (not customer-facing)

| | |
|---|---|
| **Invoked by** | `python scripts/bootstrap_repo.py <repo-url>` — run directly by a developer. The `deploy` subcommand / `DeploymentAgent` that used to wrap this were **deleted** ([ADR 0056](../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md) §1) |
| **Core** | `scripts/bootstrap_repo.py` — fork to the operator's account, LLM-picked synthetic breaking change on `test/breaking-change`, `.github/workflows/change-impact.yml` write |
| **Produces (in the fork)** | `codebase-map.json` at root, `constitution/product/product-rules.md`, a victim branch, a CI file |
| **Uses** | `agent_core/context/codebase_map_project.py::generate_map_file` (in-process, graph → map projection) |
| **Docs** | [diagrams/05-repo-onboarding.mmd](../../../diagrams/05-repo-onboarding.mmd), [spec 03](../../specs/phase-0/03-product-constitution/spec-plan.md) |
| **Note** | **Internal dev-sandbox only — not an onboarding path, not packaged, not customer-facing** (ADR 0056 §2). Connected-org onboarding is F7b (`agent-cli onboard-repo`). Carries two deviations (D1, D2) that are now **dev-sandbox-scoped** — see [05-surface-map.md](05-surface-map.md) §7 |

## F7b — Ephemeral repo onboarding ✅ (phase-d/06 task 01, done 2026-08-24)

| | |
|---|---|
| **Invoked by** | `POST /api/orgs/{id}/repos/{repo_id}/onboard` (web, enqueues a job) or `agent-cli onboard-repo --repo-url <url>` directly |
| **Core** | `agent_core/agents/onboarding.py::RepoOnboarder`, `agent_core/cli.py::cmd_onboard_repo` |
| **Produces** | Nothing durable in the target repo — `codebase-map.json` content is returned in-process, never written into a persistent clone. Per-step checklist state persists in `repo_connections.onboarding_state` (JSON); an accepted product-rules template persists in `repo_connections.product_rules_override` and is written into the *next* ephemeral clone before map generation |
| **Uses** | Plain `git clone --depth 1` (no fork), `agent_core/context/codebase_map_project.py::generate_map_file(..., home_override=<tmp>)` (in-process, isolated-storage indexing — no `scripts/` path, so it runs from a no-checkout install; ADR 0056 §5), `agent_core/context/docs_bridge.py::build_index` against the ephemeral clone, `agent_core/orchestrator.py::JobWorkerPool`/`enqueue_job` for the web path |
| **UI** | `agent_monitoring/frontend/src/pages/Settings.tsx::OnboardingPanel` — per-repo checklist (☑/☐/⚠️ with counts/errors), "Onboard"/"Re-index" trigger, product-rules "start from a template"/"skip" actions |
| **Derives baseline** | Unit D1 / [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) `tasks/01` step 6a (built 2026-08-29): the org-scoped invocation adds a `derive_baseline` checklist step — `cli._derive_onboarding_baseline_sections` draws arc42 sections 01/03/12 through the input-gated `agent_core/baseline_deriver.py::BaselineDeriver` and reports them via `agent-cli report-baseline`. **Now requires LLM credentials** — the step (and onboarding) fails (exit 1) without a model, like `cmd_open_dossier` for section 11 (Verified Decision D11). Standalone CLI use with no `--org-id`/`--connection-id` skips it |
| **Mirrors docs** | Unit D7 / [ADR 0075](../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md), spec phase-d/15 `tasks/02` (built 2026-09-01): the org-scoped invocation adds a `mirror_docs` step — `onboarding.discover_doc_mirror_files` walks `docs_bridge.DEFAULT_DOC_ROOTS` + top-level README*/CONTRIBUTING*/CHANGELOG* (extension allowlist `.md/.mdx/.txt/.rst`, 1 MiB per-file ceiling) and `cli._discover_and_report_docs_mirror` reports the complete current set via `agent-cli report-docs-mirror` → `POST /api/docs-mirror/files` (`doc_mirror_files`, verbatim copy). **Best-effort** — a failure never fails the onboard (transport is fail-open-spooled). Standalone CLI use with no `--org-id`/`--connection-id` skips it. Read back via `GET …/repos/{repo_id}/docs-mirror[/{file_path}]` |
| **Note** | Distinct from F7's dev sandbox: no fork-to-operator's-account, no synthetic breaking change, no durable clone — [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md), phase-d/06 D1/D2/D3. See phase-d/06 spec-plan.md § Contracts for why reusing the sandbox's fork/breaking-change pipeline would be actively wrong for a real org's repo. Re-indexing a stale repo (D6, Implementation Plan step 9 — staleness indicator + webhook trigger) is **not yet built**; the same onboard endpoint re-runs cleanly but nothing calls it automatically or flags staleness |

## F7c — Feature Dossier & persona ratification ✅ (phase-d/06 task 02, done 2026-08-24)

| | |
|---|---|
| **Invoked by** | `POST /api/orgs/{id}/repos/{repo_id}/dossiers` (web, enqueues a job) or `agent-cli open-dossier --repo-url <url> --org-id <id> --dossier-id <id> [--pr-url <url>]` directly |
| **Core** | `agent_core/cli.py::cmd_open_dossier` — ephemeral-clones the repo (reuses `RepoOnboarder`'s clone/map helpers, D1/D2), always runs `ProductUnderstandingAgent` (deterministic, drafts sections 01/03/12), and — only when a PR is given — `IncidentLearningAgent` + `ChangeImpactAnalysisAgent` (section 11 evidence), the same sequence `cmd_impact` already runs. Section 10 (Feature Build evidence) is looked up from an existing successful `build` run matching the PR number, never re-invoked |
| **Persists** | `dossiers` table: `sections_json` (five fixed sections' statuses: unstarted → drafted/pending_review → ratified, or `waiting_for_pr`/`waiting_for_build` partial states), `claims_json` (`{persona: user_id}` — admin-assigned, phase-b/15 unit S3), `primary_run_id` (the PU/CIA/IL sequencing run) |
| **Ratification gates** | Three new `approvals` types, persona-labeled (ADR 0022): `feature_scope` (Business Stakeholder — opened at dossier-open to ratify section 01, and again as the closing go/no-go once 03/11/12/10 are all ratified), `feature_spec` (Product Manager — ratifies section 03), `test_coverage` (QA/Test Owner — ratifies section 10, created once Feature Build evidence exists). Sections 11 (Tech Lead) and 12 (Domain Expert) ratify as a plain status flip via `POST /api/dossiers/{id}/sections/{11,12}/ratify` — no blocking `approvals` row (D5) |
| **Access control** | To resolve a gate or ratify 11/12, `_require_assigned_or_substitute`: the user assigned to the gate's persona slot **or** any org admin (tier-1b substitute, [ADR 0045](../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 / [ADR 0050](../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md) §2, unenforced); anyone else gets `403`. Slots are set by `POST /api/dossiers/{id}/assignments` (**admin-only**, phase-b/15 unit S3 — replaced ADR 0022's self-service `POST .../claim`). Confined to `/api/dossiers/*` and the three new gate types — no other route checks `persona` (R3 holds everywhere else) |
| **UI** | `frontend/src/pages/Dossier.tsx` (`/orgs/{orgId}/dossiers/{dossierId}`, wired from Settings' "Open Dossier" repo action): polls the dossier while `open`; an admin sees a per-persona assignee `<select>` from `GET /api/orgs/{id}/members` (`assignDossierPersona`), a non-admin sees the assignee read-only; approve/reject the three `approvals`-backed gates or ratify sections 11/12 for the assignee or any admin; a gate resolved by an admin who is not its assignee shows "(substitute)"; the closing Business Stakeholder go/no-go; and — once closed — the Step 10 next-steps handoffs (invite a teammate; VS Code/Slack stated as not yet available, specs 07/08) |
| **Re-index & staleness** | `GitHubWebhookHandler._handle_push` (`cloud_deployment/agent_serverless/adapters/azure_functions.py`) enqueues one `reindex-push` fan-out job (unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)); `agent-cli reindex-push` (`cli.py::cmd_reindex_push`, the worker) matches the push's `repository.full_name` against `repo_connections.remote_url` (`db.find_repo_connections_by_remote_url`, cross-org — a push carries no org_id) and enqueues the same `onboard-repo` job `POST /api/orgs/{id}/repos/{repo_id}/reindex` does manually (`api.py::_enqueue_reindex_job`, same shape). `repo_connections.last_push_seen_at`/`last_reindexed_at` (migration `0008_reindex_staleness`) drive a computed `stale` flag on `GET .../onboarding`, surfaced in Settings' onboarding panel — no scoring mechanism, per D6 |
| **Recommendations** | Unit S4 / [ADR 0062](../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md) (implements [ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)): **any** org member — not just the assignee or an admin — may attach a text recommendation to a *pending* gate via `POST /api/approvals/{id}/recommendations` (`422` empty · `404` not the caller's org's · `409` already resolved). Stored in its own `recommendations` table (Alembic `0021`), **never an `approvals` row** — so no `_require_assigned_or_substitute`, and the gate-resolution path structurally cannot see it: a recommendation can never satisfy a gate. Surfaced as `recommendations` (`{approval_id: [...]}`) on `GET /api/dossiers/{id}` and rendered by `Dossier.tsx`'s `RecommendationsBlock` as a distinct "💬 Recommendation" block, not a sign-off line |
| **Note** | The `code_correction_pr` gate (spec 03's Tech Lead blast-radius escalation) is now persona-labeled `tech_lead` too, but is unrelated to the dossier flow — it gates code-correction's own PR merge, not a dossier section. See [ADR 0022](../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) |
| **Derives baseline** | Unit D1 / [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) `tasks/02` step 6b (built 2026-08-29): after Change Impact + Incident Learning run, `cli._derive_dossier_baseline_section` assembles their existing outputs into the section-11 input document → the input-gated `BaselineDeriver` → `agent-cli report-baseline` (`observed`); a matched Feature Build run's test-run evidence feeds section 10 the same way. Best-effort — a derivation failure is logged, the dossier still opens. Separate from the dossier's own `sections_json` (Verified Decision D3 — no wiring between the two yet). This is the `baseline_sections` **11/10** rows; the ratification gate on any of them is `type='section_ratification'` (see F-map note below / `map/04-data-contracts.md`) |
| **Section ratification (baseline)** | Unit D1 `tasks/02`: `POST /api/baseline/sections/{id}/ratification` opens a `section_ratification` `approvals` row against a `baseline_sections` row's current `version`; `POST /api/approvals/{id}/approve` calls `db.ratify_baseline_section` (the **only** writer of `status='ratified'`) after checking the version hasn't moved (`409` if it has); reject leaves it `observed`. `persona` is recorded, not permission-checked — R3's persona-claim enforcement stays on the dossier gate types only. Read via `GET /api/orgs/{id}/repos/{repo_id}/baseline[/{arc42_section}]`; shown display-only in `Settings.tsx::BaselinePanel` (version + `observed`/`ratified` badge). No staleness behaviour (unit D3) |

## F8 — Run history & audit ✅

| | |
|---|---|
| **Invoked by** | every LLM-running CLI command, via `agent_monitoring/instrumentation.py` |
| **Core** | `instrumentation.py::start_run_record` / `finish_run_record` → `agent_monitoring/history.py::AgentHistoryEngine` |
| **Persists** | `data/agent_history.jsonl` (**source of truth**) + `runs` and `context_snapshots` tables (secondary index) |
| **Docs** | [ADR 0009](../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md), [status/backend-ui.md](../../../status/backend-ui.md) |
| **Tests** | `tests/agent_core/test_cli_instrumentation.py`, `tests/agent_monitoring/test_history.py`, `test_instrumentation.py` |
| **Note** | A SQL failure is logged and swallowed; the JSONL write must never break |

## F9 — Approval inbox / HITL gate ✅

| | |
|---|---|
| **Invoked by** | `/approvals` UI, `/api/approvals*`, `/ui/approvals/*` |
| **Core** | `agent_monitoring/api.py` — `approve_approval`, `reject_approval`, `_approve_patch_approval`, `_approve_feature_spec_build_approval` (phase-2/04 task 02, 2026-08-24 — submits via `agent_core/orchestrator.py::enqueue_job`, not inline), `_approve_pr_review` (unit R11 — same enqueue-then-resolve shape, action `impact-pr-publish`), `_approve_guardrail_approval`/`_write_guardrail_rule` (phase-3/05 task 02, 2026-08-24 — see F2b); `agent_monitoring/notifications.py::notify_approval_created`/`run_digest_pass`; `agent_core/orchestrator.py::DigestScheduler` |
| **Types** | `code_correction_patch` (pre-apply gate) → `code_correction_pr` (merge gate, persona `tech_lead`); phase-d/06 F7c's dossier gates: `feature_scope` (`business_stakeholder`), `feature_spec` (`product_manager`), `test_coverage` (`qa_test_owner`); phase-2/04 (task 01 done 2026-08-24): `feature_spec_build` (`product_manager`) — created unconditionally by `cmd_plan` on a successful plan, gates Feature Build behind PM approval. **Not** `feature_spec` — that string was already taken by the dossier gate above; same persona, unrelated mechanism (see phase-2/04 spec-plan.md's Existing System Fit). Unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md): `pr_review` — **unassigned** (no persona, no `assigned_to`; any member resolves it), created by the hosted `impact-pr` job when it parks instead of commenting on the PR |
| **Persists** | `approvals` table (`persona` column, ADR 0022 — populated only on the four types above; `resolved_by` continues to record *who* resolved a gate for all types, so no separate `decided_by` column was added; `job_id` column, migration `0011_approval_job_id`, phase-2/04 task 02 — nullable, populated when the approve action submits via `enqueue_job`: `feature_spec_build` (→ `build`) and `pr_review` (→ `impact-pr-publish`, unit R11)) |
| **Escalates to** | `gh pr merge` (approve, generic types) / `gh pr comment` (reject, generic types, ADR 0013 — not `gh pr close`) via `_run_gh`; `feature_spec_build` escalates to `enqueue_job("build", ...)` instead (no PR exists at this gate) — its reject path shares `code_correction_patch`'s no-PR branch since neither type has a `pr_url` yet; `pr_review` (unit R11) escalates **both** approve and reject to `enqueue_job("impact-pr-publish", …)` (the GitHub write is a worker job, never `_run_gh` — the hosted path has no `gh` auth), and marks its run `rejected` on reject |
| **Docs** | [product/hitl-decision-model.md](../../../product/hitl-decision-model.md), [approval-model.md](../../../product/approval-model.md), ADRs [0001](../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) · [0012](../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) · [0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) · [0023](../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md); [phase-d/08 spec-plan.md](../../specs/phase-d/08-notification-and-async-approval/spec-plan.md) |
| **Gap** | ⬜ Notification-driven approve/reject and Slack interactivity — out of scope for phase-d/08 v1 (D1), deferred to a follow-on spec. Digest scheduler, PR rejection write-back, and a Settings preferences UI are now built (`tasks/02`, 2026-08-24). `feature_spec_build`'s approve-triggers-build handler is now built (phase-2/04 task 02, 2026-08-24); the inbox now renders its spec markdown and task file inline, approve/reject only, no edit UI (phase-2/04 task 03, 2026-08-24 — `agent_monitoring/frontend/src/pages/Approvals.tsx`). **phase-2/04 is now feature-complete** |
| **Tests** | `tests/agent_monitoring/test_api.py` |

## F10 — Job queue / orchestrator ⚠️ (phase-4/03 all four tasks done 2026-08-25)

| | |
|---|---|
| **Invoked by** | `agent-cli enqueue`, `agent-cli jobs {list,show,pause,resume,cancel}`, `agent-cli worker`; `agent-cli schedules {list,show,add,remove,enable,disable}` (Phase 4 spec 03 task 03, 2026-08-25); `/api/jobs*`, `/api/schedules*` (`POST /api/schedules`, `GET /api/schedules`, `GET /api/schedules/{id}`, `PATCH /api/schedules/{id}`, `DELETE /api/schedules/{id}`, `POST /api/schedules/{id}/run-now` — same task), `GET /api/activity`, `GET /api/activity/stream`; `frontend/src/pages/Activity.tsx`, `frontend/src/components/CommandPalette.tsx`, `frontend/src/pages/Settings.tsx::SchedulesSection` (Task 04, 2026-08-25 — schedule visibility: name/cron/next-fire/last-fired/last-job-status/overlap-policy/enabled-toggle) |
| **Core** | `agent_core/orchestrator.py` — `JobWorkerPool`, `RepoLock`, `enqueue_job`, `retry_with_backoff`; `agent_core/scheduler.py::SchedulerLoop`/`run_scheduler_pass` (Phase 4 spec 03 task 02, 2026-08-25 — the `schedules`-table cron trigger Cases 6/7 depend on; a third daemon thread on the same `create_app` lifespan, submitting via `enqueue_job` on a `croniter`-computed due slot, never executing directly — see [03-runtime-flows.md](03-runtime-flows.md) R10). Task 03 (2026-08-25) added the CRUD surface over the same table: `agent_monitoring/api.py`'s six `/api/schedules*` routes validate the cron at write time (`croniter.is_valid`, `400` on failure) and scope every read/write to `identity.org_id` in the route layer (`_org_schedule_or_404`) since `get_schedule`/`update_schedule`/`delete_schedule` (Task 01) aren't tenant-scoped at the query layer the way `get_job` is; `run-now` calls `enqueue_job` directly and never touches `last_fired_at`. `agent_core/cli.py::cmd_schedules` mirrors `cmd_jobs`'s structure for CLI parity, trusting a local operator with an unscoped `schedule_id` for `show`/`remove`/`enable`/`disable` the same way the rest of this CLI does for local admin actions |
| **Mechanism** | A job is `{action, args_json:{argv}}`; the pool shells `agent-cli <action> <argv…>` as a subprocess and records its pid. `_run_job` now reads the subprocess's stdout on a separate thread and links `jobs.run_id` to the run the subprocess creates as soon as it prints `AGENT_PLATFORM_RUN_ID:<id>` (from `agent_monitoring/instrumentation.py::start_run_record`), not only at completion — the only correlation between a queued job and the run it produces, added by phase-d/05 task 01 after finding `jobs.run_id` was never populated |
| **Persists** | `jobs` table (+ `idx_jobs_status`, `idx_jobs_tenant`) |
| **New** | `db.list_activity` (`db_sqlite.py`/`db_postgres.py`) merges `jobs` + `runs` into one org-scoped feed with a unified status vocabulary (queued/running/waiting_on_human/paused/succeeded/failed/cancelled/rejected), filterable by repo/agent/actor/status — exposed at `GET /api/activity`. `GET /api/activity/stream` (task 02 step 4) is a `StreamingResponse` SSE poll-and-diff over the same query, org-scoped, falling back cleanly if the connection drops. `frontend/src/pages/Activity.tsx` (task 02 step 5) replaces `Dashboard.tsx`/`RunList.tsx` at the org index route: in-flight + history sections, filters/grouping in the URL, live rows merged from the SSE stream with a polling fallback. **Session 2b (2026-08-24, steps 6–8):** per-row Pause/Resume/Cancel buttons in `Activity.tsx` gated on `unified_status` to match `db_sqlite.py::pause_job`/`resume_job`/`cancel_job`'s actual valid-state rules (pause only from queued, resume only from paused, cancel from queued/paused/running/waiting_on_human), calling the existing `POST /api/jobs/{id}/pause|resume|cancel` via `api.ts`'s `pauseJob`/`resumeJob`/`cancelJob`; cancel requires a native `confirm()` (no existing confirm pattern elsewhere to reuse). Scroll position persisted per-org via `sessionStorage` (filters/grouping were already URL-param-persisted since session 2a). New `frontend/src/components/CommandPalette.tsx`, opened by ⌘K/Ctrl+K from `App.tsx`'s shell (mounted alongside `Nav`): jumps to a run/repo/agent, deep-links an unresolved approval (`waiting_on_human` activity rows) to `/approvals#run-{id}`, and "starts a run" via the existing `startOnboarding`/`reindexRepo` entry points per repo connection — the only job-enqueuing path this codebase already exposes to the frontend; a raw `POST /api/jobs` form was deliberately not built since `argv`'s shape is agent-specific and undefined for arbitrary actions from the hosted UI (no `repo_id`→`argv` mapping exists outside the `onboard-repo` action's own server-side resolution) |
| **Gap** | ⬜ ~~Nothing auto-submits to this queue~~ — phase-2/03 task 02's `AdoBoardsWebhookHandler` (see F11) is one automatic submitter (ADR 0024); **`agent_core/scheduler.py::SchedulerLoop` (Phase 4 spec 03, done 2026-08-25) is a second, and the general-purpose one**; **`GitHubWebhookHandler` (see F11, ADR 0026, 2026-08-26) is a third** — a PR-opened/synchronize/reopened event auto-submits `impact-pr` the same way — any enabled `schedules` row auto-submits on its cron slot via `enqueue_job`, verified end-to-end (Task 04) with a real `JobWorkerPool` draining a real subprocess to `succeeded`. ⬜ The live SSE path, and session 2b's row-control/persistence/palette criteria, were verified by direct logic/build/test checks (diff-logic against real DB transitions, `tsc`/`vite build`, `pytest`), not an end-to-end browser session. **Boot Alembic race (2026-08-26):** `get_connection` now holds `_INIT_DB_LOCK` before `sqlite3.connect` ([ADR 0025](../../../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md) amendment) so lifespan threads no longer keep idle handles open during SQLite DDL. A file already half-migrated (`duplicate column name: tenant_id`) still has to be deleted once. |

## F11 — Webhook / cloud entry ⚠️

| | |
|---|---|
| **Invoked by** | GitHub webhook → `POST /github-webhook`, ADO Boards service hook → `POST /ado-webhook`; both routes on each of `cloud_deployment/agent_serverless/adapters/{azure_functions,gcp_functions,aws_lambda}.py` (unit R1 / [ADR 0058](../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md), `tasks/02` 2026-08-30). `agent-cli package-webhook --cloud <c>` emits the per-cloud deploy bundle |
| **Shared core** | `GitHubWebhookHandler` (defined in `azure_functions.py`, reused by the other two adapters) |
| **Then** | `GitHubWebhookHandler.handle_request` validates the signature, filters the action, resolves the tenant in-memory, then calls `adapters/_webhook_queue.enqueue_webhook_job("impact-pr", argv, org_id=tenant.tenant_id)` — it no longer runs the pipeline inline (ADR 0026) and (unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)) does no enrichment I/O in the request path. Closes Phase 1 spec 07 item 12 in full. The **push** branch enqueues one `reindex-push` fan-out job under the `_webhook` sentinel org instead of doing the `repo_connections` lookup itself. `JobWorkerPool` dispatches `agent-cli impact-pr`, which re-derives the tenant from `--tenant-id` (`TenantRegistry.lookup_by_tenant_id`) and runs `agent_core/pipeline.py::run_model_b_pr_pipeline` — GitHub App installation-token exchange, `fetch_pr_diff_via_api`, `prepare_tenant_artifacts`/`build_context_from_pr`/`run_change_impact_pipeline`. **Unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md):** it then **parks at a pending `pr_review` `approvals` row** (`db.create_pr_review_approval`, unassigned, assessment in `patch_data`) and completes the run `success` — **no PR comment**. A member approves/rejects it in the inbox; `_approve_pr_review` / the reject handler enqueue `agent-cli impact-pr-publish --decision {approve,reject}`, which posts the one sticky comment via `run_model_b_pr_publish` (approve = assessment, reject = ADR 0013 blocking comment + reason). `AgentHistoryEngine` run tracking unchanged |
| **Local dev** | `{azure,gcp,aws}_local_runner.py` (GitHub route) and `… ado` (ADO route) — exercise the enqueue path (needs `agent-cli serve`/`worker` running to see the job execute; the response only confirms `job_id`) |
| **Secrets** | `GITHUB_WEBHOOK_SECRET` / `ADO_WEBHOOK_AUTH_HEADER` (inbound verification only). When the catcher runs standalone in a customer's cloud it also holds `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` to `POST /api/jobs` ([ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)) — **no** cloud credential, no GitHub App key. GitHub App creds via `agent_core/integrations/github_app.py` are the **worker's** (read by `run_model_b_pr_pipeline`, never the handler) |
| **Gap** | ⬜ Live per-cloud deploy of the catcher (packaging built by `agent-cli package-webhook`, unit R1 `tasks/02`; the live deploy is `tasks/03`). ✅ ADR 0012's dashboard HITL gate — **built 2026-08-31** (unit R11 / phase-b/28, [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)): analysis-and-gate, the `impact-pr` job parks at a `pr_review` approval and posts nothing until a human decides; advisory, no merge block. ⬜ Model B's `TenantRegistry.tenant_id` and Phase D's `org_id` (monitoring DB) are different identity spaces passed through as if interchangeable (same reuse ADR 0024 already accepted for the ADO path) — no reconciliation exists if they diverge (unit **P7**); a `pr_review` gate whose tenant has no hosted org is created but invisible. |

**Ticketing intake (phase-2/03 task 02, 2026-08-24):** `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py::AdoBoardsWebhookHandler` — same signature-first shape as `GitHubWebhookHandler.handle_request`, but for ADO Boards work-item-updated service hooks, not a fork of it (different event source, D4/ADR 0024). Validates a shared-secret `Authorization` header (constant-time compare — ADO service hooks use Basic Auth, not GitHub's HMAC), filters to a configured trigger-state transition (`ADO_TRIGGER_STATE` env var, default `"Ready for Spec"`, D2), resolves the tenant via `TenantRegistry.lookup_by_ado_project` (new — ADO payloads carry the project name but not the org name, so lookup keys off `TenantConfig.ado_project`; `TenantConfig.ado_organization` is carried along for `get_ticket`), then calls `enqueue_webhook_job("plan", ["--from-ticket", "--ticket-key", <work_item_id>, "--ticket-provider", "ado", "--ado-organization", <org>, "--ado-project", <project>, ...], org_id=tenant.tenant_id)` — never runs Feature Planning inline. **Unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md):** the handler no longer calls `ado_boards.get_ticket` — that fetch, and Verified Decision D5's thinness-signal prefix (`Ticket.is_thin`), moved into `agent-cli plan --from-ticket` (`cli.py::_ticket_to_request_text`). The handler enqueues the work-item *reference* only. Local simulator: `local_runner.py::simulate_ado_webhook` (plus `{azure,gcp,aws}_local_runner.py ado`). Tests: `tests/cloud_deployment/test_ado_boards_webhook.py`. **`POST /ado-webhook` per-cloud entry point built** — unit R1 / [phase-b/19](../../specs/phase-b/19-webhook-receiver-packaging/spec-plan.md) `tasks/02` (2026-08-30): a route on each of `azure_functions.py` (`@app.route`), `gcp_functions.py` / `aws_lambda.py` (path dispatch), handler built from `ADO_WEBHOOK_AUTH_HEADER`; `agent-cli package-webhook` emits the deploy bundle. Live deploy is `tasks/03`. See F4/F6 for the write-back and PR-linkage mechanics themselves.

## F12 — Docs↔code bridge ✅ (session digests: phase-d/09 tasks 01+02 done 2026-08-24; task 03 — dossier-bound trigger + two-stage digest — done 2026-08-30, ADR 0049)

| | |
|---|---|
| **Invoked by** | `agent-cli index-docs` / `sync-docs`; hooks `scripts/hooks/docs_bridge_refresh.py` (Stop) and `docs_sync_nudge.py` (PostToolUse); `agent-cli materialize-session-digests --org-id <id>` (CLI/offline path); `POST /api/sessions/{id}/close` and `PATCH /api/sessions/{id}/digest` (`agent_monitoring/api.py`, phase-d/09 task 02 — needs `AGENT_REPO_ROOT`); the dossier closing go/no-go gate (`_close_bound_session_for_dossier`, task 03) and the `write-session-digest` job / `agent-cli write-session-digest` (Stage 2, task 03) |
| **Core** | `agent_core/context/docs_bridge.py` — `parse_sections`, `resolve_file_mentions`, `build_index`, `docs_relevant_to_files`, `materialize_session_digests` (phase-d/09 D2: projects a session's digest from platform-side storage onto `<repo>/session-digests/*.md`, a *second doc root* `build_index()` walks explicitly — `DEFAULT_DOC_ROOTS` itself is unchanged); `agent_core/agents/session_digest.py` — `render_digest` (Stage 1: deterministic Markdown+frontmatter from a session's linked runs' `ContextBus` snapshots, no LLM call), `compute_expires_at` (D6: expiry, `SESSION_DIGEST_RETENTION_MONTHS` env var, default 6), and Stage 2 (task 03, ADR 0049): `assemble_session_input_document` + `compute_session_input_digest` (the input gate, `canonical_json` reused from `baseline_deriver`) + `SessionDigestDeriver` (one `LLMClient.call`) + `splice_llm_body` (keeps the Stage-1 frontmatter byte-identical), driven by `cli.py::cmd_write_session_digest` — fail-open; `agent_core/agents/product_understanding.py::_load_session_digests` (task 02 Step 1 — the retrieval half, D5: Product Understanding only, degrades to `[]` rather than unfiltered when the bridge isn't indexed) |
| **Persists** | `.agent-docs-bridge.db`; `agent_monitoring` `sessions`/`session_runs` tables (migration `0010_sessions`; `sessions.dossier_id`/`.input_digest` by `0019_session_dossier_binding`, task 03) are the digest's source of record — the materialized `.md` file is a projection, not the source of truth |
| **Docs** | [roadmap/phase-c-docs-code-bridge.md](../../../archive/roadmap/phase-c-docs-code-bridge.md), [specs/phase-d/09](../../specs/phase-d/09-session-and-org-context-memory/spec-plan.md) |
| **Tests** | `tests/agent_core/test_cli_sync_docs.py`, `tests/agent_core/test_docs_bridge_sessions.py`, `tests/agent_core/test_session_digest.py`, `tests/agent_monitoring/test_sessions_db.py` |
| **Note** | The API-triggered path (`close`/`PATCH .../digest`) needs a real filesystem `repo_root` — no per-org/per-repo path resolver exists anywhere else in this codebase (`repo_connections` only stores a `remote_url`), so this reads a single `AGENT_REPO_ROOT` env var, local/single-repo deployments only (user-confirmed scope, 2026-08-24) |

## F13 — External connectors ⚠️

| | |
|---|---|
| **Core** | `agent_core/integrations/` — `confluence.py`, `notion.py` (sources), `slack.py`, `email.py` (sinks), `html_markdown.py` (shared converter), `github_api.py`, `github_app.py`, `github_pr.py` |
| **Surfaces** | `agent-cli sync-docs`; `notifications.py` → Slack (unrouted broadcast) + email (per-org-member, stdlib SMTP, phase-d/08 D2) |
| **Docs** | [status/connectors.md](../../../status/connectors.md) |
| **Tests** | `tests/agent_core/test_integrations_connectors.py`, `test_html_markdown.py` |
| **Gap** | ⬜ Jira / Azure DevOps / Linear |

## F14 — Editor, CI & plugin surfaces ⚠️

| | |
|---|---|
| **VS Code** | `vscode_extension/src/{extension,markdown,diffHunks}.ts` → shells `agent-cli` (on-demand check, unchanged); `{apiClient,platformSession,types}.ts` → bearer PAT sign-in + status-bar pending count against the hosted API (phase-d/07 task 01); `inboxPanel.ts` + `repoFilter.ts` → Webview approval inbox, repo-scoped via a client-side join against `GET /api/runs`, approve/reject through the existing routes, `agentPlatform.openInbox` command (task 02); in-flight runs (`status === "running"` runs, repo-scoped, stand-in for spec 05's not-yet-built `/api/activity`), a `vscode://` URI handler jumping web → IDE to a run's first changed file/line via `GET /api/runs/{id}/context`, "Open in web" links (IDE → web, canonical `/orgs/{org}/runs/{id}` for runs, `#run-{run_id}` anchor for approvals), and an `scm/title` entry point beyond the palette (task 03) |
| **GitHub Action** | `github_action/action.yml` + `docker/{Dockerfile,entrypoint.sh}` |
| **Plugin** | `claude_plugin/.claude-plugin/plugin.json` (`sdlc-agent-loop` 0.4.0) + 6 `SKILL.md` |
| **Docs** | [status/plugin-packaging.md](../../../status/plugin-packaging.md), [ADR 0008](../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md), [ADR 0011](../../../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) |
| **Gap** | ⬜ plugin never published |

## F15 — Eval harness ⚠️

| | |
|---|---|
| **Invoked by** | `agent-cli eval` |
| **Core** | `agent_core/eval_harness.py` |
| **Tests** | `tests/agent_core/test_eval_harness.py` |
| **Gap** | ⬜ Fireworks-vs-Claude side-by-side comparison never run |

## F16 — Accounts, orgs & auth boundary ⚠️

| | |
|---|---|
| **Invoked by** | Every `/api/*` route, `/`/`/runs/{id}`/`/approvals`/`/ui/approvals/*` (via `get_identity`); `/auth/login`\|`/callback`\|`/logout` |
| **Core** | `agent_monitoring/auth.py` — `load_auth_config`, `Identity`, session JWT + PAT helpers; `get_identity` / `require_csrf_header` module-level in `agent_monitoring/api.py`; OIDC client wired in `api.py::create_app` (`authlib`) |
| **Mechanism** | Every `/api/*` request needs an OIDC session cookie or a bearer PAT. OIDC config + a ≥32-byte session secret are unconditionally required — the app refuses to boot without them. No `local` / no-login mode (retired outright, phase-b/12) — [ADR 0032](../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md), [ADR 0042](../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) (fail-closed: an unverifiable credential → 503, never a resolved identity), [ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) |
| **Persists** | `users`, `orgs`, `org_members`, `platform_roles` (reserved, unread — [ADR 0017](../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)), `api_tokens`, `repo_connections` |
| **Docs** | [phase-b/12 spec-plan](../../specs/phase-b/12-retire-anonymous-local-path/spec-plan.md), [phase-d/01 spec-plan](../../specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md), [phase-b-implementation-log.md](../../../status/phase-b-implementation-log.md) |
| **Gap** | ⬜ `app.vyomgrid.com` still runs the pre-cutover build — Auth0 stand-up and the live cutover are phase-b/12 tasks 02–03; no roles within an org (D6, deliberate) |

## F17 — Agent registry & capability card ✅

| | |
|---|---|
| **Invoked by** | `/agents`, `/agents/:name` UI; `GET /api/agents`, `GET /api/agents/{name}`, `PATCH /api/orgs/{org_id}/agents/{name}`; `POST /api/jobs` (enforcement) |
| **Core** | `agent_core/agents/registry.py::get_agent_registry` — derived inventory (D1): walks `agent_core/agents/` for module names, resolves each one's skill path/architecture-blocks link by directory/file existence (not hand-listed), curates only the HITL row links; `agent_monitoring/api.py::_agent_card` joins a registry entry with the org's `org_agent_settings` row |
| **Mechanism** | Model/provider resolved per agent via the existing `agent_core/cli_config.py::load_config(repo_root, agent=<name>)` override path (D5) — no new resolution logic. Enforcement is hosted-only (D3): `agent_core/` never queries `org_agent_settings`; `api_create_job` rejects a disabled agent's job with 403 before a job row exists. Org-wide enable/disable only — no `repo_scope` field anywhere (D2). |
| **Persists** | `org_agent_settings (org_id, agent_name, enabled, updated_by, updated_at)` — PK `(org_id, agent_name)`; missing row = enabled (migration `0004_org_agent_settings`) |
| **Docs** | [phase-d/02 spec-plan](../../specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md), [phase-d-implementation-log.md](../../../status/phase-d-implementation-log.md) |
| **Tests** | Verified this session via standalone `TestClient` scripts (K7 — not committed); no automated test added |

---

## F18 — Compliance & Architecture Audit ✅ (phase-4/01 tasks 01–02 done 2026-08-25)

| | |
|---|---|
| **Invoked by** | `agent-cli audit --repo-path . [--kind compliance] [--dry-run]` (`agent_core/cli.py::cmd_audit`) — standalone (Verified Decision 6: no scheduler wiring in this spec; enqueueable by name once phase-4/03's remaining tasks land) |
| **Core** | `agent_core/audit.py::run_deterministic_pass` — the deterministic reduction pass (Implementation Plan steps 1–3): loads `codebase-map.json` via the existing `CodebaseMap.compute_degrees()` (no new `CodebaseMap` methods), flags files whose whole-map degree crosses `MIN_KEYSTONE_DEGREE`, ranks them descending with file-path tiebreak, caps at `MAX_CANDIDATES = 20`. `agent_core/agents/audit.py::ArchitectureAuditAgent` (extends `BaseAgent`) narrates only that capped set via the `LLMClient` protocol — never the repository, the full map, or `product-rules.md` text (Task 02 step 3) |
| **Mechanism** | Verified Decision 1 (graph-structural only) + Decision 5 (v1 scope: keystone/layering concentration only, not the full guardrail set): the deterministic module surfaces structural **candidates**; `ArchitectureAuditAgent` judges whether each reads as an expected seam or a real concern, never blended into the deterministic numbers (ADR 0006). `MAX_CANDIDATES` is the audit's cost ceiling (Verified Decision 4) — the LLM call's input size is bounded by construction, not a metered budget. A failed LLM call is caught in `cmd_audit` and degrades the report (`narrative` null) rather than losing it (Task 02 step 5) |
| **Persists** | `audit_reports` table (revision `0013`, modeled on `0012_schedules`, per ADR 0019) via `db.create_audit_report`/`db.get_latest_audit_report` (both backends). `fingerprint` hashes the deterministic findings only, never the narrative — the delta view (`cmd_audit`'s `_format_audit_delta`) diffs the current findings' file set against the previous row of the same `kind`, leading with new/resolved rather than a full listing. The run itself is a normal `AgentRunRecord` (`action="audit"`) via `start_run_record`/`finish_run_record`, visible in Activity like `impact`/`correct` — no new UI surface (Verified Decision 3) |
| **Docs** | [phase-4/01 spec-plan](../../specs/phase-4/01-architecture-compliance-audit/spec-plan.md) (Verified Decisions), [phase-4-implementation-log.md](../../../status/phase-4-implementation-log.md) |
| **Tests** | Verified this session via standalone scripts against a fresh Alembic-migrated scratch SQLite DB and a fake `LLMClient` (determinism across two runs; LLM prompt never contains map/repo text; report persists with narrative; a failed LLM call still persists a usable report with `narrative` null and findings intact; two consecutive runs on an unchanged repo produce an empty delta; `cmd_audit` invoked directly produces a `succeeded` `AgentRunRecord` visible via `list_runs`, same as `impact`/`correct`) and `uv run pytest` (122 passed, unchanged); no automated test added (K7 — not requested) |
| **Gap** | None for v1's scope. Not yet wired to [phase-4/03](../../specs/phase-4/03-scheduled-audit-runner/spec-plan.md)'s scheduler (deliberate per Verified Decision 6) and not run against the Postgres backend live (same gap phase-4/03's tasks already carry) |

---

## F19 — Infra & Messaging Digest ✅ (phase-4/02 task 01 done 2026-08-25; task 02 done 2026-08-25)

| | |
|---|---|
| **Invoked by** | `agent-cli infra-audit --repo-path . [--dry-run]` (`agent_core/cli.py::cmd_infra_audit`) — template-only, unchanged since task 01. `agent-cli infra-audit --live --subscription-id ... --resource-group ... [--key-vault-uri ...] [--dry-run]` — task 02's live-drift path, crosses the credential boundary. Standalone (same shape as F18: no scheduler wiring in this task; enqueueable by name once scheduled) |
| **Core** | `agent_core/infra_audit.py::run_template_parsing` (task 01, unchanged) — discovers every `.bicep` file (`discover_bicep_files`), parses via `_parse_bicep_resources` into `DeclaredResource(file, symbolic_name, resource_type, api_version)`, hashes for a fingerprint. `agent_core/infra_audit.py::run_live_drift_check` (task 02) — orchestrates `run_template_parsing` → `agent_core/integrations/azure_resource_query.py::query_live_resources` (Azure only, Verified Decision 4) → `diff_declared_vs_actual` (presence/absence only, Verified Decision 5), keyed on `(resource_type, symbolic_name)`, returning `LiveDriftReport(missing, undeclared, fingerprint)` |
| **Mechanism** | Task 01's credential boundary is unchanged: `infra_audit.py` imports no cloud SDK directly. Task 02's live query lives entirely in `agent_core/integrations/azure_resource_query.py` — the **only** file importing `azure.mgmt`/`azure.identity` for resource management (verified: `grep -rl azure.mgmt agent_core/` returns exactly that path), lazy-imported inside `query_live_resources` so importing `infra_audit.py` still requires no cloud SDK installed. Read-only by construction: the one SDK call is `.resources.list_by_resource_group` — no write/update/delete method is referenced anywhere in the module. Credentials resolve only via `agent_core/secrets.py::SecretResolver` (`azure-tenant-id`/`azure-client-id`/`azure-client-secret`, env vars `AGENT_AZURE_TENANT_ID`/`AGENT_AZURE_CLIENT_ID`/`AGENT_AZURE_CLIENT_SECRET` or a `tenant_env.azure.key_vault_uri` store) + `TenantEnvironment.azure` (`subscription_id`, `resource_group`) — no new `TenantEnvironment` fields added. `agent_core/agents/infra_audit.py::InfraDigestAgent` narrates via `LLMClient`, same degrade-not-lose pattern as F18's `ArchitectureAuditAgent`; its prompt text is cloud-agnostic (no "Azure"/"ARM"/"resource group") so a future Decision 4 reopening (AWS/GCP) doesn't require rewriting it |
| **Persists** | Reuses `audit_reports` (same table as F18, `kind='infra'` for both the template-only and live-drift paths) via `db.create_audit_report` — no second report table. Live-drift findings are a flat list with a `drift_kind` field (`"missing"`/`"undeclared"`). The run is a normal `AgentRunRecord` (`action="infra-audit"` or `"infra-audit-live"`), visible in Activity like F18 |
| **Docs** | [phase-4/02 spec-plan](../../specs/phase-4/02-infra-health-digest/spec-plan.md) (Verified Decisions), [phase-4-implementation-log.md](../../../status/phase-4-implementation-log.md) |
| **Tests** | Task 01 (unverified changed): `agent-cli infra-audit --repo-path . --dry-run` with no cloud env vars set still exits 0 with identical output shape. Task 02, this session: `grep -rl azure.mgmt agent_core/` returns only `azure_resource_query.py`; grepped that file for write-shaped methods (`create`/`update`/`delete`/`begin_*`) — none found; imported all four touched modules with no Azure SDK installed — succeeded (lazy import confirmed); ran `agent-cli infra-audit --live` with `--subscription-id`/`--resource-group` but no Azure credentials configured — raised the intended `ValueError` naming the missing env vars; ran the full CLI path with `run_live_drift_check` monkeypatched to a fixture with one `missing` and one `undeclared` item — persisted `audit_reports` row (`kind='infra'`) contains both, LLM narrative generated and grepped clean of "azure"/"arm template"/"resource group"; `DriftItem` dataclass fields checked programmatically — exactly `{drift_kind, resource_type, symbolic_name, file}`, no property-comparison field; `uv run pytest` 122 passed before and after (no regressions, no tests added — K7, none requested) |
| **Gap** | Not wired to phase-4/03's scheduler. Not run against a real Azure subscription (Verified Decision 3's original concern — no customer has agreed to grant Azure read credentials yet; verified in this session only via a monkeypatched fixture, never a live Azure API call). Not run against the Postgres backend live. AWS/GCP live-query and property-level drift are out of scope per Verified Decisions 4/5, not partially built |

---

## F20 — Track C: cloud operations (read-and-propose) — [ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) + [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)

Three agents. Read-only cloud/CI access in the execution runtime; the two solution-proposers
(Infrastructure, DevOps) emit a plan + literal commands + a read-only `expected_check` and open an
SRE/Ops approval gate; the runtime **never** issues a mutating cloud, pipeline, or deploy call. The
problem-finder (SRE) proposes nothing. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

| Sub-feature | Unit · spec | State | Invoked by · core |
|---|---|---|---|
| **F20a — Infrastructure read** (live inventory + drift Q&A, all three clouds) | R6 · phase-b/21 | ✅ 2026-08-30 (stub-verified) | `agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--live]` (`cli.py::_cmd_infra_audit_inventory`) → `infra_audit.run_live_inventory` → `integrations/cloud_query.query_live_resources` dispatch (Azure `list_by_resource_group` / AWS `resourcegroupstaggingapi.get_resources` / GCP Cloud Asset `list_assets`) → `agents/infrastructure.py::InfrastructureAgent` narration grounded only in the structured read → `create_audit_report(kind="infra")` in Activity. No gate. Composes `InfraDigestAgent` for the phase-4/02 scheduled-drift path (unchanged) |
| **F20b — Infrastructure propose** (`ChangeProposal` + SRE/Ops gate) | R7 · phase-b/22 | ✅ 2026-08-30 (stub-verified) | `agent-cli infra-propose --cloud {azure,gcp,aws} --change "<intent>" [--repo-path .] [--open-pr] [--dry-run]` (`cli.py::cmd_infra_propose`) → read-only pre-read → `agents/infrastructure.py::InfrastructureAgent.propose_change` → `ChangeProposal` (`cloud_ops/proposal.py`, VD1; `validate()` rejects a shell-string / non-CLI command / a command with no `expected_check`) → IaC-declaration check (`cloud_ops/iac.py`: Bicep discovery + shallow `*.tf` grep) → declared + `--open-pr` ⇒ **draft** PR via `github_pr.open_draft_pr` (fresh branch, `--draft`, never a push to `main`) → `hosted_client.post_cloud_proposal` → `POST /api/cloud-proposals` opens one `cloud_change` approval (HITL row 11) assigned to the org's SRE/Ops slot. Verify loop: `agent-cli infra-verify --proposal <id>` → `cloud_ops/verify.run_expected_checks` (read-only) → `POST /api/cloud-proposals/{id}/verification`; `unverified` never becomes `pass`. The runtime never runs a `commands[]` entry (grep-enforced across `agent_core/cloud_ops/`) |
| — SRE/Ops approver slot | R7 · [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md) | ✅ 2026-08-30 | `org_personas` table `(org_id, persona, user_id, assigned_by, assigned_at)` (migration `0023`); `POST /api/orgs/{id}/personas` (admin-only) + `GET`; gate creation resolves `assigned_to` from it, earliest org admin as substitute; `_require_cloud_change_approver` gates approve/reject |
| **F20c — DevOps pipeline read + re-run proposal** (GitHub Actions, Azure Pipelines, AWS CodePipeline) | R8 · phase-b/23 | ✅ 2026-08-30 (stub-verified) | `agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]` (`cli.py::cmd_pipeline_audit`) → `integrations/pipeline_query.list_pipelines` / `recent_runs` (frozen interface; per-system adapter `pipeline_query_{github,azure,aws}.py`, `GET` only) → `agents/devops.py::DevOpsAgent` narration → `create_audit_report(kind="pipeline")` in Activity, no gate. `agent-cli pipeline-rerun-proposal --system <s> --run <id> [--dry-run]` (`cli.py::cmd_pipeline_rerun_proposal`) → `DevOpsAgent.propose_rerun` → `ChangeProposal` whose `commands[]` is the literal re-run invocation *for a human* (`gh run rerun <id>` / `az pipelines run --id <id>` / `aws codepipeline start-pipeline-execution --name <p>`) + a read-only `expected_check` → `hosted_client.post_cloud_proposal` → `cloud_change` gate (HITL row 11, reuses R7's SRE/Ops slot). No `--trigger`/`--now` flag; the runtime never calls a CI API (grep-enforced, `pipeline_query*.py`). `gh` added to `cloud_ops/proposal.py::_CLOUD_CLIS` |
| **F20d — DevOps new-pipeline authoring** | R9 · phase-b/24 | ✅ 2026-08-30 (stub-verified) | `agent-cli pipeline-author --system {github,azure,aws} [--repo-path .] [--section-07 <path>] [--open-pr] [--dry-run]` (`cli.py::cmd_pipeline_author`) → `pipeline_query.list_pipelines` (note if one exists) → `DevOpsAgent.author_pipeline(repo_root, system, section_07)`: `_detect_build` reads the repo's **real** signals (pyproject/pytest/uv, `package.json` `scripts.test`, ruff, Dockerfile — VD2, never a template), `_render_pipeline` emits a definition **deterministically** as a Python dict → `yaml.safe_dump` (always valid; an undetermined build → a checkout+test skeleton with a `TODO … exit 1` step + a rationale note, not a guess). LLM (if configured) only refines `rationale` prose. `ChangeProposal`: `iac_patch` = the new file (`.github/workflows/ci.yml` / `azure-pipelines.yml` / `buildspec.yml`), `commands[]` = the one-time human enable step (empty for GitHub — "merge the PR"; `az pipelines create` / `aws codebuild create-project` **text** for Azure/AWS). `--open-pr` ⇒ **draft** PR via `github_pr.open_draft_pr` (fresh `cloud-ops-pipeline/*` branch) → `post_cloud_proposal` → R7's `cloud_change` SRE/Ops gate. **No `--deploy`/`--apply` flag; nothing reaches the CI system** (VD3). D4 (§07 sign-off) / D5 (greenfield) are documented seams in `blocks/devops.md` |
| **F20e — SRE reliability-posture digest** (problem-finder) | R10 · phase-b/25 | ✅ 2026-08-30 (stub-verified) | `agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}] [--repo-path .] [--dry-run]` (`cli.py::cmd_sre_digest`) → `agent_core/sre_digest.py::collect_signals` — a deterministic no-LLM pass assembling five `SubSignal`s each tagged `present`/`absent` (VD3): cloud inventory + drift (R6, skip if no `--cloud`), recent pipeline runs (R8, skip if no `--system`), the latest `audit_reports` row `kind="compliance"` (`phase-4/01` — **consumed, not re-run**), incident postmortems (`<repo>/incidents/*.md`). → `agents/sre.py::SREAgent.execute` narrates `## Reliability Posture` / `## Risks` (each with a signal source + `low｜medium｜high` severity) / `## Check Before Release` → `create_audit_report(kind="reliability")` in Activity. **Proposes nothing** — no `commands[]`, no `ChangeProposal`, no infra-template patch, **no gate** (`_HITL_ROWS["sre"]=[]`); grep-enforced (`agents/sre.py` + `sre_digest.py` + the consolidated Track C scan). D4's §11 sign-off consumes this digest (seam — `blocks/sre.md`), not built |

| | |
|---|---|
| **Credentials** | A customer-granted **read-only** role per cloud (Azure Reader / AWS `ReadOnlyAccess` / GCP `roles/viewer`), resolved via `SecretResolver` + `TenantEnvironment` — documented in `cloud_deployment/README.md § Track C`, adapter raises a named error and never falls back to a broader credential (VD3). SDK per cloud is a lazy import behind its own extra (`azure-mgmt`/`aws-mgmt`/`gcp-mgmt`) |
| **Persists** | Reads → `audit_reports` (`kind="infra"` / `"pipeline"` / `"reliability"`) in Activity. Proposals (R7–R9) → an `approvals` row `kind="cloud_change"` (VD6 of phase-b/22), assigned to the SRE/Ops slot — no new table, no new route |
| **Registry** | New agents `infrastructure` (`_HITL_ROWS=[11]` since R7 — the `cloud_change` gate), `devops` (R8/R9), `sre` (R10, `[]`) — each auto-discovered by `agents/registry.py` with a `claude_plugin/skills/<name>/` + `docs/architecture/blocks/<name>.md` |
| **Docs** | [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md), specs phase-b/21–25, [phase-b-implementation-log.md](../../../status/phase-b-implementation-log.md), [blocks/infrastructure.md](../../../architecture/blocks/infrastructure.md) |
| **State** | F20a–F20e all ✅ built & stub-verified 2026-08-30 (units R6–R10). No Track C capability has run against a real cloud / CI account — no customer read-only credential (phase-4/02 VD3); every criterion verified against stubbed SDK/REST clients. Drift is Azure + Bicep only. Unit **D4** (the §07/§11 Deployment-View sign-off that ratifies F20d's authored pipeline and F20e's reliability digest) is a documented seam — see `blocks/devops.md` / `blocks/sre.md` — and is not built |

---

## Reverse index — file → features (shared-fate table)

Files reached by more than one feature are where a change ripples. Sorted by reach.

| File | Features | Reach |
|---|---|---|
| `agent_core/context/context_bus.py` | F1–F6, F2b, F8, F11, F18, F19 | **every agent + the audit log + `/api/runs/{id}/context`** |
| `agent_core/cli.py` | F1–F8, F2b, F7c, F10, F12, F14, F15, F18, F19 | every surface; the plugin skills parse its JSON output |
| `agent_core/cli_config.py` | F1, F3, F4, F5, F6, F17, F18 | provider/model/sandbox resolution for all LLM agents, plus F17's read-only display |
| `agent_core/models/client.py` | F1, F3, F4, F5, F6, F18 | the `LLMClient` seam — **ADR required** |
| `agent_monitoring/db.py` | F2b, F7c, F8, F9, F10, F12, F16, F17, F18, F19 | the storage router — **ADR required** |
| `agent_core/context/codebase_map.py` | F1, F3, F7, F18 | every deterministic score |
| `agent_core/sandbox.py` | F4, F6 | the only untrusted-code boundary |
| `agent_core/orchestrator.py` (`RepoLock`) | F4, F6, F10 | serializes checkout mutation |
| `agent_core/integrations/github_pr.py` | F3, F4, F6, F11 | diff fetch + PR creation |
| `agent_monitoring/api.py` | F2b, F7c, F8, F9, F10, F12, F16, F17 | all HTTP surface — every route now resolves its org through F16's `get_identity`; F12 since phase-d/09 task 02 (session close/digest-PATCH/`/api/files/context`) and task 03 (`api_open_dossier` opens the bound session; `api_approve`'s dossier-close hook writes Stage-1 + enqueues Stage 2); F2b since phase-3/05 task 02 (guardrail approve/write path) |
| `agent_monitoring/auth.py` | F16 | auth mode, session/PAT, local-mode bootstrap — **ADR-governed seam** (D9/D11, ADR 0020) |
| `agent_core/pipeline.py` | F11 (→ F1, F2, F3) | hosted path into the loop |
| `cloud_deployment/agent_serverless/adapters/azure_functions.py` (`GitHubWebhookHandler` + Azure `github-webhook` / `ado-webhook` routes) | F11, F7c | one webhook function per cloud serves the Model B PR pipeline (F11), Phase D's push-triggered re-index (F7c, Step 8) and the ADO Boards route (`AdoBoardsWebhookHandler`, added `tasks/02`) — never forked per-cloud |
| `cloud_deployment/agent_serverless/adapters/_webhook_queue.py` (`enqueue_webhook_job`, `WEBHOOK_FANOUT_ORG`) | F10, F11 | the single enqueue path for every webhook handler (unit R3 / ADR 0059) — payload-only in, enrichment worker-side; Track C / A1 / A2 handlers reuse it |
| `codebase-map.json` | F1, F3, F7, F12 | shared input artifact |
