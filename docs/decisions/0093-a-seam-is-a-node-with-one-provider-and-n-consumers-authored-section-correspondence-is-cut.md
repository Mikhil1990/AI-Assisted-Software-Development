# 0093. A seam is a node with one provider and N consumers; authored section↔section correspondence is cut

**Status:** Accepted
**Date:** 2026-09-05
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(the product-scope lift, and the rule that blocks and seams are unsigned rows belonging to one
section), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(no budget, no cap, nothing auto-resolves), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(`observed` vs `ratified`).
**Narrows:** [spec-ontology.md](../vision/spec-ontology.md) § *Relationships* — one of its three
relationship types is removed, and one is generalized.
**Retires:** `section_correspondence_edges` (Alembic `0024`), whose own docstring already calls it a
disposable projection.
**Scopes:** unit **D8**; spec [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
`tasks/03`.

## Context

[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
lifts the arc42 section to product scope and says the roster and the seam records hang off §05 as
unsigned rows. It does not say what those rows *are*. Three things had to be settled before a schema
can be written, and all three were settled in the 2026-09-05 brainstorm
([the-product-brain.md](../vision/the-product-brain.md) § *The structure*):

1. **Is a seam an edge between two blocks, or an object in its own right?** An edge cannot carry a
   contract's identity, its owner, its stability, or a consumer *list* — and a product routinely has
   several distinct relationships between the same pair of blocks.
2. **Does the ontology's authored section↔section *Correspondence* survive?** It is the mechanism
   [spec-ontology.md](../vision/spec-ontology.md) § *Staleness is the point* uses for its worked
   example (01 → 04 → 05), and unit D2 built a *section↔code* version of it, not a section↔section one.
3. **Where do seams live in arc42?** §05 white-box, §08 crosscutting concepts, or neither.

Prior art consulted and recorded as evidence, not authority: Backstage's well-known relations model
`API` as its own entity kind — which is why `providesApi`/`consumesApi` work at all — and Backstage
cannot express two distinct relations between the same pair of entities; Pact Broker's
consumer/provider matrix; the DDD context-map relationship vocabulary; and the traceability literature
on hand-maintained links, which is consistent that they decay first.

## Decision

### 1. A seam is a node: exactly one provider, N consumers

`product_seams` is its own row, not an edge:

| Column | Meaning |
|---|---|
| `seam_key` | stable identifier within the product |
| `provider_block_key` | **exactly one** — a contract has one owner or it has none |
| `contract_kind` | what kind of thing it is (HTTP route prefix, queue topic, table, package, …) |
| `identifier` | the **real** route prefix / topic / table / package name — not a description of one |
| `owner_persona` | who is accountable, inherited from the describing section |
| `stability` | how much a consumer may rely on it |
| `relationship` | the DDD context-map relationship term |

Consumers are `seam_consumers` rows (seam ↔ consuming block). **A seam with two providers is not
representable, deliberately** — if two blocks both provide it, they are providing two seams that
happen to look alike, and saying so is the point.

**The platform stores identity, ownership and the consumer list. It never stores the schema.** No
request/response body, no message payload shape, no table DDL. This is why it cannot compute whether a
change is breaking (§4 below), and that limitation is chosen: Pact and Buf already do schema-level
breaking-change detection, and rebuilding either is out of scope for a description layer.

### 2. Blocks are rows too, at "one deployable thing" grain

`product_blocks`: `block_key`, name, a one-line purpose, `kind` ∈
`service｜app｜library｜datastore｜job｜external`, and an owner persona.

**Grain rule of thumb, written down because it has no enforcement:** *one block = one deployable
thing, or one datastore, or one external system.* It is not validated, not capped, and not warned
about — [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)'s
reasoning against caps applies unchanged. Grain drift is a **bounded noise cost, not the headline
risk**: level 1 must be correct and **over-inclusive**, and level 2 re-decides inside the repo against
that repo's own code index ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)).
The one case level 2 cannot repair is a block that **spans two repos** — the rule of thumb is what
mostly prevents it, and the M:N roster is what makes it representable when it happens anyway.

### 3. The authored section↔section correspondence is CUT

[spec-ontology.md](../vision/spec-ontology.md) names three relationship types — **Correspondence**
(section ↔ section), **Review** (section → persona), **Realization** (section → artifact). This
decision **removes Correspondence in its authored form.**

**Two pages flag each other only when they share a block.** Staleness propagates through the roster,
which has an evidence source, rather than through a hand-drawn pair, which does not.

**Accepted, permanent loss, stated plainly:** amending §01 no longer stales §04, and §04 no longer
stales §05. The ontology's worked 01→04→05 chain — the example it uses to explain staleness at all —
does not survive. Nothing replaces it for sections with no block in common.

The reason is evidence, not economy. A section↔section link has **no derivation source**: no agent
produces it, no code implies it, and nothing detects when it becomes wrong. It would be typed by a
human once and then be quietly false — the decay mode the traceability literature identifies first,
and the same failure IDP catalog YAML shows in the field. A link the system cannot check is worse than
no link, because staleness computed from it looks authoritative.

**This is the one part of this ADR set most likely to be argued with.** It is recorded as a
subtraction, with its cost named, so that re-adding it is a decision someone makes on purpose and
supersedes this ADR to make.

### 4. Five typed links, and that is the whole graph

`realizes` (connection → block) · `provides` (block → seam) · `consumes` (block → seam) ·
`describes` (section → block｜seam) · `touches` (dossier → block｜seam｜section).

`block_realizations` (connection ↔ block ↔ path) carries `realizes` and **replaces**
`section_correspondence_edges`, generalizing the ontology's *Realization* from one repo to many: one
block may span repos, one repo may own several blocks.

### 5. An unrecorded consumer list reads "unknown", never "no consumers"

`seam_consumers` carries **`evidence` ∈ `derived｜declared｜unknown`**. A seam whose consumer list is
unknown must degrade every answer built on it to **"unknown consumers — human check."** It must never
render, report, or be counted as *"no consumers."*

**This is the headline risk of the whole design, and it is the one level 2 cannot catch** — a missing
consumer sits in a repository nobody is looking at, so no amount of local re-deciding will find it.
A confidently wrong fan-out is worse than an admittedly incomplete one.

### 6. Seams live in neither §05's white-box nor §08

They are their own rows, **described in §05** when both sides are internal, and **rendered into §03
(Context & Scope)** when one side crosses the product boundary. §08 is crosscutting *concepts*; a seam
is not a concept, and §08 has no drafting agent
([ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§4), so putting seams there would put them in a section that is never derived.

## Rejected alternatives

- **A seam as an edge between two blocks.** Rejected: it cannot carry identity, owner, stability or a
  consumer list, and it cannot express two different contracts between the same pair. Backstage's own
  documented limitation on multiple relations between two entities is the argument.
- **Multiple providers per seam.** Rejected: a contract with two owners has none, and the modelling
  cost lands on every consumer that then has to ask which one to trust.
- **Storing the contract schema** (OpenAPI, Avro, DDL) so breakage can be computed. Rejected as out of
  scope and as rebuilding Pact/Buf. The consequence — a human ticks "does this break existing
  callers?" — is [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)'s
  §4, accepted deliberately.
- **Keeping the authored section↔section correspondence alongside the block-shared path.** Rejected —
  see §3. It is unfalsifiable by construction and would make staleness output that no one can audit.
- **Capping or warning on block count / consumer count.** Rejected under
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md): the number of
  parts a product has is a fact about the product, and a warning nobody can act on becomes noise.
- **Putting seams in §08 Cross-cutting Concepts.** Rejected: §08 is concepts, and it has no drafting
  agent — seams would be written into a section that is never derived or signed.
- **Auto-matching a joining repository's proposed blocks against the existing ones.** Rejected: block
  identity is a judgement, and a wrong silent merge is unrecoverable. The import renders the existing
  block list beside the proposal and a human picks
  ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1).

## Consequences

- **Four new tables** — `product_blocks`, `product_seams`, `seam_consumers`, `block_realizations` —
  all product-scoped, all unsigned, none carrying a version or a status of its own.
- **`section_correspondence_edges` is dropped**, with its store functions, its API surface and the
  `correspondence` argument on the baseline ingest path. Unit D2's spec
  ([phase-d/11](../constitution/specs/phase-d/11-correspondence-edges/spec-plan.md)) becomes a
  historical record of a superseded mechanism, exactly as migration 0024 anticipated.
- **§05's input document is these rows**, which is what makes
  [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
  §4's generated prose possible.
- **A level-1 query is a join over at most three product-scoped tables**, bounded by block count
  (tens), never by file count. The code graph stays per repo and is never joined at level 1.
- **`spec-ontology.md` § *Relationships* now has two live types, not three**, and its § *Staleness is
  the point* worked example needs the note that its 01→04→05 chain is not built and will not be.
- **Nothing here may be re-added without superseding this ADR** — specifically the authored
  section↔section link (§3) and a computed breaking-change verdict (§4).
