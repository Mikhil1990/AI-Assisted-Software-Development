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


### Product surfaces become their own phase (2026-08-23)

The near-term sequence changed shape. Everything above stays true — the wedge is still a Claude
Code plugin over a six-agent loop — but **the human-facing product is now specified once, as
[Phase D](../roadmap/phase-d-product-surfaces.md), and sequenced ahead of Phases 2, 3 and 4**
([ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)).

- **Why now.** Four unbuilt phases each carried a UI requirement of their own (spec approval
  screen, SRE inbox, audit digest), and no document said what "the product surface" is — so each
  would have answered it again, differently. Meanwhile the dashboard binds to `127.0.0.1` with no
  auth, so every screen those phases propose is specced for a user who cannot reach it.
- **What it is.** One platform, three surfaces: a hosted web app you sign into, a VS Code
  extension rendering the same entity model, and a notification channel an approval can be
  actioned from — over one identity, one session, one context model. Nine specs under
  [constitution/specs/phase-d/](../constitution/specs/phase-d/).
- **What it absorbs.** Dashboard authentication and `tenant_id` enforcement — the single blocker
  behind [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md),
  [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) and
  [ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)'s hosted gate.
- **What it does not change.** The plugin/CLI local path stays the shipping product
  ([ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md)); whether it
  keeps working with no login is an open decision, not an assumption.
- **Nothing is buildable yet.** Every Phase D spec stops at **Decisions Required Before
  Implementation** — 53 blocking questions, consolidated and ordered in
  [phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md). Nine of
  them are cross-cutting; answering those unlocks most of the rest.

### Phase D's nine root decisions answered (2026-08-23)

Same day, later session, with the user. All nine root decisions (R1–R9) in
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md) are resolved:

