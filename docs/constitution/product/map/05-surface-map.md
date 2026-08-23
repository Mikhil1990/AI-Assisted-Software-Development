# Surface Map — everything public

The outside edges: CLI, HTTP, skills, config, env. Each row names the internal function it
reaches, so a surface question never needs a grep.

---

## 1. CLI — `agent-cli` (`agent_core/cli.py`, entry point in `pyproject.toml`)

| Subcommand | Handler | LLM? | Writes | Used by |
|---|---|---|---|---|
| `review` | `cmd_review` | ✅ | report file | offline PR review |
| `deploy` | `cmd_deploy` → `DeploymentAgent` → `scripts/bootstrap_repo.py` | ⚠️ yes, but **outside the seam** (see §7) | target repo: `codebase-map.json`, `constitution/product/product-rules.md` | F7 onboarding |
| `impact` | `cmd_impact` | ✅ | report file, `runs` + JSONL | CI, skill `change-impact`/`incident-learning` |
| `correct` | `cmd_correct` | ✅ | branch/PR or `approvals` row | skill `code-correction` |
| `plan` | `cmd_plan` | ✅ | spec plan + task file | skill `feature-planning` |
| `build` | `cmd_build` | ✅ | branch/PR | skill `feature-build` |
| **`context`** | `cmd_context` | ❌ | JSON to `--output` | **skills `change-impact`, `code-correction`** |
| **`plan-context`** | `cmd_plan_context` | ❌ | JSON | **skills `feature-planning`, `feature-build`** |
| **`apply-patch`** | `cmd_apply_patch` | ❌ | branch + test run | **skills `code-correction`, `feature-build`** |
| `sync-docs` | `cmd_sync_docs` | ❌ | local markdown from Confluence/Notion | F13 |
| `index-docs` | `cmd_index_docs` | ❌ | `.agent-docs-bridge.db` | F12, Stop hook |
| `eval` | `cmd_eval` | ✅ | eval output | F15 |
| `enqueue` | `cmd_enqueue` | ❌ | `jobs` row | F10 |
| `jobs {list,show,pause,resume,cancel}` | `cmd_jobs` | ❌ | `jobs` row | F10 |
| `worker` | `cmd_worker` | ❌ | runs jobs as subprocesses | F10 |
| `serve` | `cmd_serve` | ❌ | starts uvicorn | F8/F9 dashboard |

The three **bold** commands are the plugin's deterministic contract: **no LLM, no network** ever
([../guardrails.md](../guardrails.md) A9). Adding a subcommand = `cmd_*` + `add_parser` + `set_defaults(func=…)`, and it is ask-first (K3).

Common flags on the diff-taking commands: `--repo-path`, `--local`, `--base`, `--head`, `--pr`,
`--output`, `--dry-run`; plus `--detection-mode` (impact) and `--require-patch-approval` (correct).

---

## 2. HTTP — `agent_monitoring/api.py`

### JSON API

| Method + path | Calls | Notes |
|---|---|---|
| `GET /api/runs` | `db.list_runs(tenant_id, status, limit, offset)` | filters + paging |
| `GET /api/runs/{run_id}` | `db.get_run` | 404 if missing |
| `GET /api/runs/{run_id}/context` | `db.get_run` + `db.get_context_snapshot` | returns a whole serialized `ContextBus` + `_stages` |
| `GET /api/stats` | `db.get_stats` | dashboard tiles |
| `POST /api/jobs` | `db.create_job` → `db.get_job` | enqueue |
| `GET /api/jobs` | `db.list_jobs(status, tenant_id)` | |
| `GET /api/jobs/{job_id}` | `db.get_job` | |
| `POST /api/jobs/{job_id}/pause\|resume` | `db.pause_job` / `db.resume_job` | queued jobs only |
| `POST /api/jobs/{job_id}/cancel` | `db.cancel_job` | terminates a running job by pid |
| `GET /api/approvals` | `db.list_approvals(status)` | inbox |
| `POST /api/approvals/{id}/approve` | `approve_approval` | patch type → apply+test+PR; PR type → `gh pr merge` |
| `POST /api/approvals/{id}/reject` | `reject_approval` | `reason` form field **required** |

