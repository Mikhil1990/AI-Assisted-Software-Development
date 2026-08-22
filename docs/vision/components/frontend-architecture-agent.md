# Frontend Architecture Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain frontend code quality and architecture.

## What to build

### Core capabilities
- **Static analysis runner** — Lint, type-check, bundle analysis, dependency audit on frontend codebase.
- **Architecture rule engine** — Enforce patterns from Frontend/Architecture Constitution (folder structure, state management, API layer).
- **Dependency reviewer** — Flag outdated, vulnerable, or misused packages.
- **Tech debt catalog** — Track recurring violations and structural smells over time.

### Inputs required
- Frontend repo(s), lockfiles, CI results, constitution rules, PR diffs.

### Outputs produced
- Architecture review reports per PR or on schedule
- Constitution update proposals when patterns shift
- Prioritized tech debt backlog

### Integrations
- Product Understanding Agent (constitution + product context)
- PR Review Agent (architecture gate)
- Code Correction Agent (auto-fix where safe)
- Change Impact Analysis Agent (frontend blast radius)

### Build checklist (short)
- [ ] Pluggable rule set tied to constitution
- [ ] AST / framework-aware analysis (React, Vue, etc.)
- [ ] Dependency and bundle size baselines
- [ ] Scheduled full-repo scans + PR-scoped scans
- [ ] Structured findings format for other agents

### Success criteria
Frontend changes comply with documented architecture; debt is visible and trending down.
