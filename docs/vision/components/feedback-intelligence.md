# Feedback Intelligence

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Learn from human interventions — routes to **two audiences**.

| Signal source | Output goes to |
|---------------|----------------|
| Client overrides (Agent Human Platform) | Tenant analytics; optional tenant constitution fixes |
| Aggregated patterns (privacy-safe) | [Platform Operations](platform-operations.md) — prompt/rule improvements |

## What to build

### Core capabilities
- **Override capture** — Record when humans reject, edit, or reverse agent outputs.
- **Pattern miner** — Cluster recurring mistakes by agent, prompt, or context gap.
- **Weak prompt detector** — Correlate overrides with prompt versions and task types.
- **Missing context detector** — Identify when agents lacked product/infra/code context.
- **Improvement recommender** — Suggest prompt, rule, or constitution updates.

### Inputs required
- Human decisions from Agent Human Platform, agent inputs/outputs, Agent History Engine data.

### Outputs produced
- Override analytics reports
- Ranked improvement recommendations
- Training/eval dataset candidates for Agent Evaluation Engine

### Integrations
- Agent Human Platform (override events)
- Agent Evaluation Engine (close the loop on quality)
- Constitution Management (policy fixes)
- Product Understanding Agent (context gap fixes)

### Build checklist (short)
- [ ] Structured override reason codes + free text
- [ ] Clustering pipeline on rejection patterns
- [ ] Prompt version ↔ outcome correlation
- [ ] Separate queues: tenant recommendations vs internal platform recommendations
- [ ] Privacy-safe aggregation across tenants

### Success criteria
Human corrections systematically reduce future mistakes—not one-off fixes.
