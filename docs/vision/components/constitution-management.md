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

> **Vision update 2026-08-29.** "Tenant constitution" is the **hosted product brain** (one per
> product, many repos subscribe). Platform templates are **our process** and never go into customer
> git. A thin per-repo file in git is not this table's tenant constitution —
> [knowledge-placement.md](../knowledge-placement.md). Org-wide tenant knowledge is deferred. Not built.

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
