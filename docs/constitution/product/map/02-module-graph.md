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
| `agent_core/infra_audit.py` | `pathlib`, `re`, `hashlib`, `json` stdlib, `integrations/azure_resource_query.py` (types + `query_live_resources`, task 02), `models/tenant.py` (`TenantEnvironment`) | any cloud SDK directly, any LLM client, `agent_monitoring/*`, `cli.py` — the credential boundary (Phase 4 spec 02 Verified Decision 3) still holds: this module imports no cloud SDK itself; the one cloud SDK import in this capability lives entirely inside `integrations/azure_resource_query.py`, lazy-imported inside its own function body, so importing `infra_audit.py` still requires no cloud SDK installed (verified 2026-08-25) |
| `agent_core/integrations/azure_resource_query.py` | `models/tenant.py`, `secrets.py`, and — **lazily, inside `query_live_resources` only** — `azure.identity`, `azure.mgmt.resource` (`azure-mgmt` extra) | `cli.py`, any agent, `agent_monitoring/*` — the **only** file in the repo allowed to import an Azure resource-management SDK (Phase 4 spec 02 task 02, 2026-08-25, Verified Decision 4); read-only by construction, calls only `.resources.list_by_resource_group` |
| `agent_core/cli.py` | all agents, `cli_config`, `git_context`, `integrations/github_pr`, `agent_monitoring.db`, `agent_monitoring.instrumentation`, and — **lazily, inside a single command body** — `agent_core.hosted_client` (`cmd_report_run`/`_flush_spool`), `agent_monitoring.api` (`approve_approval`/`reject_approval`) + `agent_monitoring.auth` (`Identity`) in `cmd_auto_persona_decision` only (phase-b/17 unit S6 — the auto job resolves a dossier gate through the same human code path; lazy so `agent-cli` stays importable without the `monitoring` extra) | nothing forbidden — it is the top |
| `agent_core/hosted_client.py` | stdlib `urllib.request`/`urllib.parse`/`json` only — **no `requests`/`httpx`** (dependency-free by design, phase-b/13, mirrors the VS Code extension's use of `fetch`) | any agent, `cli_config`, `agent_monitoring/*` — a leaf: `post_run()`, `post_baseline_section()`, `get_baseline_section_digest()`. No retry (the report-* spools are the retry mechanism) |
| `agent_core/baseline_deriver.py` | `agent_core.models.client` (typing only), stdlib `hashlib`/`json`/`re` | `cli.py` (lazily, in `derive_and_report_baseline_section` and `_derive_onboarding_baseline_sections`) — a leaf: deterministic `assemble_input_document` / `compute_input_digest`, per-section prompt loading, and `BaselineDeriver.derive` (one `LLMClient.call` per section). Unit D1 / [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md). **Not** a registered agent. `cmd_onboard_repo` passes a `derive_baseline` callback into `RepoOnboarder.run` (`tasks/01` step 6a, built 2026-08-29) that draws 01/03/12 and raises — failing onboarding — when no LLM credentials are configured (D11) |
| `agent_core/agents/session_digest.py` | `context/context_bus.py`, `models/client.py`, `agent_core.baseline_deriver` (reuses `canonical_json` for the Stage-2 input digest), stdlib `hashlib`/`json`/`re`, `yaml` | `cli.py` (`cmd_write_session_digest`, `materialize-session-digests`), `agent_monitoring/api.py` (`render_digest` at dossier close). **Not** a registered agent — deterministic `render_digest` (Stage 1) + `assemble_session_input_document`/`compute_session_input_digest`/`SessionDigestDeriver` (Stage 2, one `LLMClient.call`). phase-d/09 / [ADR 0049](../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) |
| `agent_core/cli_config.py` | `models/{client,providers}` | agents |
| `agent_core/context/context_bus.py` | pydantic only | **everything** — it is the contract, it must stay leaf-like |
| `agent_core/models/client.py` | `requests`, pydantic | agents, cli, monitoring |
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
| `hosted_client.post_baseline_section` / `get_baseline_section_digest` → `POST/GET /api/baseline/sections[/digest]` | HTTP contract (bearer PAT) | `cli.py::cmd_report_baseline` + `derive_and_report_baseline_section`; body matches `api.py::BaselineSectionIngestRequest` (incl. `input_digest`, server stamps `tenant_id`) — unit D1, [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) | ✅ |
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
