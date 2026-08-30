# 0066. Close-the-loop writes one diary and one current-truth home

**Status:** Accepted
**Date:** 2026-08-31

Amends [0004](0004-docs-layered-by-volatility-and-audience.md) (docs layering) and
[0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
(generated views). Softens guardrails **A3** and **N12**.

## Context

Doc churn outruns code churn. Measured over the 30 commits ending at `e360cbb` (2026-08-31):
**27,392 doc lines changed against 16,829 code lines** — 1.6:1. That ratio is not caused by
specs (`constitution/specs/` is the work product of Mode A, not overhead). It is caused by the
**close-the-loop write set**: the number of hand-maintained homes a single behaviour change is
required to be written into.

[ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
diagnosed "nine places asserting build status" and fixed the *generated* half — build status now
has one authored source (each spec-plan's `**Status:**` line) rendered into `specs/README.md`,
`status/not-built.md`, `roadmap/unit-catalog.md` and `CLAUDE.md` §8. It explicitly did not shrink
what a session is required to *write*. Three costs survived it:

1. **Three diaries for one sitting.** A Mode B session appends the same narrative to
   `status/<phase>-implementation-log.md`, to its stream ledger (`deployment.md`,
   `agent-context.md`, …) **and** to `direction-wedge.md`. ADR 0051 already ruled that the wedge
   records direction only, but task files kept instructing the third write: `phase-b/28 tasks/02`
   step 9 and `phase-b/12 tasks/03` both mandate a wedge line for a build event.
2. **Hand tables sitting beside generated blocks.** `status/not-built.md` carries a generated
   `spec-status` block *and* a hand "Open gaps" table *and* a frozen "Superseded table
   (2026-08-27)". `architecture/09-architecture-decisions.md` is a hand ADR index that had drifted
   to **39 rows topping out at ADR 0050 while 66 ADRs existed** — a stale copy of a directory
   listing.
3. **Superseded material left in the live tree.** `constitution/arc42-template-EN.md` (a blank
   vendor template, zero inbound references), the four domain questionnaires
   `10-backend`/`20-api`/`30-data`/`40-infra` (referenced only by a phase-0 review baseline, never
   loaded by Mode A or Mode B), `02-technology-decision-constitution.md`, `05-repo-fit.md`,
   `product/dashboard-spec.md` (superseded by [0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md))
   and the retired `roadmap/phase-*.md` files all remain where a session can load them, and some
   are still linked from live documents.

Three separate documents also carry the same "where does the answer live" routing table:
`CLAUDE.md` §6, `docs/README.md` §*By question*, and `product/knowledge-architecture.md` §4.

## Decision

**A session writes each fact once: one diary entry, and one authored home for current truth.**
Concretely, five rules bind every lane from this date:

1. **One diary per session.** Append to the implementation log **or** the stream ledger, never
   both. Spec-lane sessions use `status/<phase>-implementation-log.md`; non-spec lanes use the
   stream ledger. `direction-wedge.md` is written **only when direction changed** — what we
   decided to pursue or stop pursuing. A build event is never a wedge entry.
2. **Never hand-edit a file that has a generated block for that fact.** `not-built.md`'s build
   status, `specs/README.md`, `unit-catalog.md`, `CLAUDE.md` §8 and — new in this ADR —
   `architecture/09`'s ADR table are rendered by `scripts/spec_status_rollup.py`. Superseded
   tables are deleted rather than frozen in place; git holds the history.
3. **`map/03-runtime-flows.md` and `architecture/06-runtime-view.md` are not duplicates and are
   not merged.** `map/03` is step→function resolution and is mandatory whenever a flow's wiring
   changes. `architecture/06` is the human narrative and is updated **only when the scenario's
   story changes** — a new participant, a reordered gate, a different outcome. Rewiring that
   leaves the story intact touches `map/03` alone.
4. **One authored routing table: `CLAUDE.md` §6.** `docs/README.md` and
   `knowledge-architecture.md` point at it rather than restating it. CLAUDE.md is loaded every
   session regardless, so making it the pointer would cost a file read on the most frequent
   operation in the repo.
5. **Superseded material moves to `docs/archive/`**, which carries a README stating that sessions
   never load it. Archiving is not deletion: inbound links from live documents are repointed, and
   links from review-baseline specs (which are append-only history) are left intact.

**Rejected: deleting the superseded files outright.** `guardrails.md` rule A12 cites
`05-repo-fit.md` as its rationale, and phase-0 spec-plans cite the domain questionnaires as review
baselines. Deleting breaks live citations and rewrites append-only history for a saving git
already provides.

**Rejected: archiving the built-phase implementation logs.** They are 3,100+ lines each, but ADR
0051 already gave them generated `log-index` blocks and sessions read them by `sed` line range, so
their cost at read time is near zero. Moving them would break the log-index hook and dozens of
links to buy nothing. The cost was never that the logs exist — it was that a session wrote three
of them.

**Rejected: collapsing `map/03` into `architecture/06`.** They differ in resolution, not content:
13 function-level flows against 8 narrative scenarios. Collapsing loses the step→function table,
which is the half the codebase graph cannot reconstruct.

## Consequences

- A Mode B close-the-loop drops from three diary writes to one, and from two hand build-status
  edits to zero. The expected effect is on doc *churn*, not doc *count* — nothing that is true
  today stops being written down.
- `scripts/spec_status_rollup.py` grows a second generated block type (`adr-index`) and a second
  authored source (the `**Status:**` line of each file in `docs/decisions/`). An ADR whose status
  line is malformed now fails `--check`.
- **Losing the wedge line for build events means `direction-wedge.md` stops being a session
  index.** That is intended — the implementation log is the index, and it has one. Anyone who used
  the wedge to reconstruct chronology uses the log's generated index instead.
- Guardrail **A3** narrows from "a dated entry in the right `docs/status/` file" to "*one* dated
  entry in the *one* right file". Guardrail **N12** keeps its append-only rule for ledger
  *entries*, but no longer protects superseded tables inside otherwise-live documents from
  deletion.
- `docs/archive/` becomes a place sessions can be told not to load. That only holds while the
  bridge index and the routing table exclude it; both are updated by this change.
