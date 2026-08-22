# Platform Operations (Internal)

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Gate how the product behaves for all tenants. **Not customer-facing.**

**Scope:** Your company's team only. Separate from [Agent Human Platform](agent-human-platform.md), which serves **client operators**.

## What to build

### Core capabilities
- **Prompt & template registry** — Versioned core prompts, workflows, and tool policies per agent type.
- **Rollout gates** — No prompt/model/workflow change reaches tenants without eval pass + internal approval.
- **Platform constitution framework** — Default sections, severity levels, rule schema (tenants fill content; you own structure).
- **Internal review inbox** — Queue for prompt changes, eval regressions, and cross-tenant improvement recommendations.

### What belongs here (not in tenant inbox)

| Item | Owner |
|------|-------|
| Core agent prompts | Platform ops |
| Agent workflow defaults | Platform ops |
| Golden datasets & eval rubrics | Platform ops |
| Model version rollout | Platform ops |
| Platform policy templates | Platform ops |

### What stays in tenant inbox

PR impact reports, specs, fix PRs, merge decisions, **their** product/architecture constitution content.

### Integrations
- Agent Evaluation Engine (regression gates)
- Feedback Intelligence (improvement recommendations → internal queue)
- Agent Monitoring Platform (agent definitions store)
- Constitution Management (platform templates layer only)

### Build checklist (short)
- [ ] Separate auth boundary from tenant Human Platform
- [ ] Prompt/model registry with version pinning per tenant rollout
- [ ] Regression gate before any prompt promotion
- [ ] Internal inbox distinct from client approval inbox

### Success criteria
Agent behavior changes are deliberate, tested, and never conflated with a client's day-to-day approvals.
