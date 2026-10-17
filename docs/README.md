# Documentation

**Start here → [architecture/01-introduction-and-goals.md](architecture/01-introduction-and-goals.md)**

An arc42 description of the system as it is actually being built: a six-agent closed loop (Product
Understanding, Change Impact Analysis, Incident Learning, Code Correction, Feature Planning, Feature
Build) plus a **dashboard-first** human-in-the-loop layer, with decisions routed to eight named
personas.

**Why any of it exists → [vision/product-vision.md](vision/product-vision.md).** Short version: writing
code was never the slow part — the delivery cycle is consumed by two sync problems either side of it,
getting stakeholders agreed on what's needed *before*, and getting the built thing deployed and adopted
*after*. The bet is that people manage specs and agents do the execution for both halves. The
architecture below is the near-term wedge, which is narrower than that on purpose.

## Layers

Every document lives in a folder named for its volatility and audience — nothing sits at the root
([ADR 0004](decisions/0004-docs-layered-by-volatility-and-audience.md)).

| Folder | Answers | Changes | Start with |
|---|---|---|---|
| **[architecture/](architecture/01-introduction-and-goals.md)** | How does it work? | rarely | [01 — Introduction & goals](architecture/01-introduction-and-goals.md) |
| **[architecture/blocks/](architecture/blocks/README.md)** | What does each agent actually do? | with the code | [blocks index](architecture/blocks/README.md) |
| **[architecture/workflows/](architecture/workflows/01-repo-and-product-brain.md)** | How does one standing workflow run, step by step? (repo → brain → cloud; the work cycle) | with the code | [01 — repo & product brain](architecture/workflows/01-repo-and-product-brain.md) · [02 — persona work cycle](architecture/workflows/02-persona-work-cycle.md) |
| **[constitution/product/](constitution/product/README.md)** | How should an agent work in *this* repo? | when seams or guardrails change | [product constitution index](constitution/product/README.md) |
| **[product/](product/README.md)** | Who decides what, and where? | rarely | [HITL decision model](product/hitl-decision-model.md) |
| **[decisions/](decisions/)** | Why is it like this? | kept current in place | [09 — ADR index](architecture/09-architecture-decisions.md) |
| **[status/](status/current-implementation.md)** | What's true today? | weekly | [status/current-implementation.md](status/current-implementation.md) |
| **[roadmap/](roadmap/unit-catalog.md)** | What's next? | per unit | **[roadmap/unit-catalog.md](roadmap/unit-catalog.md)** — the flat catalog of independent units that replaced the phases ([ADR 0041](decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)) |
| **[constitution/specs/](constitution/specs/README.md)** | What was each feature meant to do, and what shipped? | per feature | [spec index — all phases](constitution/specs/README.md) |
| **[vision/](vision/product-vision.md)** | Where does this end up? | rarely | [product-vision.md](vision/product-vision.md) — then [objective.md](vision/objective.md), [spec-ontology.md](vision/spec-ontology.md), [knowledge-placement.md](vision/knowledge-placement.md), [future-activities.md](vision/future-activities.md) |
| **[diagrams/](diagrams/README.md)** | Show me. | with the code | [diagram index](diagrams/README.md) |

`constitution/product/` and `docs/product/` share a word and answer different questions. The first
is the coding workshop for this tree (rules, skills, map). The second is HITL routing for this
platform (personas, gates, approval schema). Neither is a customer’s hosted brain; the onboarding
template that *is* that split lives in [future-activities.md](vision/future-activities.md) D and F.

`status/` and `roadmap/` are **indexes**, not single pages — each section/phase is its own file so
one topic can be opened without loading the whole ledger (2026-08-22):

