# Backend Architecture Agent

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Maintain backend system quality.

## What to build

### Core capabilities
- **Service & API analyzer** — Map services, endpoints, contracts, and cross-service calls.
- **Design pattern validator** — Check against backend constitution (layering, auth, error handling, idempotency).
- **Dependency & coupling analysis** — Detect circular deps, god services, leaky abstractions.
- **API contract drift detector** — Compare OpenAPI/Proto specs to implementation.

### Inputs required
- Backend repos, API specs, service mesh / gateway configs, test coverage reports.

### Outputs produced
- Service health and design review reports
- API quality scores and breaking-change warnings
- Constitution update proposals

### Integrations
- Product Understanding Agent
- Change Impact Analysis Agent (service/API impact)
- PR Review Agent
- Database Agent (data access patterns)

### Build checklist (short)
- [ ] Service graph builder from code + infra
- [ ] OpenAPI/gRPC contract validation
- [ ] Rule engine for backend constitution
- [ ] Cross-service dependency map
- [ ] Integration with CI for PR checks

### Success criteria
Backend structure stays coherent; API and service changes are reviewed against documented standards.

## Multi-app / cloud environment

**Scoped data, shared logic.** Review rules are shared; repos and service maps are per app.

| Per-app scope | Examples |
|---------------|----------|
| Repos | Backend services belonging to this application |
| API specs | OpenAPI/gRPC files for this app's endpoints |
| Gateway config | API management rules for this deployment |

Point the agent at the correct repo set via `AppEnvironment`; constitution rules can be shared or app-specific.
