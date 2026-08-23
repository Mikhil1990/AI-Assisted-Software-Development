# 9. Architecture Decisions

*arc42 section 9. This section indexes the ADRs in [../decisions/](../decisions/) — decisions are
written there, not inline here.*

| ADR | Decision | Status |
|---|---|---|
| [0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md) | Dashboard is the primary HITL decision surface; PR stays synced as secondary | Accepted |
| [0002](../decisions/0002-six-agent-loop-as-current-architecture.md) | arc42 describes the six-agent wedge as current architecture, not the long-term vision | Accepted (one consequence amended by 0004) |
| [0003](../decisions/0003-persona-based-approval-routing.md) | Route dashboard decisions to eight named personas, not one generic "human" | Accepted |
| [0004](../decisions/0004-docs-layered-by-volatility-and-audience.md) | Docs are layered by volatility and audience; nothing at the root | Accepted |
| [0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) | `LLMClient` protocol is the model-agnostic seam; no agent knows its provider | Accepted (retrofitted) |
| [0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) | Scores are deterministic and never blended into LLM prose | Accepted (retrofitted) |
| [0007](../decisions/0007-storage-backend-router.md) | Storage is a backend router: SQLite by default, Postgres by config | Accepted (retrofitted) |
| [0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md) | Local-first distribution via Claude Code plugin; cloud is a target, not a prerequisite | Accepted (retrofitted) |
| [0009](../decisions/0009-jsonl-as-source-of-truth-audit-log.md) | The JSONL log is the audit source of truth; the database is an index over it | Accepted (retrofitted) |
| [0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) | `codebase-memory-mcp` replaces graphify as the `codebase-map.json` generator | Accepted |
| [0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) | Distribution is multi-tool plugins (Claude Code, Cursor, Codex, ...); MCP is scoped to individual agents, not the ecosystem surface | Accepted |
| [0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) | The hosted webhook path gates on the same dashboard approval as the local path | Accepted (decision recorded; not yet built) |
| [0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) | Rejecting an approval pushes a blocking comment back to the PR | Accepted (decision recorded; not yet built) |
| [0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) | The human-facing surfaces are one platform — hosted web, VS Code, notifications — specified once as Phase D and sequenced ahead of Phases 2–4 | Accepted (decision recorded; nothing built) |

## How these group

- **0001, 0003, 0012, 0013** — the HITL model: dashboard-first, persona-routed, extended to the
  hosted path and to rejection. Operationalized in
  [../product/hitl-decision-model.md](../product/hitl-decision-model.md) and
  [../product/dashboard-spec.md](../product/dashboard-spec.md).
- **0005, 0006, 0007** — the three seams that keep the system decomposable: provider, determinism,
  storage. 0005 and 0007 are deliberately the same shape.
- **0008, 0011** — how it reaches users: local-first plugin, then multi-tool plugins with MCP scoped
  to individual agents.
- **0009, 0010** — how it proves what it did and how the codebase graph is generated.
- **0014** — what the human-facing product *is*: one platform, three surfaces, specified as
  [Phase D](../roadmap/phase-d-product-surfaces.md) ahead of Phases 2–4. It is the delivery vehicle
  for 0001/0003's HITL model and the owner of the "no auth on the dashboard" debt in
  [11-risks-and-technical-debt.md](11-risks-and-technical-debt.md).
- **0002, 0004** — how this documentation set is organized.

## Retrofitted ADRs

0005–0009 record decisions made before the 2026-08-22 restructure. They were previously narrated
only as dated "decided" banners inside
[../status/current-implementation.md](../status/current-implementation.md) — which meant the
reasoning was real but unfindable, mixed into a status ledger that changes weekly. They are
retrofitted because each one is load-bearing: a future contributor who doesn't know *why* the
`LLMClient` protocol or the deterministic split exists is likely to break it.

The banners in `status/current-implementation.md` remain as the dated build record; the ADRs carry
the reasoning.

## Smaller decisions

Narrower calls that don't warrant a standalone record stay as dated inline banners in
[../status/current-implementation.md](../status/current-implementation.md) and
[../vision/objective.md](../vision/objective.md). A new decision of comparable weight to those above
gets an ADR here using [0000-template.md](../decisions/0000-template.md).

## Decisions still owed

Open questions that will need an ADR once resolved — tracked so their absence is visible:

| Question | Where discussed |
|---|---|
| Do sequential persona gates run in series or parallel? | [../product/approval-model.md](../product/approval-model.md) Q6 |
| Should rejection regenerate a revised artifact? | [../product/approval-model.md](../product/approval-model.md) Q3 |
| Pricing / monetization model | [../vision/objective.md](../vision/objective.md) § Open Questions |
| Open-source licensing | [../status/current-implementation.md](../status/current-implementation.md) § gap review |
| Which individual agents (if any) get an MCP wrapper | [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) — narrower than "should agents ship as MCP tools," which 0011 already resolved |