- **R1 — hosting model:** the hosted app never executes and never holds a durable clone. A
  read-only, per-run/evicted cache stands in — customer-VPC by default with our control plane
  orchestrating it, our own pods opt-in, scoped to Azure/AWS/GCP only (the same three clouds the
  Phase 1/07 webhook adapters already integrate with). [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
- **R2 — local path:** stays fully independent of the hosted account model, exactly as it ships
  today. [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
- **R3:** no roles in v1 — anyone in the org has full access.
- **R4:** generic OIDC identity provider from day one, not GitHub OAuth.
- **R5:** an org **is** the tenant_id — one identifier, not two.
- **R6:** a real migration framework (e.g. Alembic) is introduced now, in the accounts/orgs spec.
- **R7 — Platform Admin boundary:** deferred, but the schema reserves room for it so it's additive
  later, not a retrofit. [ADR 0017](../decisions/0017-platform-admin-boundary-reserved-not-built.md)
- **R8 — navigation model:** Phase D's four-location model wins. [dashboard-spec.md](../product/dashboard-spec.md)
  and [ADR 0003](../decisions/0003-persona-based-approval-routing.md)'s per-persona rendering
  consequence are superseded (ADR 0003's approval-*routing* decision itself stands).
  [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
- **R9:** Phase D wires agent runs through the existing job queue instead of running them
  synchronously, so Command Center has something to show.

**What this unblocks:** [phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
now has one open decision left (org creation model) instead of eight — it can be scheduled once
that's picked. 18 of the 53 original blocking decisions across all nine specs are now resolved
(recorded as Verified Decisions in each spec plan, or as ADRs 0015–0018); the rest are genuinely
per-spec and get answered when that spec is scheduled. Full record:
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md).

### Phase D spec 01 closed out and made buildable (2026-08-23)

A review of the Phase D tree after the roots landed found the answers had not fully propagated: four
documents and all three task files still described decisions as open, and five implementation gaps
sat between "the root is answered" and "a session can build this". Both are now closed.

**Stale text corrected** (the answers were right; these four just hadn't caught up):

- [roadmap/phase-d-product-surfaces.md](../roadmap/phase-d-product-surfaces.md) § *"Nothing here is
  buildable yet"* declared all 53 decisions open. Replaced with a per-spec buildability table. This
  is the file `CLAUDE.md` routes "roadmap for one phase" to, so a fresh session hit it first and stopped.
- [not-built.md](not-built.md)'s Phase D row said "nothing is buildable without answering them first".
- [product/dashboard-spec.md](../product/dashboard-spec.md) was a live contradiction, not just stale:
  its banner claimed phase-d/04 Decision 7 was *unanswered* and that "only this document carries" the
  per-persona view rules — while [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
  had already superseded both, and ADR 0018's own Consequences asserted the file *was* marked
  superseded. It now carries a SUPERSEDED banner, and design principle 2 ("a Business Stakeholder and
  a Developer must not see the same page") is explicitly called out as superseded with it.
- The three [tasks/](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/) files
  presented resolved decisions as forks — task 01 offered *"either introduce the migration tool that
  was chosen, or add the backfill as a one-off script"*, which hands a coding model the cheap branch
  of a decision already made. Task dependency headers also listed answered decisions as blockers, and
  task 01 claimed a dependency on D3 that none of its steps used while task 03, which does need it,
  didn't list it. All three rewritten.

**Gaps closed** — these were not stale text, they were things no document said:

- **Alembic was chosen but never designed.** Nothing said where migrations live, whether existing
  tables get baselined, what happens to `init_db`, or how one history serves two backends.
  [ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md): one
  revision history, `0001_baseline` reflects today's schema, existing databases are *stamped*,
  `init_db` stops authoring DDL and every `CREATE TABLE IF NOT EXISTS` leaves both backend modules.
  Keeping `IF NOT EXISTS` alongside Alembic was the real wrong answer available — it drifts SQLite
  from Postgres silently.
- **"Generic OIDC" is a provider choice, not a session contract**, and specs 01 and 07 were each
  deferring the token's form to the other.
  [ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md): auth code + PKCE
  via `authlib`; HttpOnly cookie for the browser; a revocable bearer PAT (minted in Settings, stored
  hashed, in `SecretStorage` on the IDE side) for non-browser clients. Closes [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)
  D1 and gives [08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) D3 its precondition.
- **`platform_role` was mandated by [ADR 0017](../decisions/0017-platform-admin-boundary-reserved-not-built.md)
  and appeared in no spec.** It is now a required `platform_roles` table in 01's Data Changes, shipped
  unread with an ADR-referencing comment, and "omitted as unused" is listed as a review rejection.
- **`repo_connections` was one line of hand-wave** and its Risks bullet predated ADR 0015. Now columned
  out with a `cache_mode` of `customer_vpc` | `our_pods`, credentials as secret-resolver references,
  and an explicit "no `access_token` column" — the shape ADR 0015 rejected.
- **Two invariants had no mechanism.** Hosted-vs-local was load-bearing in three places with no
  definition → an explicit `AGENT_MONITORING_AUTH_MODE` that refuses to boot `hosted` without OIDC
  config (inferring from config presence fails open). "Scope where the query is built" → a **required
  positional `org_id`** on every accessor, so omitting it is a `TypeError`; `org_id: Optional = None`
  is named as the regression to reject.
- **R9's consequence for 01 had no owner.** Routing hosted runs through the job queue makes
  `jobs.tenant_id NOT NULL DEFAULT 'local'` a cross-tenant leak; 01 now drops that default.

**Where this leaves the phase:** [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
is decision-complete (D1–D11) with buildable tasks — 20 of the original 53 decisions resolved.
Specs 02–09 each still carry 3–6 spec-local decisions and have no `tasks/`; the roots no longer block
them, but each needs its own decision session before it is buildable.

### Phase D spec 01 verified against the code before scheduling (2026-08-23)

A read-back pass over the closed-out spec, checking each claim against the source rather than
against the previous draft. Five corrections, one of them material.

- **Material — the tenant is currently a client-supplied query parameter.**
  `api_list_runs` (`agent_monitoring/api.py:214`) and `api_list_jobs` (`:275`) both accept
  `tenant_id` **from the caller**. No document mentioned it, so "thread the resolved org through
  every route" could have been satisfied while leaving a boundary any caller walks around with
  `?tenant_id=<other-org>`. Spec 01 and task 02 now require the parameter **deleted** — not
  defaulted, not validated against the session — and it is the first item in § Review Notes.
- **Two different `list_runs` were conflated.** `db_sqlite.py:176` / `db_postgres.py:218` is the
  module function taking `conn` that the API actually uses; `history.py:140` is a *method* on
  `AgentHistoryEngine` reading the JSONL trail. The task file described one and cited the other.
  Both now named separately, both in scope for D10.
- **The genuinely unscoped accessors are now named:** `get_run`, `get_approval`, `list_approvals`
  and `get_stats` take no tenant argument at all today. `db.py:30-61` re-exports every accessor by
  name, so a signature change has to land in both backends *and* both import lists.
- **`jobs.tenant_id`'s default exists twice** — the SQL `DEFAULT 'local'` and a Python-level
  `tenant_id: str = "local"` on `create_job` (`db_sqlite.py:314`). Dropping only the SQL default
  changes nothing. Both now required to go.
- **Path corrections:** the secret resolver is `agent_core/secrets.py::SecretResolver`, not a
  package; `api.py` has **20** routes at `213-458`, not ~18.

**Test baseline for the next session: `uv run pytest` → 81 passed** (2026-08-23, pre-change).

### Phase D spec 02 decisions closed (2026-08-23)

[02 — Agent Registry & Capability Card](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md)
is now decision-complete: D1 (derived, not authored — links to `architecture/blocks/` and
`hitl-decision-model.md` rather than restating them), D4 (all 8 modules in `agent_core/agents/`
appear, including `pr_review` and `deployment`, not only the six named in
[ADR 0002](../decisions/0002-six-agent-loop-as-current-architecture.md)), and D5 (model/provider is
visible on the card, read-only, sourced from `load_config()`). D2 and D3 were already resolved in an
earlier pass. One `tasks/01` file written covering all six implementation-plan steps. **Spec 02 is
buildable; 03, 04, 05, 06, 07, 08, 09 are not.**

### Phase D spec 03 decisions closed (2026-08-23)

[03 — Actor Chain & Attribution Trail](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md)
is now decision-complete: D2 (attribution stays **internal-only** — the human → agent chain is
visible on the run detail UI and in the JSONL trail, but outward PR comments are unchanged;
Implementation Plan step 6 and Planned Scope item 6 are dropped), D3 (chain depth is **run → agent
only** — an actor stamp on each `ContextBus` result, no tool/action-call-level instrumentation;
Planned Scope item 3 is out of scope), D4 (a resumed run **keeps its original `initiated_by`**; the
resumer is captured separately via the pre-existing `approvals.resolved_by` field, matching the
spec's "attribution is append-only" contract and the boundary-capture invariant — no mid-run "who is
the current user" lookup). D1 and D5 were already resolved in an earlier pass. One incidental
naming collision this spec's Data Changes section had flagged against
[product/dashboard-spec.md](../product/dashboard-spec.md) (`resolved_by` vs. `decided_by`+
`persona`) is now moot — [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
supersedes that document in full — and recorded as D6: the column is `resolved_by`, no `persona`
column ships from this spec.

One `tasks/01` file written covering Implementation Plan steps 1–5 and 7 (step 6 dropped per D2).
The task's Before-you-start block spells out the one piece of real design work this spec needed: a
hosted run's initiating human is known at `POST /api/jobs` (`agent_monitoring/api.py:713`) but the
run itself starts later, in a different process (`JobWorkerPool._run_job`,
`agent_core/orchestrator.py:203`) with no live `Identity` — so the actor has to be persisted onto the
`jobs` row and passed down as an explicit `--initiated-by` CLI flag, never re-resolved mid-run.
**Spec 03 is buildable; 04, 05, 06, 07, 08, 09 are not.**

### Phase D spec 04 decisions closed (2026-08-23)

[04 — Workspace Shell & Navigation Model](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
is now decision-complete: D1 (**retire the server-rendered pages** — `GET /`, `GET /runs/{run_id}`,
`GET /approvals`, `POST /ui/approvals/{id}/approve|reject`, and `agent_monitoring/templates/` are
removed; the SPA becomes the only web UI, since carrying both through the four-location shell and
every screen queued behind it in Phases D/2/3/4 doubles the cost of each one — recorded as
[ADR 0021](../decisions/0021-retire-server-rendered-ui-spa-only.md), which narrows but does not
supersede [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md)'s
local-first guarantee for the agent platform itself), D3 (`session` is **reserved as a first-class
entity now**, with its deep-link scheme declared, even though [09](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)
isn't scheduled — no UI ships for it until 09 lands), and D4 (**org switcher in the shell**, matching
spec 01's existing multi-org membership model — `GET /api/me` already returns a plural `orgs` list and
users join additional orgs via Settings invites). D2, D5, D6, D7 were already resolved in an earlier
pass. One `tasks/01` file written covering the eight Implementation Plan steps (including the two D1/D4
resolutions added). **Spec 04 is buildable; 05, 06, 07, 08, 09 are not.**

### Phase D spec 06 decisions closed (2026-08-23)

[06 — Onboarding & First-Run Experience](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)
is now decision-complete: D2 (server-side map generation is an **isolated per-run
`codebase-memory-mcp` instance**, scoped to ADR 0015's ephemeral cache pod — never the shared,
single-writer dev-machine DB), D3 (product rules are **optional, with a visible quality warning** —
matching the spec's own "degrade, don't block" contract), D4 (**no in-product demo repo** in this
spec — the `dotnet/eShop` fork stays a phase-0 dev fixture), D6 (staleness policy is **re-index on
webhook push, plus manual** — no scheduled cron, reusing the existing `GitHubWebhookHandler`). D1 was
already resolved.

D5 (what the guided first run is) resolved to something larger than originally scoped: the guided
first run **opens a Feature Dossier** — the change-set-against-a-baseline object from
[vision/spec-ontology.md](../vision/spec-ontology.md) — and runs the six built agents against it,
amending only the arc42 sections a built agent actually drafts or evidences (01, 03, 12, 11, 10),
closing on a Business Stakeholder go/no-go. This required **narrowing root decision R3** ("no roles
in v1") for the ratification gates on this one flow, recorded as
[ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) —
R3 stands unchanged everywhere else. The fuller spec-ontology.md machinery (Architect /
Security-Compliance / SRE-Ops / Customer-Success personas, sections 02/04/06/08/09, the
`Section`/correspondence/staleness graph) stays vision-layer and out of scope.

One `tasks/` set written covering the ten Implementation Plan steps (onboarding-as-a-job, per-step
progress, checklist endpoint and UI, product-rules bootstrap, the `approvals` schema extension and
new gate types, dossier open + agent sequencing, dossier + ratification UI, webhook-driven
re-indexing, next-steps handoffs). **Spec 06 is buildable; 05, 07, 08, 09 are not.**

### Phase D spec 07 decisions closed (2026-08-24)

[07 — VS Code Surface Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) is
now decision-complete: D1's remaining *acquisition ergonomics* (D1's credential type was already
settled by [ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)) resolved
to **paste-only for v1** — a PAT minted on the web Settings screen, pasted into a VS Code input box,
stored in `SecretStorage`; device-code flow and VS Code's built-in `AuthenticationProvider` API stay
valid later ergonomic upgrades, not required to ship. D4 resolved to **webview**, reusing the existing
`vscode_extension/src/markdown.ts` to render approval artifacts (patches, specs) properly — a tree
view can't show enough of one to decide on. D5 resolved to **stays separate**: the extension does not
absorb the Claude Code plugin's six skills; the plugin remains a distinct local-first distribution
([ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md)/[ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)).
D5's answer is recorded as an amendment to
[ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) (rather than a new
ADR — it declines to open a new seam, not create one) and closes
[vision open-question #18](../vision/open-questions.md). D2, D3 were already resolved in an earlier
pass.

One `tasks/01` file written covering Implementation Plan steps 1–3 (HTTP client using global `fetch`
— no new npm dependency — PAT session storage and verification via `GET /api/me`, entity-model types
mirroring `agent_monitoring/frontend/src/types.ts`, and a polling status-bar count off
`GET /api/approvals?status=pending`). Steps 4–9 (webview inbox, approve/reject, in-flight runs, deep
links, entry points beyond the palette) are a second task file, written when that session is
scheduled — not before, since none of those steps' decisions are still open, but the inbox's Webview
implementation itself is real design work better scoped once task 01 is verified working. **Spec 07 is
buildable; 05, 08, 09 are not.**

### Phase D spec 07 task 01 verified; task 02 written (2026-08-24)

`tasks/01` (HTTP client, PAT session storage, entity-model types, polling status-bar count) was
implemented and verified against a real running `hosted`-mode server — see
[phase-d-implementation-log.md](phase-d-implementation-log.md)'s dated entry for exactly which
criteria were live-verified versus code-reading only (no Extension Development Host GUI in this
environment).

Steps 4–9's single "second task file" turned out to be more than one session's worth once scoped
concretely, so it split further: `tasks/02` (written, not yet implemented) covers steps 4, 5, 9 — the
Webview inbox panel (D4) and approve/reject through the existing `/api/approvals/{id}/approve|reject`
routes, plus the cheap local-only regression check. Repo-scoped filtering ("pending approvals for this
repo") is a **client-side join** against `GET /api/runs`, not a new server query parameter — `Approval`
carries only `run_id`, and this spec's Data Changes section rules out new storage. `tasks/03` (not yet
written) will cover steps 6–8 — in-flight runs in the panel, deep links both directions, and entry
points beyond the palette — once `tasks/02` is verified working.

### Phase D spec 08 decisions closed (2026-08-24)

[08 — Notification & Async Approval](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md)
is now decision-complete: **D1** resolved to **notify-and-link only for v1** — no Slack app, no
signed callbacks, no action-from-notification anywhere, matching the minimal-slice pattern the rest
of Phase D already took (07's paste-only PAT, 06's no-roles default). **D2** resolved to **email
ships first**, with real per-user routing; Slack stays exactly its existing unrouted single-webhook
broadcast (`agent_core/integrations/slack.py`), just gaining a deep link; PR comment gains the
[ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) rejection write-back.
**D3** collapsed as a consequence: since only email is routed per-user in v1, the account's own
OIDC-verified email *is* the authenticated link — no new per-channel linking flow needed. **D4**
resolved to **immediate for approvals, digest for everything else**. **D6** resolved to **link to
the app only**, no inline PR-comment action links. D5 was already resolved 2026-08-23 (root R3).
No new ADR was needed — all six are spec-local, recorded as Verified Decisions D1–D6 in the spec
plan directly. `tasks/01` (schema, recipient resolution, email channel) and `tasks/02` (digest
scheduler, PR rejection write-back, preferences UI) were written in the same session — Implementation
Plan steps 5–6 (Slack app, signed callback) are in neither, since D1 took action-from-notification
out of this spec's v1 scope entirely. **Specs 01, 02, 03, 04, 06, 07, and 08 are now
decision-complete; 05, 09 are not.**

### Phase D spec 09 decisions closed (2026-08-24)

[09 — Session & Org Context Memory](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)
is now decision-complete: **D1** resolved to **explicit open/close by the user**, matching the
`POST /api/sessions/{id}/close` this spec's own API Contract already sketched — no inactivity
timeout, no per-PR/branch derivation. **D2** resolved to **platform-side storage, a second doc
root** `build_index()` walks — not a commit into the customer's repo, since that needs a write
path this system doesn't have and conflicts with
[ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)'s read-only,
evicted-after-run cache. **D3** resolved to **optional review with an unreviewed marker** rather
than a hard gate, avoiding a second mandatory approval on top of the existing pre-apply patch gate
([phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)'s approval-fatigue
concern). **D4** resolved to **drop scope item 7** (ownership/dependency context) — no
CODEOWNERS or service-catalog integration exists anywhere in this codebase to back it. **D5**
resolved to **Product Understanding only** consumes digests, the established context-loader seam.
**D6** resolved to **expire after N months** — no conflict-detection mechanism exists to support
"supersede on conflict." No new ADR was needed — all six are spec-local, recorded as Verified
Decisions D1–D6 in the spec plan directly. `tasks/01` (session entity + lifecycle, digest writer,
bridge indexing via the new doc root) and `tasks/02` (retrieval into Product Understanding,
session/file-context UI, the review/correct-digest flow) were written in the same session.
**Specs 01, 02, 03, 04, 06, 07, 08, and 09 are now decision-complete; only 05 is not.**

### Phase D spec 09 built (2026-08-24)

`tasks/01` and `tasks/02` are both implemented and verified — [09 — Session & Org Context
Memory](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md) is
**complete for its v1 scope**. Task 02 hit one seam neither the spec text nor the task file had
settled: three of its API routes (`POST /api/sessions/{id}/close`, `PATCH
/api/sessions/{id}/digest`, `GET /api/files/context`) need a real filesystem path to the connected
repo to read/write `session-digests/*.md`, and no per-org/per-repo path resolver exists anywhere
else in this codebase — `repo_connections` only stores a `remote_url`, never a local checkout
path. Raised to the user rather than invented; **resolved to a single `AGENT_REPO_ROOT` env var**,
read once at `create_app()` — local/single-repo deployments only. Those three routes return a
clean 503 when it's unset rather than guessing a path. A per-repo resolver (e.g. a new column on
`repo_connections`) is explicitly deferred to whenever this ships to a real multi-repo hosted
deployment — noted in the spec-plan's Start here for the next session that touches this area.

### Phase D spec 05 decisions closed (2026-08-24)

[05 — Command Center: Multi-Run Fleet View](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md)
is now decision-complete: **D2** resolved to **SSE** for live status updates — no WebSocket
infrastructure exists anywhere in this codebase today (confirmed by search across
`agent_monitoring/` and the frontend), and every write this spec makes (enqueue, pause, resume,
cancel) already goes through a POST to the existing job endpoints, so a one-way server→client
stream is the smallest real answer rather than a compromise; falls back to polling `/api/activity`
on a dropped connection. **D3** resolved to **defer** mid-run feedback into a running agent
entirely for v1 — no agent in this codebase polls for input mid-execution today (every agent is a
batch process over `ContextBus`, confirmed by reading `agent_core/context/context_bus.py` and the
orchestrator), so shipping it would mean modifying every agent's execution loop, not adding a UI
feature; the terminal approve/reject gate stays the only feedback channel. Scope item 8, the
`POST /api/runs/{id}/feedback` route, and the `run_feedback` table are all cut from this spec's v1
as a consequence. D1 (runs flow through the job queue), D4 (replaces `Dashboard`+`RunList`), and D5
(anyone in the org can cancel) were already resolved 2026-08-23. No new ADR was needed — both are
spec-local, recorded as Verified Decisions D2/D3 in the spec plan directly. `tasks/01` (unified
status vocabulary across jobs/runs, `/api/activity` merged feed, SQL-side filters on
repo/agent/actor/status — Implementation Plan steps 1–3) was written in the same session; steps 4–8
(SSE transport, the fleet view UI replacing `Dashboard`+`RunList`, row controls, persisted view
state, command palette) are frontend scope for a second task file, written once `tasks/01` is
verified working. **All nine Phase D specs (01–09) are now decision-complete** — see
[decisions-required.md](../constitution/specs/phase-d/decisions-required.md) for the full register.

### Phase D spec 05 task 02 written; session 2a implemented (2026-08-24)

`tasks/02-fleet-view-frontend.md` (Implementation Plan steps 4–8) written, split into session 2a
(steps 4–5) and 2b (steps 6–8), mirroring phase-d/01 task 01's two-session pattern since a new SSE
route plus a page rewrite replacing two existing pages is not one sitting. Session 2a implemented
the same session: `GET /api/activity/stream` (SSE, poll-and-diff — no pub/sub exists anywhere in
this codebase, per D2) and `Activity.tsx`, which replaces `Dashboard.tsx`/`RunList.tsx` at the org
index route (both deleted). `uv run pytest` stayed at 98 passed; `tsc`/`build` clean. One
verification gap, flagged rather than silently passed: this session's sandbox could not bind a
listening port, so live SSE push and the polling fallback were verified only via the extracted
diff logic against real DB state transitions, not an end-to-end browser session — see
[phase-d-implementation-log.md](phase-d-implementation-log.md)'s dated entry for the full
evidence and the recommended manual follow-up check.

**2026-08-24 — phase-d/05 task 02 session 2b done: row controls, persisted view state, command
palette.** Row Pause/Resume/Cancel wired to the existing job endpoints (gated by `unified_status`
to match the backend's real valid-transition rules), scroll position persisted per-org via
`sessionStorage` (filters/grouping were already URL-persisted from 2a), and a new ⌘K command
palette jumping to runs/repos/agents/approvals and starting onboarding/reindex on a repo. Backend
untouched (frontend-only scope, per the task's Before-you-start). `uv run pytest` 98 passed
(unchanged), `tsc`/`vite build` clean. Live-browser criteria (SSE push, click-through, reload
restore, ⌘K) remain unverified — same sandbox limitation as 2a, now identified as a concurrent
Alembic-migration race in `db_sqlite.py::init_db` across the orchestrator's background threads and
the request thread, not a port-binding issue as first suspected; see the implementation log's
dated entry. **Phase D spec 05 is now feature-complete pending that one manual/browser check.**

### Phase 2 spec 03 (Ticketing Intake) decisions closed (2026-08-24)

[03 — Ticketing Intake](../constitution/specs/phase-2/03-ticketing-intake/spec-plan.md) is now
decision-complete: **D1** provider = **ADO Boards** (best repo-fit — existing Azure integration
work, no existing Jira/Linear code); **D2** trigger = a **named status transition** (e.g. "Ready
for Spec"), not a label or comment command; **D3** write-back **is** in v1 (a ticket comment,
required to meet the spec's own Success Criteria item 2); **D5** thin tickets are **planned
anyway with a low-confidence flag**, not rejected or bounced back for more info (no calibration
data exists yet to set a reject threshold, and an ask-back loop would double v1's surface); **D6**
PR↔ticket linkage is **in this spec**, not deferred (without it, the spec would ship short of its
own Success Criteria item 3). **D4** (is this the job queue's first automatic submitter — yes) is
architecturally significant beyond this one spec — it sets a pattern [phase-4/03](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
can reuse and closes [phase-1/07](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)'s
own documented gap (item 12) for the ADO path — so it was recorded as
[ADR 0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) rather than
only in this spec's Verified Decisions; D1/D2/D3/D5/D6 are spec-local and recorded there instead.
The spec's three `tasks/` files existed from an earlier draft but still branched on the open
decisions ("only if Decision 3...") — rewritten in place against the resolved text in the same
session; no decision was silently defaulted. Spec status flipped to *decisions closed 2026-08-24;
ready to schedule*.

### Phase 2 spec 04 (Spec Approval UI) decisions closed (2026-08-24)

[04 — Spec Approval UI](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) is now
decision-complete. All five open rows closed without a new ADR — each either applies an
already-decided root or is a spec-local scope call: **D1** (auth in scope) — **yes, required**;
resolved by [phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
shipping 2026-08-23 and [ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)'s
cookie-session model — the spec's own "real blocker" is gone. **D2** (inline vs. enqueue) —
**`enqueue_job`**, now de-risked by [ADR 0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)
(same session, phase-2/03) establishing the pattern a day earlier. **D3** (edit-before-approve in
v1) — **no**, approve/reject only; ships the smaller surface matching `code_correction_patch`
exactly, defers editing (and its validation story) to v2. **D4** (edit validation) — moot,
falls away with D3. **D5** (approval fatigue — one gate or two) — **two, unconditional**; the
[HITL decision model](../product/hitl-decision-model.md)'s rows 4 (PM, after planning) and 8
(Developer, after build) were already different personas at different stages, not one person
double-gated. Three `tasks/` files rewritten against the resolved text (task 03 renamed from
`03-spec-renderer-and-editing.md` to `03-spec-renderer.md` since editing is out of scope). Spec
status flipped to *decisions closed 2026-08-24; ready to schedule*.

### Phase 2 spec 04 (Spec Approval UI) feature-complete (2026-08-24)

Task 03 (spec/task-file renderer, approve/reject only) implemented, closing out
[04 — Spec Approval UI](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md): all three
task files done, all Success Criteria met. `Approvals.tsx` gained a `feature_spec_build` branch
rendering `spec_markdown`/`task_file_content` inline, alongside the existing patch-diff branch; no
edit affordance, no new endpoints. The inbox's auth gate needed no new code — `App.tsx`'s identity
boot already blocks all route content behind a resolved session, and `GET /api/approvals` already
requires `get_identity`. `uv run pytest` stayed at 122 passed; `tsc`/`vite build` clean. One
verification gap, flagged rather than silently passed: the unauthenticated-request criterion was
checked by reading the auth code, not a live unauthenticated request or browser session — this
session's sandbox cannot bind a listening port (same limitation noted in phase-d/05's task 02
entries). See [phase-2-implementation-log.md](phase-2-implementation-log.md)'s dated entry for the
full evidence.

### Phase 3 spec 05 (Policy Guardrail Flow) decisions closed (2026-08-24)

[05 — RCA → Policy Guardrail Flow](../constitution/specs/phase-3/05-policy-guardrail-flow/spec-plan.md)
is now decision-complete. All five open rows closed, none rising to ADR — each is spec-local or
applies an already-decided root: **D1** (PR vs. direct commit) — **PR**, reusing
`apply_and_propose_patch`'s branch/commit/push/PR sequence with `ProductRules(rules_path)`
parsing the edited file substituted for the test-command step, since a prose file has no test
suite but does have the parser that already consumes it every run. **D2** (pruning) —
**unbounded in v1**, tracked as a known gap; no usage data yet to size an expiry/review
mechanism against, and no scheduled-job runner exists outside phase-4/03 (not built) to run one
on. **D3** (who may approve) — **same single operator as patches**; closed from existing
evidence rather than asked, since [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)
already documents RBAC as deferred to v2+ with an unmet trigger. **D4** (retroactivity) — **no,
future runs only**, matching how `product-rules.md` is already read fresh every run. **D5**
(bad-rule detection) — **manual review only**, no eval-fixture infra in v1. The spec's two
`tasks/` files existed from an earlier draft but both still gated on "Decisions 1–3 answered" —
rewritten in place against the resolved text in the same session. Spec status flipped to
*decisions closed 2026-08-24; ready to schedule*.

### Phase 3 spec 05 (Policy Guardrail Flow) complete (2026-08-24)

Both task files done in the same day the decisions closed. Task 01 built `agent-cli
propose-guardrail` (a `PolicyGuardrailCandidate` payload persisted as a `type='policy_guardrail'`
approval — no LLM call, mirrors `cmd_apply_patch`'s "produced elsewhere" pattern; the spec's own
Implementation Plan had named the wrong derivation point, `incident_learning.py`, corrected during
the session — see its Review Notes). Task 02 built the guarded write path:
`_approve_guardrail_approval`/`_write_guardrail_rule`/`_write_guardrail_rule_locked` in
`agent_monitoring/api.py` — the write function re-verifies the approval is pending independently
of `approve_approval`'s own check, appends the rule under its category heading with provenance,
runs `ProductRules(rules_path)` as the correctness check (D1), aborts before commit on parse
failure, and on success opens a PR chaining a `policy_guardrail_pr` approval. All three Success
Criteria verified against a scratch repo/DB, not asserted from the happy path alone. `uv run
pytest` stayed at 122 passed (no tests added, K7). Full evidence in
[phase-3-implementation-log.md](phase-3-implementation-log.md)'s two dated entries.

### Phase 3 spec 04 (Prod UX Error Digest) held, not decision-complete (2026-08-24)

[04 — Prod UX Error Digest](../constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md)'s
Mode A session closed only **Decision 1** (is this in scope right now?) and stopped there rather
than working through all six rows. Answer: **hold**, given by the user against two stacked
blockers found during recon — the spec's own text says it *"requires a real production app with
real traffic to be worth anything — the wedge has none,"* and separately its scheduler dependency,
[phase-4/03](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md), is itself
`❌ Not built`, so there is nowhere to register it as a job action even if built today. Decisions
2–6 (observability source, digest surface, trend definition, route-mapping-failure handling,
frontend-to-`endpoints[]` coverage) were **not asked** — contingent on 1 and moot while held.
Decision 3 (surface) is worth noting as effectively pre-answered by [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
/phase-d/04's extension rule (Activity, not Inbox) whenever this reopens. **No task files were
written or rewritten** — the spec's existing `tasks/01` and `tasks/02` predate this session, were
found phrased as forks against decisions that were never actually closed (the same failure mode
CLAUDE.md §2.1 warns about), and are now marked stale at their top rather than rewritten, since
there is nothing decision-complete to write against. Spec status flipped to *on hold — Decision 1
closed 2026-08-24; not ready to schedule*. Recorded in the spec's own *Verified Decisions* section,
not as a new ADR (a scope/priority call, not a seam). Reopening this spec restarts Mode A from
Decision 2, not from scratch.

### Phase 4 spec 03 (Scheduled Audit Runner) decisions closed (2026-08-25)

[03 — Scheduled Audit Runner](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
is now decision-complete. All five open rows closed, none rising to a new ADR — **D1** (where the
scheduler runs) — **a daemon thread inside `agent-cli serve`**, sharing the FastAPI lifespan that
already starts/stops `JobWorkerPool`; closed from existing evidence rather than freshly decided,
since [ADR 0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) already
put the structurally identical digest scheduler in exactly this shape. **D2** (catch-up after
downtime) — **skip to the next future slot**; `last_fired_at` is an audit field, not a replay
cursor. **D3** (cost ceiling) — **none in v1**, tracked as a known gap; no cost telemetry exists
to enforce a budget against ([phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md)
is deferred v2+). **D4** (ship with a consumer?) — **scheduler ships alone**; both candidate
consumers ([phase-4/01](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md),
[phase-4/02](../constitution/specs/phase-4/02-infra-health-digest/spec-plan.md)) are themselves
`❌ Not built` and still need their own Mode A sessions, so end-to-end validation (Task 04) uses a
trivial no-op/CLI action instead. **D5** (add `croniter`) — **approved**; small, pure-Python, no
scheduler runtime attached.

A stale-evidence correction was also made and recorded, not asked as a new decision: the spec's
original **Data Changes** section specified per-backend `CREATE TABLE IF NOT EXISTS`, written
before [ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
landed. Recon this session confirmed Alembic adoption is now live in the codebase
(`agent_monitoring/migrations/`, `init_db` in both backends now calls `command.upgrade(cfg,
"head")` instead of creating tables) — the spec's Data Changes section and all four `tasks/` files
were rewritten against a single Alembic revision (`0012_schedules`, modeled on
`0009_notification_preferences.py`) rather than raw per-backend DDL. The four `tasks/` files
existed from an earlier draft, each still gated on unanswered decisions (e.g. task 02: "pending
Decision 5") — rewritten in place against the resolved text in the same session, same failure
mode CLAUDE.md §2.1 warns about. Spec status flipped to *decisions closed 2026-08-25; ready to
schedule*.

### Phase 4 spec 01 (Compliance & Architecture Audit) decisions closed (2026-08-25)

[01 — Compliance & Architecture Audit](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md)
is now decision-complete, in the Mode A session phase-4/03's own Verified Decision 4 flagged as
still needed. All six rows closed; none rose to a new ADR (all six reuse existing seams or scope
a v1, none change a seam). **D1** (reduction strategy) — **graph-structural only**, reusing
`compute_degrees()`/`get_keystones()`/`get_relevant_edges()` (`agent_core/context/codebase_map.py:127-151`)
exactly as they exist; dependency-manifest diffing and sampled file review were rejected (the
latter for violating [ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)'s
determinism split). **D2** (prose rules → checkable) — **structural rules only** for v1;
`extract_rules_for_files()` does text extraction, not assertion evaluation, and the Implementation
Plan's LLM pass already narrates candidates rather than independently judging the repo, so having
it "judge" prose rules would contradict that design. **D3** (report surface) — **closed without
asking**, from existing evidence: [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
and the spec's own header already settle it as a run type within Activity, not the inbox. **D4**
(cost ceiling) — **structural bound via the reduction pass's candidate-set cap** (fixed size +
one LLM call), not a metered dollar/token budget — no cost telemetry exists to enforce one
([phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) is
deferred). **D5** (first-audit scope) — **one category, proven end to end: keystone/layering-breach
detection** — the only category the existing primitives already fully support, and anti-bloat
plus [phase-3/04](../constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md)'s
recent scope-driven hold both favor narrow. **D6** (ship order) — **manual `agent-cli` invocation
first**; phase-4/03's scheduler is decisions-closed but only 2 of 4 tasks done, and its own D4
already said this spec's audit will be validated with a trivial no-op in the scheduler's own e2e
task, not vice versa.

A stale-evidence correction was also made, not asked as a decision: the spec's Data Changes
section still specified raw per-backend `CREATE TABLE IF NOT EXISTS`, written before
[ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) landed
— corrected to route through an Alembic revision modeled on `0012_schedules`, same correction
phase-4/03 made to its own spec the session before. Both `tasks/` files existed from an earlier
draft gated on the now-closed decisions (task 01: "Do not begin without it [Decision 1]"; task 02:
"Depends on... Decisions 2–4") — rewritten in place against the resolved text, same failure mode
CLAUDE.md §2.1 warns against. Spec status flipped to *decisions closed 2026-08-25; ready to
schedule*. **No code was written in the decision half of this session** (Mode A).

### Phase 4 spec 01 task 01 (Deterministic Reduction Pass) implemented (2026-08-25)

Same session then switched to Mode B and built
[Task 01](../constitution/specs/phase-4/01-architecture-compliance-audit/tasks/01-deterministic-reduction.md)
against the decisions closed above: `agent_core/audit.py::run_deterministic_pass` — loads
`codebase-map.json` via `CodebaseMap.compute_degrees()` (no new `CodebaseMap` methods, no LLM
import, no repo file reads beyond the map), flags keystone candidates, ranks them stably, caps
at `MAX_CANDIDATES = 20` (documented as the audit's cost ceiling per Verified Decision 4, not a
display limit). All six Evaluation Criteria verified by direct script/grep, not self-report:
identical fingerprint/findings across two runs and across `PYTHONHASHSEED` 0/1/42, no LLM
reference in the module, 20/20 findings within the cap against `codebase-map.json`'s 513 edges,
all 20 findings' file paths resolve on disk. `uv run pytest` stayed at 122 passed (no tests
added, K7, none requested). Full evidence in
[phase-4-implementation-log.md](phase-4-implementation-log.md)'s dated entry. `map/01-feature-map.md`
(new F18 row + reverse-index update) and `map/02-module-graph.md` (new `agent_core/audit.py`
edge-table row) updated to match. Spec's Start-here table marks Task 01 done; **Task 02 (LLM
narration, `audit_reports` persistence via Alembic, delta view, `agent-cli audit` registration)
is next**, unstarted.

### Phase 4 spec 02 (Infra & Messaging Digest) decisions closed — template-only slice (2026-08-25)

[02 — Infra & Messaging Digest](../constitution/specs/phase-4/02-infra-health-digest/spec-plan.md)
is now decision-complete for a template-only slice; the live-query half is deferred, not decided.
All six rows closed, none rising to a new ADR (Decisions 1 and 3 are scope/priority calls, the
rest reuse existing seams). **D1** (does this belong in the product at all) — **build,
template-only** — the user's call, distinguished from phase-3/04's hold: that spec was blocked on
an unbuilt scheduler dependency and no real production traffic, while this spec's scheduler
dependency ([phase-4/03](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)) is
now done and template parsing needs zero cloud credentials — a genuinely buildable slice with no
external blocker. **D2** (which IaC format first) — **Bicep** — the only IaC file anywhere in the
repo (`website/infra/main.bicep`, weak evidence since it's the marketing site's own infra, not a
customer-repo fixture) plus the Azure-first adapter precedent
([phase-1/07](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)). **D3**
(is the live-query half in scope) — **no, template-only for this build** — cloud read credentials
are a materially bigger adoption ask than repo access, with no customer yet who has agreed to
grant them; matches phase-4/01's own precedent (Verified Decision 5) of shipping one narrow,
fully-supported slice before widening scope. **D4** (which cloud first) and **D5** (what counts as
actionable drift) — **deferred, not answered** — both are moot while D3 keeps the live-query half
out of scope; reopening them needs its own future Mode A session, not a default. **D6** (where the
digest lands) — **its own surface within Activity**, closed from existing evidence
([ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)), same
precedent already applied to phase-4/01 and phase-3/04.

Both `tasks/` files existed from an earlier draft. `tasks/01-iac-template-parsing.md` was gated on
"confirm Decision 1 with the user" as its first step and left the IaC format as an open choice —
rewritten in place against the resolved text (Bicep only, no confirmation step) — same failure
mode CLAUDE.md §2.1 warns against. `tasks/02-live-query-and-drift.md` was **not** rewritten: unlike
phase-4/01 and phase-4/03's task rewrites, its governing decision (D3) resolved to "deferred," not
"build," so there is nothing decision-complete to write against — it now carries a banner marking
it deferred, same handling phase-3/04 used for its own stale, decision-gated tasks. Spec status
flipped to *decisions closed 2026-08-25 (template-only slice); live-query half deferred; ready to
schedule (Task 01 only)*. **No code was written in this session (Mode A).**

### Phase 4 spec 02 (Infra & Messaging Digest) task 01 built (2026-08-25)

Same session then switched to Mode B and built
[Task 01](../constitution/specs/phase-4/02-infra-health-digest/tasks/01-iac-template-parsing.md)
against the decisions closed above: `agent_core/infra_audit.py::run_template_parsing` discovers
and parses Bicep templates into a normalized `DeclaredResource` set (no cloud SDK import, no
LLM import — the credential boundary enforced structurally), wired into a new
`agent-cli infra-audit` command that persists into the shared `audit_reports` table
(`kind='infra'`) the same way [phase-4/01](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md)'s
`agent-cli audit` does. Verified against the repo's one real Bicep file
(`website/infra/main.bicep`) end to end on a fresh Alembic-migrated scratch DB with no cloud
credentials set; grepped clean for cloud-SDK imports. `uv run pytest` stayed at 122 passed (no
tests added, K7, none requested). Full evidence in
[phase-4-implementation-log.md](../status/phase-4-implementation-log.md)'s dated entry.
`map/01-feature-map.md` (new F19 row) and `map/02-module-graph.md` (new
`agent_core/infra_audit.py` edge-table row) updated to match. Spec's Start-here table marks
Task 01 done; **Task 02 (live cloud queries, drift detection, narration) stays deferred**,
pending a future Mode A session that answers Decisions 4 and 5.

### Phase 4 spec 02 (Infra & Messaging Digest) — Decisions 4 and 5 reopened and closed (2026-08-25)

The 2026-08-25 Task-01 session had deferred Decisions 4 (which cloud first for live queries) and
5 (what counts as actionable drift), moot while Decision 3 kept the live-query half out of scope,
and explicitly said reopening them "needs its own future Mode A session, not a default." The user
chose to reopen that session the same day rather than leave Task 02 deferred.

**D4** (which cloud first) — **Azure** — Task 01 already picked Bicep, Azure's own IaC language,
as the declared-resource source; a live-query diff only makes sense against the cloud whose
resources Bicep actually declares. AWS/GCP would either require a second IaC format (reopening
Decision 2) or compare Bicep-declared Azure resources against the wrong cloud's live state.
`TenantEnvironment.azure` and the `azure_functions.py` adapter precedent already exist.

**D5** (what is actionable drift) — **presence/absence only** — declared-in-Bicep-but-missing,
and present-in-Azure-but-undeclared. No property-level diffing (SKU, tier, config values) in this
slice; that needs a per-resource-type comparison schema, a materially larger lift, and matches
this spec's own precedent (Decision 3) of shipping one narrow slice before widening.

Neither rose to a new ADR — both reuse existing seams (`TenantEnvironment.azure`,
`SecretResolver`, the adapter precedent). `tasks/02-live-query-and-drift.md` was rewritten in
place against the resolved text (Azure-only, presence/absence, six explicit Steps, six measurable
Evaluation Criteria) — no longer carries the "deferred, do not build against this" banner.
Note: closing these decisions does not by itself satisfy Verified Decision 3's original
concern — a customer still needs to agree to grant Azure read credentials before Task 02 is
*run* against a real subscription; the task can be built and verified against a
mocked/stubbed Azure client in the meantime. Spec's Status line and Start-here table updated to
"ready to schedule." **No code was written in this session (Mode A).**

### Phase 4 spec 02 (Infra & Messaging Digest) task 02 built (2026-08-25)

Same session then switched to Mode B and built
[Task 02](../constitution/specs/phase-4/02-infra-health-digest/tasks/02-live-query-and-drift.md)
against the decisions closed above: `agent_core/integrations/azure_resource_query.py` (the only
module allowed to import an Azure resource SDK, lazy-imported, read-only by construction) →
`agent_core/infra_audit.py::run_live_drift_check` (orchestrates Task 01's parsing, the live
query, and a new presence/absence-only `diff_declared_vs_actual`) →
`agent_core/agents/infra_audit.py::InfraDigestAgent` (cloud-agnostic narration prompt) → wired
into `agent-cli infra-audit --live`. Verified: no-`--live` behavior unchanged (zero cloud
credentials, identical output); `grep -rl azure.mgmt agent_core/` returns exactly the one new
integrations file; no write-shaped SDK method referenced; a monkeypatched fixture round-tripped
both `missing` and `undeclared` drift through persistence and narration. `uv run pytest` stayed
at 122 passed (no tests added, K7, none requested). Full evidence in
[phase-4-implementation-log.md](phase-4-implementation-log.md)'s dated entry.
`map/01-feature-map.md` (F19 rewritten) and `map/02-module-graph.md` (two new rows, one updated)
reconciled to match. Spec's Status line and Start-here table now mark both tasks done.
**Phase-4/02 is complete — all three Phase 4 specs (01, 02, 03) now have their scheduled slices
built.** Not run against a real Azure subscription — no customer has agreed to grant read
credentials yet (Verified Decision 3's original concern, unchanged by this session).

### Session model: four streams, a queue, apps do docs only (2026-08-27)

The repo is now a Claude Code desktop-app project, so sessions can start from desktop and
(via cloud sessions) mobile. Rules recorded in [CLAUDE.md §10](../../CLAUDE.md) and
[ADR 0029](../decisions/0029-app-sessions-restricted-to-docs-lane.md): app/mobile sessions run the
**docs lane only** (`/product-change`, spec Mode A) — the code lane stays local where the
`codebase-memory` graph and docs-sync hooks exist. Work is organised into four sequential
streams, each with a `docs/status/` ledger — `frontend-ux.md`, `agent-context.md`,
`deployment.md`, `stakeholder-sync.md` — plus [`backlog.md`](backlog.md) as the queue. Sessions
run one at a time; no parallelism. This is a process change, not a scope change — the six-agent
wedge and Phase D sequencing above are unaffected.

### Vision reframed to two halves, and the docs reconciled to it (2026-08-27)

**The thesis changed shape.** [product-vision.md §1](../vision/product-vision.md) had said the
delivery cycle is consumed by everything *before* the code. It now names **two** sync problems, one
either side of the code: getting stakeholders agreed on what's needed before it, and getting a built
feature deployed and adopted after it — infra, release sequencing, ops readiness, security sign-off,
rollback, with the same stakeholders still out of sync. The bet is unchanged in kind (people manage
specs, agents execute and surface decisions) but now covers both halves. Recorded in `product-vision.md`
§1 and §6.4, and in [spec-ontology.md](../vision/spec-ontology.md)'s framing of sections 07/11 and the
Release projection as first-class. **This is a scope statement in `vision/`, not a commitment** — no
phase owns the after-code half today, and `roadmap/` says so.

**A review of the whole vision→plan chain then found one large defect and several small ones.**

- **The document layer stopped being unbuilt on 2026-08-24 and nine documents still said it was.**
  phase-d/06 `tasks/02` shipped a **Feature Dossier** (a change set amending baseline sections
  01/03/12/11/10), **five blocking persona ratification gates**, and `approvals.persona`, per
  [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md).
  Meanwhile [implementation-plan.md](../roadmap/implementation-plan.md) still read *"no phase below
  delivers any of it, and none is being added"*, `product-vision.md` and `spec-ontology.md` both said
  nothing in them was built, and `personas.md` said the system *"cannot currently enforce any of this"*
  two paragraphs above its own table marking five personas built. All corrected today.
- **What is genuinely still not built** — and now stated in one place, `not-built.md`: no stored arc42
  **baseline object** (the dossier amends a baseline that is not itself a thing), no `Section` entity or
  correspondence edges, **no staleness propagation**, no persisted realization edge, and nothing for the
  after-code half. Note the vocabulary collision: phase-d/06's "staleness indicator" is a
  **codebase-map freshness flag**, not document staleness. Two of the six things the vision's own MVP
  needs are built, and they were the two cheapest.
- **`open question #8` never fired.** The deliberately-undefined "wedge has proven itself" threshold was
  the stated gate on pulling any document-layer work forward. A slice was pulled forward through a
  spec-level decision (phase-d/06 D5) without it. Reopening #8 and #20 (Phase D's cut line, whose own
  revisit condition has now passed) is proposed and not yet done.
- **Smaller fixes:** `architecture/09`'s ADR index stopped at 0014 — 0015–0029 added; two inbound links
  still cited the superseded `dashboard-spec.md` as authoritative (`docs/README.md`, `architecture/01`)
  — both marked; `CLAUDE.md` §2.4/§8 refreshed from 2026-08-23 to today; `docs/README.md` status index
  gained the stream ledgers and phase logs; `phase-d/06`'s own Planned Scope rows 5 and 7 contradicted
  its Implementation Plan — reconciled; `vision/phase-0-bootstrapping.md` moved to
  `roadmap/phase-0-bootstrapping-flows.md` (it is roadmap material, ADR 0004); `vision/item-list.md`
  marked fully superseded; `not-built.md` table reset with the old table frozen below it.

**Still open after this session** — questions raised, deliberately not answered here: is the Feature
Dossier the product's primary work object or an onboarding fixture; what is the blocking-edge budget and
deadlock rule (#16, = `approval-model.md` Q4/Q5 — one answer, not two, and the shipped flow chains five
blocking gates in series); where is Phase D's cut line (#20); does the after-code half get a scheduled
home. Plus the cheap closers #10, #11, #14, #15. See [stakeholder-sync.md](stakeholder-sync.md).

### The hosted web app becomes the product; the plugin becomes its runtime (2026-08-27)

**Decision, by the user, recorded as [ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md).**
It supersedes [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) on
primacy — ADR 0016 (2026-08-23) had declared the local plugin *the product* and the hosted app "an
optional layer on top." That is reversed. The hosted web app is the product; the Claude Code plugin and
`agent-cli` are its **execution runtime** and its reach into the editor, positioned as team tooling
offered to an organization alongside the platform.

**Why it changed in four days.** Phase D put the product in the hosted app — auth, orgs, repo
connections, the four-location shell, and decisively the **Feature Dossier with blocking persona
ratification** ([ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)),
which is the first built slice of the thesis. Personas, org membership, shared approval state and a
decision graph cannot exist in a single-operator CLI. The 2026-08-27 vision review named the
contradiction (the vision describes a stakeholder decision substrate; ADR 0016 described a local
single-user plugin) and this closes it.

**The plugin is not demoted to legacy.** [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
forbids the hosted app from executing agents on its own compute, so the local runtime is load-bearing
and permanent, not transitional. ADR 0016's engineering consequences all survive: every actor/initiator
field still tolerates an anonymous local run, `agent-cli` still never phones home to run, and the
no-login local path still works today.

**Deliberately not decided** (do not read these as settled): whether the no-login local path is
eventually retained, org-gated, or retired; and packaging — an **organization team plugin bundled with a
Claude team licence**, as the local half of a hosted subscription, is recorded as a *candidate shape*
under [open question #1](../vision/open-questions.md), not a commitment, and depends on licence terms
this project has not verified.

**Knock-on effects worth tracking.** Monetisation (#1) narrows: the paid thing, if any, is the hosted
platform, which makes the "open launcher, closed local engine" comparable a poorer fit. The
"native-skill runs are invisible to the dashboard" gap ([#9](../vision/open-questions.md), flagged since
ADR 0008) stops being an accepted gap and becomes a defect — a runtime whose work never reaches the
product it serves. Onboarding ([phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md))
is now the front door rather than a convenience. **Phase sequencing is not changed by this** — phases
are being re-arranged in a separate session; this is an input to that, not a substitute.

Also amended this session: [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
now states explicitly that "every user sees the same shell" governs *rendering*, while ADR 0022 governs
*who may act* — the two were being read as contradictory.

### The org connection is the unit, and all auth moves to the web app (2026-08-27)

Two further decisions by the user, same day, completing the reshaping that
[ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) started.
Recorded as [ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
and [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md).

**1. The organization connection is the unit of the product, and coding tools are means.** The org team
plugin is now **decided** packaging — local execution surfaces are provisioned to an org, not adopted by
an individual. A bundled Claude licence is **additional and optional, never the mechanism**: attaching
the commercial model to one vendor's coding tool was rejected outright, because multiple coding tools
exist and will keep appearing, and this platform's own thesis
([product-vision.md §2/§8](../vision/product-vision.md)) already says tools plug in *underneath* as
executors and are not the product. Consequence worth naming: **multi-tool plugin parity stops being
aspirational.** [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)
chose it in principle; today only the Claude Code plugin exists and it is unpublished. That is now a gap
against a decision.

**2. Authentication happens in the hosted web app, and only there.** The plugin requires a web-app login;
so do the **native** in-session skills. One identity source, carrying the org, doing access + scoping +
attribution with one mechanism instead of three. Every run — native, subprocess, CI, webhook — reports to
the hosted backend on Azure. **This closes [open question #9](../vision/open-questions.md)**, the
"native-skill runs are invisible to the dashboard" gap open since 2026-08-12: it was never fixable while
the native path had no identity to attribute a run to.

**What this does *not* change.**
[ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) is untouched: execution
stays on the customer's machine or CI, and the platform still **never holds a durable at-rest copy of
customer source code**. What flows to Azure is run records, decisions, and approval/attribution state —
the product's own material, not the repository. That line is what makes an enterprise security review
short, and it should stay sharp in every doc that describes the data path.

**⚠️ The code does not match ADR 0032.** `AGENT_MONITORING_AUTH_MODE=local` — no login, default org,
`127.0.0.1` — is still the shipped default, and native runs still don't report. The ADR decides; nothing
is built. Three things need a code-lane session, and two of them are unanswered questions rather than
mechanical work:

1. Retire or re-scope `local` auth mode — **and decide what a *development* checkout of this repo runs
   instead.** A contributor still has to be able to run it; that is a different question from a customer
   running anonymously, and it is not answered.
2. Give the native path a session and a run-reporting call (the concrete fix for #9).
3. **Decide the offline / degraded story** — what a plugin does when the hosted app is unreachable
   mid-run. Unanswered, and the most likely source of a bad first experience.

**Also settled:** [open question #1](../vision/open-questions.md) now has a *what* (an org connection to
the hosted platform) even though price and tiers stay open, and ADR 0016 is fully superseded — its
positioning by 0030, its anonymous-local engineering rules by 0032.

Phase sequencing remains deferred to its own session.

### The "proven itself" gate is defined, and baseline semantics are settled (2026-08-27)

Two answers from the user, closing the oldest open question in the tree and correcting a framing error
in this session's own review.

**1. [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) —
the wedge has proven itself when one organization other than the author is connected to the hosted
platform and running.** Connected means a repo onboarded through the normal path; running means agent
runs actually reaching the hosted backend. Deliberately the same unit as the sale
([ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)), so
proving the product and selling it are one milestone. Usage counts were rejected — the author can
generate them, and a gate the gated party can move is not a gate. **Not met today:** the 2026-08-16
external tester predates the hosted org model; converting that tester is the nearest path to it.
[Open question #8](../vision/open-questions.md), open since 2026-08-12 and twice reaffirmed as
deliberately undefined, is **closed**. Overriding the gate is allowed and now requires its own ADR —
which is the whole point, given phase-d/06 crossed the old undefined one without any document noticing
for three days.

**2. [ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) — a
Product Architecture Baseline is derived current state, never an ideal reference.** This corrects a
framing error in this session's earlier review, which reported "the dossier amends a baseline that is not
an object" in a way that implied someone must first *author* a correct arc42 set. They must not.
[spec-ontology.md](../vision/spec-ontology.md) already defined the baseline as "the system as it is
today ... never finished, only re-baselined" — what was missing was how one comes into existence. Now
written: **agents derive it per section** from the existing product (code, codebase graph, whatever docs
exist), or from the accompanying documentation for a greenfield product, and it grows as the product
does. Partial is valid — four sections (02, 04, 08, 09) have no drafting agent at all today. Nothing
anywhere holds "what the architecture ought to be"; intent-vs-reality gaps live in a dossier or in
section 11.

**The build gap this leaves is real but different from what the review said.** The baseline object still
needs to exist, be versioned, and be maintained — that is unbuilt. What is *not* required is a
documentation project before a customer sees value, which would have made the product unadoptable.

**And it opens one load-bearing question — [#21](../vision/open-questions.md).** Staleness is defined as
"still ratified, but against a version that no longer holds," so it is relative to a human signature. If
the baseline is continuously re-derived by agents and never ratified, **nothing downstream can ever go
stale**, and [product-vision.md §6.1](../vision/product-vision.md)'s core capability has no anchor.
Candidate shapes are in ADR 0034; none is chosen. This must be answered before any staleness work is
specified. Also filed: [#22](../vision/open-questions.md) — is the Feature Dossier the primary work
object or an onboarding fixture.

Both sit behind ADR 0033's gate. Phase sequencing remains deferred to its own session.

### Ratification anchored to humans; threshold demoted; all three clouds first-class (2026-08-27)

Three more answers from the user, closing the question ADR 0034 opened.

**1. [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) —
only human decisions ratify, and each stakeholder holds a queue.** Agent-derived baseline content is
`observed`: it describes the system and nothing more, and it can never be *stale*, because it was never
signed — it is simply re-derived when the system moves. A **human** signature records what version it was
signed against, and that is the thing that goes stale and returns to its owner with the delta. Each
stakeholder keeps a queue with two halves — decisions to be made, decisions made — and **stays attached to
a feature until its lifecycle closes**, rather than exiting after one gate. This generalises what the
built dossier flow already does ([ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
and makes [product-vision.md §4/§5](../vision/product-vision.md)'s *bookending* the normal case rather
than a two-persona special case. [Question #21](../vision/open-questions.md) is closed.

**Three things this makes required work rather than documented gaps:** `assigned_to` on approvals (a
per-stakeholder queue cannot be rendered from one global queue — [approval-model.md](../product/approval-model.md)
has listed this as missing since it was written), a `ratified_against_version` on any signed section (a
signature that does not record what it was signed against can never be told it is stale), and a real
distinction between `observed` and `ratified` everywhere — any surface that flattens them re-opens the
hole this closes. **And it escalates [#16](../vision/open-questions.md)** (blocking-edge budget, deadlock
rule) to the highest-priority open question in the model: keeping stakeholders engaged for a whole
lifecycle multiplies open items per person, and a queue that only fills is worse than no queue.

**2. [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
amended — the threshold is a marker, not a brake.** The definition stands, but it is explicitly not to be
weighted heavily. The intended direction of travel is the reverse: **sign an org, then build what that org
needs.** A real customer requirement outranks the counter, and the "overriding needs an ADR" clause now
applies only to work pulled forward on *speculation* — which is what it was written about.

**3. [ADR 0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) — Azure,
GCP and AWS are all first-class.** No "reference cloud" and no follow-on clouds. Adapters for all three
already exist over one cloud-agnostic `GitHubWebhookHandler`; what does not exist is deploy packaging, and
that gap must close **for all three together** rather than one at a time. Same reasoning ADR 0031 applied
to coding tools: the customer's cloud is their ground, not our differentiator. Note the distinction being
kept — this is about where a *customer* runs, not where *we* host (Azure, unchanged); ADR 0015 already
allows the read-only per-run cache to run in the customer's own cloud, and this widens exactly that seam.

### Stakeholder queue display, and why it is not an agent (2026-08-27)

Amendment to [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
by the user. The queue shows **age in days, colour-banded**, and supports **urgency raised by another
stakeholder with a stated reason** — not a self-declared priority field, and the reason is part of the
record, because urgency without a reason becomes noise and is ignored within a week.

**On which agent runs it — mostly none, deliberately.** Age, colour bands, sort order, the urgency flag
and who is waiting on whom are all computable from `approvals` rows and timestamps. Putting an LLM in
that path would violate [ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)
and make a surface that has to be trustworthy depend on a component that is not. It is platform logic in
`agent_monitoring`. Raising urgency is a human write, not an inference.

**What is genuinely agent-shaped has no home in the catalog:** routing (which personas must sign what for
a given feature — [spec-ontology.md](../vision/spec-ontology.md) already calls this the Tech Lead's real
job and notes it "is not a section") and triage (noticing a stalled queue and proposing what to do). All
six built agents operate on **repository artifacts**; this operates on **people and pending decisions**.
No new agent is created now — an agent that only formats a queue would have no judgment to exercise.
Recorded instead as a fifth gap in [objective.md](../vision/objective.md)'s catalog, to be filled when
routing is actually automated rather than decided by whoever opens the feature.

### Persona assignment, recommendation, and the three-tier coverage fallback (2026-08-27)

Two decisions by the user, recorded as
[ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) and
[ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md).
They close the routing question this session opened, and they change the built system's access model.

**1. Assignment is an admin act; display stays open; anyone may recommend.** User profiles expand, and
when a feature is defined the **admin assigns people to persona slots from a dropdown** of org members —
per feature, not as standing global roles. Everyone in the org sees every decision (preserving
[ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)'s one shell), and
**anyone may attach a recommendation**, which is input and never a signature — the same line
[product-vision.md §6.3](../vision/product-vision.md) draws for agent evidence, now drawn for human
advice. Only the assigned person decides; the admin may grant that right to someone else when they are
unavailable; and **the human who actually decided is recorded in the sign-off**, not just the slot.

This **supersedes ADR 0022's self-service claiming** (whoever is fastest claims a slot is not the same as
whoever is accountable) and it **supersedes root decision R3 — "no roles in v1" — generally**, where
ADR 0022 had only narrowed it for one flow. **Consequence for the phase re-cut:**
[phase-b/10 — Governance, RBAC & Escalation](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md),
currently "❌ Deferred — gated on a second real approver," has had its gate passed by decision. An admin
role and per-feature assignment are prerequisites now, not future niceties. Also new: **recommendations
are a record type** distinct from approvals — the `payload`/`thread` gap `approval-model.md` already
names.

**2. An uncovered slot falls back: paid consultant, then admin-enabled auto.** Three tiers — the assigned
human; failing that a **human from our organisation acting as a paid consultant, billed to the customer**;
failing that (if the org has not subscribed) **admin-enabled auto**, opt-in per persona per feature, where
a SOTA model's recommendation stands. This is the direct answer to
[product-vision.md §7](../vision/product-vision.md)'s "personas are aspirational" risk — most orgs do not
have a named Security owner or SRE.

**The accountability line, recorded precisely because a loose reading would gut the model.** ADR 0035 says
only humans ratify. Auto mode does not break it: **the ratifying human is the admin, in advance.** Turning
a persona to auto for a feature is itself a named, recorded, revocable human decision, and each
auto-decision is attributed to that delegation and that admin — not to the model. Two binding
consequences: an auto-decision must always name the human who enabled it, and auto-enabled slots must
render visibly differently from individually-considered ones. Collapsing the two is how a stakeholder
graph quietly becomes a rubber stamp, which is the one thing this product cannot be.

**Rejected on the way:** letting the AI ratify as a persona in its own right (removes the accountable
human entirely); auto-on-by-default (defaults become the system); and timeout-consent, "silence becomes
approval after N days" — one of the shapes [#16](../vision/open-questions.md) named, rejected because it
converts inattention into approval.

**Open-question movement.** [#16](../vision/open-questions.md)'s **deadlock** half is answered; its
**budget** half — how many blocking edges one section may carry — remains the highest-priority open
question. [#1](../vision/open-questions.md) gains a **second revenue line**: the consultant service, which
is an operational commitment (staffing, qualification, and how much context a consultant must see —
that last one interacts with [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
and is flagged, not resolved) as much as a commercial one. The agent-catalog gap opened earlier today
narrows from "routing and triage" to **triage alone**, and stays unscheduled.

### Phases retired; work becomes a flat catalog of units (2026-08-28)

Stream: `agent-context`. Docs lane. Three ADRs and one new roadmap file.

**1. [ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md) — the
eight phases are retired as a plan.** They sat on **two orthogonal axes at once**: 0/1/2/3/4 SKU-shaped
(a customer-visible capability), B/C/D layer-shaped (a slab of platform under all of them). Neither axis
yields an independent unit, because every SKU needs a slab and every slab was sized to serve all the
SKUs — which is why Phase D absorbed four SKU phases' UI requirement, grew larger than 0, B and C
combined, and never acquired a cut line. Replaced by
[roadmap/unit-catalog.md](../roadmap/unit-catalog.md): **28 units, six navigational tracks, no order.**
Twenty-three are startable cold; five sit in four declared chains (`S1→S3→S6`, `D1→D4`, `D1+D2→D3`,
`D1→D5`), each chain's first link independently startable and independently valuable. Every unit answers the four-part separability test in
writing and states a done-condition as **a named command and its expected output**. Deliberate absence of
ordering is the point: [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
as amended says sign an org then build what it needs, and a pipeline cannot express that.
[Open question #20](../vision/open-questions.md) is **closed** — not with a cut line, but by dissolving
the container. Rejected: a cut line through Phase D; a Phase E for the document layer (how Phase D was
created); cutting by SKU only; one unit per ADR; splitting deploy packaging by cloud (ADR 0036 forbids
it — the split is by step). [implementation-plan.md](../roadmap/implementation-plan.md) and its eight
per-phase files are kept as the historical record of intent, marked superseded as a plan.

**2. [ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) —
no blocking-edge budget, and nothing resolves a decision on the org's behalf.** A section may carry as
many blocking edges as its structure implies; **a stale section is a legitimate steady state, not an
error**; the platform surfaces state and the organization acts on it. Not everything is ours to resolve —
the claim is *"we can tell you what your sign-off was signed against and whether that still holds"*, never
a claim to make anyone act. Rejected: hard caps, soft caps with warnings, edge expiry (timeout-consent in
another hat, already rejected by ADR 0038), and escalation ladders — the last as an accountability leak,
since routing a decision to a different human moves it off the person the sign-off will name. The
deadlock risk in [product-vision.md §7](../vision/product-vision.md) is accepted and controlled by
[ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) instead: an admin
chooses the blocking signatures per feature, so the count is a named human's choice, not a default.
[#16](../vision/open-questions.md) — the highest-priority open question in the model since 2026-08-27 —
is **closed**, and **staleness propagation becomes buildable** (unit D3), because there is no enforcement
branch left to design.

**3. [ADR 0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md) —
the Feature Dossier is the work object for an existing product; greenfield gets a vision section.** The
dossier is promoted from onboarding fixture to the general unit of work; ADR 0022's *build* scope is
untouched and generalising it is scheduled as units, not assumed. For a product with no code to derive
from, the org writes a **vision section** — intent for the thing that does not exist yet — and dossiers
are written from it. This is not the authored ideal
[ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) rejects: a
vision section is never scored against, and sections appear as `observed` as soon as they are derivable.
It fills a gap ADR 0034 left — nothing held intent before a product exists.
[#22](../vision/open-questions.md) is **closed**; units S2, S3 and P3 are dossier-scoped, and D5 is new
work no spec covers.

**Three status corrections, made with the user's approval, because the mapping was wrong without them.**
`specs/README.md` disagreed with the specs' own Status lines and the dated implementation logs:
**phase-3/05 is built** (2026-08-24) — the index and [CLAUDE.md](../../CLAUDE.md) §8 both still called it
*"the loop's missing feedback edge"*; **phase-3/04 is on hold**, not "not built", and its scheduler
blocker was built by phase-4/03 on 2026-08-25; and **phase-d/05's "nothing submits to the job queue"
blocker is closed** — three things now enqueue automatically, so the fleet view is no longer a surface
over an empty queue and is startable today. `phase-b/10` is likewise no longer "deferred": ADR 0037
passed its gate by decision. No ledger history was rewritten.

### 2026-08-29 — Unit P1 decisions closed; the anonymous local auth path is scheduled for removal

A Mode A session closed every decision for **unit P1 — retire the anonymous local auth path**, and
wrote its spec ([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md),
`tasks/01`–`03`). [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
retired `AGENT_MONITORING_AUTH_MODE=local` as a decision on 2026-08-27; the code never matched it. P1
is now buildable (Mode B).

- **The `local` mode is deleted outright**, not renamed. No runtime configuration will serve `/api/*`
  without a credential. Tests bypass auth with a FastAPI dependency override (test scaffolding, not a
  mode); auth-boundary tests mint a real credential.
- **P1's scope was widened to the full live cutover** of `app.vyomgrid.com` — the user chose to have
  P1 own IdP selection and stand-up, not just the code default. P1 is a multi-session spec now.
- **[ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) — Auth0
  is the identity provider for `app.vyomgrid.com`.** Supabase Auth, Entra ID and self-hosted Keycloak
  were the rejected alternatives. No code names Auth0; it is the configured OIDC value, and a customer
  self-hosting still brings their own issuer ([ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) D1).
- **[ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) —
  credential verification is local to the API; degraded mode fails closed.** No IdP call on the
  request path (a session cookie is a local HMAC check, a PAT a local DB lookup); on inability to
  verify, deny; no offline credential cache or action queue in any surface. This answers
  ADR 0032's item 3 for the auth boundary — the execution runtime's mid-run reporting resilience
  stays with unit P2.
- **Out of scope (confirmed):** the `agent-cli` → history-engine direct-DB run-write path. It never
  touches `/api/*`; carrying identity there is P2's concern.

### 2026-08-29 — Unit P1 built: `app.vyomgrid.com` is live on Auth0

phase-b/12's three task files are all built. The `local` no-login mode is gone from the code (task
01), the Auth0 `vyomgrid` tenant is stood up (task 02), and `app.vyomgrid.com` is cut over (task 03):
anonymous `/api/*` → `401`, `/auth/login` → Auth0, the inert `AGENT_MONITORING_AUTH_MODE` setting
removed from bicep and the live App Service. The `tenant_id="local"` backfill (VD8) was a no-op — the
prod DB was empty. **ADR 0032's item 1 is now shipped end to end.** The native-skill-runs-report half
remains unit P2.

### 2026-08-29 — Unit P2 decisions closed; native skill runs get a hosted-backend reporting path

A Mode A session closed every decision for **unit P2 — native skill runs reach run history**, wrote
[ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md), and
created its spec ([phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md),
`tasks/01`–`03`). This is the build half of what [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
decided (item 2) and of [open question #9](../vision/open-questions.md). P2 is now buildable (Mode B),
multi-session. Independent of P1 — the PAT machinery it reuses already shipped.

- **[ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
  — native runs report through a new authenticated `POST /api/runs` ingest endpoint**, bearer-PAT
  authenticated, server-stamping `initiated_by` (token owner) and `tenant_id` (token org). The subprocess
  path keeps its direct co-located DB write; only the native/un-co-located path needs HTTP.
- **Rejected: reuse `POST /api/jobs`.** A job is queued work the orchestrator dispatches; a native run
  already executed in a session we don't control. Fake terminal jobs would pollute `jobs` and the fleet
  view (P3) permanently, to save ~a day of endpoint code. The user weighed this explicitly.
- **Rejected: instrument the CLI helpers to write JSONL+SQLite locally** — on a laptop that writes to
  local disk, not the hosted backend; fails ADR 0032 for the hosted product.
- **Report once, when done.** `POST /api/runs` takes a terminal record; native runs get no live
  "running" state (avoids orphan rows when a developer reads the impact report and stops mid-skill).
- **The `agent-cli` reads `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` from the environment** (PAT
  minted from the web app's Settings screen, same credential as the VS Code extension). No `agent-cli
  login` in this unit.
- **Reporting is fail-open with a local spool** (`~/.agent-platform/spool/runs.jsonl`) and opportunistic
  replay on the next `report-run` call. **This is a deliberate departure from
  [ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)'s
  fail-closed posture, scoped to the execution runtime only** — the API's auth boundary is unchanged.
  Rationale: blocking a developer's local analysis on a network blip is the "won't forgive it twice"
  failure ADR 0032 warned about; the run is spooled and replayed, not lost.
- **Scope is presence + attribution only** (VD7). Cost / token / prompt-version stamping stays with
  phase-b/11 / unit P6. The ingest body can gain those fields later without a break.
- **Spec home: `phase-b/13`** — P2 inherits two phase-b specs; a new `track-p/` directory was rejected.


### 2026-08-29 — Unit S1 decisions closed; the org admin role is scheduled

A Mode A session closed every decision for **unit S1 — Roles & admin**, wrote
[ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
and rewrote [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) from
"❌ deferred" to a Mode B plan (`tasks/01`–`03`) scoped to S1 only. This is the consequence
[ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) named — an
admin role is a prerequisite for the stakeholder graph. **First link of chain S1 → S3 → S6.**

- **[ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
  — the org admin role gates configuration mutations and is the first substitute approver.**
  Binary `admin | member` as a `role` column on `org_members` (`CHECK`-constrained, `DEFAULT
  'member'`) — not a separate table, no `viewer`/`owner` tier. `platform_roles`
  ([ADR 0017](../decisions/0017-platform-admin-boundary-reserved-not-built.md)) stays untouched.
- **Admin gates org-configuration mutations only** — `POST invites`, the repo-connection routes,
  `PUT /api/orgs/{id}` (rename), and the new `PUT /api/orgs/{id}/members/{id}`. Every read, and
  **approval resolve/reject**, stay open to any member — who decides a given approval is unit S3's
  call, and S1 must not pre-empt it by making the inbox admin-only.
- **An org's first admin is its earliest-joined member** (= the creator, since `create_org` adds
  them first). The `0014` migration backfills `MIN(created_at)` per org. Prod DB is effectively
  empty, so the blast radius is nil. Backfilling *all* members to `admin` was rejected.
- **The last admin cannot be demoted or removed** (`409`). An admin may demote themselves while
  another admin remains.
- **"Builder" is a capability of the `admin` role, not a third enum value.** An admin may act as the
  **substitute decider** on an approval when the assigned decider is unavailable — attributed to the
  admin, flagged as a substitution. **Recorded only in S1** (no persona assignment exists yet);
  **S3/S6 build the flow.** It inserts as **tier 1b** in
  [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)'s
  coverage order: assigned human → admin substitute → paid consultant → admin-enabled auto. ADR 0038
  gets a pointer line; its consultant/auto tiers and accountability reasoning are unchanged.
- **Frontend scope is minimal:** `/me` gains the caller's `role` in the current org; the SPA hides
  the admin-only controls for a non-admin. No admin console — that overlaps S3's assignment surface.
- **Spec stays at `phase-b/10`, not renumbered.** Planned-scope items 3–8 (routing, SLA, escalation,
  extra notification channels, supervision console) keep their explicit trigger and are scheduled as
  units S2–S6.


### 2026-08-29 — Unit P6 decisions closed; cost, token & prompt-version telemetry is scheduled

A Mode A session closed every decision for **unit P6 — cost, token & prompt-version telemetry**, wrote
[ADR 0046](../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md),
and rewrote [phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) from
"❌ deferred" to a Mode B plan (`tasks/01`–`03`, 11 Verified Decisions). This closes gaps 1 and 2 of the
2026-08-10 Phase B review and is the data prerequisite for any eval work beyond fixture replay.

- **[ADR 0046](../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)
  — what v1 captures, and the gaps it leaves deliberate.**
- **Coverage by engine:** SDK-engine runs get real `cost_usd` + token counts from `ResultMessage`;
  legacy-engine runs (Fireworks/OpenAI/Anthropic HTTP) get **token counts only, `cost_usd` null** — no
  per-model USD rate table in this unit (a standing maintenance chore for a pre-customer product; token
  counts already answer the cheap-model-vs-Claude question). Native-skill runs get null for both. **All
  three nulls are recorded as intentional** — a consumer reads `cost_usd is None` as "not captured",
  never "$0". A rate table is a later unit if a customer needs dollar-accurate cross-vendor numbers.
- **Usage crosses the `LLMClient` seam via a side-channel attribute** (`client.last_usage: LLMUsage`),
  **not** a `call() -> str` return-type change. K1 seam, hence the ADR. Rejected: `call() -> {text,
  usage}` — cleaner shape, but rewrites every agent + call site + test at once, against the
  never-break-a-run rule for a v1 telemetry add. The side-channel is additive; code that ignores it is
  unchanged. Multi-call runs **accumulate** usage onto the `ContextBus`.
- **One prompt-version hash per run** = `sha256:` + 16 hex of the **effective** prompt (override-or-
  packaged `system.md` + appended detection-mode block + resolved `user_template.md`) of the run's
  **primary reasoning agent**. Computed in the agent just before the LLM call; last writer wins and the
  primary agent runs last, so no action→agent map is needed. **Hash only** — no prompt registry to
  resolve it back to text (a later unit); per-agent effective prompts are already in the `ContextBus`
  snapshot. Rejected: full prompt text on every row, per-agent hash map on the row.
- **Schema:** four additive **nullable** columns on `runs` (both backends) + `AgentRunRecord` +
  `ContextBus`; one Alembic revision `0015`, no backfill; dual-write stays best-effort (never break a
  run). `POST /api/runs` gains three **optional** cost/token passthrough fields now (no `prompt_hash`)
  so a future native mechanism needs no endpoint change — consistent with ADR 0044 §5.
- **UI v1:** `RunDetail.tsx` shows per-run cost / tokens / prompt hash; `GET /api/stats` gains
  `total_cost_usd` (NULLs skipped, `None` not `0.0` when all-null), surfaced as a compact total-spend
  figure on the Activity view.
- **Out of scope, triggers kept:** the Agent Evaluation Engine (scope item 6) and the
  Fireworks-vs-Claude side-by-side (item 7). This unit delivers the data they need and nothing that
  consumes it beyond display + one aggregate.
- **Spec home: `phase-b/11`** — unit P6, track P. Not renumbered.

### 2026-08-29 — Unit S2 decisions closed; `assigned_to` and the per-person approval queue is scheduled

A Mode A session closed all four decisions for **unit S2 — `assigned_to` and the per-person decision
queue** and wrote [phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md)
(one task file, `tasks/01`, Mode B ready). No new ADR — every call was implementation-shaped, closed
against ADR 0035 (which requires the field) and ADR 0040 (which scopes it to dossiers), not a new
product-shape decision.

- **Scope: the three dossier persona gates only** (`feature_scope`/`feature_spec`/`test_coverage`).
  `code_correction_patch` and the other non-dossier types have no persona and no claim map to resolve
  an assignee from, and stay globally visible exactly as today — consistent with ADR 0040's "S2 is
  dossier-scoped, not run-scoped."
- **`assigned_to` is a stored column** on `approvals` (nullable, no hard FK — matches `resolved_by`'s
  pattern), written at gate-creation time from the dossier's existing `claims_json` and backfilled on
  `POST /api/dossiers/{id}/claim` for any pending gate whose persona was just claimed. A join-at-read
  design was considered and rejected: a stored column is the shape `expires_at`/`supersedes` will need
  too if those units are ever scheduled, and a join would have to be unwound to add them.
- **`GET /api/approvals?assigned_to=` honors only the literal `me`**, resolved against the caller's own
  `identity.user_id`. An admin/oversight view of another user's queue is deliberately deferred — it
  would need its own authorization decision (who may view whose queue) that this unit's own
  done-condition doesn't require answering.
- **No SPA change in this unit.** `Approvals.tsx` is untouched; this is an API/store-only vertical
  slice. A "my queue" toggle is a follow-on task against this same API, not a reason to widen this one.
- **Spec home: `phase-b/14`** — unit S2, track S. Not renumbered.


### 2026-08-29 — Unit D1 decisions closed; the baseline object & `Section` entity are scheduled

A Mode A session closed every decision for **unit D1 — the baseline object and the `Section` entity**,
wrote [ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
and created spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
(`spec-plan.md` + `tasks/01`–`02`, 8 Verified Decisions). D1 is the **first link of three
document-layer chains** — D1→D3 (staleness propagation), D1→D4 (release sign-off), D1→D5 (greenfield
vision section) — so this unblocks the after-the-code half of [product-vision.md §6](../vision/product-vision.md).

- **[ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  closes [ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)'s
  three "deliberately not decided" items.**
- **Version grain is per-section.** Each `baseline_sections` row has its own monotonic integer
  `version`; `ratified_against_version` points at a section version. No whole-baseline version in this
  unit (additive later if D4 needs a snapshot). Rejected: one baseline-wide version — it would make
  every section write look like it staled every ratification, forcing D3 to diff for real impact.
- **A version bumps iff the normalized section text changed** (`sha256` delta). No semantic
  materiality threshold, no agent judgement on the signature trust path (ADR 0006 / ADR 0035).
  Identical re-derivation is a no-op. This is ADR 0034 Q2's answer: *"material" = the text is
  different.*
- **Ratification is section-by-section, on demand, never forced by derivation.** Agent-derived
  sections are `observed`; a human signs one section and the signature records its version. There is
  no "ratify the baseline" moment — that is the documentation project ADR 0034 ruled out. Reuses
  `approvals` (new `section_ratification` gate type, A5/A7); the per-stakeholder queue is unit S2.
- **Coverage = sections a built agent derives.** 01/03/12 at onboarding (Product Understanding,
  deterministic, repo-only), 11 + 10 on the first dossier/PR run (Change Impact + Incident Learning;
  Feature Build evidence). Sections 02/04/05/06/07/08/09 get **no row** until a drafting agent exists —
  no placeholder rows, no third status. Partial is the normal state.
- **Stored hosted-side as derived arc42 prose**, written only via a runtime→backend ingest call
  (`agent-cli report-baseline` → `POST /api/baseline/sections`, PAT-auth, fail-open-spooled — ADR 0044
  style). The backend receives and stores; it never computes (ADR 0015). Review-note guard against
  pasted source in section text.
- **D1 does nothing about staleness.** A `version` past a `ratified_against_version` is left sitting;
  computing/rendering/routing that is unit D3. No queue, no notification, no auto-clear (ADR 0039).
- **Scope kept tight:** D1 builds the baseline side + a read API + a minimal SPA panel. The dossier
  keeps `dossiers.sections_json` untouched; wiring a dossier amendment to a baseline row is a
  follow-on unit.
- **Schema:** new `baseline_sections` table (both backends), Alembic **`0016`** (`0015` reserved by
  P6 / `phase-b/11`), additive, no backfill.
- **Spec home: `phase-d/10`** — unit D1, track D. New spec; phases are retired, specs never
  renumbered. Extends `phase-d/06`.

### 2026-08-29 — Unit D1 (`phase-d/10`) partially built; step 6 sent back to Mode A

`tasks/01` **steps 1–5 are built and verified** (Mode B session): the `baseline_sections` table
(Alembic `0017`, rebased onto P6's `0016` which landed concurrently), the deterministic
normalization + `sha256` content-hash helper, the store fns on both backends, the PAT-authenticated
`POST /api/baseline/sections` ingest, and `agent-cli report-baseline` (fail-open, own spool file).
`uv run pytest` 140 → 142 (the two named tests), no regressions.

**Step 6 is blocked and needs a Mode A decision session.** The spec's *Existing System Fit* and
`tasks/01` step 6 assume "Product Understanding drafts sections 01/03/12" as arc42 prose that
`report-baseline` ships. It does not: `ProductUnderstandingAgent.execute` produces a structured
`ProductUnderstandingContext` (edges/endpoints/entities/rules/blast-radius), and the dossier flow
only flips `sections_json` status strings — nothing anywhere renders per-section arc42 prose. So
`baseline_sections.text` has no defined source. **Open question for Mode A:** what is the
deterministic arc42-section-derivation contract (01/03/12 at onboarding; 11/10 on a dossier run) —
an ADR 0047 amendment or a new decisions-required row. Until it closes, step 6 + all of `tasks/02`
(11/10 derivation, the `section_ratification` gate + guard, read API, SPA) stay unbuilt. The ingest
infrastructure is in place with no caller.

### 2026-08-29 — Unit D1 step 6 reopened decision closed ([ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md))

A Mode A session answered "what produces `baseline_sections.text`", wrote
[ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
added Verified Decisions **D9–D12** to spec `phase-d/10`, and rewrote its task files
(`tasks/03` new + first to build, `tasks/01` step 6 → 6a, `tasks/02` step 6 → 6b). D1 is buildable
again.

- **No agent emits arc42 prose** — confirmed against the code (`ProductUnderstandingAgent` is
  deterministic/no-LLM; Change Impact emits one free-form narrative; the dossier flow only flips
  status strings). Section text is drafted by a **thin `BaselineDeriver` helper** in the runtime
  (`agent_core/baseline_deriver.py`) that takes an `LLMClient` + per-section prompt templates. Not a
  seventh agent, no capability card. ADR 0006 permits this — narrative is the LLM's job.
- **Input-gated drafting** kills the churn ADR 0047 §2 rejected: a deterministic per-section input
  document (assembled from the loop agents' outputs) → `input_digest = sha256(canonical_json + "\n" +
  prompt_version)`. Runtime skips the LLM call on a `GET /api/baseline/sections/digest` match;
  backend `upsert_baseline_section` no-ops on a stored `input_digest` match. An unchanged re-index
  makes **zero** LLM calls and bumps **no** version. `baseline_sections.input_digest` is a new
  nullable column (additive migration; `0017` shipped without it).
- **`agent-cli onboard-repo` now requires LLM credentials** — the derive step hard-fails without a
  model (like `cmd_open_dossier` for section 11). Deliberate change: onboarding is LLM-free today,
  and the user's call is that a "successful" onboard with a silently empty baseline is the worse
  state. ADR 0047 §4's coverage table is unchanged.
- **Recorded gap (user-requested review):** hosted onboarding (`RepoOnboarder.run`) makes **no LLM
  call at all** today — it clones, maps deterministically, and only *checks* for a `product-rules.md`.
  The LLM product-constitution generator (`generate_product_constitution`) is stranded in
  `scripts/bootstrap_repo.py` (Phase 0 guinea-pig pipeline), never wired into hosted onboarding. A
  real customer org onboarding gets nothing generated. ADR 0048 wires the *baseline* derivation in;
  wiring the product-constitution generation (and any later LLM-backed onboarding derivation —
  glossary enrichment, section 02/04 drafts once those agents exist) is a **separate open unit**,
  now logged in [not-built.md](not-built.md).
- **Scope:** stays inside `phase-d/10` (D12) — the schema/ingest/CLI half is already built and
  verified; splitting a dependent unit would strand it.

### 2026-08-29 — Runbook correction: P4 (`phase-d/08`) was already built

`runbook.md` §1 "Ready to build now" listed **P4 / `phase-d/08` `tasks/02`** (digest scheduler, PR
rejection write-back, notification-preferences UI) as pending. It is not — both task files were
built and verified **2026-08-24** (see `phase-d-implementation-log.md`, the two 2026-08-24
`phase-d/08` entries; `spec-plan.md` Status: "✅ `tasks/01` and `tasks/02` done and verified —
spec complete for v1 scope"). Runbook updated: P4 row removed from §1, added to §3 (already done).
§1 now carries only **P6 / `phase-b/11`** (`tasks/02` then `tasks/03`) as ready-to-build Mode B.
No code touched.

### 2026-08-29 — Unit P6 (`phase-b/11`) fully built

All three task files done and verified in two Mode B sessions:

- **`tasks/01`** (schema + record plumbing) — `runs.cost_usd`/`input_tokens`/`output_tokens`/`prompt_hash`
  nullable columns, Alembic `0016`, `LLMUsage` + `ContextBus` totals + `finish_run_record` wiring.
- **`tasks/02`** (capture at the engines) — `last_usage` populated in `ClaudeAgentSDKClient` (from the
  non-error `ResultMessage`) and `UnifiedLLMClient` (each provider's `usage` block, cost null);
  `effective_prompt_hash` helper; the four LLM-calling primary agents stamp `context.prompt_hash` and
  accumulate usage. Product Understanding is deterministic (no LLM call) and PR-review delegates, so
  neither has a call site — both are no-ops, recorded as deviations from VD7/VD8's wording, not
  reopenings.
- **`tasks/03`** (surfaces) — `RunIngestRequest` optional `cost_usd`/`input_tokens`/`output_tokens`
  passthrough; `GET /api/stats.total_cost_usd` = `SUM(cost_usd)` (NULLs skipped, `null` when all-NULL)
  on both backends; `RunDetail.tsx` cost/token/prompt-hash line; `Activity.tsx` "Total spend" header
  figure. `Run` + `Stats` TS types extended; `tsc --noEmit` clean.

`uv run pytest` **142 → 142** across all three (new tests declined per K7; verified with scratch
scripts + isolated structural checks). **One item still owed:** a live-model end-to-end run to confirm
non-null `cost_usd`/`tokens`/`prompt_hash` reach `GET /api/runs/{id}` — no SDK/provider credentials in
the build environment; engine capture, agent wiring and the record path are each verified separately.
`runbook.md` §1 is now empty of ready-to-build Mode B work; next is a Mode A session (D1 step 6, P3,
or P5).

### 2026-08-29 — Units P3 / P5 (and P4) reconciled: all of Phase D 01–09 is built

Routed into a Mode A decision session for **unit P3** (`phase-d/05`, Command Center fleet view) off
`runbook.md` §2. Recon found there is **no Mode A work**: `phase-d/05`'s decisions closed 2026-08-24
(D2 = SSE, D3 = defer mid-run feedback; no new ADR), `tasks/01` + `tasks/02` were built 2026-08-24,
and the four live-browser Evaluation Criteria were verified 2026-08-26 via bootstrapped Playwright.
The spec-plan Status line and `phase-d-implementation-log.md` both said so; `specs/README.md`,
`runbook.md`, `unit-catalog.md`, `CLAUDE.md` §2.4/§8, `not-built.md` and
`roadmap/phase-d-product-surfaces.md` had not caught up.

The same stale-ledger defect covered **P5** (`phase-d/09`, session & org context memory — built and
verified 2026-08-24, Verified Decisions D1–D6, `AGENT_REPO_ROOT` seam settled mid-build) and **P4**
(`phase-d/08` `tasks/02` — digest scheduler + PR rejection write-back + preferences UI, built and
verified 2026-08-24; the previous entry above had already flagged P4).

**No code, no ADRs, no spec/tasks written** — this was a docs-lane reconciliation. Files updated to
match the spec Status lines and the implementation log:

- `docs/constitution/specs/README.md` — rows 05, 08, 09 flipped to ✅; the phase-D intro paragraph
  now says only D1 (`phase-d/10`) has work left.
- `runbook.md` — P3 and P5 removed from §2 Tier 1, added to §3 (already done); P4 row already there;
  top "Updated" note rewritten.
- `docs/roadmap/unit-catalog.md` — P3/P4/P5 sections marked ✅ BUILT with evidence; the three
  spec→unit table rows flipped.
- `CLAUDE.md` §2.4 (Mode B pointer is now `phase-d/10`; P3/P5 no longer listed as Mode A) and §8
  ("Not built" list — phase-d/05/08/09 removed).
- `docs/status/not-built.md` — the four phase-d rows struck through.
- `docs/roadmap/phase-d-product-surfaces.md` — retitled, status banner added, stale
  "What is buildable (2026-08-23)" table replaced with the historical note.

**Where the next session starts:** the only open Phase D work is **D1 / `phase-d/10`** — Mode B,
`tasks/01` step 6a next (`runbook.md` §1). For a fresh Mode A session, pick from `runbook.md` §2
(S3, R2, or Tier 2) — P3 and P5 are no longer candidates.

### 2026-08-29 — Unit P5 (`phase-d/09`) reopened and closed: the session machinery gets a trigger ([ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md))

The reconciliation entry above marked P5 built-and-done. It was half right. `tasks/01` + `tasks/02`
(session entity, deterministic digest writer, bridge indexing, retrieval into Product Understanding,
Sessions UI, review flow) were built and verified 2026-08-24 — **but nothing opens a session.**
`open_session` is called only from tests; both `phase-d/09` implementation-log entries flagged this
explicitly as *"genuinely unscoped by this spec, not deferred by choice."* D1 named the session
*boundary* ("explicit, not a timer") but never the *surface*. This is the same shape as `phase-d/10`
D1 step 6 — built ingest infrastructure with no caller — and it got the same treatment: a Mode A
session, not a "mark it done" reconciliation.

**Decided (ADR 0049, product-shape; Verified Decisions D7–D10 on the spec):**

- **D7 — a session is bound 1:1 to a Feature Dossier.** Opens in `api_open_dossier` alongside
  `create_dossier`; closes on the dossier-close path (the Business-Stakeholder go/no-go gate).
  `sessions` gains a nullable unique `dossier_id`. This *is* the explicit human act D1 required — a
  dossier is opened deliberately — and it rides an object that already has an open/close lifecycle
  and already spans runs. Rejected: a standalone "Start session" control (new concept to manage; a
  forgotten-open session produces nothing) and auto-open-per-repo (revives the inactivity heuristic
  D1 pushed away; spans unrelated work). User chose the dossier binding from four options.
- **D8 — `session_runs` = the dossier's runs.** One or two in v1 (the `open-dossier` sequencing run,
  plus a section-10 Feature Build run when present). Thin, but carries what a run record does not
  (ratified sections, who ratified, closing-gate outcome). Multi-run/multi-dossier sessions deferred.
- **D9 — the digest is a two-stage write.** Stage 1: the existing deterministic `render_digest`,
  synchronously in the close path — a digest exists the instant a dossier closes, close never blocks
  on or fails because of it. Stage 2: an async `write-session-digest` job (run as `agent-cli` by the
  orchestrator, per ADR 0015 — no LLM call on the hosted request path) that assembles a deterministic
  input document, computes an `input_digest`, **no-ops on a match** (zero LLM calls on an unchanged
  re-close — the ADR 0048 §2 churn gate), else LLM-redrafts the four narrative sections and PATCHes
  the digest back (`reviewed` stays false). **Fail-open** — no credentials / job failure leaves the
  Stage-1 digest, deliberately unlike ADR 0048 §4's hard-fail for onboarding (a close is a
  mid-review user action, not provisioning). The user asked for exactly this hybrid: a deterministic
  gate *plus* an LLM pass, because the template mis-summarises in both directions.
- **D10 — the `AGENT_REPO_ROOT` single-repo seam stays** the v1 limit (implementation-shape, no ADR).
  A per-org repo-root resolver is a separate unit if a multi-repo hosted deployment needs one.

**Output:** ADR 0049, Verified Decisions D7–D10 + updated Status/Start-here/Risks/Implementation
Plan/Success Criteria in `phase-d/09/spec-plan.md`, new `tasks/03`. Reconciled: `specs/README.md`
(row 09 + the phase-D intro), `unit-catalog.md` (P5 entry + spec table), `not-built.md`, `CLAUDE.md`
(§2.4 area + §8), `runbook.md` (P5 → §1 Mode B), `decisions-required.md`. **No code** (Mode A / N17).
`pytest` not run — no code change; the working tree already carries another session's uncommitted
`phase-d/10` step-6a + P6 work.

**Where the next session starts:** `phase-d/09` `tasks/03` is Mode B (buildable). Also open:
`phase-d/10` `tasks/02` (D1). Neither is scheduled ahead of a signed org's requirement (ADR 0033 as
amended).

### 2026-08-29 — Authority docs reconciled to the 2026-08-29 implementation logs (`/product-change`, no code)

A docs-lane pass to bring the summary/authority docs level with the day's phase-b and phase-d
implementation-log entries — no decisions, all observation; every decision already lives in its ADR
(0042–0049).

- **Built and verified 2026-08-29:** **P1** (`phase-b/12` — anonymous local auth path retired, Auth0,
  `app.vyomgrid.com` cut over); **P2** (`phase-b/13` — native skill runs report via `POST /api/runs`
  + `agent-cli report-run`, plugin `0.5.0`); **S1** (`phase-b/10` — binary `admin｜member` on
  `org_members`, migration `0014`, admin-gated config routes, `/me` role, SPA gating; `137 passed`);
  **S2** (`phase-b/14` — `approvals.assigned_to`, migration `0015`, `GET /api/approvals?assigned_to=me`,
  no SPA change; `140 passed`); **P6** (`phase-b/11` — cost/token/prompt-version telemetry, Alembic
  `0016`; `142 passed`; one live-model run still owed).
- **D1 (`phase-d/10`):** `tasks/03` (`BaselineDeriver` + `input_digest` input-gate, Alembic
  `0017`/`0018`, ADRs 0047 + 0048) and `tasks/01` (schema, store, `POST /api/baseline/sections`,
  `agent-cli report-baseline`, **incl. step 6a — onboarding derives arc42 sections 01/03/12 with the
  D11 LLM-config hard-fail**) built and verified — `144 passed`. **`tasks/02` is the one open D1
  task** (dossier derivation of 11/10, the `section_ratification` gate + invariant guard, the two
  baseline read routes, the SPA "Baseline" panel), Mode B.
- **P5 (`phase-d/09`):** `tasks/03` is under active development in a separate session as of today.

**Reconciled:** `CLAUDE.md` §2.4 + §8, `docs/constitution/specs/README.md` (Phase D intro + rows 09
and 10, plus the "Last reviewed" line), `docs/roadmap/unit-catalog.md` (header note, D1 entry, P5
entry, spec-mapping rows). **No code** (Mode A / N17). `pytest` not run — no code change.

### 2026-08-29 — Unit S3 (persona slot assignment) — Mode A decisions closed ([ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md))

Second link of the S1→S3→S6 chain. S1 (`phase-b/10`) shipped the `admin｜member` role, so the
prerequisite for admin assignment is met. Seven decisions closed, all on the recommended option:

1. **Storage** — reuse `dossiers.claims_json`; only the writer route changes
   (`POST /api/dossiers/{id}/assignments`, admin-only, replaces `POST .../claim`). No migration, no
   new table — the first Track-S unit with no schema change. A `dossier_persona_assignments` table
   was rejected.
2. **Claim path deleted, not deprecated** — route, `DossierClaimRequest`, `claimDossierPersona`, and
   the `Dossier.tsx` claim buttons all removed (ADR 0037 supersedes the mechanism; prod DB empty).
3. **S3 ships a minimal SPA change** (unlike S2) — the `Dossier.tsx` claim row becomes an admin-only
   assignee `<select>` from `GET /api/orgs/{id}/members`; non-admins see it read-only.
4. **Tier-1b admin substitute is built here** — `_require_assigned_or_substitute` admits the assignee
   **or** any org admin, on any dossier gate. **Unenforced** (admin self-certifies; matches ADR 0039
   "surfaced not enforced"). This is the flow phase-b/10 VD8 / ADR 0045 §5 assigned to S3.
5. **Substitution flagged by inference** — `resolved_by` is an admin and `!= assigned_to` ⇒ render
   "(substitute)". No new `approvals` column (phase-b/14's no-`decided_by` precedent).
6. **Persona eligibility on user profiles** (ADR 0037) — **deferred**; admin assigns any org member.
7. **Third-party delegation** (ADR 0037 "grant decision rights to a specific other person") —
   **deferred**; the tier-1b admin substitute already covers "assigned person absent".

**Recorded:** [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md);
new spec `docs/constitution/specs/phase-b/15-persona-slot-assignment/` (spec-plan + `tasks/01`, `tasks/02`);
`specs/README.md` row 15; `unit-catalog.md` S3 status; `runbook.md` §1/§2. **No code** (Mode A / N17).
`pytest` not run.

**Where the next session starts:** `phase-b/15` `tasks/01` is Mode B (backend). Also open: `phase-d/10`
`tasks/02` (D1), `phase-d/09` `tasks/03` (P5, in flight elsewhere). None is scheduled ahead of a
signed org's requirement (ADR 0033 as amended).

---

### 2026-08-29 — Unit D1 (`phase-d/10`) complete: the Baseline Object ships (Mode B, `tasks/02`)

`tasks/02` built and verified — the last unbuilt task of unit D1. `cmd_open_dossier` now derives
`baseline_sections` rows 11 and 10 from the Change Impact + Incident Learning / Feature Build outputs
it already produces (input-gated `BaselineDeriver`, best-effort). The `section_ratification`
`approvals` gate type is added at the app level (no migration — the type set isn't schema-enforced):
`POST /api/baseline/sections/{id}/ratification` opens it against a section's current `version`, and
`api._approve_section_ratification` is the **only** path that writes `status='ratified'` (via
`db.ratify_baseline_section`), refusing with `409` if the version moved since the gate opened — a hard
refuse, no staleness behaviour (that's D3). `upsert_baseline_section` gains a `status` guard that
raises; its test ships. Read routes `GET /api/orgs/{id}/repos/{repo_id}/baseline[/{arc42_section}]`
(org-scoped) and a display-only `Settings.tsx::BaselinePanel`. `uv run pytest` 144 → **145**.
Postgres store branches and live-model derivation are dialect-neutral / stub-verified only.

**Unit D1 is complete** — all three task files (`tasks/03`, `tasks/01` incl. step 6a, `tasks/02`)
built and verified 2026-08-29 (ADRs 0047 + 0048). D1 unblocks **D3** (staleness propagation now has
its trigger: a `baseline_sections.version` past a `ratified_against_version`), **D4** (release
sign-off has the ratification mechanism), and **D5**.

**Where the next session starts:** `phase-d/09` `tasks/03` (P5, may still be in flight elsewhere);
`phase-b/15` `tasks/01`/`02` (S3). D2 (correspondence edges) is Mode A, unblocked, and the natural
next document-layer step.