- **status/** → [direction-wedge](status/direction-wedge.md) · [connectors](status/connectors.md) · [backend-ui](status/backend-ui.md) · [plugin-packaging](status/plugin-packaging.md) · [spec-map-and-diagrams](status/spec-map-and-diagrams.md) · [not-built](status/not-built.md)
- **status/ — session queue and per-stream ledgers** (2026-08-27, [CLAUDE.md §10](../CLAUDE.md)) → [backlog](status/backlog.md) · [frontend-ux](status/frontend-ux.md) · [agent-context](status/agent-context.md) · [deployment](status/deployment.md) · [stakeholder-sync](status/stakeholder-sync.md)
- **status/ — per-phase implementation logs** → [phase-2](status/phase-2-implementation-log.md) · [phase-3](status/phase-3-implementation-log.md) · [phase-4](status/phase-4-implementation-log.md) · [phase-d](status/phase-d-implementation-log.md)
- **roadmap/** → **[unit catalog](roadmap/unit-catalog.md)** (current) · the per-phase files below are the **historical record** of what each phase set out to deliver, superseded as a plan 2026-08-28: [phase 0](archive/roadmap/phase-0-dev-sandbox.md) (+ [phase-0 flows](archive/roadmap/phase-0-bootstrapping-flows.md)) · [phase B](archive/roadmap/phase-b-monitoring-and-human-platform.md) · [phase C](archive/roadmap/phase-c-docs-code-bridge.md) · [phase D](archive/roadmap/phase-d-product-surfaces.md) · [phase 1](archive/roadmap/phase-1-change-impact.md) · [phase 2](archive/roadmap/phase-2-specs-and-codegen.md) · [phase 3](archive/roadmap/phase-3-diagnostics.md) · [phase 4](archive/roadmap/phase-4-audits.md)

## By question

**The routing table lives in [CLAUDE.md §6](../CLAUDE.md)** — one authored copy, per
[ADR 0066](decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md). It used to
be restated here and in `constitution/product/knowledge-architecture.md`, and the three drifted.
Add a row there, not here.

This page stays the map of the docs *tree*: the layers above, the arc42 section list below, and the
conventions at the end.

## arc42 sections

| # | Section | # | Section |
|---|---|---|---|
| 1 | [Introduction & goals](architecture/01-introduction-and-goals.md) | 7 | [Deployment view](architecture/07-deployment-view.md) |
| 2 | [Constraints](architecture/02-constraints.md) | 8 | [Crosscutting concepts](architecture/08-crosscutting-concepts.md) |
| 3 | [Context & scope](architecture/03-context-and-scope.md) | 9 | [Architecture decisions](architecture/09-architecture-decisions.md) |
| 4 | [Solution strategy](architecture/04-solution-strategy.md) | 10 | [Quality requirements](architecture/10-quality-requirements.md) |
| 5 | [Building block view](architecture/05-building-block-view.md) | 11 | [Risks & technical debt](architecture/11-risks-and-technical-debt.md) |
| 6 | [Runtime view](architecture/06-runtime-view.md) | 12 | [Glossary](architecture/12-glossary.md) |

## Conventions

- **Status legend, used everywhere:** ✅ implemented & runnable · ⚠️ code-complete or partial, needs
  a live env · ⬜ not started.
- **arc42 stays narrative-stable.** It never inlines build status; it links to `status/`.
- **`status/` and `roadmap/` never re-argue a decision.** They link to `decisions/`.
- **`vision/` is never written as though it were built.** When it disagrees with `architecture/`,
  `architecture/` wins. Where a slice of a vision doc *has* been built — as of 2026-08-27 exactly one,
  the Feature Dossier flow ([ADR 0022](decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
  — the vision doc says so explicitly and names what around it is still not built. Silence there is
  what let the roadmap claim for three days that none of it existed.
- **A new significant decision gets an ADR** using [the template](decisions/0000-template.md), before
  the code. A new approval gate gets a row in
  [hitl-decision-model.md](product/hitl-decision-model.md) before the screen.
- **A document that fits no layer** means the layering is wrong — not that the root needs a new file.
