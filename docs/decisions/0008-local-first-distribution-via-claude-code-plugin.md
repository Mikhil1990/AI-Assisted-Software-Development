# 0008. Local-first distribution via Claude Code plugin; cloud is a target, not a prerequisite

**Status:** Accepted (retrofitted 2026-08-22; decided incrementally from 2026-08-10) — **Amended by [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md):** the plugin is Claude Code only. "`agent_core` never assumes a Claude Code caller" still binds the server side. Also amended by [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md): no account-free local use.
**Date:** 2026-08-22

## Context

The original distribution plan was a GitHub Action / Azure Functions SaaS: hosted infra,
multi-tenant billing, and an orchestrator before anyone could try the product. For a solo build with
no users, that is a large amount of infrastructure standing between the idea and the first piece of
feedback. Claude Code offers an install path that reaches developers where they already work with no
hosted infrastructure at all.

## Decision

The near-term distribution surface is a **Claude Code plugin** (`claude_plugin/`, six skills) plus
`agent-cli`, both running locally. No cloud deployment is required to use the system. Cloud adapters
exist for when a specific user needs them — GCP Cloud Functions was built because the first external
tester runs there — but hosted deployment is a target, never a prerequisite.

Skills follow a **deterministic-context + native-reasoning** split: `agent-cli context`,
`plan-context`, and `apply-patch` are LLM-free git/filesystem helpers, and the calling Claude Code
session does the reasoning. Earlier skills shelled out to `agent-cli impact`/`correct`, which spawned
a *second* `claude` process with no access to the calling session's context.

## Consequences

- Time-to-first-feedback is an install, not a deployment.
- Two execution paths exist with different properties: native skills (rich session context) and
  `agent-cli` subprocess (CI/headless, and the only one that writes to dashboard run history).
- **Native skill runs are invisible to the dashboard.** Acceptable while usage is low; a real gap
  once native invocation is the common path, and it directly contradicts dashboard-first HITL
  ([0001](0001-dashboard-first-hitl-with-pr-sync.md)) for anyone using the plugin.
- The plugin is not published anywhere real yet.
- Whether these agents should also ship as MCP tools is unresolved as of this ADR (2026-08-22);
  resolved the same day by [0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) —
  MCP is scoped to individual agents, not the platform's distribution surface.
- This is a distribution decision only. Nothing in `agent_core` may depend on Claude Code being the
  caller ([0005](0005-llmclient-protocol-as-model-agnostic-seam.md)).

**Amendment (2026-08-23, see [0021](0021-retire-server-rendered-ui-spa-only.md)):** this ADR's
local-first guarantee for the **agent platform** (plugin, `agent-cli`, the six-agent loop) is
unaffected and stays fully independent of any hosted account. What's narrowed is the no-build-step,
no-JS-framework *dashboard fallback* this ADR's context motivated — those server-rendered pages are
retired; the SPA is now the only web UI.
