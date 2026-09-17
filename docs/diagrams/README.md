# Diagrams — index, scope, and conventions

Canonical Mermaid sources plus the reasoning about which diagrams should exist. Folded in from the
former `docs/flow-charts.md` ([ADR 0004](../decisions/0004-docs-layered-by-volatility-and-audience.md))
so there is one diagram index, not two.

**Runtime narrative these illustrate:** [../architecture/06-runtime-view.md](../architecture/06-runtime-view.md)
· **Build status:** [../status/current-implementation.md](../status/current-implementation.md)

**Legend:** ✅ implemented & runnable · ⚠️ code-complete, needs live env · ⬜ not started

## Index

| # | Title | Diagram | Illustrates |
|---|---|---|---|
| **0** | **Full implemented execution flow (detailed)** | [00-implemented-execution-detailed.mmd](00-implemented-execution-detailed.mmd) | Runtime [Scenario A](../architecture/06-runtime-view.md) |
| 1 | Three-platform stack | [01-three-platform-stack.mmd](01-three-platform-stack.mmd) | [vision/objective.md](../vision/objective.md) |
| 2 | Product Understanding hub | [02-product-understanding-hub.mmd](02-product-understanding-hub.mmd) | [blocks/product-understanding.md](../architecture/blocks/product-understanding.md) |
| **3** | **Human-in-the-loop / approval lifecycle** | [03-human-in-the-loop.mmd](03-human-in-the-loop.mmd) | [product/approval-model.md](../product/approval-model.md) |
| 4 | Pre-merge analysis | [04-pre-merge-analysis.mmd](04-pre-merge-analysis.mmd) | Runtime Scenario A |
| 5 | Repo onboarding | [05-repo-onboarding.mmd](05-repo-onboarding.mmd) | Runtime Scenario C |
| 6 | Spec & build | ⬜ not drafted | Runtime Scenario B |
| 7 | Observe → learn → fix | ⬜ not drafted | Runtime Scenario D |
| 8 | Trigger & tenancy | [08-trigger-tenancy.mmd](08-trigger-tenancy.mmd) | Runtime Scenario E, [07-deployment-view.md](../architecture/07-deployment-view.md) |
| — | Package layout (supplementary) | [package-layout.mmd](package-layout.mmd) | [05-building-block-view.md](../architecture/05-building-block-view.md) |

**Diagram 3 was the longest-standing gap** — the human-in-the-loop pattern is the centre of the
product ([ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md)) and had no diagram. It
now covers the full approval lifecycle including the rejection path.

**Still owed:** 6 (spec & build) and 7 (observe → learn → fix). 7 is near-term priority — it is the
loop that closes, and the argument the product rests on.

**Known staleness:** none of these show `orchestrator.py` (job queue, `RepoLock`) or
`context/docs_bridge.py` — see [11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md).

## Scope — why these diagrams and not others

Three platforms, not one pipeline. Every customer SKU is a **spine** (Monitoring + Human + History)
plus 1–3 task agents, so diagrams explain **platform shape**, **workflow families**, and
**delivery** — never one chart per agent.

| Tier | Diagrams | Purpose |
|---|---|---|
| **A — Platform context** | 1, 2, 3 | Stable anchors: the stack, the knowledge hub, the human pattern |
| **B — Workflow families** | 4, 5, 6, 7 | One per delivery pattern, not one per use case |
| **C — Delivery & scale** | 8 | Trigger topology and tenancy |

The nine use cases collapse into four workflow families: pre-merge analysis (Cases 1, 2), repo
onboarding, spec & build (Cases 4, 5), and observe → learn → fix (Cases 3, 8, 9). Scheduled audits
(Cases 6, 7) are a variant of pre-merge analysis — scheduled, no PR — and get no separate diagram.

| If you drew… | Problem |
|---|---|
| One per agent (13+) | Duplicates the same PU → CIA pattern; unusable as context |
| One per use case (9) | Cases 1/2 and 6 collapse to the same shape |
| One giant diagram | Loses tenant vs. platform-ops separation and Model A vs. B (the A/B split itself is retired — [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)) |

## Conventions

**Include:** 6–10 nodes; exact names (`ProductUnderstandingAgent`, `agent-cli review`,
`codebase-map.json`); one trigger and one output; read-only vs. writes-code where it matters.

**Exclude:** file paths, CLI flags, branch names; every Platform 1 agent (use "other agents (Phase
N)" on diagram 1 only); implementation status — that lives in
[../status/current-implementation.md](../status/current-implementation.md), and duplicating it here
guarantees the diagram goes stale.

Preview by pasting into [Mermaid Live Editor](https://mermaid.live) or any Mermaid-capable Markdown
preview.
