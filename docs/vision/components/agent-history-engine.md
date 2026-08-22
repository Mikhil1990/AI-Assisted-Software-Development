# Agent History Engine

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain operational memory.

## What to build

### Core capabilities
- **Decision log** — Immutable record of what each agent decided and why.
- **Action log** — Tools called, files changed, APIs hit, with timestamps.
- **Context snapshots** — Point-in-time context given to an agent for reproducibility.
- **Lineage tracker** — Chain agent A → agent B → human override → agent C.
- **Investigation UI/API** — Query history by incident, PR, agent, or time range.
- **Historical comparison** — Diff agent behavior across versions or prompts.

### Inputs required
- Agent Monitoring Platform events, agent outputs, human actions, workflow IDs.

### Outputs produced
- Searchable audit trail
- Lineage graphs for investigations
- Export for compliance and postmortems

### Integrations
- All agents (write events)
- Incident Learning Agent (investigation source)
- Agent Evaluation Engine (baseline comparisons)
- Agent Human Platform (human action attribution)

### Build checklist (short)
- [ ] Event schema (decision, action, context, lineage)
- [ ] Append-only store with retention policies
- [ ] Full-text and structured search
- [ ] Replay/simulate from snapshot (debug)
- [ ] PII redaction for stored context

### Success criteria
Any agent action can be traced, explained, and compared—critical for trust and debugging at scale.
