# Agent Evaluation Engine

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Determine whether agents are improving or degrading. **Long-term moat.**

**Scope:** Platform-internal. Gates rollouts via [Platform Operations](platform-operations.md). Clients see outcomes (better reports), not prompt eval UI.

## What to build

### Core capabilities
- **Agent scorer** — Rate outputs on correctness, completeness, latency, and cost.
- **Drift detector** — Compare current behavior to baseline prompts and golden outputs.
- **Reliability tracker** — Success/failure rates, flake detection, timeout rates.
- **Prompt effectiveness** — A/B or shadow testing of prompt variants.
- **Model effectiveness** — Compare models on same tasks with unified benchmarks.
- **Regression detector** — Alert when scores drop after prompt/model/policy changes.

### Inputs required
- Agent run history, human feedback, golden datasets, incident outcomes, cost metrics.

### Outputs produced
- Agent scorecards and trend lines
- Drift and regression alerts
- Prompt/model upgrade recommendations

### Integrations
- Agent Monitoring Platform (runtime metrics)
- Agent History Engine (historical comparisons)
- Feedback Intelligence (human override signals)
- Incident Learning Agent (failure attribution)

### Build checklist (short)
- [ ] Evaluation rubric per agent type
- [ ] Golden test sets with expected outputs
- [ ] Automated + human-in-loop scoring pipeline
- [ ] Versioned prompt/model registry
- [ ] Regression gates before prompt rollout

### Success criteria
You can prove agents are getting better over time—and catch degradation before customers do.
