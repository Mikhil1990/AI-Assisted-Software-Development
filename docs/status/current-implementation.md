# Current Implementation — Phase 0

**Stable architectural narrative now lives in [architecture/](../architecture/01-introduction-and-goals.md)**
(arc42) and [product/](../product/personas.md) (personas, journeys, HITL decision model) — this file
stays the frequently-updated, dated build-status ledger those sections link out to.

Maps [specs/phase-0/](../constitution/specs/phase-0/) to what is built today. Diagram scope follows [diagrams/README.md](../diagrams/README.md) (Tier A + B + C items for Phase 0–1). Detailed runnability: [specs/phase-0/implementation-status.md](../constitution/specs/phase-0/implementation-status.md).

**Mermaid sources:** [docs/diagrams/](../diagrams/README.md) — start with [**00-implemented-execution-detailed.mmd**](../diagrams/00-implemented-execution-detailed.mmd) for the full executed flow

**Legend:** ✅ implemented & runnable locally · ⚠️ code-complete, needs live env · ⬜ not started


**This file is an index.** It was ~5,500 words in one page; as of 2026-08-22 each section is
its own file so an agent (or a person) can open one topic instead of the whole ledger. The
headings below are kept so existing deep links (`current-implementation.md#...`) still resolve.

| Section | File | Answers |
|---|---|---|
| Direction & the six-agent loop | [direction-wedge.md](direction-wedge.md) | What are we building right now, and why this scope? |
| Connectors | [connectors.md](connectors.md) | What integrations exist, what's missing? |
| Backend / UI | [backend-ui.md](backend-ui.md) | What does Phase B v1 + the SPA actually ship? |
| Plugin packaging | [plugin-packaging.md](plugin-packaging.md) | How is the Claude Code plugin laid out, tested, published? |
| Spec map & diagrams | [spec-map-and-diagrams.md](spec-map-and-diagrams.md) | Which spec maps to which module? Where are the diagrams? |
| Not built yet | [not-built.md](not-built.md) | What's still open? |

---

## Direction: Claude Code ecosystem wedge (current priority)

→ [direction-wedge.md](direction-wedge.md) — the wedge rationale, the 2026-08-16 expansion to a
six-agent closed loop, the Fireworks model-provider decision, the GCP + Supabase deployment
decision, and the open-source agent-studio gap review.

### Model provider: Fireworks as a first-class option (2026-08-16)

→ [direction-wedge.md § Model provider](direction-wedge.md#model-provider-fireworks-as-a-first-class-option-2026-08-16)

### Deployment target: GCP + Supabase (2026-08-16)

→ [direction-wedge.md § Deployment target](direction-wedge.md#deployment-target-gcp--supabase-2026-08-16)

> **Superseded — heading kept so existing deep links resolve.** We host on **Azure**
> (`app.vyomgrid.com`); Azure, GCP and AWS are all first-class *customer* deployment targets
> ([ADR 0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)).
> Current deployment state: [deployment.md](deployment.md) and
> [architecture/07-deployment-view.md](../architecture/07-deployment-view.md).

### Connectors required for the closed loop

→ [connectors.md](connectors.md)

### Backend / UI — Phase B v1 built (2026-08-10)

→ [backend-ui.md](backend-ui.md)

### Claude Code plugin structure

→ [plugin-packaging.md](plugin-packaging.md)

---

## Spec → implementation map

→ [spec-map-and-diagrams.md](spec-map-and-diagrams.md)

## Diagrams

→ [spec-map-and-diagrams.md § Diagrams](spec-map-and-diagrams.md#diagrams)

## What is not built yet

→ [not-built.md](not-built.md)

---

What to pick up next: [roadmap/unit-catalog.md](../roadmap/unit-catalog.md) — the flat unit catalog
that replaced the phases as a plan ([ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md);
[ADR 0055](../decisions/0055-the-unit-catalog-is-the-single-planning-document-the-runbook-is-retired.md) made it
the single planning document). The per-phase roadmap files are the historical record only:
[docs/archive/](../archive/README.md) — never plan from them.
