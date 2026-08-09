# Current Implementation — Phase 0

Maps [specs/phase-0/](../specs/phase-0/) to what is built today. Diagram scope follows [flow-charts.md](flow-charts.md) (Tier A + B + C items for Phase 0–1). Detailed runnability: [specs/phase-0/implementation-status.md](../specs/phase-0/implementation-status.md).

**Mermaid sources:** [docs/diagrams/](diagrams/README.md) — start with [**00-implemented-execution-detailed.mmd**](diagrams/00-implemented-execution-detailed.mmd) for the full executed flow

**Legend:** ✅ implemented & runnable locally · ⚠️ code-complete, needs live env · ⬜ not started

---

## Direction: Claude Code ecosystem wedge (current priority)

Distribution is changing from "GitHub Action / Azure Functions SaaS" (Model A/B below) to a **Claude Code skill/plugin ecosystem**: agents run on the Claude Agent SDK, ship as installable Claude Code skills, and reach developers where they already work — no dashboard, multi-tenant billing, or hosted orchestration required to prove the concept. The dashboard/orchestration/governance platform (`agent_monitoring/`, `agent_human/`) remains the longer-term direction once this wedge has real users, not a prerequisite for it.

**Why this wedge, not the broader platform first:** the ~20-agent platform vision (`objective.md`) competes head-on with well-funded incumbents (Devin, Cursor, Sourcegraph, CodeRabbit) on their strongest ground. The differentiated, less-crowded angle is the governance/audit/learning loop — an agent set that connects past incidents to future changes — which none of those tools do. That loop is also the cheapest to prove: it needs no autonomous multi-step code generation, no hosted multi-tenant infra, and reuses code that already exists in this repo.

**The four-agent closed loop** (supersedes the Phase 1 → Phase 3 ordering in [implementation-plan.md](implementation-plan.md) for near-term work — Feature Planning/Build stays deferred):

1. **Product Understanding** — repo knowledge substrate. Already has code (`agent_core/agents/product_understanding.py`) and a graph engine to build on (`tools/graphify/`, `scripts/graphify_to_codebase_map.py`).
2. **Change Impact Analysis** — blast-radius prediction on a PR diff. Already has code (`agent_core/agents/change_impact.py`).
3. **Incident Learning** — new. Ingests postmortems, correlates root cause back to the responsible commit/PR via git history, and feeds Change Impact Analysis so it can cite past incidents on future PRs that touch the same code.
4. **Code Correction** — new. When Change Impact Analysis flags a risky change against a past incident, proposes the safeguard/fix as a PR rather than only warning.

**Demo hook:** *"This touches the payment retry logic. Last time this changed, it caused a 3-hour outage (Nov 2024, [postmortem link]). Recommended: add an idempotency test before merge."* — followed by Code Correction opening a PR with that test.