**Error mapping (consistent across both approval routes):** `LookupError` → 404 · `ValueError` →
409 on approve / 400 on reject · `RuntimeError` (a `gh` failure) → 502.

### Web UI — SPA only (server-rendered pages retired)

| Path | Purpose |
|---|---|
| `GET /` | redirects to `/app` |
| `POST /api/session/switch-org` | re-mints the session cookie for a different org the caller is a member of (cookie sessions only) |
| `GET /app`, `/app/{full_path}` | React/Vite SPA from `agent_monitoring/frontend/dist` — the only web UI |

The Jinja2 server-rendered pages (`GET /`, `GET /runs/{run_id}`, `GET /approvals`,
`POST /ui/approvals/{id}/approve\|reject`, `agent_monitoring/templates/`) are **retired**
([ADR 0021](../../../decisions/0021-retire-server-rendered-ui-spa-only.md), phase-d/04 D1) — carrying
both UIs through the four-location shell and every screen queued behind it would have doubled the
cost of each one. This narrows, but does not supersede, [ADR 0008](../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)'s
local-first guarantee, which is about the agent platform (plugin/`agent-cli`), not this fallback UI.

**SPA client-side routing (phase-d/04 spec 04 task 02):** every entity route is org-scoped —
`/app/orgs/:orgId/{runs, runs/:runId, approvals, agents, agents/:name, settings,
sessions/:sessionId}`, plus the index (`/app/orgs/:orgId/`) for Activity/Dashboard. `:orgId` is a
display/deep-link concern only, never an authorization boundary — `App.tsx`'s `OrgShell` compares
it to `identity.org_id` on mount and calls `POST /api/session/switch-org` to resync (or renders
`ErrorState`'s 403 view if the caller isn't a member). Four top-level nav locations (`Nav.tsx`):
Inbox (`/approvals`, badged with `stats.pending_approvals`), Activity (index + `/runs`), Agents,
Settings. `session` is a reserved entity (D3) — its route exists and renders a placeholder; no
backing API route until [spec 09](../../specs/phase-d/09-session-and-org-context-memory/spec-plan.md).

---

## 3. Plugin skills → CLI helpers

`claude_plugin/skills/<name>/SKILL.md`; the frontmatter `description` **is** the auto-trigger.

| Skill | Deterministic helper it calls | Reasoning done by | Extra scripts |
|---|---|---|---|
| `product-understanding` | `agent-cli deploy`, `sync-docs` | the session | `scripts/run_pu.py` |
| `incident-learning` | `agent-cli impact` | the session | `scripts/run_incident_learning.py` |
| `change-impact` | **`agent-cli context`** | the session | — |
| `code-correction` | **`agent-cli context`**, **`apply-patch`** | the session | — |
| `feature-planning` | **`agent-cli plan-context`** | the session | — |
| `feature-build` | **`agent-cli plan-context`**, **`apply-patch`** | the session | — |

Prerequisites every skill states: the target repo is onboarded (`codebase-map.json` +
`constitution/product/product-rules.md`) and `agent-cli` is installed (`uv pip install -e .`).

---

## 4. Config file — `config/config.example.json` → `config/local.json`

| Key | Consumer |
|---|---|
| `llm.{provider,api_url,api_key,model,max_tokens,temperature,top_p,top_k}` | `cli_config.load_config` → `LLMConfig` |
| `llm.agents.<agent_name>.*` | per-agent override; unset fields fall back to `llm.*` |
| `guinea_pig.{repo,scan_root}` | F7 onboarding |
| `sandbox.{docker_image,timeout_seconds,memory,cpus,network}` | `cli_config.resolve_sandbox_config` → `sandbox.py` |
| `codebase_graph.{generator,binary,map_path,index_mode}` | map generation |

Agent-override keys: `product_understanding`, `change_impact`, `incident_learning`,
`code_correction`, `feature_planning`, `feature_build`, `pr_review`.

---

## 5. Environment variables (complete, grouped)

