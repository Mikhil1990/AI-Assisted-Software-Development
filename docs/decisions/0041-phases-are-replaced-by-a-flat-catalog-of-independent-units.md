# 0041. Phases are replaced by a flat catalog of independent units

**Status:** Accepted
**Date:** 2026-08-28

## Context

Work here has been organised into eight phases — 0, 1, 2, 3, 4, B, C, D — since
[implementation-plan.md](../archive/roadmap/implementation-plan.md) was written. They accumulated rather than
were designed, and they sit on **two orthogonal axes at once**:

- **0, 1, 2, 3, 4 are SKU-shaped** — each delivers a customer-visible capability tied to a Minimum
  Viable Case.
- **B, C, D are layer-shaped** — each delivers a slab of platform underneath all of the SKUs.

Neither axis yields an independent unit, and the reason is structural: every SKU needs a slab, and every
slab was sized to serve all the SKUs. The failure this produces is visible in Phase D. It absorbed the
UI requirement of four SKU phases ([ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md)),
grew to nine specs covering auth, multi-tenancy, a shell, a fleet view, onboarding, an IDE client, a
notification service and a context-memory layer — larger than Phases 0, B and C combined — and acquired
no cut line. That is [open question #20](../vision/open-questions.md), open since 2026-08-23 with its
own revisit condition ("once D1 is built") already passed.

Three further pressures make the phase model actively wrong rather than merely untidy:

- **[ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) as amended
  (2026-08-27) inverts sequencing**: sign an org, then build what that org needs. A real customer
  requirement outranks any pre-declared order. A plan expressed as an ordered sequence of phases cannot
  express that, and would have to be violated to follow it.
- **Work that crosses every phase now exists.** Closing the deploy packaging gap covers three clouds at
  once ([ADR 0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)). The
  [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) auth gap is a defect against a
  decision spanning Phases B and D. The stakeholder-graph work forced by ADRs
  [0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
  [0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) and
  [0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) belongs to no
  phase at all.
- **The document layer and the after-the-code half have no owner.** [product-vision.md §6.4](../vision/product-vision.md)
  is covered by no phase, and the roadmap says so explicitly.

## Decision

**The eight phases are retired as a plan. Work is organised as a flat catalog of independent units:
[docs/roadmap/unit-catalog.md](../roadmap/unit-catalog.md).**

- **A unit must pass the separability test — all four parts, answered in writing in the catalog:**
  1. It can be started without any other unqueued unit finishing first.
  2. It has its own verifiable done-condition, stated as a **named command and its expected output** —
     never a description.
  3. Abandoning it half-built leaves the system working.
  4. It is sized to one session, or a short chain of sessions. A unit that fails this is split, and the
     catalog states where.
- **There is no order.** The catalog is a catalog, not a pipeline. Units carry **tracks** (`R`, `P`, `S`,
  `D`, `A`, `X`) which are navigational labels with no sequencing meaning, and a **stream**
  ([CLAUDE.md §10](../../CLAUDE.md)) which routes the session's ledger entry. Any unit outside a declared
  chain may be taken first.
- **Dependencies are declared, never implied.** Five units depend on another unit, across four chains,
  and the catalog names each one explicitly. Everything else is startable cold. A dependency discovered later is written into
  the catalog rather than absorbed into an ordering.
- **A unit is not a spec.** Existing specs are **not renumbered**. Each maps to the unit that now owns it,
  in the catalog's mapping table; `phase-d/07` remains `phase-d/07` forever.
- **Phase D ceases to exist as a phase.** Its six built specs are history; its three unbuilt ones become
  units alongside everything else, with no residual claim to be built together or first.

## Rejected alternatives

- **Keep the phases and draw a cut line through Phase D** (the shape #20 literally asked for). Rejected:
  it fixes one lump and leaves the mechanism that produced it. The next absorbing layer would repeat it.
- **Add a Phase E for the document layer and the after-the-code half.** Rejected for the same reason,
  more so — it is precisely how Phase D was created.
- **Cut by SKU only, dissolving the platform phases into the SKUs that need them.** Rejected: every SKU
  drags a slab of platform in behind it, which is failure of separability test 1 by construction.
- **Cut by ADR — one unit per accepted decision.** Rejected: ADRs record decisions, not work. Some imply
  no work (0033), some imply six units (0037), and several units serve no single ADR.
- **Split the deploy packaging unit by cloud** (three units, one per cloud). Rejected —
  [ADR 0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) forbids exactly this
  tiering. The unit is split by *step* instead.
- **Keep phases for communication and use units only internally.** Rejected: two plans is worse than
  either, and the phase names would keep leaking sequencing back in.

## Consequences

- **[Open question #20](../vision/open-questions.md) is closed** — Phase D was a program, and the answer
  is not a cut line but the dissolution of the container.
- **[implementation-plan.md](../archive/roadmap/implementation-plan.md) is superseded as a plan.** It and the
  eight per-phase files are retained as historical records of what each phase set out to deliver; the
  catalog is what a session reads to pick up work.
- **[ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md)'s product claim survives; its
  phase framing does not.** "One platform, three surfaces" is still how the product is shaped. "Phase D,
  sequenced ahead of Phases 2–4" is retired.
- **[CLAUDE.md §2 (the spec lane) is unchanged.** A unit is scheduled as a spec and built through Mode A
  / Mode B exactly as before. The catalog changes *what gets picked up next*, not how it is executed.
- **[specs/README.md](../constitution/specs/README.md) remains the authority on build status** and gains a
  pointer to the mapping table. Its phase groupings become historical grouping, not scheduling.
- **The backlog ([status/backlog.md](../status/backlog.md)) draws from the catalog.** A session with no
  named task takes the top unchecked item for its stream, as before; what may be added to the queue is
  now a unit.
- **Nothing is orphaned, and two things are explicitly homeless-by-decision** rather than assigned a
  unit to look tidy: `phase-1/08`'s registry (probably superseded by hosted orgs, unconfirmed) and the
  triage agent (deliberately unscheduled). Both are stated as such in the catalog.
