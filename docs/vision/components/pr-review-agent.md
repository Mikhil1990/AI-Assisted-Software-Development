# PR Review Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Prevent bad changes from entering the system.

## What to build

### Core capabilities
- **PR diff analyzer** — Understand scope, intent, and touched surfaces.
- **Multi-lens reviewer** — Run architecture, security, quality, and constitution checks in one pass.
- **Finding aggregator** — Merge results from specialist agents into a single review.
- **Compliance gate** — Block or warn based on constitution and policy severity.

### Inputs required
- PR metadata and diff, outputs from architecture/security/impact agents, constitution rules.

### Outputs produced
- Structured PR review (comments, severity, required actions)
- Merge recommendation (approve / request changes / escalate)
- Audit record for Agent History Engine

### Integrations
- Change Impact Analysis Agent
- Frontend/Backend Architecture Agents
- Database Agent (migrations)
- Code Correction Agent (suggested fixes)
- Agent Human Platform (escalation for disputed findings)

### Build checklist (short)
- [ ] Git provider integration (GitHub/GitLab/Azure DevOps)
- [ ] Pluggable review lenses with priority ordering
- [ ] Constitution rule matcher
- [ ] Security baseline (secrets, auth, injection)
- [ ] PR comment API and status checks

### Success criteria
Every PR gets consistent, constitution-aware review before merge; critical issues are caught automatically.
