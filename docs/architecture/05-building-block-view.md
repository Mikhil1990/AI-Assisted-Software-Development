# 5. Building Block View

*arc42 section 5. Level 1 is the whole system; Level 2 decomposes the two subsystems that hold all
the behaviour; Level 3 is one page per built agent, in [blocks/](blocks/).*

## Level 1 — whitebox of the whole system

```
┌───────────────────────────────────────────────────────────────────────┐
│                          agent_core (SDK core)                        │
│                                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                │
│  │   Product    │─▶│    Change    │─▶│  Incident    │                │
│  │Understanding │  │Impact Analysis│ │  Learning    │                │
│  └──────────────┘  └──────────────┘  └──────┬───────┘                │
│         │                                    │                        │
│         │                                    ▼                        │
│         │                            ┌──────────────┐                │
│         │                            │Code Correction│                │
│         │                            └──────┬───────┘                │
│         ▼                                    │                        │
│  ┌──────────────┐  ┌──────────────┐          │                        │
│  │   Feature    │─▶│   Feature    │──────────┤                        │
│  │  Planning    │  │    Build     │          │                        │
│  └──────────────┘  └──────────────┘          │                        │
│                                                ▼                        │
│                                       ContextBus (shared run state)    │
└───────────────────────────────────┬───────────────────────────────────┘
                                     │ run + approval records
                                     ▼
                    ┌────────────────────────────────┐
                    │   agent_monitoring (HITL layer) │
                    │  db.py · api.py · frontend/     │
                    │  (dashboard — primary decision  │
                    │   surface for all 8 personas)   │
                    └────────────────┬────────────────┘
                                     │ approve/reject → sync
                                     ▼
                              GitHub (PR, checks)
```

## Level 1 building blocks

