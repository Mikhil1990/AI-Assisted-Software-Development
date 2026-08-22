# Infrastructure Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain platform reliability.

## What to build

### Core capabilities
- **Infra inventory scanner** — Map cloud resources, networking, IAM, and environment topology.
- **Messaging & events reviewer** — Audit Event Hub, Service Bus, queues, topics, dead-letter rates.
- **Background job monitor** — Track workers, schedulers, retries, and failure patterns.
- **Reliability recommender** — Suggest scaling, redundancy, and config fixes.

### Inputs required
- IaC repos (Terraform, Bicep, etc.), cloud APIs, observability metrics, message broker metrics.

### Outputs produced
- Infra health reports
- Reliability risk findings
- Config drift alerts

### Integrations
- DevOps Agent (deploy targets and pipelines)
- Backend Architecture Agent (service ↔ infra mapping)
- Incident Learning Agent
- Change Impact Analysis Agent (infra blast radius)

### Build checklist (short)
- [ ] Cloud provider adapters (Azure-first if Event Hub/Service Bus)
- [ ] IaC parser and live-state comparison
- [ ] Queue/topic health dashboards
- [ ] Background service heartbeat tracking
- [ ] SLO/SLA alignment checks

### Success criteria
Platform reliability risks are visible proactively; messaging and background services stay healthy.

## Multi-app / cloud environment

**Must change per app.** This agent reads live cloud state — one adapter set per application.

| Per-app config | Examples |
|----------------|----------|
| Cloud account / subscription | Azure sub, AWS account, GCP project |
| Messaging | Event Hub, Service Bus, SQS, Kafka topic names |
| IaC source | Terraform/Bicep repo and state backend |
| Observability | Metrics namespace, alert rules |

Build a **cloud provider adapter layer**; agent logic stays shared across all apps.
