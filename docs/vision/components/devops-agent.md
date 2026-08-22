# DevOps Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain delivery pipeline quality.

## What to build

### Core capabilities
- **Pipeline analyzer** — Review CI/CD YAML, stages, gates, and failure patterns.
- **Deployment reviewer** — Validate deploy strategies, rollbacks, and environment promotion.
- **Build optimizer** — Suggest cache, parallelization, and flaky test fixes.
- **Release validator** — Pre/post-deploy checks (smoke tests, config, feature flags).

### Inputs required
- Pipeline definitions, build history, deployment logs, environment configs, artifact metadata.

### Outputs produced
- Pipeline quality reports
- Release readiness scores
- Build optimization recommendations

### Integrations
- Infrastructure Agent (deploy targets)
- PR Review Agent (pipeline change review)
- Feature Build Agent (CI integration for new features)
- Agent Monitoring Platform (orchestrated release workflows)

### Build checklist (short)
- [ ] Parsers for GitHub Actions, Azure DevOps, etc.
- [ ] Build failure clustering
- [ ] Deploy correlation with incidents
- [ ] Environment config diff tool
- [ ] Release checklist automation

### Success criteria
Pipelines are fast, reliable, and releases are validated before and after deploy.

## Multi-app / cloud environment

**Must change per app.** Each application has its own delivery path.

| Per-app config | Examples |
|----------------|----------|
| Pipeline source | GitHub Actions, Azure DevOps YAML path |
| Deploy target | App Service, AKS, Functions, container registry |
| Environments | dev / staging / prod promotion rules |
| Artifacts | Build outputs, release tags for that app |

Same pipeline analyzer logic; swap parsers and deploy targets via `AppEnvironment`.
