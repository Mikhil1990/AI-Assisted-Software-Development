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
| **Depends on** | `agent_core/context/codebase_map.py` (`CodebaseMap`, `ProductRules`), `codebase-map.json`, target repo's `constitution/product/product-rules.md`, `agent_core/context/docs_bridge.py` (synced docs) |
| **Writes** | `ContextBus.product_understanding` (`ProductUnderstandingContext`, incl. deterministic `BlastRadiusScore`) |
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
| **Note** | `--require-patch-approval` splits this feature across a human decision — see flow R3 |

## F5 — Feature Planning ✅

| | |
|---|---|
| **Invoked by** | `agent-cli plan`; skill `feature-planning` (uses `agent-cli plan-context`) |
| **Core** | `agent_core/agents/feature_planning.py::FeaturePlanningAgent` |
| **Reads** | `ContextBus.feature_request`, `.product_understanding`, `metadata["clarifying_answers"]` |
| **Writes** | `ContextBus.feature_plan: FeaturePlanResult` (`needs_clarification \| planned`, spec plan + task file) |
| **Docs** | [blocks/feature-planning.md](../../../architecture/blocks/feature-planning.md) |

## F6 — Feature Build ✅

| | |
|---|---|
| **Invoked by** | `agent-cli build`; skill `feature-build` (uses `agent-cli plan-context` + `apply-patch`) |
| **Core** | `agent_core/agents/feature_build.py::FeatureBuildAgent` |
| **Reads** | `ContextBus.task_file_content`, `.product_understanding`, `.past_incidents`, `.change_impact_report` |
| **Writes** | `ContextBus.feature_build: FeatureBuildResult` (incl. `self_check_report`) |
| **Shares with F4** | sandbox test run, `RepoLock`, PR creation path |
| **Docs** | [blocks/feature-build.md](../../../architecture/blocks/feature-build.md) |

## F7 — Repo onboarding / deploy ✅

| | |
|---|---|
| **Invoked by** | `agent-cli deploy --repo-url <url>` |
| **Core** | `agent_core/agents/deployment.py::DeploymentAgent` → `scripts/bootstrap_repo.py` |
| **Produces (in the target repo)** | `codebase-map.json` at root, `constitution/product/product-rules.md` |
| **Uses** | `scripts/codebase_memory_to_codebase_map.py` (graph → map projection) |
| **Docs** | [diagrams/05-repo-onboarding.mmd](../../../diagrams/05-repo-onboarding.mmd), [spec 03](../../specs/phase-0/03-product-constitution/spec-plan.md) |
| **Note** | The prerequisite F1–F6 assume; every `SKILL.md` states it. **Carries two known deviations (D1, D2)** — see [05-surface-map.md](05-surface-map.md) §7 |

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
| **Core** | `agent_monitoring/api.py` — `approve_approval`, `reject_approval`, `_approve_patch_approval`; `agent_monitoring/notifications.py::notify_approval_created` |
| **Types** | `code_correction_patch` (pre-apply gate) → `code_correction_pr` (merge gate) |
| **Persists** | `approvals` table |
| **Escalates to** | `gh pr merge` / `gh pr close` via `_run_gh` |
| **Docs** | [product/hitl-decision-model.md](../../../product/hitl-decision-model.md), [approval-model.md](../../../product/approval-model.md), ADRs [0001](../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) · [0012](../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) · [0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) |
| **Tests** | `tests/agent_monitoring/test_api.py` |

## F10 — Job queue / orchestrator ⚠️

| | |
|---|---|
| **Invoked by** | `agent-cli enqueue`, `agent-cli jobs {list,show,pause,resume,cancel}`, `agent-cli worker`; `/api/jobs*` |
| **Core** | `agent_core/orchestrator.py` — `JobWorkerPool`, `RepoLock`, `enqueue_job`, `retry_with_backoff` |
| **Mechanism** | A job is `{action, args_json:{argv}}`; the pool shells `agent-cli <action> <argv…>` as a subprocess and records its pid |
| **Persists** | `jobs` table (+ `idx_jobs_status`, `idx_jobs_tenant`) |
| **Gap** | ⬜ **Nothing auto-submits to this queue** — every job is enqueued by hand today |

