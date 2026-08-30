# Module Graph — allowed edges and fan-in

The import graph as law. If an edge is not listed, it is not allowed without an ADR.

---

## Layers (imports point downward only)

```
  surfaces      cli.py · api.py · adapters/ · vscode_extension · github_action · claude_plugin
                                   │
  orchestration pipeline.py · orchestrator.py · instrumentation.py
                                   │
  agents        agents/*.py  (all extend agents/base.py)
                                   │
  contracts     context/context_bus.py · models/client.py            ← the two protocols
                                   │
  capabilities  context/codebase_map.py · context/docs_bridge.py · integrations/* ·
                sandbox.py · secrets.py · git_context.py · cli_config.py · tenant_registry.py ·
                agent_monitoring/auth.py (auth mode, session/PAT — no FastAPI import)
                                   │
  storage       agent_monitoring/db.py → db_sqlite.py | db_postgres.py · history.py
```

**Never invert an edge.** An agent importing `agent_core/cli.py`, or `context_bus.py` importing an
agent, is a cycle and a design error.

---

## Edge table

| From | May import | Must not import |
|---|---|---|
| `agent_core/agents/*.py` | `agents/base.py`, `context/context_bus.py`, `models/client.py`, `context/codebase_map.py`, `context/codebase_map_project.py` (`agents/onboarding.py` only — in-process map generation, ADR 0056 §5), `sandbox.py`, `integrations/github_pr.py`, `orchestrator.RepoLock` | `cli.py`, `cli_config.py`, `agent_monitoring/*`, any concrete LLM client |
| `agent_core/agents/registry.py` | `cli_config.load_config` (D5, phase-d/02 — read-only model/provider display; not agent execution) | `cli.py`, `agent_monitoring/*`, any concrete LLM client. **Deliberate exception to the row above**: this module is a derived inventory of the `agents/` package, not an agent itself (extends nothing, runs no LLM call) |
| `agent_core/agents/base.py` | `context/context_bus.py`, `models/client.py` | everything else |
| `agent_core/agents/audit.py` | `agents/base.py`, `context/context_bus.py`, `models/client.py` | `cli.py`, `agent_monitoring/*`, `agent_core/audit.py` — the LLM narration pass (Phase 4 spec 01 task 02, 2026-08-25); reads only `context.audit_findings` off the bus, never `agent_core/audit.py` or `CodebaseMap` directly, same separation `change_impact.py` keeps from `product_understanding.py` |
| `agent_core/agents/infra_audit.py` | `agents/base.py`, `context/context_bus.py` | `cli.py`, `agent_monitoring/*`, `agent_core/infra_audit.py`, any cloud SDK — the drift-narration pass (Phase 4 spec 02 task 02, 2026-08-25); reads only `context.audit_findings` off the bus, never `agent_core/infra_audit.py` or `agent_core/integrations/azure_resource_query.py` directly, same separation `agents/audit.py` keeps from `agent_core/audit.py` |
| `agent_core/audit.py` | `context/codebase_map.py` (`CodebaseMap.compute_degrees()` only) | any LLM client, `agent_monitoring/*`, `cli.py` — this is the deterministic reduction pass (Phase 4 spec 01 task 01, 2026-08-25), no different in kind from `scheduler.py`'s row below: a leaf capability module, called by `cli.py`, calling nothing above it |
| `agent_core/infra_audit.py` | `pathlib`, `re`, `hashlib`, `json` stdlib, `integrations/cloud_query.py` (types + `query_live_resources` dispatch — switched from `azure_resource_query.py` for the R6 all-clouds read, spec phase-b/21), `models/tenant.py` (`TenantEnvironment`) | any cloud SDK directly, any LLM client, `agent_monitoring/*`, `cli.py` — the credential boundary (Phase 4 spec 02 VD3) still holds: this module imports no cloud SDK itself; every cloud SDK import is lazy inside a per-cloud `*_resource_query.py` function body, so importing `infra_audit.py` requires no cloud SDK installed. `run_live_inventory` (R6) and `run_live_drift_check` both go through `cloud_query` |
| `agent_core/integrations/cloud_query.py` | `models/tenant.py`, `secrets.py` (types only) | `cli.py`, any agent, `agent_monitoring/*`, any cloud SDK — the dispatch layer (spec phase-b/21 unit R6, [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)); defines `LiveResource`, `query_live_resources(tenant_env)` switches on `tenant_env.cloud_provider` to the Azure / AWS / GCP adapter (each lazy-imported). Read-only by construction |
| `agent_core/integrations/{azure,aws,gcp}_resource_query.py` | `integrations/cloud_query.py` (`LiveResource`), `models/tenant.py`, `secrets.py`, and — **lazily, inside the query function only** — the cloud's own SDK (`azure-mgmt` / `aws-mgmt` (`boto3`) / `gcp-mgmt` extra) | `cli.py`, any agent, `agent_monitoring/*` — the only files allowed to import a cloud resource-management SDK (spec phase-b/21 VD2; Azure since Phase 4 spec 02). Read-only by construction: each calls only one `list`/`get`/`describe` (`resources.list_by_resource_group` / `resourcegroupstaggingapi.get_resources` / Cloud Asset `list_assets`); grep-enforced by `tests/agent_core/test_cloud_query_readonly.py` |
| `agent_core/agents/infrastructure.py` | `agents/base.py`, `agents/infra_audit.py` (composes `InfraDigestAgent` for the pure-drift path), `cloud_ops/proposal.py` (`ChangeProposal`, R7), `context/context_bus.py` | `cli.py`, `agent_monitoring/*`, `agent_core/infra_audit.py`, any cloud SDK — the Infrastructure agent (specs phase-b/21 R6 + phase-b/22 R7, ADR 0061). Reads only `context.infra_*` off the bus, never raw cloud JSON. `execute` narrates (R6); `propose_change` returns a `ChangeProposal` (R7) — literal `commands[]` for a human, never a call the code makes (grep-enforced across `cloud_ops/`) |
| `agent_core/cloud_ops/` (`proposal.py`, `iac.py`, `verify.py`) | `infra_audit.discover_bicep_files` (in `iac.py`), stdlib only otherwise; `verify.py` uses `proposal.py` types | any cloud SDK, `subprocess`/`az`/`gcloud`/`aws`, `agent_monitoring/*`, `cli.py` — the Track C propose-only artifact package (specs phase-b/22–25, [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §2–§3). `ChangeProposal` (VD1 fields + `validate()`/`to_markdown()`/`to_json()`; `_CLOUD_CLIS = (az, gcloud, aws, gh)` — `gh` added by R8 for the GitHub Actions re-run command text), `find_declaring_template` (Bicep + shallow `*.tf` grep), `run_expected_checks` (read-only, via an injected reader — no shell-out). Grep-enforced read-only by `tests/agent_core/test_cloud_query_readonly.py` |
| `agent_core/integrations/pipeline_query.py` (+ `pipeline_query_{github,azure,aws}.py`) | `dataclasses` stdlib; each adapter lazy-imports `requests` (github/azure) or `boto3` (aws, `--extra aws-mgmt`), plus `integrations/ado_boards._resolve_pat` (azure) / `secrets.default_resolver` (aws) | `cli.py` (via the `pipeline-*` verbs), `agents/devops.py`, `agent_monitoring/*` — the frozen read interface for Track C's DevOps agent (specs phase-b/23 R8 + phase-b/24 R9, ADR 0061). `Pipeline` / `PipelineRun` system-neutral dataclasses; `list_pipelines(system, ctx)` / `recent_runs(system, pipeline_id, ctx, limit=20)` route on `system ∈ {github,azure,aws}`. `GET` / `list_*` only — no trigger, no `POST`; grep-enforced (`pipeline_query*.py`) by `tests/agent_core/test_cloud_query_readonly.py`. Importing the module pulls in no HTTP/SDK dependency |
| `agent_core/agents/devops.py` | `agents/base.py`, `cloud_ops/proposal.py` (`ChangeProposal`/`ExpectedCheck`/`ProposedCommand`), `context/context_bus.py`, `integrations/pipeline_query.py` (`PipelineRun` type), `yaml` | `cli.py`, `agent_monitoring/*`, any cloud/CI SDK — the DevOps agent (specs phase-b/23 R8 + phase-b/24 R9, ADR 0061). Reads only `context.pipeline*` off the bus. `execute` narrates; `propose_rerun(run, system)` (R8) and `author_pipeline(repo_root, system, section_07)` (R9 — `_detect_build` + `_render_pipeline` deterministic `yaml.safe_dump`; LLM only refines `rationale`) return a `ChangeProposal` — literal `commands[]` for a human, never a CI call the code makes. No `--trigger`/`--deploy` path |
| `agent_core/agents/sre.py` | `agents/base.py`, `context/context_bus.py` | `cli.py`, `agent_monitoring/*`, `cloud_ops/*`, any SDK — the SRE agent (spec phase-b/25 R10, ADR 0061 §1 — problem-finder). Reads only `context.sre_signal_bundle`. `execute` narrates `## Reliability Posture` / `## Risks` / `## Check Before Release`. **Proposes nothing** — imports no `ChangeProposal`, emits no `commands`, opens no gate (`_HITL_ROWS["sre"]=[]`). Grep-enforced |
| `agent_core/sre_digest.py` | `pathlib`/`dataclasses`/`json` stdlib; **lazily** `agent_core/infra_audit` (R6 reads), `integrations/pipeline_query` (R8 reads), `agent_monitoring.db` (`get_latest_audit_report`), `agents/incident_learning._parse_postmortem` | `cli.py`, `agents/sre.py` (via the bus) — the deterministic no-LLM signal collector for R10. `collect_signals` → a `SignalBundle` of five `SubSignal`s each `present`/`absent` (VD3). Read calls only; grep-enforced by the consolidated Track C scan in `tests/agent_core/test_cloud_query_readonly.py` |
| `agent_core/cli.py` | all agents, `cli_config`, `git_context`, `integrations/github_pr`, `agent_monitoring.db`, `agent_monitoring.instrumentation`, and — **lazily, inside a single command body** — `agent_core.hosted_client` (`cmd_report_run`/`_flush_spool`), `agent_monitoring.api` (`approve_approval`/`reject_approval`) + `agent_monitoring.auth` (`Identity`) in `cmd_auto_persona_decision` only (phase-b/17 unit S6 — the auto job resolves a dossier gate through the same human code path; lazy so `agent-cli` stays importable without the `monitoring` extra) | nothing forbidden — it is the top |
| `agent_core/hosted_client.py` | stdlib `urllib.request`/`urllib.parse`/`json` only — **no `requests`/`httpx`** (dependency-free by design, phase-b/13, mirrors the VS Code extension's use of `fetch`) | any agent, `cli_config`, `agent_monitoring/*`, `agent_serverless/adapters/_webhook_queue` — a leaf: `post_run()`, `post_baseline_section()`, `get_baseline_section_digest()`, `post_job()` (unit R1 / [ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md) — the webhook catcher's enqueue), `post_cloud_proposal()` / `get_cloud_proposal()` / `post_cloud_verification()` (unit R7 — Track C proposal + verification, [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)), `get_runtime_tenant_config()` (unit P7 / [ADR 0065](../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md) — `TenantRegistry`'s hosted source). No retry (the report-* / cloud-proposal spools / the sender's webhook re-delivery are the retry mechanism) |
| `agent_core/baseline_deriver.py` | `agent_core.models.client` (typing only), stdlib `hashlib`/`json`/`re` | `cli.py` (lazily, in `derive_and_report_baseline_section` and `_derive_onboarding_baseline_sections`) — a leaf: deterministic `assemble_input_document` / `structural_artifacts` / `compute_input_digest`, per-section prompt loading, and `BaselineDeriver.derive` → `DerivedSection(text, realized_by)` (one `LLMClient.call` per section, prompt now returns a JSON object — `prompt_version: 2`). Unit D1 / [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md); unit D2 (spec phase-d/11) added `structural_artifacts` (the deterministic `structural` correspondence-edge set, from the same input-document structures) and the `realized_by` enrichment. `cli.derive_and_report_baseline_section` assembles `structural + llm` edges into the `POST /api/baseline/sections` body → `agent_monitoring/db*.section_correspondence_edges`. **Not** a registered agent. `cmd_onboard_repo` passes a `derive_baseline` callback into `RepoOnboarder.run` (`tasks/01` step 6a, built 2026-08-29) that draws 01/03/12 and raises — failing onboarding — when no LLM credentials are configured (D11) |
| `agent_core/agents/session_digest.py` | `context/context_bus.py`, `models/client.py`, `agent_core.baseline_deriver` (reuses `canonical_json` for the Stage-2 input digest), stdlib `hashlib`/`json`/`re`, `yaml` | `cli.py` (`cmd_write_session_digest`, `materialize-session-digests`), `agent_monitoring/api.py` (`render_digest` at dossier close). **Not** a registered agent — deterministic `render_digest` (Stage 1) + `assemble_session_input_document`/`compute_session_input_digest`/`SessionDigestDeriver` (Stage 2, one `LLMClient.call`). phase-d/09 / [ADR 0049](../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) |
| `agent_core/cli_config.py` | `models/{client,providers}`, `models/agent_sdk_client.AgentSDKConfig` (config type only) | agents |
| `agent_core/context/context_bus.py` | pydantic only | **everything** — it is the contract, it must stay leaf-like |
| `agent_core/models/client.py` | `requests`, pydantic | agents, cli, monitoring |
| `agent_core/models/agent_sdk_client.py` | pydantic, `anyio`; **lazily, inside `_call_async` only** — `claude_agent_sdk` | agents, monitoring — importing `AgentSDKConfig` / the module must not load the SDK. `GET /api/agents` reads provider/model via `load_config` and must stay a config-only hop |
| `agent_core/pipeline.py` | agents, `context_bus`, `integrations/*`, `tenant_registry` | `cli.py` |
| `agent_core/scheduler.py` | `croniter`, and — **lazily, inside `run_scheduler_pass`/`SchedulerLoop._loop`** — `orchestrator.enqueue_job`, `agent_monitoring.db` | any agent; `agent_monitoring.db`/`orchestrator` at module top level, same lazy-import convention as `orchestrator.DigestScheduler`'s row above — a schedule tick never executes a job directly, only ever writes a `jobs` row |
| `agent_monitoring/api.py` | `agent_monitoring.db`, `agent_monitoring.auth`, `notifications`, and — **lazily, inside the function/`create_app`'s hosted-mode branch, or inside a single route** — `agent_core.agents.code_correction`, `authlib`, `starlette.middleware.sessions`, `agent_core.orchestrator.enqueue_job` (`run-now` route only), `agent_core.scheduler.next_fire_after_last` (`_enrich_schedule` only, Task 04 — same lazy-import convention `SchedulerLoop`'s own construction already uses in this file), `agent_monitoring.history.AgentHistoryEngine` (`POST /api/runs` route only — phase-b/13 native-run ingest) | any agent at module import time (keeps the API importable without agent deps); `authlib`/`itsdangerous` at module top level (keeps `local` mode importable without a real OIDC config) |
| `agent_monitoring/auth.py` | `agent_core.secrets`, `jwt` (base install — `PyJWT[crypto]`) | `fastapi`, `agent_monitoring.api` — stays importable without the `monitoring` extra even though nothing outside `agent_monitoring/api.py` currently imports it |
| `agent_monitoring/instrumentation.py` | `history.py`, `db.py` | agents |
| `agent_monitoring/notifications.py` | `integrations/slack.py`, `integrations/email.py`, and — **lazily, inside `_notify_email_recipients`/`run_digest_pass`, only reached when a caller passes `conn`/`org_id` or actually runs a digest pass** — `agent_monitoring.db` (recipient resolution, preference lookup, delivery ledger) | any agent; `agent_monitoring.db` at module top level — the local no-login CLI path (ADR 0016) must keep importing this module without ever touching storage; `agent_core/orchestrator.py::DigestScheduler` (lazily, inside its loop) |
| `agent_monitoring/history.py` | `db.py` | api, agents |
| `agent_monitoring/db.py` | `db_sqlite` **or** `db_postgres` (chosen by env) | anything else |
| `cloud_deployment/agent_serverless/adapters/*` | `GitHubWebhookHandler`, and — **lazily, inside `handle_request`** — `agent_core.orchestrator.enqueue_job` (ADR 0026: enqueues `impact-pr`, no longer imports `agent_core.pipeline` directly — that pipeline logic moved to `agent_core.pipeline::run_model_b_pr_pipeline`, called by `agent_core/cli.py::cmd_impact_pr` instead) | another adapter's provider-specific code |
| `scripts/hooks/*` | stdlib + `agent_core.context.docs_bridge` | agents, monitoring |
| `scripts/spec_status_rollup.py` | stdlib only — deliberately imports nothing from the repo, so the Stop hook cannot be broken by an unrelated import error | everything; it is a docs generator and must never be wired into `pytest` |
| `agent_core/context/codebase_map_project.py` | stdlib + `subprocess` (shells to the `codebase-memory-mcp` binary only) | any agent, `cli.py`, `cli_config.py`, `agent_monitoring/*` — a leaf projector (graph → `codebase-map.json`). Relocated from `scripts/` per ADR 0056 §5 so `agent-cli onboard-repo` runs from a no-checkout install. Imported by `agent_core.agents.onboarding` and `scripts/bootstrap_repo.py`; `scripts/codebase_memory_to_codebase_map.py` is a thin CLI shim over its `main()` |
| `scripts/bootstrap_repo.py` | `agent_core.context.codebase_map_project` (in-process map generation), git/subprocess | **should** import `cli_config` for LLM access — today it does not (deviation D1, now dev-sandbox-scoped, [05-surface-map.md](05-surface-map.md) §7). Internal dev sandbox only — not packaged, not a customer onboarding path (ADR 0056 §2) |

