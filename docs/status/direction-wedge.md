> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Direction: Claude Code ecosystem wedge (current priority)

Distribution is changing from "GitHub Action / Azure Functions SaaS" (Model A/B below) to a **Claude Code skill/plugin ecosystem**: agents run on the Claude Agent SDK, ship as installable Claude Code skills, and reach developers where they already work — no dashboard, multi-tenant billing, or hosted orchestration required to prove the concept. The dashboard/orchestration/governance platform (`agent_monitoring/`, `agent_human/`) remains the longer-term direction once this wedge has real users, not a prerequisite for it.

**Why this wedge, not the broader platform first:** the ~20-agent platform vision (`docs/vision/objective.md`) competes head-on with well-funded incumbents (Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground. The differentiated, less-crowded angle is the governance/audit/learning loop — an agent set that connects past incidents to future changes — which none of those tools do. That loop is also the cheapest to prove: it needs no autonomous multi-step code generation, no hosted multi-tenant infra, and reuses code that already exists in this repo.

**2026-08-16 — scope expanded to a six-agent closed loop, decided with the first external tester lined up.** A friend who deploys on Google Cloud + Supabase is going to use the wedge and feed back real feature requests — the first user beyond the solo operator. Two changes follow from that:

1. **Feature Planning + Feature Build are pulled forward into the wedge**, no longer deferred to Phase 2. Analysis-only (PU → CIA/Incident Learning → Code Correction) stops short of a full cycle — a real external tester needs to go from "understand the repo" to "a working change actually gets built," not just a narrow safeguard patch on a diff someone else already wrote. Code Correction remains the narrow, incident-triggered fixer; Feature Build is the general "turn an approved plan into code" agent — different trigger, different scope, both needed to close the loop.
2. **GCP + Supabase move from long-term to a near-term supported target** (see "Deployment target: GCP + Supabase" below) — not because the platform is going multi-cloud generally, but because the first real external tester runs there, and forcing her onto Azure/SQLite-only would mean testing an environment nobody actually uses.

**The six-agent closed loop** (supersedes the Phase 1 → Phase 3 ordering in [roadmap/implementation-plan.md](../roadmap/implementation-plan.md) for near-term work):

1. **Product Understanding** — repo knowledge substrate. Already has code (`agent_core/agents/product_understanding.py`) and a graph engine to build on (`tools/graphify/`, `scripts/graphify_to_codebase_map.py`).
2. **Change Impact Analysis** — blast-radius prediction on a PR diff. Already has code (`agent_core/agents/change_impact.py`).
3. **Incident Learning** — postmortem ingestion, correlates root cause back to the responsible commit/PR via git history, and feeds Change Impact Analysis so it can cite past incidents on future PRs that touch the same code.
4. **Code Correction** — when Change Impact Analysis flags a risky change against a past incident, proposes the safeguard/fix as a PR rather than only warning.
5. **Feature Planning** — new, pulled forward from Phase 2. Takes a feature request (from the external tester, a PBI, a ticket) and, using Product Understanding's repo context, produces a spec + task breakdown before any code is written. Progressive clarification, not a big upfront questionnaire (see `docs/roadmap/implementation-plan.md` Case 4).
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
- **Not in scope yet:** multi-tenant RBAC, Supabase Auth integration, or treating GCP as the *primary* target over local-first — this is "make the existing single-tenant wedge reachable by one real external user on her own infra," not a general multi-cloud rollout. That stays Phase 1 Spec 09 / Phase B v2+ territory (see [roadmap/implementation-plan.md](../roadmap/implementation-plan.md)).

### 2026-08-10 gap review: open-source agent studio landscape

Benchmarked the wedge against open-source agent **studios/frameworks** (LangGraph, CrewAI, AutoGen/AG2, Dify, Flowise) rather than the observability stacks already covered in [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)'s gap review. Three decisions:

1. **Agent core stays model-agnostic; Claude Code remains the distribution channel, not an architectural dependency.** The connectors table below already lets every agent swap `ClaudeAgentSDKClient` for the legacy `UnifiedLLMClient` (Fireworks/OpenAI/Anthropic direct HTTP) via config alone — this decision confirms that stays true going forward: no agent logic may assume the `claude` CLI subprocess is present. This also re-aligns the wedge with `docs/vision/objective.md`'s original SDK-core framing (`agent-platform` as a standalone core, cloud/provider adapters as thin wrappers), which the wedge had implicitly narrowed by defaulting to the Claude Agent SDK. Claude Code plugin packaging is still the near-term distribution choice — cheapest install path, no hosted infra needed — that reasoning is unchanged.
2. **Visual builder/canvas pulled into Phase B v1.** Every open-source agent studio (Dify, AutoGen Studio, Flowise, CrewAI Studio) centers on a canvas for composing/inspecting an agent pipeline; Phase B's current v1 scope (run history + approval inbox) has no equivalent. Added as a v1 item — see [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui).
3. **Not open source yet.** No license or public-repo decision now — consistent with "not a prerequisite for the wedge" above. Revisit once the wedge has real users, same gate as the rest of the platform delivery layer.

### Codebase graph: codebase-memory-mcp replaces graphify (2026-08-22)

Two graph engines were indexing the same tree. `tools/graphify/` (vendored, 379 MB, its own git
repo, needed a `~/.graphify/providers.json` with a Fireworks key) produced `codebase-map.json`
via `scripts/graphify_to_codebase_map.py`; `codebase-memory-mcp` was already indexing the repo
for day-to-day code discovery. Graphify is removed and the map is now generated from the
codebase-memory graph — decision and mapping table in
[ADR 0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md).

- **New generator — ✅ built.** `scripts/codebase_memory_to_codebase_map.py` shells out to
  `codebase-memory-mcp cli` (the MCP tools are unreachable from Python at runtime) and emits the
  unchanged map schema: `File` nodes → `files`, `CALLS`/`IMPORTS`/`USAGE` projected onto file
  pairs → `edges`, `Route` → `endpoints`, `Class` → `entities`. Pseudo-paths
  (`<python-builtins>`), dot-dirs, and vendored trees are filtered out. It refuses to index while
  a Claude Code session holds the graph DB open — two writers corrupt it.
- **`scripts/bootstrap_repo.py` switched to it.** `run_graphify_extraction()` and the old
  adapter call are gone, replaced by one `generate_codebase_map(clone_dir, scan_root)`. Repo
  onboarding no longer makes an LLM call to build the map, which is better alignment with
  ADR 0006 than the path it replaces.
- **The old map was silently broken.** The committed root `codebase-map.json` was generated
  2026-06-27 with paths rooted at `agent_core/` — 37 files, **zero** overlap with the repo's 72
  tracked `.py` files, so every consumer filtering through it was working on nothing. Regenerated:
  291 files, 513 edges, 31 endpoints, 90 entities, verified through
  `CodebaseMap.trace_dependencies()` (83-file blast radius for `code_correction.py`).
- **Phase C's docs↔code bridge went from crippled to working** as a direct result: file mentions
  108 → 519, because `docs_bridge.py` filters mentions through the map's file universe.
- **Removed:** `tools/graphify/`, `scripts/graphify_to_codebase_map.py`, six stray
  `graphify-out/` cache dirs, `.cursor/rules/graphify.mdc`, and the dead `graphify` block in
  `config/config.example.json` (no code ever read it). `docs/vision/` keeps its graphify
  sections as history; `specs/phase-0/02-codebase-graph/spec-plan.md` carries a superseded
  banner with the new generator behaviour documented in place.
- **New prerequisite:** the `codebase-memory-mcp` binary must be installed to onboard a repo.