| Group | Variables | Effect |
|---|---|---|
| **Engine** | `AGENT_LLM_PROVIDER`, `AGENT_LLM_PROVIDER_<AGENT>`, `AGENT_LLM_MODEL_<AGENT>` | provider/model, globally or per agent (agent name upper-cased) |
| **Fireworks** | `FIREWORKS_API_KEY`, `FIREWORKS_API_URL`, `FIREWORKS_MODEL`, `FIREWORKS_PROVIDER` | legacy HTTP client |
| **Anthropic / SDK** | `ANTHROPIC_API_KEY`, `CLAUDE_AGENT_SDK_MODEL` | `ClaudeAgentSDKClient` |
| **Storage** | `AGENT_MONITORING_DB_BACKEND` (`sqlite`\|`postgres`), `AGENT_MONITORING_DB_PATH`, `SUPABASE_DB_URL`, `DATABASE_URL` | which store, and where |
| **Audit** | `AGENT_HISTORY_PATH` | JSONL location |
| **Sandbox** | `AGENT_SANDBOX_DOCKER_IMAGE`, `_TIMEOUT_SECONDS`, `_MEMORY`, `_CPUS`, `_NETWORK` | test-run limits; loosening is ask-first (K10) |
| **Orchestrator** | `AGENT_ORCHESTRATOR_CLI_COMMAND`, `_MAX_WORKERS`, `_MAX_PER_TENANT` | how jobs are shelled and throttled |
| **Secrets** | `AGENT_SECRETS_VAULT_PATH`, `VAULT_ADDR`, `VAULT_TOKEN` | `secrets.SecretResolver` |
| **GitHub** | `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_WEBHOOK_SECRET` | App auth + webhook signature |
| **Connectors** | `CONFLUENCE_BASE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN`, `NOTION_API_KEY`, `SLACK_WEBHOOK_URL` | F13 |
| **Tenancy** | `TENANT_REGISTRY_PATH` | `tenant_registry.TenantRegistry` |
| **Graph / hooks** | `CODEBASE_MEMORY_MCP_BIN`, `CLAUDE_PROJECT_DIR` | map generation, hook scripts |

Precedence in `load_config`: per-agent env → per-agent config → global env → global config →
built-in default. **Every value is resolvable without editing code** — that is the config-only-swap
property the seams exist to protect.

---

## 6. Other surfaces

| Surface | Entry file | Talks to the platform via |
|---|---|---|
| VS Code extension | `vscode_extension/src/extension.ts` | shells `agent-cli` |
| GitHub Action | `github_action/action.yml`, `docker/entrypoint.sh` | runs `agent-cli impact` in a container |
| Cloud webhooks | `cloud_deployment/agent_serverless/adapters/*.py` | `GitHubWebhookHandler` → `pipeline.py` |
| Local cloud emulation | `{azure,gcp,aws}_local_runner.py` | same handler, local HTTP |
| Slack | `agent_monitoring/notifications.py` | outbound webhook only |

---

## 7. Known deviations from the constitution (verified 2026-08-22)

Recorded here rather than silently tolerated. Neither is fixed — both are findings.

**D1 — `scripts/bootstrap_repo.py` bypasses the `LLMClient` seam.** It defines its own
`load_llm_config()` (Fireworks-only, reading `config/local.json` / env directly) and calls
`requests.post(config["api_url"], …)` inline, instead of going through
`cli_config.load_config` → `build_llm_client` → `LLMClient`. Consequence: `agent-cli deploy` does
**not** honor `AGENT_LLM_PROVIDER`, per-agent overrides, or the Claude Agent SDK client — the
config-only-swap property ([ADR 0005](../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) does not hold on the onboarding path. Every other LLM
call in the repo does respect it.

**D2 — a stale path in `bootstrap_repo.py::…_product_rules`.** The eShop shortcut looks for
`META_REPO_ROOT / "specs" / "phase-0" / "03-product-constitution" / "templates" /
"eshop-product-rules.md"`, but `specs/` moved under `docs/constitution/specs/`. The file now lives
at `docs/constitution/specs/phase-0/03-product-constitution/templates/eshop-product-rules.md`, so
the `is_file()` check fails and onboarding a repo named "eshop" silently falls through to LLM
generation instead of copying the reviewed template.