| Block | Responsibility | Code | Level 2 |
|---|---|---|---|
| **`agent_core`** | All agent logic, shared run state, provider/integration seams, job orchestration | `agent_core/` | [below](#level-2a--agent_core-whitebox) |
| **`agent_monitoring`** | Run history, approval store, dashboard API + SPA — the HITL layer | `agent_monitoring/` | [below](#level-2b--agent_monitoring-whitebox) |
| **`cloud_deployment`** | Thin per-cloud webhook adapters over one cloud-agnostic handler | `cloud_deployment/agent_serverless/` | [07-deployment-view.md](07-deployment-view.md) |
| **`claude_plugin`** | Six Claude Code skills — the local execution surface and in-editor reach, offered as team tooling alongside the hosted app | `claude_plugin/skills/` | [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md), [ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) |
| **`constitution/`** | Product rules + synced docs, read by agents as ground truth | `constitution/` | [08-crosscutting-concepts.md](08-crosscutting-concepts.md) |

---

## Level 2a — `agent_core` whitebox

```
agent_core/
├── agents/           ← the six built agents + BaseAgent (see blocks/)
├── context/
│   ├── context_bus.py    ContextBus — the typed run-state contract
│   ├── codebase_map.py   CodebaseMap, ProductRules — deterministic graph queries
│   └── docs_bridge.py    Docs↔Code Bridge index (Phase C)
├── models/
│   ├── client.py         LLMClient protocol + UnifiedLLMClient (direct HTTP)
│   ├── agent_sdk_client.py  ClaudeAgentSDKClient (spawns `claude` CLI)
│   ├── providers.py      per-provider default configs
│   └── tenant.py         TenantConfig / TenantEnvironment
├── integrations/     ← github_api, github_pr, github_app, confluence, notion, slack
├── orchestrator.py   ← job queue, RepoLock, JobWorkerPool, retry/backoff
├── pipeline.py       ← run_change_impact_pipeline — the agent sequencing
├── sandbox.py        ← run_test_command (Docker | credential-stripped subprocess)
├── secrets.py        ← SecretResolver (env → managed store fallback)
├── git_context.py    ← diff resolution: branch, fork parent, PR ref
├── eval_harness.py   ← fixture-replay drift detection
├── cli_config.py     ← config resolution + build_llm_client
├── hosted_client.py  ← post_run() → hosted POST /api/runs (stdlib urllib, no dep; phase-b/13); get_compiled_skills() (unit D18)
├── skill_compiler.py    ← WikiSkill compile pass: bounded input-gated class-C, handle-free, fail-open (unit D18, ADR 0112)
├── skill_materializer.py ← compiled skills → .sdlc-agent*/skills/ per run, per-agent fallback to the nine shipped SKILL.md (unit D18)
└── cli.py            ← agent-cli entry point
```

| Sub-block | Responsibility | Key symbols |
|---|---|---|
| **`agents/`** | One module per agent, each a `BaseAgent` subclass depending on the `LLMClient` protocol. Level 3: [blocks/](blocks/). | `BaseAgent`, six agent classes, `apply_and_propose_patch()` |
| **`context/context_bus.py`** | The typed contract every agent reads and writes. Pydantic models; serialized to JSON as the dashboard's per-run snapshot. | `ContextBus`, `ProductUnderstandingContext`, `BlastRadiusScore`, `IncidentRecord`, `CodeCorrectionResult`, `FeaturePlanResult`, `FeatureBuildResult` |
| **`context/codebase_map.py`** | Loads `codebase-map.json`; answers dependency/degree/keystone queries **deterministically** — the source of every score no LLM produces. | `CodebaseMap`, `ProductRules`, `compute_degrees()`, `get_keystones()` |
| **`context/docs_bridge.py`** | Indexes `constitution/docs/*.md` sections against the files they mention, so a diff can pull the doc paragraphs that describe it. | `parse_sections()`, `build_index()`, `docs_relevant_to_files()` |
| **`models/`** | The provider seam. `LLMClient` is a Protocol; two implementations; provider chosen by config. | `LLMClient`, `UnifiedLLMClient`, `ClaudeAgentSDKClient`, `create_config_from_dict()` |
| **`integrations/`** | One module per external system, all read/write-only wrappers with no agent logic inside. | `fetch_pr_diff_via_api()`, `upsert_sticky_pr_comment()`, `get_installation_token()`, `SlackClient` |
| **`orchestrator.py`** | Job queue + lifecycle. `RepoLock` serializes the shared working tree across the API's approval-resume path and concurrent CLI runs; `JobWorkerPool` enforces global + per-tenant concurrency caps and a wall-clock timeout. Jobs live in the existing `jobs` table — no Redis/Celery. | `RepoLock`, `JobWorkerPool`, `enqueue_job()`, `retry_with_backoff()` |
| **`pipeline.py`** | Sequences agents for the PR-triggered path and assembles a `ContextBus` from a PR. | `run_change_impact_pipeline()`, `build_context_from_pr()` |
| **`sandbox.py`** | The only path any `--test-command` runs through. | `run_test_command()` |
| **`secrets.py`** | Env var first, managed store as a fallback; per-backend lazy import. | `SecretResolver`, `default_resolver()` |
| **`cli.py` / `cli_config.py`** | `agent-cli` verbs, and the config resolution that picks concrete implementations behind the protocols. | `cmd_impact`, `cmd_plan`, `cmd_build`, `cmd_context`, `cmd_apply_patch`, `cmd_serve`, `cmd_worker`, `build_llm_client()` |

**The two seams that keep this decomposable:** every agent depends on the `LLMClient` *protocol*
([ADR 0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) and communicates through
`ContextBus`, never by calling another agent directly. Adding an agent means adding a module and a
`ContextBus` field — not touching the six that exist.

### Deterministic vs. LLM-produced content

`codebase_map.py` produces every number a persona sees; the `LLMClient` produces every narrative —
the full split, the eval-split and the "any future score" rule are in
[08-crosscutting-concepts.md](08-crosscutting-concepts.md) § Deterministic vs. LLM-generated content
([ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).

---

## Level 2b — `agent_monitoring` whitebox

```
agent_monitoring/
├── db.py             ← backend router: re-exports one of the two below
├── db_sqlite.py      ← default backend (local file)
├── db_postgres.py    ← Supabase/Postgres backend, identical signatures
├── history.py        ← AgentHistoryEngine — append-only JSONL, dual-written
├── instrumentation.py ← run start/finish + ContextBus snapshot hooks for agent-cli
├── notifications.py  ← notify_approval_created() → Slack
├── auth.py           ← auth mode switch, OIDC session cookie, bearer PAT, local-mode bootstrap
├── telemetry.py      ← Azure Monitor OpenTelemetry + debug-capture middleware, both env-gated
├── api.py            ← FastAPI app: /api/* JSON + SPA mount (server-rendered pages retired, ADR 0021)
└── frontend/src/     ← React/Vite SPA — the only web UI
    ├── pages/        Dashboard, RunList, RunDetail, Approvals, Settings, Agents
    └── components/   Nav, PipelineStages, StatusBadge, ErrorState
```

| Sub-block | Responsibility | Key symbols |
|---|---|---|
| **`db.py`** | Backend router. Every caller imports `db` and never knows which backend is live — same config-only-swap shape as `build_llm_client`. [ADR 0007](../decisions/0007-storage-backend-router.md) | re-exports `record_run_start`, `create_approval`, `claim_next_job`, … |
| **`db_sqlite.py` / `db_postgres.py`** | Eleven tables — `runs`, `context_snapshots`, `approvals`, `jobs`, plus Phase D's identity tables (`users`, `orgs`, `org_members`, `platform_roles`, `api_tokens`, `repo_connections`) and spec 02's `org_agent_settings` ([map/04-data-contracts.md §3](../constitution/product/map/04-data-contracts.md)) — with mirrored signatures between backends. Every `runs`/`approvals`/`jobs` accessor takes `org_id` as a required positional parameter, no default (D10). Schema owned by Alembic revisions (`agent_monitoring/migrations/`, [ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)); `init_db()` upgrades to head instead of authoring DDL. | `init_db()`, `create_patch_approval()`, `resolve_approval()`, `get_stats()`, `set_org_agent_setting()` |
| **`history.py`** | Append-only JSONL audit log. A DB write failure is logged and swallowed; the JSONL write is the one that must not fail. [ADR 0009](../decisions/0009-jsonl-as-source-of-truth-audit-log.md). `record_terminal_run()` writes an already-completed run (both JSONL events + one SQLite row) for runs reported after the fact over `POST /api/runs` — phase-b/13. | `AgentHistoryEngine`, `record_terminal_run()` |
| **`instrumentation.py`** | The thin wrapper `cmd_review`/`cmd_impact` call to record a run. Recording starts only once real execution begins — dry-runs and early no-ops are deliberately not runs. | run start/complete, snapshot persist |
| **`telemetry.py`** | Two independent, env-gated pieces wired into `create_app()`: real request telemetry to Application Insights via `azure-monitor-opentelemetry` when `APPLICATIONINSIGHTS_CONNECTION_STRING` is set ([ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md)) — plus the INFO lines of the model client and job worker (the `llm_call` lines) only ([ADR 0260](../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md) §7), and a redacted request-header logger when `AGENT_MONITORING_DEBUG_CAPTURE` is set — a temporary live-repro aid, default off. Both no-ops otherwise. | `configure_azure_monitor()`, `configure_debug_capture()` |
| **`auth.py`** | The single auth boundary (phase-b/12 / [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)). OIDC issuer/client id/secret and a ≥32-byte session-signing secret are **unconditionally required** — the app refuses to boot without them rather than serving unauthenticated; there is no `local` / no-login mode. `load_auth_config()` is resolved once per process. Session JWT (PyJWT) and bearer-PAT hashing live here; `authlib`'s OIDC client itself is wired in `api.py::create_app()` since it needs the app instance. `get_identity` / `require_csrf_header` are module-level in `api.py` so the test suite can inject a synthetic `Identity` via `app.dependency_overrides` (the only non-credentialed path, and test-only). | `load_auth_config()`, `Identity`, `create_session_token()`, `generate_api_token()` |
| **`api.py`** | The dashboard's whole server: run/approval/job JSON endpoints, org/repo-connection/invite/token routes, the agent registry routes (`GET /api/agents`, `GET /api/agents/{name}`, `PATCH /api/orgs/{org_id}/agents/{name}` — [F17](../constitution/product/map/01-feature-map.md)), `/auth/login`\|`/callback`\|`/logout`, `POST /api/session/switch-org` (re-mints the session cookie for another org the caller belongs to — cookie sessions only, phase-d/04 D1/D4, [ADR 0021](../decisions/0021-retire-server-rendered-ui-spa-only.md)), the approve/reject actions that resume a paused pipeline, `POST /api/runs` (bearer PAT — ingests a completed native-skill run's record; `initiated_by`/`tenant_id`/`deployment_model` stamped server-side, phase-b/13 / [ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)), and `derive_pipeline_stages()` which reconstructs per-agent status from a stored `ContextBus`. Every `/api/*` route resolves its org from `get_identity()` — a cookie or bearer PAT, never a client-supplied `tenant_id`/`org_id` parameter; `GET /` redirects to `/app`, the only web UI (the Jinja2 server-rendered pages are retired). State-changing routes require a matching CSRF token when the caller authenticated via cookie. `api_create_job` also rejects a job whose action names an agent disabled for the caller's org (403, before a job row exists). The org-configuration mutation routes (invites, rename, repo-connection CRUD/onboard/reindex, member-role change) additionally require the caller to be an `admin` of the org — `_require_org_admin()`, phase-b/10 unit S1; reads and approval resolve/reject stay member-open. `GET /api/me` and the `switch-org` response (`_me_payload()`) expose the caller's `role` in the current org plus a `role` on each `orgs[]` entry, so the SPA can hide controls a non-admin cannot use (task 03). `GET /api/approvals?assigned_to=me` filters the inbox to the caller's own dossier-gate assignments (`approvals.assigned_to`, revision `0015`, phase-b/14 unit S2). | `create_app()`, `approve_approval()`, `reject_approval()`, `_approve_patch_approval()`, `derive_pipeline_stages()`, `_require_org_membership()`, `_require_org_admin()`, `_agent_card()` |
| **`frontend/src/`** | Six pages today (Settings and Agents added in Phase D). Screen-by-screen spec and the per-persona gaps: [../product/dashboard-spec.md](../archive/product/dashboard-spec.md) (superseded by [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) — still the most detailed screen inventory, must not be followed literally). | `Dashboard`, `RunList`, `RunDetail`, `Approvals`, `Settings`, `Agents`, `PipelineStages` |

**Approving is not a passive record.** `POST /api/approvals/{id}/approve` on a
`code_correction_patch` item *resumes execution* — it calls `apply_and_propose_patch()` inside the
request handler, which is exactly why `RepoLock` exists. The approval store is a control plane, not
a log. State machine and field-level detail: [../product/approval-model.md](../product/approval-model.md).

---

## Level 3 — the six built agents

One page per agent, describing what it actually does today rather than its long-term spec.

| Agent | Level 3 page | Long-term spec |
|---|---|---|
| Product Understanding | [blocks/product-understanding.md](blocks/product-understanding.md) | [vision](../vision/components/product-understanding-agent.md) |
| Change Impact Analysis | [blocks/change-impact-analysis.md](blocks/change-impact-analysis.md) | [vision](../vision/components/change-impact-analysis-agent.md) |
| Incident Learning | [blocks/incident-learning.md](blocks/incident-learning.md) | [vision](../vision/components/incident-learning-agent.md) |
| Code Correction | [blocks/code-correction.md](blocks/code-correction.md) | [vision](../vision/components/code-correction-agent.md) |
| Feature Planning | [blocks/feature-planning.md](blocks/feature-planning.md) | [vision](../vision/components/feature-planning-agent.md) |
| Feature Build | [blocks/feature-build.md](blocks/feature-build.md) | [vision](../vision/components/feature-build-agent.md) |

## Future-scope catalog

Agents not part of this architecture today but specified for the long-term vision (PR Review,
Backend/Frontend Architecture, Database, Infrastructure, DevOps, and the full Monitoring/Human
Platform specs) live in [../vision/components/](../vision/components/README.md). This system is
designed to grow into that catalog, not be replaced by it — new agents plug into the same
`ContextBus` / `LLMClient` / approval-store seams described above.
