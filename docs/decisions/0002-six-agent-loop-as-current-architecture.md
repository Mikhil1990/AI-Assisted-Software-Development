# 0002. Arc42 describes the six-agent wedge as the current architecture, not the long-term vision

**Status:** Accepted
**Date:** 2026-08-22

## Context

`docs/` previously mixed a long-term ~20-agent multi-cloud platform vision
(`objective.md`) with the near-term wedge status ledger (`current-implementation.md`,
`implementation-plan.md`) inside the same flat folder, with `objective.md` and a `components/` index
reading as the primary framing document even though the wedge (six agents + dashboard) is what
actually exists and is being built. Introducing arc42 required deciding which system it describes.

## Decision

The arc42 documents under `docs/architecture/` describe the system **as it is being built now**: the
six-agent closed loop (Product Understanding, Change Impact Analysis, Incident Learning, Code
Correction, Feature Planning, Feature Build) plus the dashboard and HITL approval layer. The full
~20-agent, multi-cloud, multi-tenant platform vision is relocated to `docs/vision/` as an explicit
future-scope appendix, referenced from arc42's building-block view and solution strategy, but never
described as though it were already built.

## Consequences

- `docs/architecture/*.md` never needs a "long-term" vs. "near-term" disclaimer inline — that split now
  lives at the folder level (`architecture/` vs `vision/`).
- `docs/vision/components/*.md` specs remain valid as a future-scope catalog (linked from
  [05-building-block-view.md](../architecture/05-building-block-view.md)), not deleted or rewritten.
- ~~Frequently-updated build-status ledgers (`current-implementation.md`, `implementation-plan.md`,
  `flow-charts.md`) stay at `docs/` root rather than folding into `architecture/`.~~
  **Amended by [0004](0004-docs-layered-by-volatility-and-audience.md):** those ledgers now live in
  `status/` and `roadmap/`, and `flow-charts.md` is folded into `diagrams/README.md`. The principle
  is unchanged — arc42 stays narrative-stable and links out for what's actually built today.
- If the long-term vision is ever promoted to "what we're actually building," this ADR is superseded
  and `vision/objective.md`'s content moves into `architecture/` in its place.
