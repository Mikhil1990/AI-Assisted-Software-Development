# Agent Monitoring Platform

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Operate hundreds or thousands of agents safely and reliably.

## What to build

### Core capabilities
- **Agent orchestrator** — Schedule, queue, and run agent jobs with concurrency limits.
- **Context bus** — Share structured context between agents (not full chat history dumps).
- **Workflow engine** — Define multi-step flows (plan → build → review → deploy).
- **Objective tracker** — Map agent runs to business goals and completion state.
- **Retry & backoff** — Handle transient failures with idempotent retries.
- **Feedback loops** — Route agent outputs to downstream agents or humans.
- **Lifecycle manager** — Start, pause, terminate agents; enforce timeouts and budgets.
- **Dependency resolver** — Run agents in correct order based on declared deps.

### Inputs required
- Agent definitions (prompts, tools, policies), workflow DAGs, resource quotas, credentials.

### Outputs produced
- Run status, logs, and metrics per agent
- Workflow completion events
- Failure alerts and retry decisions

### Integrations
- All agents (runtime host)
- Agent Evaluation Engine (quality signals)
- Agent History Engine (persistence)
- Agent Human Platform (escalations, kill switches)

### Build checklist (short)
- [ ] Job queue and worker pool
- [ ] Workflow DSL or visual builder
- [ ] Shared context store with scoping
- [ ] Per-agent budget (time, tokens, cost)
- [ ] Circuit breakers and graceful termination
- [ ] Observability (traces, metrics, logs)

### Success criteria
Many agents run concurrently without chaos; workflows complete reliably with clear accountability.
