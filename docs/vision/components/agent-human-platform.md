# Agent Human Platform

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Controlled collaboration between **client operators** and agents on *their* work.

**Scope:** Tenant-facing only. Core prompts, agent templates, and platform rollout gates live in [Platform Operations](platform-operations.md) — not here.

## What to build

### Core capabilities
- **Approval inbox** — Queue tenant items: impact reports, specs, fix PRs, merge decisions, **tenant** constitution updates.
- **Stakeholder decisions (vision 2026-08-29)** — A non-developer surface is decision-only (options, ratify, reject) and amends hosted product/repo docs, never source; session lock while those docs are open — [knowledge-placement.md](../knowledge-placement.md). Not built.
- **Escalation router** — Send blocked or high-risk agent decisions to the right person/team.
- **Supervision console** — Live view of running agents, workflows, and kill switches.
- **Analytics dashboard** — Human intervention rates, approval latency, override patterns.
- **Governance engine** — Role-based policies for who can approve what and when agents must stop.

### Inputs required
- Agent outputs flagged for review, org structure, RBAC policies, SLA definitions.

### Outputs produced
- Approval/rejection decisions with rationale
- Escalation tickets and notifications
- Governance audit log

### Integrations
- Code Correction Agent, Feature Planning Agent (approval gates)
- Constitution Management (tenant constitution approval only)
- Feedback Intelligence (capture override reasons)
- Agent Monitoring Platform (pause/terminate agents)

### Build checklist (short)
- [ ] Approval workflow state machine
- [ ] RBAC and team routing rules
- [ ] Notification channels (email, Slack, Teams)
- [ ] Supervision UI with agent status
- [ ] SLA tracking on pending approvals

### Success criteria
Humans stay in control without becoming bottlenecks; every critical agent action has a clear approval path.
