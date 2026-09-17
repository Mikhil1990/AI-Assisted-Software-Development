# Archive — superseded material. Sessions do not load this.

Everything in this directory has been **superseded, retired, or replaced**. It is kept because
[ADR 0004](../decisions/0004-docs-layered-by-volatility-and-audience.md) makes `decisions/`
append-only and because several review-baseline specs cite these files by name — deleting them
would break the record. It is *not* kept because any of it is still true.

**The rule ([ADR 0066](../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)):
never read a fact from this directory, never reconcile a change into it, and never follow a
process described here.** Nothing under `docs/archive/` is indexed into the docs↔code bridge
(`agent_core/context/docs_bridge.py::EXCLUDED_DOC_DIRS`), so the `docs_sync` hook will never name
an archived section as a reconcile target. If a link brought you here, the live answer is in the
table below.

## What is here, and what replaced it

| Archived | Why | Read instead |
|---|---|---|
| `constitution/arc42-template-EN.md` | Blank vendor template; the filled product is the real one | [architecture/01–12](../architecture/01-introduction-and-goals.md) |
| `constitution/10-backend.md`, `20-api.md`, `30-data.md`, `40-infra.md` | Generic domain questionnaires. Mode A and Mode B never loaded them; `CLAUDE.md` only ever named `90` and `99` | [product-rules.md](../constitution/product/product-rules.md), [map/](../constitution/product/map/README.md), [architecture/](../architecture/01-introduction-and-goals.md) |
| `constitution/02-technology-decision-constitution.md` | Product-neutral "don't pick a stack for elegance". This repo's version of that rule is guardrail **N9** plus the ADRs | [guardrails.md](../constitution/product/guardrails.md) N9, [architecture/02-constraints.md](../architecture/02-constraints.md) |
| `constitution/05-repo-fit.md` | Same rule as guardrail **A12** (match local convention) | [guardrails.md](../constitution/product/guardrails.md) A12 |
| `product/dashboard-spec.md` | Superseded by Phase D's four-location navigation. **Do not implement a screen from it** | [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), [hitl-decision-model.md](../product/hitl-decision-model.md), [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md) |
| `roadmap/implementation-plan.md` + `roadmap/phase-*.md` | Phases are retired as a way of scheduling work | [ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md), [unit-catalog.md](../roadmap/unit-catalog.md) |
| `constitution/00-orchestrator.md` | Generic Mode A prompt sketch, superseded by CLAUDE.md §2.2 + `90-spec-synthesizer.md` + `99-execution-enforcement.md`; nothing routed to it by name | [CLAUDE.md](../../CLAUDE.md) §2.2, [constitution/90-spec-synthesizer.md](../constitution/90-spec-synthesizer.md), [constitution/99-execution-enforcement.md](../constitution/99-execution-enforcement.md) |
| `status/mode-a-sync-plugin-workflow.md` | One-off Mode A session prompt for unit D14; D14 is built | [unit-catalog.md](../roadmap/unit-catalog.md) |
| `vision/item-list.md` | The Phase 0/1 question list, fully superseded by its own banner (2026-08-27); moved here as a layer move | The stub at [vision/item-list.md](../vision/item-list.md) keeps the banner's "where it was settled" table; open questions: [open-questions.md](../vision/open-questions.md) |

The phase-0/1/2/3/4/B/C/D **specs** under `docs/constitution/specs/` are *not* archived: they are
review baselines (retrospective records of shipped code) and stay where the spec index can render
their Status lines.
