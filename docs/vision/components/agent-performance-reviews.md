# Agent Performance Reviews

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Measure agent effectiveness for operators and leadership.

## What to build

### Core capabilities
- **Reliability metrics** — Uptime, success rate, error types per agent.
- **Outcome metrics** — Merged PRs, incidents prevented, specs approved without rework.
- **Cost metrics** — Token usage, compute, and cost per successful outcome.
- **Intervention metrics** — Human override rate and time-to-approval.
- **Trend analysis** — Week/month views with benchmarks and targets.

### Inputs required
- Agent Monitoring Platform metrics, Agent Evaluation Engine scores, human platform events, billing data.

### Outputs produced
- Per-agent and per-workflow scorecards
- Executive summaries and trend reports
- Cost/ROI views for agent investment decisions

### Integrations
- Agent Evaluation Engine (quality scores)
- Feedback Intelligence (intervention data)
- Agent History Engine (volume and outcome linkage)
- Agent Human Platform (approval latency)

### Build checklist (short)
- [ ] Metrics pipeline (OpenTelemetry or similar)
- [ ] Standard KPI definitions per agent type
- [ ] Dashboards for ops vs leadership views
- [ ] Alerting on SLA breaches (e.g. override rate spike)
- [ ] Export/API for BI tools

### Success criteria
Leadership can answer “are our agents worth it?” with data—not anecdotes.
