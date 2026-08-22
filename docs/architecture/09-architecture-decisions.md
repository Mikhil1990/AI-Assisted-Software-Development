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

## How these group

- **0001, 0003** — the HITL model: dashboard-first, persona-routed. Operationalized in
  [../product/hitl-decision-model.md](../product/hitl-decision-model.md) and
  [../product/dashboard-spec.md](../product/dashboard-spec.md).
- **0005, 0006, 0007** — the three seams that keep the system decomposable: provider, determinism,
  storage. 0005 and 0007 are deliberately the same shape.
- **0008, 0009** — how it reaches users and how it proves what it did.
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
| How does the hosted webhook path reconcile with dashboard-first HITL? | [11-risks-and-technical-debt.md](11-risks-and-technical-debt.md) |
| Should agents also ship as MCP tools? | [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md) |
| Pricing / monetization model | [../vision/objective.md](../vision/objective.md) § Open Questions |
| Open-source licensing | [../status/current-implementation.md](../status/current-implementation.md) § gap review |
