# 0004. Docs are layered by volatility and audience, with nothing at the root

**Status:** Accepted
**Date:** 2026-08-22
**Amends:** [0002](0002-six-agent-loop-as-current-architecture.md) (third consequence bullet)

## Context

[ADR 0002](0002-six-agent-loop-as-current-architecture.md) established `architecture/` vs `vision/`
and left the frequently-updated ledgers (`current-implementation.md`, `implementation-plan.md`,
`flow-charts.md`) at `docs/` root. Three loose files with no folder identity is not a layer — it's a
residue, and it left `docs/` root mixed-purpose. Separately, `flow-charts.md` and
`diagrams/README.md` had become two indexes of the same diagram set, and `docs/README.md` had
absorbed the entire ~20-component catalog into the front door.

## Decision

Every document lives in a folder named for its **volatility and audience**; `docs/README.md` is the
only file at the root.

| Folder | Volatility | Audience |
|---|---|---|
| `architecture/` | stable narrative | anyone asking how it works |
| `architecture/blocks/` | changes with the code | anyone reading one agent |
| `product/` | stable | anyone asking who decides what |
| `decisions/` | append-only | anyone asking why |
| `status/` | changes weekly | anyone asking what's true today |
| `roadmap/` | changes per phase | anyone asking what's next |
| `vision/` | rarely | anyone asking where this ends up |
| `diagrams/` | with the code | anyone who prefers a picture |

`status/` and `roadmap/` are separate because "what is true now" and "what we plan" answer different
questions and go stale at different rates. `flow-charts.md` is folded into `diagrams/README.md` —
one diagram index. The component catalog moves to `vision/components/README.md`.

## Consequences

- The third consequence bullet of ADR 0002 ("ledgers stay at `docs/` root") no longer holds. The
  principle it protected — arc42 stays narrative-stable and links out for current status — is
  unchanged and better served by `status/`.
- arc42 links out to `../status/` and `../roadmap/` rather than sibling files.
- Every inbound link from code comments, `specs/`, and package READMEs was rewritten; new links must
  use the layered paths.
- A document that doesn't fit a layer is a signal the layering is wrong, not a reason for a new root
  file.