Deferred out of this wedge deliberately: PR Review Agent (redundant with Change Impact's own PR comments for now), Feature Planning/Build (most crowded ground, highest reliability risk for a solo build), and all architecture/quality agents (Backend/Frontend/DB/DevOps/Infra — commoditized, linter-adjacent).

### Connectors required for the closed loop

| Connector | Used by | Status | Notes |
|-----------|---------|--------|-------|
| GitHub API — PR diff read, PR comments, status checks | Change Impact, Code Correction | ✅ have | `agent_core/integrations/github_api.py`, `github_pr.py` |
| GitHub App auth | All GitHub-facing agents | ✅ have | `agent_core/integrations/github_app.py` |
| Git log/blame/diff (local) | Product Understanding, Incident Learning | ✅ have | `agent_core/git_context.py` |
| Codebase knowledge graph | Product Understanding | ✅ have | `tools/graphify/`, `scripts/graphify_to_codebase_map.py`, `codebase-map.json` |
| Claude Agent SDK (agent runtime) | All four agents | ✅ have | `agent_core/models/agent_sdk_client.py` (`ClaudeAgentSDKClient`) implements the same `LLMClient` protocol (`agent_core/models/client.py`) as the legacy `UnifiedLLMClient`, backed by `claude_agent_sdk.query()` (spawns the `claude` CLI, single-shot/tool-free calls). `agent_core/cli_config.py::load_config` now defaults every `agent-cli` command to this engine; `AGENT_LLM_PROVIDER=fireworks/openai/anthropic` (or `llm.provider` in `config/local.json`) opts back into the legacy direct-HTTP `UnifiedLLMClient`. All four agents (`BaseAgent` subclasses) take the protocol type, so either engine is a drop-in swap via config alone — no agent code depends on a concrete client class. |
| Claude Code plugin (`.claude-plugin/plugin.json` + `skills/`) | All four agents | ⚠️ partial | `claude_plugin/` now has all four skills (`product-understanding`, `change-impact`, `incident-learning`, `code-correction`) wrapping existing agent code, which itself now runs on the Claude Agent SDK by default (see the row above). `change-impact`/`code-correction` still shell out to `agent-cli` as a subprocess rather than calling the agents natively via the SDK's tool/subagent primitives, and the plugin is not yet published/installed anywhere real. **Correction:** the vendored `tools/graphify/graphify/skill.md` is *not* a valid reference — it has no `plugin.json`/`.claude-plugin/`, so it isn't packaged as an installable plugin, only a loose skill file. Its `SKILL.md` frontmatter format is still a fine content reference; the packaging around it is not. |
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
| Documentation / knowledge sources | Confluence, Notion, Google Docs/Drive, SharePoint | Product Understanding, Constitution Management | ⬜ not started | Product Understanding and the constitution only read local markdown (`constitution/product/product-rules.md`) in the repo today. No connector pulls specs/ADRs from where teams actually keep them. `product-understanding-agent.md` names "docs" as a future ingestion source but nothing implements it. |
| Incident / observability sources | PagerDuty, Opsgenie, Azure Monitor, Sentry, Datadog | Incident Learning | ⬜ deferred | Incident Learning only reads local `incidents/*.md`; live ingestion is intentionally deferred until a customer needs it (see connectors table above). |
| Ticketing / project management | Jira, Azure DevOps Boards, Linear | Code Correction (PR↔ticket linkage), Feature Planning (deferred agent) | ⬜ not started | Code Correction's PRs currently have no link back to a ticket/issue. |
| Notification / approval routing | Slack, Teams, email | Agent Human Platform (approval inbox) | ⬜ not started | `agent_human/` is `__init__.py` only. A Code Correction PR today is approved/rejected as an ordinary GitHub PR — no routing, no SLA tracking, no audit beyond GitHub's own history. |
| Secrets management | Vault, AWS Secrets Manager, Azure Key Vault | All GitHub-App/LLM-key-holding agents | ⬜ not started | Currently env vars + `config/local.json` + a GitHub App private key on disk. Acceptable for solo-dev/wedge use, a real gap once multi-tenant. |
| Sandboxed test execution | Container/VM isolation for `--test-command` | Code Correction | ⬜ not started | `code-correction-agent.md`'s checklist calls for a "sandbox test runner"; what's implemented runs the test command directly in the live repo checkout on a branch, not in an isolated environment. Fine for a solo repo, a real risk once an LLM-authored patch's test command runs with full local privileges against untrusted diffs. |

### Backend / UI — does not exist yet

Everything today is CLI (`agent-cli ...`) or Claude Code skills; there is no server, API, or
dashboard on top of any of it. This is a deliberate wedge decision (see "Direction" above —
"no dashboard... required to prove the concept"), not an oversight, but the concrete gap is:

- `agent_human/` — `__init__.py` only. No approval inbox, no escalation router, no
  supervision console, no RBAC. A Code Correction PR is approved/rejected as an ordinary
  GitHub PR today; there is no in-house approval workflow layered on top.
- `agent_monitoring/` — `history.py` only (an append-only JSONL audit log via
  `AgentHistoryEngine`). Nothing reads it back — no API, no UI, no query layer. Seeing what
  an agent did means opening the JSONL file directly.
- No way to browse past incidents, the context bus, or a Change Impact / Code Correction run
  without reading raw JSON/Markdown output from the CLI.

Full specs for what these would eventually become: [agent-human-platform.md](components/agent-human-platform.md), [agent-monitoring-platform.md](components/agent-monitoring-platform.md).

### Claude Code plugin structure

The wedge ships as **one plugin containing four skills** (one per agent), not four separate plugins — they share context (Product Understanding feeds the other three) and should install/version together.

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
│   └── code-correction/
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
| Claude Agent SDK integration for the loop | **✅ Done** — `agent_core`'s LLM engine defaults to the Claude Agent SDK (see connectors table above). Still open: `change-impact`/`code-correction` skills invoke it via an `agent-cli` subprocess rather than calling agents natively through the SDK's own tool/subagent primitives — a packaging change, not a capability gap. |
| Alternate git providers, doc/knowledge sources (Confluence/Notion/etc.), ticketing, notifications, secrets management, sandboxed test execution | Not started — see "Connectors not yet built" above |
| Backend / UI (approval inbox, supervision console, run history viewer) | Not started — see "Backend / UI — does not exist yet" above |
| VS Code extension (Case 2 IDE path) | Deferred — Phase 1 Spec 08 |
| AWS Lambda / GCP adapters | Deferred — Phase 1 Spec 09 |
| Orchestrator + evaluation engine | Deferred — grows out of the wedge once it has real users, not a prerequisite |
| Multi-tenant production registry | Deferred — Spec 10 |
| Feature Planning / Build (Cases 4–5) | Deferred — Phase 2, deliberately excluded from the wedge (most crowded ground, highest solo-build risk) |
| Tenant + platform human inboxes | Deferred — Platform 3, tracked in detail under "Backend / UI" above |

See [implementation-plan.md](implementation-plan.md) for the full phase roadmap (still the longer-term SaaS reference; the wedge above reorders near-term priority within it).
