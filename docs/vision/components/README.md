# Component Catalog — long-term scope

**This is not a build spec.** It is the ~20-agent, three-platform system this one is designed to
grow into once the wedge has real users ([ADR 0002](../../decisions/0002-six-agent-loop-as-current-architecture.md)).

> **⚠️ Written under an earlier framing.** Most pages here predate the dashboard-first,
> persona-routed HITL model ([ADR 0001](../../decisions/0001-dashboard-first-hitl-with-pr-sync.md),
> [ADR 0003](../../decisions/0003-persona-based-approval-routing.md)) and describe the human side as
> one undifferentiated approver. **Where a page disagrees with `architecture/` or `product/`, those
> win.** For the six agents that exist, read
> [../../architecture/blocks/](../../architecture/blocks/README.md) — that describes what the code
> actually does today.

**Legend:** 🟢 built (see `architecture/blocks/`) · ⚪ deferred · 🔵 partially built as the wedge's dashboard

## Platform 1 — Software Development

| Component | Spec | Status |
|---|---|---|
| Product Understanding Agent | [product-understanding-agent.md](product-understanding-agent.md) | 🟢 [as built](../../architecture/blocks/product-understanding.md) |
| Change Impact Analysis Agent | [change-impact-analysis-agent.md](change-impact-analysis-agent.md) | 🟢 [as built](../../architecture/blocks/change-impact-analysis.md) |
| Incident Learning Agent | [incident-learning-agent.md](incident-learning-agent.md) | 🟢 [as built](../../architecture/blocks/incident-learning.md) |
| Code Correction Agent | [code-correction-agent.md](code-correction-agent.md) | 🟢 [as built](../../architecture/blocks/code-correction.md) |
| Feature Planning Agent | [feature-planning-agent.md](feature-planning-agent.md) | 🟢 [as built](../../architecture/blocks/feature-planning.md) — scoped narrow |
| Feature Build Agent | [feature-build-agent.md](feature-build-agent.md) | 🟢 [as built](../../architecture/blocks/feature-build.md) — scoped narrow |
| PR Review Agent | [pr-review-agent.md](pr-review-agent.md) | ⚪ redundant with Change Impact's own PR comments for now |
| Frontend Runtime Agent | [frontend-runtime-agent.md](frontend-runtime-agent.md) | ⚪ |
| Frontend Architecture Agent | [frontend-architecture-agent.md](frontend-architecture-agent.md) | ⚪ |
| Backend Architecture Agent | [backend-architecture-agent.md](backend-architecture-agent.md) | ⚪ |
| Database Agent | [database-agent.md](database-agent.md) | ⚪ |
| Infrastructure Agent | [infrastructure-agent.md](infrastructure-agent.md) | ⚪ |
| DevOps Agent | [devops-agent.md](devops-agent.md) | ⚪ |

## Platform 2 — Agent Monitoring

A single-tenant v1 is **already built** as the wedge's dashboard (`agent_monitoring/`) — see
[../../architecture/05-building-block-view.md](../../architecture/05-building-block-view.md) § Level 2b.
These specs describe the full multi-tenant version.

| Component | Spec | Status |
|---|---|---|
| Agent Orchestration & Runtime | [agent-monitoring-platform.md](agent-monitoring-platform.md) | 🔵 job queue + lifecycle built (`agent_core/orchestrator.py`); multi-tenant scheduling deferred |
| Agent Serverless Framework | [agent-serverless-framework.md](agent-serverless-framework.md) | 🔵 Azure + GCP adapters built, not deployed |
| Agent Evaluation Engine | [agent-evaluation-engine.md](agent-evaluation-engine.md) | 🔵 minimal fixture-replay harness (Change Impact only) |
| Agent History Engine | [agent-history-engine.md](agent-history-engine.md) | 🔵 JSONL + DB dual-write built ([ADR 0009](../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)) |

## Platform 3 — Agent Human

The Developer/Tech Lead approval slice is built. The other six personas' decision points are not —
[../../product/hitl-decision-model.md](../../product/hitl-decision-model.md) lists exactly which, and
[../../product/dashboard-spec.md](../../archive/product/dashboard-spec.md) specifies the screens.

### Two human layers — keep separate

| Layer | Who | Approves | Component |
|---|---|---|---|
| **Tenant operations** | 7 of the 8 [personas](../../product/personas.md) | PR reports, specs, fix PRs, their constitution | [agent-human-platform.md](agent-human-platform.md) |
| **Platform operations** | Platform Admin only | Core prompts, agent templates, eval rollouts | [platform-operations.md](platform-operations.md) |

Do **not** build one inbox or one approval flow for both — different auth, UI, and data boundaries
([../../architecture/02-constraints.md](../../architecture/02-constraints.md)).

> **Phase D specs the tenant-operations half (2026-08-23).**
> [ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) turns the
> three rows below into nine build specs under
> [constitution/specs/phase-d/](../../constitution/specs/phase-d/) — the first part of this catalog
> to leave the "long-term scope" status this page otherwise carries. **Platform Operations is not
> in Phase D**; whether its separate boundary is built alongside tenant identity or deferred is
> [phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
> Decision 7. The rule above is exactly what that decision exists to protect.

| Component | Spec | Audience |
|---|---|---|
| Human Collaboration Layer | [agent-human-platform.md](agent-human-platform.md) | Client — specced as [phase-d/01](../../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md), [04](../../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md), [05](../../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md), [08](../../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) |
| VS Code Extension (thin client) | [agent-vscode-extension.md](agent-vscode-extension.md) | Client (devs) — specced as [phase-d/07](../../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) |
| Platform Operations | [platform-operations.md](platform-operations.md) | Internal — **not** in Phase D; see the boundary note above |
| Constitution Management | [constitution-management.md](constitution-management.md) | Both — the write-back half is [phase-d/09](../../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md); **intended placement** (vision 2026-08-29, not built): [knowledge-placement.md](../knowledge-placement.md) |
| Feedback Intelligence | [feedback-intelligence.md](feedback-intelligence.md) | Both — the intended consumer of every rejection `reason` collected today |
| Agent Performance Reviews | [agent-performance-reviews.md](agent-performance-reviews.md) | Both — blocked on cost/token capture, which is [discarded today](../../architecture/10-quality-requirements.md) |

## Multi-app / multi-cloud

With multiple cloud applications, **most agents stay the same**. Only agents touching live runtime,
infra, or observability need per-app config via an `AppEnvironment` registry.

| Category | Agents | Why |
|---|---|---|
| **Per-app adapters** | Infrastructure, DevOps, Database, Frontend Runtime | Different cloud accounts, pipelines, DB endpoints, RUM tools |
| **Scoped data, shared logic** | Change Impact, Incident Learning, Backend Architecture, Product Understanding | Same code; graphs and rules tagged with `app_id` |
| **Cloud-agnostic** | Everything else | Work on git + constitution only |

**Rule of thumb:** needs cloud credentials → per-app adapter. Needs git + constitution only →
unchanged.