## F11 — Webhook / cloud entry ⚠️

| | |
|---|---|
| **Invoked by** | GitHub webhook → `cloud_deployment/agent_serverless/adapters/{azure_functions,gcp_functions,aws_lambda}.py` |
| **Shared core** | `GitHubWebhookHandler` (defined in `azure_functions.py`, reused by the other two adapters) |
| **Then** | `agent_core/pipeline.py` — `prepare_tenant_artifacts`, `build_context_from_pr`, `run_change_impact_pipeline`, `fetch_artifact` |
| **Local dev** | `{azure,gcp,aws}_local_runner.py` |
| **Secrets** | `GITHUB_WEBHOOK_SECRET`, GitHub App creds via `agent_core/integrations/github_app.py` |
| **Gap** | ⬜ GCP/AWS deploy packaging of the local package |

## F12 — Docs↔code bridge ✅

| | |
|---|---|
| **Invoked by** | `agent-cli index-docs` / `sync-docs`; hooks `scripts/hooks/docs_bridge_refresh.py` (Stop) and `docs_sync_nudge.py` (PostToolUse) |
| **Core** | `agent_core/context/docs_bridge.py` — `parse_sections`, `resolve_file_mentions`, `build_index`, `docs_relevant_to_files` |
| **Persists** | `.agent-docs-bridge.db` |
| **Docs** | [roadmap/phase-c-docs-code-bridge.md](../../../roadmap/phase-c-docs-code-bridge.md) |
| **Tests** | `tests/agent_core/test_cli_sync_docs.py` |

## F13 — External connectors ⚠️

| | |
|---|---|
| **Core** | `agent_core/integrations/` — `confluence.py`, `notion.py` (sources), `slack.py` (sink), `html_markdown.py` (shared converter), `github_api.py`, `github_app.py`, `github_pr.py` |
| **Surfaces** | `agent-cli sync-docs`; `notifications.py` → Slack |
| **Docs** | [status/connectors.md](../../../status/connectors.md) |
| **Tests** | `tests/agent_core/test_integrations_connectors.py`, `test_html_markdown.py` |
| **Gap** | ⬜ Jira / Azure DevOps / Linear |

## F14 — Editor, CI & plugin surfaces ⚠️

| | |
|---|---|
| **VS Code** | `vscode_extension/src/{extension,markdown,diffHunks}.ts` → shells `agent-cli` |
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

---

## Reverse index — file → features (shared-fate table)

Files reached by more than one feature are where a change ripples. Sorted by reach.

| File | Features | Reach |
|---|---|---|
| `agent_core/context/context_bus.py` | F1–F6, F8, F11 | **every agent + the audit log + `/api/runs/{id}/context`** |
| `agent_core/cli.py` | F1–F8, F10, F12, F14, F15 | every surface; the plugin skills parse its JSON output |
| `agent_core/cli_config.py` | F1, F3, F4, F5, F6 | provider/model/sandbox resolution for all LLM agents |
| `agent_core/models/client.py` | F1, F3, F4, F5, F6 | the `LLMClient` seam — **ADR required** |
| `agent_monitoring/db.py` | F8, F9, F10 | the storage router — **ADR required** |
| `agent_core/context/codebase_map.py` | F1, F3, F7 | every deterministic score |
| `agent_core/sandbox.py` | F4, F6 | the only untrusted-code boundary |
| `agent_core/orchestrator.py` (`RepoLock`) | F4, F6, F10 | serializes checkout mutation |
| `agent_core/integrations/github_pr.py` | F3, F4, F6, F11 | diff fetch + PR creation |
| `agent_monitoring/api.py` | F8, F9, F10 | all HTTP surface |
| `agent_core/pipeline.py` | F11 (→ F1, F2, F3) | hosted path into the loop |
| `codebase-map.json` | F1, F3, F7, F12 | shared input artifact |
