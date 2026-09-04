# Constitution Management

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Versioned rules that drive agent behavior — split by **who owns the content**.

## Two layers (do not merge)

| Layer | Owner | Content | Approved via |
|-------|-------|---------|--------------|
| **Tenant constitution** | Client | Product rules, ADRs, architecture standards for their app | [Agent Human Platform](agent-human-platform.md) |
| **Platform templates** | Your company | Section schema, default severities, rule format | [Platform Operations](platform-operations.md) |

Tenant agents consume **tenant constitution**. Platform templates define **structure only** — never client business rules.

> **Vision update 2026-08-29 / 2026-09-04.** Do not read this page as the plan. The live picture of
> the product is the **brain**; how agents should work is a **product constitution** — one **set of
> files** every repo of that product uses. The **repo constitution** is this tree only, in their git.
> Connecting a repo should leave that git file and subscribe to the hosted set — not copy our docs,
> not a mixed `product-rules.md` in a throwaway clone. WikiSkill is the product file set, not a
> third pile and not the brain. Platform templates stay **our process** and never go into customer
> git.
> [future-activities.md](../future-activities.md) B2 and D,
> [knowledge-placement.md](../knowledge-placement.md). Not built.
> The checklist below (schema, NL→rules compiler, agent dependency map) is the **old** component
> sketch — park it until an agent actually fails because prose was not a structured rule.

## What to build

### Core capabilities
- **Constitution repository** — Versioned docs for product, architecture, review, and engineering policies.
- **Tenant update workflow** — Agents propose changes to tenant docs; client approves via Agent Human Platform.
- **Diff & merge** — Review proposed updates with impact on dependent agents and rules.
- **Rule extraction** — Machine-readable rules derived from constitution prose for automated checks.
- **Propagation** — Push updated rules to PR Review, Planning, and Architecture agents.

### Inputs required
- Proposals from Product Understanding, Incident Learning, Architecture agents; human edits.

### Outputs produced
- Versioned constitution documents
- Executable rule sets for other agents
- Change history with authors and rationale

### Integrations
- Product Understanding Agent (primary author)
- Incident Learning Agent (policy updates)
- PR Review Agent, Feature Planning Agent (rule consumers)
- Agent History Engine (audit)

### Build checklist (short)
- [ ] Constitution schema (sections, ownership, severity)
- [ ] Git-like versioning or CMS with approval
- [ ] Natural language → structured rule compiler
- [ ] Dependency map (which agents use which rules)
- [ ] Rollback and effective-date scheduling

### Success criteria
Organizational knowledge is living, versioned, and directly drives automated agent behavior.