---

## Node fan-in — what has the most dependents

The blast-radius ranking to consult before editing. "Seam" = an ADR is required
([../guardrails.md](../guardrails.md) K1).

| Node | Kind | Dependents | Seam? |
|---|---|---|---|
| `context/context_bus.py::ContextBus` | contract | all 7 agents, `cli.py`, `pipeline.py`, `instrumentation.py`, `api.py` (via snapshot JSON) | ✅ |
| `models/client.py::LLMClient` | protocol | 5 LLM agents, `cli_config.build_llm_client`, both concrete clients, every test double | ✅ [ADR 0005](../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) |
| `agent_monitoring/db.py` | router | `api.py`, `history.py`, `instrumentation.py`, `cli.py`, `orchestrator.py` | ✅ [ADR 0007](../../../decisions/0007-storage-backend-router.md) |
| `agents/base.py::BaseAgent` | ABC | all 7 agents | ⚠️ signature change = all agents |
| `context/codebase_map.py::CodebaseMap` | capability | F1, F3, F7 + every deterministic score | ✅ [ADR 0006](../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| `cli.py` JSON output (`context`, `plan-context`, `apply-patch`) | contract | 4 plugin skills, in every installed copy | ✅ |
| `hosted_client.post_run` → `POST /api/runs` | HTTP contract (bearer PAT) | `cli.py::cmd_report_run`, all 4 native skills; the wire body must match `agent_monitoring/api.py::RunIngestRequest` and must **not** carry `initiated_by`/`tenant_id`/`deployment_model` (server-stamped) — phase-b/13, [ADR 0044](../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) | ✅ |
| `hosted_client.post_baseline_section` / `get_baseline_section_digest` → `POST/GET /api/baseline/sections[/digest]` | HTTP contract (bearer PAT) | `cli.py::cmd_report_baseline` + `derive_and_report_baseline_section`; body matches `api.py::BaselineSectionIngestRequest` (incl. `input_digest` and, unit D2 / spec phase-d/11, an optional `correspondence: [{artifact_path, source}]` list → `db.replace_section_correspondence_edges` on a non-no-op upsert; server stamps `tenant_id`) — unit D1, [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) | ✅ |
| `hosted_client.post_job` → `POST /api/jobs` | HTTP contract (bearer PAT) | `agent_serverless/adapters/_webhook_queue.py::enqueue_webhook_job` when `AGENT_PLATFORM_API_URL`/`_PAT` are set (webhook catcher standalone in a customer's cloud); body is `{action, argv}` matching `api.py::JobCreateRequest` — **no** `org_id`/`tenant_id` (the PAT's org wins) — unit R1, [ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md) | ✅ |
| `hosted_client.get_runtime_tenant_config` → `GET /api/runtime/tenant-config` | HTTP contract (bearer PAT) | `agent_core/tenant_registry.py::TenantRegistry._hosted_lookup` when `AGENT_PLATFORM_API_URL`/`_PAT` are set; returns a `TenantConfig`-shaped body, cached per process. Behind the **unchanged** `lookup_by_*` signatures — no `TenantRegistry` caller (pipeline, cli, the 3 adapters) changed — unit P7, [ADR 0065](../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md). A `404`/`403` here on `lookup_by_tenant_id` (an asserted identity) raises `TenantRegistryError` naming the id, not a silent `None` (task 03, ADR 0065 §5); a repo/installation discovery miss stays `None` | ✅ |
| `history.py` JSONL record | contract | audit log, `list_runs`, replay | ✅ [ADR 0009](../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md) |
| `orchestrator.py::RepoLock` | capability | F4, F6, F10 | ✅ |
| `instrumentation.py::RUN_ID_MARKER_PREFIX` | stdout-text contract (not an import) | `orchestrator.py::_extract_run_id_marker`/`_read_stdout` — the only link between `jobs.run_id` and the run its subprocess produces (phase-d/05 task 01) | ⚠️ change the marker format in one place without the other and job/run correlation silently breaks — no import ties them, so nothing else catches it |
| `sandbox.py::run_test_command` | boundary | F4, F6 | ✅ security posture |
| `GitHubWebhookHandler` | contract | 3 cloud adapters | ✅ |
| `cli_config.py::load_config` | capability | every LLM agent invocation | — |
| `integrations/html_markdown.py` | helper | `confluence.py`, `notion.py` | — |

---

## Package boundaries

| Package | Installed how | Boundary rule |
|---|---|---|
| `agent_core`, `agent_monitoring`, `agent_human` | root `pyproject.toml`, `packages = [...]` | `agent_core` must import cleanly **without** the `monitoring` extra installed |
| `cloud_deployment/` | its **own** `pyproject.toml` + `uv.lock` | depends on `agent_core`; nothing in `agent_core` may import it |
| `claude_plugin/` | not a Python package | talks to the platform **only** through the `agent-cli` command line |
| `vscode_extension/`, `agent_monitoring/frontend/` | npm, separate lockfiles | talk over the CLI / HTTP API only |

Optional-extra edges: `monitoring` → FastAPI/uvicorn/jinja2/alembic/authlib/itsdangerous · `supabase` → psycopg ·
`{aws,gcp,azure}-secrets` → that cloud's SDK · `dev` → pytest/httpx. **Code behind an extra must
degrade, not crash, when the extra is absent.** `db_sqlite.py`/`db_postgres.py::init_db` import
`alembic` lazily (inside the function, not at module top) for exactly this reason — both modules
are imported eagerly via `db.py` from `cli.py`, which must stay importable with only the base
install.
