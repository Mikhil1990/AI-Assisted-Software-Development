# Session backlog — the queue for app-initiated docs-lane work

Per [CLAUDE.md §10](../../CLAUDE.md). Sessions run one at a time. A session with no
named task takes the **top unchecked item for its stream**, does it, checks it off,
and appends its outcome to that stream's ledger.

- Items are ordered within a stream; order across streams doesn't matter.
- Only docs-lane items belong here (questions, ADRs, specs, `docs/` edits). Code work
  is scheduled through the spec lane / `/tech-change` on a local machine, not here.
- Add an item as `- [ ] (stream) one line — what "done" looks like`.

## Queue

*(Empty. Add items as `- [ ] (stream) one line — what "done" looks like`. Candidates come from the
[unit catalog](../roadmap/unit-catalog.md); note that most units need a **Mode A** decision session
before they are buildable, and that per [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
as amended a signed org's requirement outranks anything queued here.)*

## Done

### 2026-08-28
- [x] (meta) **Re-cut the phase plan for maximum separability** — done. [ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
      retires the eight phases; [roadmap/unit-catalog.md](../roadmap/unit-catalog.md) holds 28 units in
      six tracks with no order, each with its separability answers and a command-shaped done-condition,
      and a spec mapping table with two items explicitly recorded as homeless rather than assigned a unit
      to look tidy. Two open questions closed on the way —
      [#16](../vision/open-questions.md) by [ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
      and [#22](../vision/open-questions.md) by [ADR 0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md);
      [#20](../vision/open-questions.md) closed by 0041. Ledgers:
      [direction-wedge](direction-wedge.md), [agent-context](agent-context.md). The brief this ran from
      is preserved below.

### Brief — phase re-cut for separability (queued 2026-08-27, completed 2026-08-28)

**Goal.** Today's phases (0, 1, 2, 3, 4, B, C, D) are historical accidents — some are SKU-shaped, some
are platform-shaped, and Phase D alone is larger than 0, B and C combined
([#20](../vision/open-questions.md)). Re-cut them so units are **as independent as possible**, so a unit
can be run on its own or dropped into a queue without dragging others in.

**The separability test each proposed unit must pass:**
1. It can be started without any other unqueued unit being finished first.
2. It has its own verifiable done-condition, stated as a command and expected output.
3. Abandoning it half-built leaves the system working.
4. It maps to work one session, or a short chain of sessions, can actually finish.

**Constraints that are already decided — do not re-open, read them first:**
- Product shape: ADRs [0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)
  (hosted app is the product), [0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  (org connection is the unit; tool-agnostic), [0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
  (all auth through the hosted app; **code does not match — this is real work to schedule**),
  [0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) (three clouds,
  packaging closes once for all three).
- Document layer: ADRs [0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
  (baseline is derived current state), [0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (only humans ratify; per-stakeholder queues; `assigned_to` and `ratified_against_version` are now
  required work).
- Sequencing pressure: [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
  as amended — **sign an org, then build what it needs.** A real customer requirement outranks any
  pre-declared order, so the re-cut must be re-orderable, not a fixed pipeline.

**Known lumps to break up or isolate:** Phase D (nine specs, six built); "close the deploy packaging gap"
(one unit, three clouds); the ADR 0032 auth gap (hosted-only auth + native run reporting); the document
layer's four missing pieces (baseline object, `Section` entity, correspondence edges, staleness
propagation); the after-code half, which no unit owns at all.

**Do not:** write code · answer [#16](../vision/open-questions.md), [#22](../vision/open-questions.md) or
any open decision in passing · renumber existing specs (map them instead) · rewrite `docs/status/` history.

**Open first:** [specs/README.md](../constitution/specs/README.md) (the authority on what is built),
[roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md), the last five
[direction-wedge.md](direction-wedge.md) entries, and [#20](../vision/open-questions.md).

### 2026-08-27
- [x] (meta) Establish the four streams, the queue, and the app = docs-lane rule — CLAUDE.md §10, [ADR 0029](../decisions/0029-app-sessions-restricted-to-docs-lane.md).
