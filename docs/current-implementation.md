# Current Implementation — Phase 0

Maps [specs/phase-0/](../specs/phase-0/) to what is built today. Diagram scope follows [flow-charts.md](flow-charts.md) (Tier A + B + C items for Phase 0–1). Detailed runnability: [specs/phase-0/implementation-status.md](../specs/phase-0/implementation-status.md).

**Mermaid sources:** [docs/diagrams/](diagrams/README.md) — start with [**00-implemented-execution-detailed.mmd**](diagrams/00-implemented-execution-detailed.mmd) for the full executed flow

**Legend:** ✅ implemented & runnable locally · ⚠️ code-complete, needs live env · ⬜ not started

---

## Direction: Claude Code ecosystem wedge (current priority)

Distribution is changing from "GitHub Action / Azure Functions SaaS" (Model A/B below) to a **Claude Code skill/plugin ecosystem**: agents run on the Claude Agent SDK, ship as installable Claude Code skills, and reach developers where they already work — no dashboard, multi-tenant billing, or hosted orchestration required to prove the concept. The dashboard/orchestration/governance platform (`agent_monitoring/`, `agent_human/`) remains the longer-term direction once this wedge has real users, not a prerequisite for it.

**Why this wedge, not the broader platform first:** the ~20-agent platform vision (`objective.md`) competes head-on with well-funded incumbents (Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground. The differentiated, less-crowded angle is the governance/audit/learning loop — an agent set that connects past incidents to future changes — which none of those tools do. That loop is also the cheapest to prove: it needs no autonomous multi-step code generation, no hosted multi-tenant infra, and reuses code that already exists in this repo.

**2026-08-16 — scope expanded to a six-agent closed loop, decided with the first external tester lined up.** A friend who deploys on Google Cloud + Supabase is going to use the wedge and feed back real feature requests — the first user beyond the solo operator. Two changes follow from that:

1. **Feature Planning + Feature Build are pulled forward into the wedge**, no longer deferred to Phase 2. Analysis-only (PU → CIA/Incident Learning → Code Correction) stops short of a full cycle — a real external tester needs to go from "understand the repo" to "a working change actually gets built," not just a narrow safeguard patch on a diff someone else already wrote. Code Correction remains the narrow, incident-triggered fixer; Feature Build is the general "turn an approved plan into code" agent — different trigger, different scope, both needed to close the loop.
2. **GCP + Supabase move from long-term to a near-term supported target** (see "Deployment target: GCP + Supabase" below) — not because the platform is going multi-cloud generally, but because the first real external tester runs there, and forcing her onto Azure/SQLite-only would mean testing an environment nobody actually uses.

**The six-agent closed loop** (supersedes the Phase 1 → Phase 3 ordering in [implementation-plan.md](implementation-plan.md) for near-term work):

1. **Product Understanding** — repo knowledge substrate. Already has code (`agent_core/agents/product_understanding.py`) and a graph engine to build on (`tools/graphify/`, `scripts/graphify_to_codebase_map.py`).
2. **Change Impact Analysis** — blast-radius prediction on a PR diff. Already has code (`agent_core/agents/change_impact.py`).
3. **Incident Learning** — postmortem ingestion, correlates root cause back to the responsible commit/PR via git history, and feeds Change Impact Analysis so it can cite past incidents on future PRs that touch the same code.
4. **Code Correction** — when Change Impact Analysis flags a risky change against a past incident, proposes the safeguard/fix as a PR rather than only warning.
5. **Feature Planning** — new, pulled forward from Phase 2. Takes a feature request (from the external tester, a PBI, a ticket) and, using Product Understanding's repo context, produces a spec + task breakdown before any code is written. Progressive clarification, not a big upfront questionnaire (see `docs/implementation-plan.md` Case 4).
6. **Feature Build** — new, pulled forward from Phase 2. Takes an approved Feature Planning task file and writes the code + tests, running Change Impact Analysis against its own diff before opening a draft PR — the loop closes on itself rather than ending at "here's a report."

**Demo hook (four-agent, still valid):** *"This touches the payment retry logic. Last time this changed, it caused a 3-hour outage (Nov 2024, [postmortem link]). Recommended: add an idempotency test before merge."* — followed by Code Correction opening a PR with that test.

**New demo hook (six-agent, full cycle):** external tester describes a feature in plain language → Feature Planning asks 2–3 clarifying questions using Product Understanding's context → produces a task file → Feature Build implements it, self-checks the diff through Change Impact Analysis, and opens a draft PR — Incident Learning and Code Correction still guard the same PR if it touches previously-incident-flagged code.

Deferred out of this wedge deliberately: PR Review Agent (redundant with Change Impact's own PR comments for now), and all architecture/quality agents (Backend/Frontend/DB/DevOps/Infra — commoditized, linter-adjacent). Feature Planning/Build's original Phase 2 risk framing ("most crowded ground, highest reliability risk for a solo build") still applies and is the reason to keep these two agents scoped narrow (single-repo, no ticketing webhook, draft PR only, human approves before merge) rather than building out the full Case 4/5 SaaS workflow now.

### Model provider: Fireworks as a first-class option (2026-08-16)

**What already existed:** `agent_core/models/providers.py::get_fireworks_default_config` and the legacy `UnifiedLLMClient` direct-HTTP path already support Fireworks — `AGENT_LLM_PROVIDER=fireworks` (or `llm.provider` in `config/local.json`) has worked as an opt-out of the Claude Agent SDK engine since the SDK-default switch. This was an escape hatch, not a documented feature.

**What changes now:** Fireworks becomes a formally supported, first-class model choice for the wedge's agents — not just a fallback for when the Claude Agent SDK is unavailable. Two things to keep straight:

- **`ClaudeAgentSDKClient` itself stays Anthropic-only.** It works by spawning the `claude` CLI subprocess (`agent_core/models/agent_sdk_client.py`), and that subprocess authenticates against Anthropic (or Bedrock/Vertex, if the CLI is configured for those) — there is no supported way to point the `claude` CLI's own model calls at Fireworks. "Fireworks inside the Claude Agent SDK" therefore means *at the `LLMClient` protocol layer that sits alongside the SDK*, not inside the SDK's own subprocess.
- **The swap point is `agent_core/models/client.py`'s `LLMClient` protocol**, which every `BaseAgent` subclass already depends on rather than a concrete class (`agent_core/cli_config.py::build_llm_client` picks the concrete implementation from config). `ClaudeAgentSDKClient` and `UnifiedLLMClient` (Fireworks/OpenAI/Anthropic-direct) both implement it today. This is the extension point: per-agent, per-run model choice, config-only, no agent code change — already true, now made explicit as a supported feature rather than incidental architecture.

**Still to build:** per-agent config (today `AGENT_LLM_PROVIDER` is one process-wide setting, not e.g. "Feature Build uses Fireworks's cheaper model, Code Correction stays on Claude"); a documented model-selection guide (which Fireworks model for which agent, cost/quality tradeoffs); and eval-harness coverage comparing Fireworks vs. Claude Agent SDK output on the same fixture diffs (`agent_core/eval_harness.py` currently only exercises whatever `AGENT_LLM_PROVIDER` is set to, not both side-by-side).

### Deployment target: GCP + Supabase (2026-08-16)

The wedge is local-first CLI + Claude Code plugin today — no cloud deployment is required to use it. This section tracks what "run it where the first external tester actually lives" needs, now that there is one.

- **GCP Cloud Functions adapter — ✅ built 2026-08-16.** `cloud_deployment/agent_serverless/adapters/gcp_functions.py::main()` is a thin GCP Cloud Functions Gen2 HTTP entry point (Functions Framework signature) that extracts the raw body + `X-Hub-Signature-256` header from the Flask `Request` and delegates to the same cloud-agnostic `GitHubWebhookHandler.handle_request()` the Azure adapter uses (`adapters/azure_functions.py` — despite the filename, that handler takes only raw bytes + a signature string, no Azure-specific types, so no agent logic was forked per cloud). Maps the handler's result to an HTTP status (200 success/ignored, 401 bad signature, 404 tenant not found, 400 other errors, 500 misconfigured). `cloud_deployment/agent_serverless/gcp_local_runner.py` simulates a GCP invocation locally with a duck-typed fake `Request` (no `functions-framework` dependency needed to test locally) — verified against both a valid and an invalid signature. **Known gap:** GCP Cloud Functions resolves dependencies from a `requirements.txt` against PyPI, with no equivalent of `uv pip install -e ..` for an unpublished local package — actually deploying this function needs a manual packaging step (wheel or vendoring) not yet automated; see `cloud_deployment/README.md`. Code and local simulator are complete and tested; the "make it installable on GCP's build system" step is the remaining gap.
- **Supabase (Postgres) as a storage backend option — ✅ built 2026-08-16.** `agent_monitoring/db.py` is now a backend router: `AGENT_MONITORING_DB_BACKEND=postgres` (plus `SUPABASE_DB_URL`/`DATABASE_URL`) switches every caller (`agent_monitoring/history.py`, `instrumentation.py`, `api.py`, `agent_core/cli.py`) to `agent_monitoring/db_postgres.py` instead of the default `db_sqlite.py` (the original `db.py` content, renamed) — same config-only-swap pattern as `LLMClient`. Schema (`runs`/`context_snapshots`/`approvals`) and every function signature mirror the SQLite backend exactly; SQLite's `INSERT OR REPLACE` upserts become Postgres `ON CONFLICT ... DO UPDATE`. New `supabase` extra (`uv sync --extra supabase`, installs `psycopg[binary]`) — importing `db_postgres` without it raises a clear "run uv sync --extra supabase" error rather than an ImportError. Verified against a real throwaway Postgres container: `db.py`'s full function set (run start/complete, context snapshot save/get, list/get run, approval create/resolve/list, patch approval, idempotent re-init) and `agent_monitoring/api.py::create_app()`'s FastAPI routes (`/api/runs`, `/`, `/approvals`) all pass with the Postgres backend active — not just import-checked. SQLite stays the default; no behavior change for solo/local use.
- **Not in scope yet:** multi-tenant RBAC, Supabase Auth integration, or treating GCP as the *primary* target over local-first — this is "make the existing single-tenant wedge reachable by one real external user on her own infra," not a general multi-cloud rollout. That stays Phase 1 Spec 09 / Phase B v2+ territory (see [implementation-plan.md](implementation-plan.md)).

### 2026-08-10 gap review: open-source agent studio landscape

Benchmarked the wedge against open-source agent **studios/frameworks** (LangGraph, CrewAI, AutoGen/AG2, Dify, Flowise) rather than the observability stacks already covered in [implementation-plan.md § Phase B](implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)'s gap review. Three decisions:

1. **Agent core stays model-agnostic; Claude Code remains the distribution channel, not an architectural dependency.** The connectors table below already lets every agent swap `ClaudeAgentSDKClient` for the legacy `UnifiedLLMClient` (Fireworks/OpenAI/Anthropic direct HTTP) via config alone — this decision confirms that stays true going forward: no agent logic may assume the `claude` CLI subprocess is present. This also re-aligns the wedge with `objective.md`'s original SDK-core framing (`agent-platform` as a standalone core, cloud/provider adapters as thin wrappers), which the wedge had implicitly narrowed by defaulting to the Claude Agent SDK. Claude Code plugin packaging is still the near-term distribution choice — cheapest install path, no hosted infra needed — that reasoning is unchanged.
2. **Visual builder/canvas pulled into Phase B v1.** Every open-source agent studio (Dify, AutoGen Studio, Flowise, CrewAI Studio) centers on a canvas for composing/inspecting an agent pipeline; Phase B's current v1 scope (run history + approval inbox) has no equivalent. Added as a v1 item — see [implementation-plan.md § Phase B](implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui).
3. **Not open source yet.** No license or public-repo decision now — consistent with "not a prerequisite for the wedge" above. Revisit once the wedge has real users, same gate as the rest of the platform delivery layer.

### Connectors required for the closed loop

| Connector | Used by | Status | Notes |
|-----------|---------|--------|-------|
| GitHub API — PR diff read, PR comments, status checks | Change Impact, Code Correction | ✅ have | `agent_core/integrations/github_api.py`, `github_pr.py` |
| GitHub App auth | All GitHub-facing agents | ✅ have | `agent_core/integrations/github_app.py` |
| Git log/blame/diff (local) | Product Understanding, Incident Learning | ✅ have | `agent_core/git_context.py` |
| Codebase knowledge graph | Product Understanding | ✅ have | `tools/graphify/`, `scripts/graphify_to_codebase_map.py`, `codebase-map.json` |
| Claude Agent SDK (agent runtime) | All four agents | ✅ have | `agent_core/models/agent_sdk_client.py` (`ClaudeAgentSDKClient`) implements the same `LLMClient` protocol (`agent_core/models/client.py`) as the legacy `UnifiedLLMClient`, backed by `claude_agent_sdk.query()` (spawns the `claude` CLI, single-shot/tool-free calls). `agent_core/cli_config.py::load_config` now defaults every `agent-cli` command to this engine; `AGENT_LLM_PROVIDER=fireworks/openai/anthropic` (or `llm.provider` in `config/local.json`) opts back into the legacy direct-HTTP `UnifiedLLMClient`. All four agents (`BaseAgent` subclasses) take the protocol type, so either engine is a drop-in swap via config alone — no agent code depends on a concrete client class. |
| Claude Code plugin (`.claude-plugin/plugin.json` + `skills/`) | All six agents | ⚠️ partial | `claude_plugin/` has all six skills (`product-understanding`, `change-impact`, `incident-learning`, `code-correction`, `feature-planning`, `feature-build`). **2026-08-16 — Feature Planning/Build built natively from the start:** `agent_core/agents/feature_planning.py`/`feature_build.py` plus `claude_plugin/skills/feature-planning|feature-build/SKILL.md`, following the same deterministic-context + native-reasoning split as the 2026-08-12 rewrite below. New deterministic CLI command `agent-cli plan-context` (Product Understanding scoped to any known-related files, plus the full `product-rules.md` as a fallback — no LLM call) backs `feature-planning`; `feature-build` reuses `agent-cli apply-patch`, now generalized with `--draft`/`--pr-title`/`--commit-message` flags (`apply_and_propose_patch()` in `agent_core/agents/code_correction.py` gained the same optional params, defaults preserve `code-correction`'s existing behavior) so it opens a **draft** PR instead of forking the apply/test/push/PR logic. `agent-cli plan`/`agent-cli build` (subprocess, LLM-calling) also exist for CI/headless use, mirroring `agent-cli impact`/`correct`. Plugin bumped to 0.4.0, `claude plugin validate --strict` passes. **2026-08-12 — native SDK rewrite done (change-impact/code-correction):** `change-impact`/`code-correction` no longer shell out to `agent-cli impact`/`agent-cli correct` as a subprocess (which spawned a *second* `claude` CLI process for the LLM call, with no access to the calling session's context). They now use two new deterministic (no-LLM) CLI commands — `agent-cli context` (diff + Product Understanding + Incident Learning as JSON) and `agent-cli apply-patch` (apply/test/push/PR, extracted as `apply_and_propose_patch()` in `agent_core/agents/code_correction.py`) — as thin git/filesystem helpers, while the calling Claude Code session itself writes the impact report / patch, following instructions embedded in each `SKILL.md`. `product-understanding`/`incident-learning` were already native (standalone scripts, no LLM call ever). Remaining gap: the plugin is not yet published/installed anywhere real, and native-path runs don't yet appear in the Agent Monitoring run history/approval inbox (`agent-cli impact`/`correct`, still used by CI/Model A/B, do). **Correction:** the vendored `tools/graphify/graphify/skill.md` is *not* a valid reference — it has no `plugin.json`/`.claude-plugin/`, so it isn't packaged as an installable plugin, only a loose skill file. Its `SKILL.md` frontmatter format is still a fine content reference; the packaging around it is not. |
| Postmortem ingestion (MVP: local markdown folder) | Incident Learning | ✅ have | `agent_core/agents/incident_learning.py` — reads `<repo>/incidents/*.md`, resolves files via frontmatter or `git show --name-only <commit>` |
| PagerDuty / Opsgenie / Azure Monitor API | Incident Learning | ⬜ deferred | Only needed once a customer wants live incident ingestion instead of pasted postmortems |
| Branch/PR creation + sandbox test runner | Code Correction | ✅ have | `agent_core/agents/code_correction.py` — generates a patch via LLM, applies it on a new branch, runs a caller-supplied `--test-command`, and only pushes + opens a PR (`gh pr create`) if it exits 0. Never merges. `--test-command` is required for anything past `--dry-run`. |
| Constitution store (lightweight) | Change Impact, Code Correction | ✅ have (minimal) | `constitution/` markdown files already exist; no full CMS needed for this wedge |

### Connectors not yet built (beyond the wedge's four-agent loop)

The table above covers what the current closed loop needs. These are gaps the loop
doesn't need to prove the concept, but that block it from running against a real team's
actual tools instead of a GitHub-only demo repo. Tracked here so they aren't lost, not
because they're scheduled next — see "How to apply" in the wedge memory / discuss with
the user before picking one up.

| Category | Examples | Used by (would be) | Status | Notes |
|----------|----------|---------------------|--------|-------|
| Alternate git providers | Azure DevOps, GitLab, Bitbucket | Change Impact, Code Correction | ⬜ not started | `objective.md` sketches the GitHub→ADO adapter mapping (trigger/diff-fetch/output/CI); no GitLab/Bitbucket mapping exists yet. Everything in `agent_core/integrations/` is GitHub-shaped (`gh` CLI, GitHub REST). |
| Documentation / knowledge sources | Confluence, Notion, Google Docs/Drive, SharePoint | Product Understanding, Constitution Management | ⚠️ partial — **✅ Confluence + Notion built 2026-08-12** | `agent_core/integrations/confluence.py` and `notion.py` (read-only, REST + API-token auth) plus `agent-cli sync-docs --source confluence\|notion` pull pages into local markdown under `constitution/docs/` — a one-time/on-demand sync, not a live per-run query, matching the wedge's local-first architecture. `ProductUnderstandingAgent` now lists any `constitution/docs/*.md` files (title/source/url, via a new `synced_docs` field on `ProductUnderstandingContext`) — unfiltered by relevance to the diff, since these are freeform pages, not graph-traceable code. Google Docs/Drive and SharePoint remain unbuilt; Drive has an MCP connector available but needs the user to authorize it via claude.ai connector settings first. HTML→Markdown conversion (`agent_core/integrations/html_markdown.py`) is a minimal hand-rolled converter (headings/bold/italic/code/links/flat lists) — tables and nested lists degrade to plain text, not a full-fidelity renderer. |
| Incident / observability sources | PagerDuty, Opsgenie, Azure Monitor, Sentry, Datadog | Incident Learning | ⬜ deferred | Incident Learning only reads local `incidents/*.md`; live ingestion is intentionally deferred until a customer needs it (see connectors table above). |
| Ticketing / project management | Jira, Azure DevOps Boards, Linear | Code Correction (PR↔ticket linkage), Feature Planning (now in-wedge, still no ticketing input built) | ⬜ not started | Code Correction's PRs currently have no link back to a ticket/issue; Feature Planning takes plain-language input for now, not a Jira/ADO ticket. |
| Notification / approval routing | Slack, Teams, email | Agent Human Platform (approval inbox) | ⚠️ partial — **✅ Slack built 2026-08-12** | `agent_core/integrations/slack.py` (Incoming Webhook only, no OAuth app/bot) + `agent_monitoring/notifications.py::notify_approval_created()`, wired into all three places a new approval item is created: `cmd_correct`'s `code_correction_pr` approval, the `--require-patch-approval` pre-apply gate's `code_correction_patch` approval, and the chained `code_correction_pr` approval created after a patch approval succeeds (`agent_monitoring/api.py`). Best-effort/no-op unless `SLACK_WEBHOOK_URL` is set — approvals stay pull-based either way, this only adds a push nudge. Teams/email and SLA tracking still not built. |
| Secrets management | Vault, AWS Secrets Manager, Azure Key Vault | All GitHub-App/LLM-key-holding agents | ⬜ not started | Currently env vars + `config/local.json` + a GitHub App private key on disk. Acceptable for solo-dev/wedge use, a real gap once multi-tenant. |
| Sandboxed test execution | Container/VM isolation for `--test-command` | Code Correction | ⬜ not started | `code-correction-agent.md`'s checklist calls for a "sandbox test runner"; what's implemented runs the test command directly in the live repo checkout on a branch, not in an isolated environment. Fine for a solo repo, a real risk once an LLM-authored patch's test command runs with full local privileges against untrusted diffs. |

### Backend / UI — Phase B v1 built (2026-08-10)

[implementation-plan.md § Phase B](implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui) v1
is code-complete: `agent-cli` local commands now record run history and a Code Correction
PR now lands in a real approval inbox instead of only an ordinary GitHub PR notification.
The multi-tenant/RBAC/orchestrator parts of the full specs stay deferred (Phase B v2+).

- `agent_monitoring/db.py` — SQLite store (`runs`, `context_snapshots`, `approvals` tables,
  no migration framework — additive `CREATE TABLE IF NOT EXISTS`). `agent_monitoring/history.py`'s
  `AgentHistoryEngine` dual-writes here alongside the existing JSONL log (a SQLite failure
  is logged and swallowed, never breaks the JSONL write).
- `agent_monitoring/instrumentation.py` — thin wrapper `cmd_review`/`cmd_impact`/`cmd_correct`
  in `agent_core/cli.py` call to start/finish a run record and persist the `ContextBus`
  snapshot. Run recording starts only after the credentials/dry-run/no-incident checks pass
  (i.e. once real agent execution begins) — dry-runs and early no-op exits are deliberately
  not recorded as runs in v1.
- `agent_monitoring/api.py` — FastAPI app (`agent-cli serve`, needs `uv sync --extra
  monitoring`), binds `127.0.0.1` only, no auth. JSON endpoints under `/api/*`
  (`/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/context`, `/api/approvals`,
  `POST /api/approvals/{id}/approve|reject`) plus server-rendered pages at `/` (run
  history), `/runs/{id}` (detail + the read-only pipeline-stage canvas), `/approvals`
  (inbox). **Refinement vs. the original plan:** approve/reject use plain HTML forms
  (`/ui/approvals/{id}/approve|reject`, full-page POST/redirect) rather than htmx —
  same "no build step, no JS framework" goal, but avoids adding htmx as an external
  asset/CDN dependency; the JSON API still exists separately under `/api/*` for
  programmatic use.
- `agent_core/eval_harness.py` — minimal eval/regression harness (`agent-cli eval`),
  replays fixture diffs (`tests/fixtures/eval_cases/<case>/`) through Product
  Understanding → Incident Learning → Change Impact Analysis and diffs the report
  against a saved-good expected file. No scoring rubric, no CI gate — drift detection only.
- `tests/` — top-level pytest suite (50 tests as of this writing) covering the SQLite
  layer, dual-write, CLI instrumentation (via a stub `LLMClient`, no real API calls),
  the FastAPI app (JSON + HTML routes), the eval harness, and the pre-apply HITL gate.
  Run with `uv sync --extra dev --extra monitoring && uv run pytest`.
- **Pre-apply HITL gate — ✅ built 2026-08-11:** `agent-cli correct --require-patch-approval`
  pauses `CodeCorrectionAgent` after patch generation, before it ever touches the repo —
  a `code_correction_patch` approval must be resolved via the API/UI before apply/test/push/PR
  runs. See [implementation-plan.md § Phase B](implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)
  for the full mechanism.

Still not built: RBAC/multi-user, notification routing (Slack/Teams/email), SLA tracking,
cost/token capture, prompt-version stamping — all tracked as Phase B v2+.

Full specs for what these would eventually become: [agent-human-platform.md](components/agent-human-platform.md), [agent-monitoring-platform.md](components/agent-monitoring-platform.md).

### Claude Code plugin structure

The wedge ships as **one plugin containing six skills** (one per agent), not six separate plugins — they share context (Product Understanding feeds the other five) and should install/version together. `feature-planning` and `feature-build` were added 2026-08-16 (see "six-agent closed loop" above) and are now built.

```
claude_plugin/                        # new top-level dir, sibling to agent_core/
├── .claude-plugin/
│   └── plugin.json                   # ONLY file in this folder — no skills/agents/hooks here
├── skills/
│   ├── product-understanding/
│   │   └── SKILL.md
│   ├── change-impact/
│   │   └── SKILL.md
│   ├── incident-learning/
│   │   └── SKILL.md
│   ├── code-correction/
│   │   └── SKILL.md
│   ├── feature-planning/             # ✅ built 2026-08-16
│   │   └── SKILL.md
│   └── feature-build/                # ✅ built 2026-08-16
│       └── SKILL.md
├── agents/                           # optional — dedicated subagents, if needed later
├── hooks/                            # optional — not needed for the wedge
├── .mcp.json                         # optional — only if agents are exposed as an MCP server; not required to start
└── README.md                         # public docs: prerequisites, commands, usage examples
```

**Rules that are easy to get wrong** (per Anthropic's plugin spec — enforce these during build, they're a common mistake):
- Only `plugin.json` goes inside `.claude-plugin/`. `skills/`, `agents/`, `hooks/` all live at the plugin root, *not* nested inside `.claude-plugin/`.
- `plugin.json` needs `name`, `version`, `description`, `author`, `repository`, `license` — this is marketplace metadata, not agent config.
- Each skill is `skills/<skill-name>/SKILL.md` with YAML frontmatter (`description`, `disable-model-invocation`) — the agent's actual prompt/instructions are the markdown body, not the frontmatter.

**Local dev/test loop:**
1. `claude --plugin-dir /path/to/claude_plugin` — fastest iteration; invoke skills as `/claude_plugin:change-impact` etc.
2. `/plugin marketplace add /path/to/claude_plugin` then `/plugin install <name>` — tests real install behavior; `/reload-plugins` after live edits.
3. `claude plugin validate /path/to/claude_plugin` — run before every publish; catches schema errors, misplaced files, missing manifest fields.

**Publish path (once the wedge works end-to-end):** push to a public GitHub repo → users install via `claude plugin add github:<user>/<repo>`, or submit to the `claude-community` marketplace (platform.claude.com/plugins/submit) for `/plugin install` discoverability. Not needed until local testing (`claude --plugin-dir`) proves the loop works — don't build for publish before that.

---

## Spec → implementation map

| Spec | What it specifies | Implementation | Status |
|------|-------------------|----------------|--------|
| 01 Guinea Pig Repo | Fork eShop, verify clone | `scripts/bootstrap_repo.py` fork step | ✅ |
| 02 Codebase Graph | `codebase-map.json` from graphify | `scripts/graphify_to_codebase_map.py`, `agent_core/context/codebase_map.py` | ✅ |
| 03 Product Constitution | `product-rules.md` in repo | `bootstrap_repo.py` + eShop template | ✅ |
| 04 Victim Branch | `test/breaking-change` demo PR | `bootstrap_repo.py` victim branch step | ✅ |
| 05 Local Script Runner | `agent-cli review`, `impact`, `deploy` | `agent_core/cli.py`, agents, `ClaudeAgentSDKClient`/`UnifiedLLMClient` (`cli_config.build_llm_client`) | ✅ |
| 06 CI Trigger | Model A (Actions) + Model B (webhook) | `github_action/`, `cloud_deployment/agent_serverless/adapters/azure_functions.py` | ⚠️ |
| — Agent History | Audit trail per run | `agent_monitoring/history.py` (JSONL) | ✅ |
| — Tenant registry | Multi-repo routing (JSON stub) | `agent_core/tenant_registry.py`, `config/tenants.example.json` | ⚠️ |
| Phase 1 (07–10) | IDE check, Lambda/GCP, multi-tenant prod | — | ⬜ |

---

## Diagrams

| # | Title | Source |
|---|-------|--------|
| **0** | **Implemented execution (detailed)** | [**diagrams/00-implemented-execution-detailed.mmd**](diagrams/00-implemented-execution-detailed.mmd) |
| 1 | Three-platform stack | [diagrams/01-three-platform-stack.mmd](diagrams/01-three-platform-stack.mmd) |
| 2 | Product Understanding hub | [diagrams/02-product-understanding-hub.mmd](diagrams/02-product-understanding-hub.mmd) |
| 4 | Pre-merge analysis | [diagrams/04-pre-merge-analysis.mmd](diagrams/04-pre-merge-analysis.mmd) |
| 5 | Repo onboarding (`deploy`) | [diagrams/05-repo-onboarding.mmd](diagrams/05-repo-onboarding.mmd) |
| 8 | Trigger & tenancy | [diagrams/08-trigger-tenancy.mmd](diagrams/08-trigger-tenancy.mmd) |
| — | Package layout | [diagrams/package-layout.mmd](diagrams/package-layout.mmd) |

### Implemented execution (detailed)

**All entry points, modules, agent internals, and outputs** mapped to actual code. Green = runnable locally; yellow = wired, needs live env.

→ [**00-implemented-execution-detailed.mmd**](diagrams/00-implemented-execution-detailed.mmd)

### Diagram 1 — Three-platform stack

**Phase:** 0 · **Cases:** 1 · Shows platform shape; Monitoring/Human are partial stubs.

→ [01-three-platform-stack.mmd](diagrams/01-three-platform-stack.mmd)

### Diagram 2 — Product Understanding hub

**Phase:** 0 · **Cases:** 1, 2 · PU feeds CIA; PR Review orchestrates both.

→ [02-product-understanding-hub.mmd](diagrams/02-product-understanding-hub.mmd)

### Diagram 4 — Pre-merge analysis

**Phase:** 0–1 · **Cases:** 1, 2 · Read-only; human merges.

→ [04-pre-merge-analysis.mmd](diagrams/04-pre-merge-analysis.mmd)

### Diagram 5 — Repo onboarding (`deploy`)

**Phase:** 0 · **Cases:** 1 (setup) · Writes artifacts once per repo.

→ [05-repo-onboarding.mmd](diagrams/05-repo-onboarding.mmd)

### Diagram 8 — Trigger & tenancy

**Phase:** 0–1 · **Cases:** 1 · Model A primary; Model B scaffold; multi-tenant prod deferred.

→ [08-trigger-tenancy.mmd](diagrams/08-trigger-tenancy.mmd)

### Package layout (implemented modules)

→ [package-layout.mmd](diagrams/package-layout.mmd)

---

## What is not built yet

| Area | Status |
|------|--------|
| **Incident Learning + Code Correction** | **✅ Done** — four-agent closed loop is code-complete; see connectors table above. |
| Claude Agent SDK integration for the loop | **✅ Done** — `agent_core`'s LLM engine defaults to the Claude Agent SDK (see connectors table above), and (2026-08-12) `change-impact`/`code-correction` skills now reason natively in the calling Claude Code session rather than via an `agent-cli` subprocess — see the plugin row above. |
| Alternate git providers, doc/knowledge sources (Confluence/Notion/etc.), ticketing, notifications, secrets management, sandboxed test execution | Not started — see "Connectors not yet built" above |
| Backend / UI v1 (run history + approval inbox, single-tenant) | **✅ Done** — [implementation-plan.md § Phase B](implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui) v1; see "Backend / UI — Phase B v1 built" above |
| VS Code extension (Case 2 IDE path) | Deferred — Phase 1 Spec 08 |
| AWS Lambda adapter | Deferred — Phase 1 Spec 09 |
| GCP Cloud Functions adapter | **✅ Done** (2026-08-16) — `cloud_deployment/agent_serverless/adapters/gcp_functions.py`; see "Deployment target: GCP + Supabase" above. Actual `gcloud functions deploy` packaging (unpublished local package on GCP's PyPI-only build) is the one remaining manual step, not the adapter code itself |
| Orchestrator + evaluation engine, RBAC/governance, escalation routing | Deferred — Phase B v2+, grows out of Phase B v1 once agents run as background/scheduled jobs, not a prerequisite for the wedge |
| Multi-tenant production registry | Deferred — Spec 10 |
| Feature Planning / Build (Cases 4–5) | **✅ Done** (2026-08-16) — `agent_core/agents/feature_planning.py`/`feature_build.py` + `claude_plugin/skills/feature-planning|feature-build/`; pulled into the wedge, no longer deferred to Phase 2 — see "six-agent closed loop" above. Scoped narrow (single-repo, draft PR only, human-approved) per the original solo-build reliability risk framing. Code-complete and the full existing pytest suite (81 tests) still passes with it in place, but it has no dedicated tests of its own yet and hasn't been run end-to-end against a real onboarded repo |
| Supabase (Postgres) storage backend for Phase B | **✅ Done** (2026-08-16) — `agent_monitoring/db_postgres.py` + `db.py`'s backend router (`AGENT_MONITORING_DB_BACKEND=postgres`); opt-in alternative to SQLite, verified against a real Postgres container; see "Deployment target: GCP + Supabase" above |
| Per-agent model provider config, Fireworks-vs-Claude eval comparison | ⬜ Not started — Fireworks itself already works via `AGENT_LLM_PROVIDER=fireworks` (process-wide), formalized as first-class 2026-08-16; see "Model provider: Fireworks" above |
| Supervision console, full multi-user approval workflow | Deferred — Phase B v2+ (Platform 3 spec), tracked in detail under "Backend / UI" above; Phase B v1 ships a single-operator approval inbox, not the full console |

See [implementation-plan.md](implementation-plan.md) for the full phase roadmap (still the longer-term SaaS reference; the wedge above reorders near-term priority within it).
