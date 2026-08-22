# Incident Learning Agent

> **🟢 This agent is built — but this page is its *long-term spec*, not what the code does.**
> For the as-built description: [`architecture/blocks/incident-learning.md`](../../architecture/blocks/incident-learning.md).
> Capabilities below go well beyond the current implementation.


**Goal:** Ensure failures permanently improve the system. **Highest strategic priority.**

## What to build

### Core capabilities
- **Incident ingestor** — Pull from PagerDuty, Opsgenie, Azure Monitor, postmortems.
- **Root cause analyzer** — Link symptoms → code → PR → deploy → config change.
- **Knowledge updater** — Propose constitution, review policy, and planning policy changes.
- **Pattern detector** — Find recurring failure modes across incidents.
- **Closed-loop verifier** — Track whether recommended guardrails were actually implemented.

### Inputs required
- Incident timelines, logs, traces, PR/deploy history, existing policies, on-call notes.

### Outputs produced
- Root cause reports with code/PR links
- Policy and constitution update proposals
- New review rules for PR Review Agent
- Post-incident action items with owners

### Integrations
- Product Understanding Agent (knowledge updates)
- Constitution Management (approved policy changes)
- Change Impact Analysis Agent (risk model tuning)
- Agent Evaluation Engine (agent failure attribution)
- Frontend Runtime / Infrastructure agents (signal sources)

### Build checklist (short)
- [ ] Incident source adapters
- [ ] Timeline reconstruction (deploy + code correlation)
- [ ] RCA template with evidence links
- [ ] Policy diff generator
- [ ] Recurrence tracking dashboard

### Success criteria
Each significant incident yields durable system improvements—not one-off fixes.

## Multi-app / cloud environment

**Scoped data, shared logic.** RCA workflow is shared; incident sources differ per app.

| Per-app scope | Examples |
|---------------|----------|
| Alert source | Azure Monitor, App Insights, Datadog monitor |
| Deploy correlation | That app's pipeline and release history |
| On-call routing | Team and escalation path per product |

Register incident ingest adapters per app; RCA and policy-update logic stays unified.
