# 0135. The product description is derived from product-scoped stored inputs, not from one repository's clone

**Status:** Accepted — §4 answered by [ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) (repo docs and their link index are stored hosted-side; the map itself still is not)
**Date:** 2026-09-15
**Unit:** gap G4 (catalogued in [unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Scopes:** spec [phase-d/28](../constitution/specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md)
**Supersedes:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
**§4's placement of the 01/03/12 derivation only** — "step 6a of onboarding, in the runtime, against the
just-materialized clone". Its §1 (derived, never authored), §2 (the deterministic per-section input
document and the `input_digest` gate), §3 (the prompt contract) and §5 (fail-open spool) **survive
verbatim and are not reopened here.** The gate is not weakened; this decision is what makes it able
to hold at all.
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
§1 (the baseline is keyed `UNIQUE(product_id, arc42_section)`) and §4 (§05 is derived from the
roster, product-scoped, DB-side — the precedent this generalizes),
[ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md) (one
product profile per org), [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
(the per-connection documentation mirror this reads),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§2 (the content-hash version bump) and
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (why the codebase map is not
stored hosted-side, which is the constraint this decision works within).

## Context

Storage scope was settled a week ago and is not in question: `baseline_sections` is keyed
`UNIQUE(product_id, arc42_section)` (ADR 0092 §1), an org has exactly one product profile (ADR 0077),
and the vision has always said the baseline is "one object per product, not one copy per repository".

**The derivation was never moved with the storage.** `_derive_onboarding_baseline_sections`
(`agent_core/cli/onboard.py:857–901`) still builds the input document for sections 01, 03 and 12 from
*one clone*: that repository's `codebase-map.json`, that repository's `README`, that connection's
materialized repo profile, and a Product Understanding pass over that working tree. It then upserts
into the product-scoped row. `agent-cli import-product` runs `RepoOnboarder.run` once per repository
(`agent_core/agents/product_import.py::run_product_import`), so for a product spanning several
repositories the single product description is whatever the last repository onboarded says.

**That is not a dormant limitation — it is active thrash.** The input gate and the input document
disagree about scope:

| | Scope | Evidence |
|---|---|---|
| Stored `input_digest` the gate compares against | **product** | `get_baseline_section_input_digest` resolves `_resolve_org_product_id` then reads the product row (`agent_monitoring/api/_helpers.py:2344–2349`) |
| The input document the digest is computed from | **repository** | `_derive_onboarding_baseline_sections` (`agent_core/cli/onboard.py:857–901`) |

With one repository the two coincide and the gate works. With two, the stored digest is always some
*other* repository's, so it can never match. Every onboard or re-index of any repository therefore:
redrafts all three sections with real model calls, overwrites the text, bumps `version` (ADR 0047 §2),
and — through D3's `recompute_section_staleness` — stales every human signature against those
sections. Two repositories alternating re-indexes never converge. So "accept last-write-wins while
customers are single-repo" is not the cheap option it looks like; it is an unbounded redraft loop that
begins the moment a second repository exists, and it corrodes exactly the signatures ADR 0035 says are
the only thing that ratifies anything.

Three things are already built that bear on the fix, and one deliberate absence constrains it:

- **§05 already does this correctly.** `derive_section_05_from_roster`
  (`agent_core/agents/product_import.py:400–473`) assembles a product-scoped input document from the
  roster, runs it through the **unmodified** ADR 0048 gate, upserts product-scoped, and recomputes
  staleness. It runs DB-side from the hosted worker, not from a clone. `assemble_input_document`
  already carries a `roster` parameter and branches to `_roster_input_document` for `"05"`
  (`agent_core/baseline_deriver.py:159–177`).
- **The roster is product-scoped and multi-repo by construction** — `product_blocks`,
  `product_seams`, `seam_consumers`, `block_realizations` (migration `0041_product_roster`), the last
  of which exists precisely because "one block may span repos, one repo may own several blocks".
- **Every repository's README is already stored hosted-side.** D7's `doc_mirror_files` mirrors each
  connection's documentation roots plus top-level `README*`/`CONTRIBUTING*`/`CHANGELOG*` verbatim
  (`agent_core/agents/onboarding.py::discover_doc_mirror_files`), reconciled on every onboard and
  cascade-deleted on disconnect.
- **The codebase map is deliberately never stored hosted-side.** Migration `0026_org_runtime_config`
  says so in its own docstring; ADR 0015 is why. So a DB-side derivation cannot see any repository's
  map, and the roster is not a substitute for it: `product_blocks.name` is a URL slug,
  `purpose` is a generated sentence ("Realizes the backend repository at <url>."), seams are that one
  repository's HTTP endpoints and every consumer row is the `unknown` sentinel
  (`product_import.py:67–103`). The roster carries **topology, not prose and not structure below the
  repository grain.**

## Decision

### 1. Sections 01, 03 and 12 are derived from product-scoped stored inputs

The input document for 01/03/12 is assembled from what the platform already stores about the
**product**, across every repository connection in the org:

- the **roster** — blocks, seams with their consumers, and realizations — the same projection §05
  already uses, which is what makes the description multi-repo at all;
- the **documentation mirror** — each connection's `README`-class files, per repository, labelled
  with the connection they came from, so the prose input is the union rather than one repository's;
- the org's **product profile answers** (the ontology interview, ADR 0077/0095), which are already
  product-scoped and already describe purpose, users and repository roles.

Nothing is read from a working tree. There is no clone in the input path.

### 2. The derivation moves off the clone, to where §05 already runs

`_derive_onboarding_baseline_sections` is removed from `RepoOnboarder._finish`'s per-repository path.
A single product-scoped derivation runs **after** onboarding completes — the same position and the
same DB-direct shape as `_maybe_derive_section_05` — for every trigger that can change the product's
inputs: the ordered import, a single-repository onboard, and a re-index.

**One path, always, including a single-repository org.** Keeping a per-clone path "for the simple
case" would reintroduce the scope mismatch of §Context the day that org connects a second repository,
and would leave two derivations of the same row to drift apart. A single-repository product loses
nothing: its roster has one block and its mirror has one README.

### 3. The gate, the version rule and staleness are unchanged

ADR 0048 §2's `input_digest`, ADR 0047 §2's content-hash version bump, and D3's
`recompute_section_staleness` are reused exactly as `derive_section_05_from_roster` reuses them. With
§1 and §2 in force the digest is now computed from the same scope it is stored at, so an unchanged
product costs no model call and no version bump — which is what ADR 0048 §2 always intended and what
the current placement quietly prevented.

### 4. What is lost, stated rather than discovered later

The per-repository codebase-map summary leaves the input document: `entities`, the endpoint list,
`file_count`, and section 03's `dependencies` (assembled from map `edges` in
`assemble_input_document`). Section 03 leans on the roster's seams and the mirror instead. This is
accepted, not overlooked:

- storing a map summary hosted-side to recover it is a migration, a new stored artifact, and a push
  against ADR 0015's posture — it may be argued later, in its own ADR, on evidence that the derived
  text actually got worse, never as an unrecorded convenience;
- the honest read of what a level-1 import can see is already recorded in ADR 0093 §5 (consumers are
  `unknown`, never zero rows), and this is the same kind of honesty about the same limit.

### 5. Sections 11 and 10 are out of scope, and why — this is not an oversight

`BASELINE_SECTIONS` derives **six** sections: 01, 03, 12, 11, 10 and 05. A 2026-09-05 ledger entry
pinned this fact precisely because earlier entries kept saying "01/03/12"; this decision covers the
three it names and **no more**.

Sections **11** (risks & technical debt) and **10** (quality requirements) carry the *same structural
mismatch* — `_derive_dossier_baseline_section` (`agent_core/cli/dossier.py:270–317`) derives them on
every dossier open, from that dossier's PR evidence, into the same product-scoped row, behind the same
product-scoped digest gate. It does not need a second repository to bite: two dossiers in **one**
repository already alternate-overwrite §11, bump `version`, and stale whoever signed it. That is more
damaging there than here, because [ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
builds the SRE/Ops release sign-off on §11's staleness meaning something.

**It is nonetheless a different decision**, and folding it in here would be guessing at it. The cause
differs — 01/03/12 is *repository*-scoped description against a product row; 11/10 is *dossier*-scoped
evidence against a product row — and so does the shape of any fix: 11/10 have no union of stored
descriptions to draw on, and ADR 0073's "evidence attaches, never merges" already governs part of that
territory. Recorded as **gap G4b** ([unit-catalog.md](../roadmap/unit-catalog.md) § Cross-cutting gaps still open) and in
the unit catalog's cross-cutting table, un-owned and un-dated, rather than left to be rediscovered.

### 6. Section 05 is not re-derived, re-shaped, or merged into this

§05 keeps its own derivation, its own prompt and its own trigger. This decision makes 01/03/12 look
like §05; it does not fold them together.

## Consequences

- A multi-repo product gets **one** description drawn from all of its repositories, and the digest
  gate starts holding instead of never matching.
- Re-indexing one repository of a five-repo product no longer redrafts and overwrites the product
  description, and no longer stales everyone's signature for no reason.
- Onboarding gets **faster and cheaper**: three LLM calls and a Product Understanding pass leave the
  per-repository hot path.
- Onboarding no longer needs LLM credentials for the baseline step, which removes the hard-fail
  `_derive_onboarding_baseline_sections` raises today. The credential requirement moves to the
  product-scoped derivation, where it is a single failure for the product rather than per repository.
- Sections 01/03/12 become slightly less structurally detailed (§4) and materially more correct about
  what the product *is*.
- `derive_and_report_baseline_section`'s onboarding caller goes away; `cmd_open_dossier`'s (sections
  11/10) is untouched, as is the spool path.

## Alternatives rejected

- **Accept last-write-wins and document it.** Rejected on the §Context evidence: it is not a quiet
  gap but a redraft/overwrite/stale loop that fires as soon as a second repository exists.
- **Derive the union in memory at the end of an import run**, from the maps every repository's
  `RepoOnboarder.run` already returned. Keeps full map fidelity, and fits `run_product_import`'s
  existing loop — but it only works inside `import-product`. A later single-repository re-index holds
  only its own map, so it would have to be forbidden from redrafting 01/03/12, leaving the product
  description frozen at import time and a second code path to keep in step.
- **Store a per-repository map summary so the DB-side derivation keeps full fidelity.** A migration
  and a new stored artifact against ADR 0015's posture, bought before any evidence that §4's loss
  actually hurts. Left open as its own future ADR (§4).
- **Per-connection sections at a different grain.** Already rejected by ADR 0092 §1 and not reopened.
