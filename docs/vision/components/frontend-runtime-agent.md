# Frontend Runtime Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain production frontend health.

## What to build

### Core capabilities
- **Telemetry collector** — Ingest console logs, JS errors, network traces, and Core Web Vitals from production.
- **Anomaly & trend detector** — Spot error spikes, failed API calls, slow routes, and UX regressions.
- **Session replay / trace linker** (optional) — Tie errors to user flows when available.
- **Recommendation engine** — Rank issues by user impact and suggest fixes or escalations.

### Inputs required
- Browser error reporting (Sentry, Datadog RUM, etc.)
- CDN / edge logs, API gateway logs
- Release/version tags for correlation

### Outputs produced
- Health dashboards and alerts
- Issue reports with stack traces and affected routes
- Improvement recommendations for Feature Planning / Code Correction agents

### Integrations
- Product Understanding Agent (expected behavior vs observed)
- Frontend Architecture Agent (code-level follow-up)
- Incident Learning Agent (major outage input)
- Agent Monitoring Platform (scheduled runs, retries)

### Build checklist (short)
- [ ] SDK or adapter for common frontend observability tools
- [ ] Error grouping and deduplication
- [ ] Release correlation (error rate vs deploy)
- [ ] Severity scoring model
- [ ] Alert routing to human platform when thresholds hit

### Success criteria
Production UX issues are detected before customers report them, with actionable context.

## Multi-app / cloud environment

**Must change per app.** Production telemetry is tied to each frontend deployment.

| Per-app config | Examples |
|----------------|----------|
| Error/RUM tool | Sentry project, Datadog RUM app ID |
| Logs | CDN edge logs, API gateway for that frontend |
| Release tags | Deploy version mapping for correlation |

Same anomaly detection logic; plug in observability adapters per app.
