# 0092. The arc42 baseline is product-scoped; blocks and seams are unsigned rows described by §05

**Status:** Accepted
**Date:** 2026-09-05
**Supersedes:** [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
**§3's connection scoping only.** Its §1 (section-by-section, on-demand ratification), §2 (per-section
monotonic version, bumped iff the normalized-text content hash moved), §4 (coverage is what a built
agent produces; a missing row means "not yet derived") and §5 (`approvals` is the ratification
mechanism) **survive verbatim and are not reopened here.**
**Builds on:** [ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
(one product profile per org, auto-provisioned — this is why a product id already exists),
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (`org_id ≡ tenant_id`, no
hierarchy), [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) (derived
current state, never an authored ideal), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(`observed` vs `ratified`), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input-gated drafting pass), [ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
(one source, many renderings).
**Scopes:** unit **D8** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md).
**Companion decisions:** [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
(the block/seam model and the one cut link), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
(the level-1 gate and the benchmark), [ADR 0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
(the interview amendment).

## Context

[spec-ontology.md](../vision/spec-ontology.md) § *Structures* has always said the Product
Architecture Baseline is **"one object per product, not one copy per repository — a product may span
many repos; the baseline is not duplicated into each."** What unit D1 built is the opposite:
`baseline_sections` is keyed `UNIQUE(repo_connection_id, arc42_section)`, and so are
`section_correspondence_edges` (repo-relative `artifact_path`) and `dossiers`. A second repository in
the same org therefore starts a **second story** rather than joining the first, and nothing anywhere
records which repository realizes which part of the product.

[ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md) then
established the missing scope without using it: an org has **exactly one** `product_profiles` row,
auto-provisioned on demand, and *"a product that spans several repositories is simply several
`repo_connections` in the same org."* That row is the product identity this decision keys to; nothing
new has to be invented to name a product.

A brainstorm session on 2026-09-05 (docs lane, stream `agent-context`) settled the structure — one
signed grain, one addressed grain, six objects, five typed links and one cut, the seam placement, how
repos arrive, who signs, the two human touchpoints, the benchmark and a seven-step change order. It is
recorded in [the-product-brain.md](../vision/the-product-brain.md) § *The structure* and in
[status/agent-context.md](../status/agent-context.md). **Nothing in it was an ADR.** This decision and
its three companions are the ADR set that structure asked for; they re-state it, they do not re-ask it.

## Decision

### 1. The product is the scope, and `product_profiles.id` is its identifier

`baseline_sections` is re-keyed **`UNIQUE(product_id, arc42_section)`**. `product_id` is
`product_profiles.id`, resolved by the built `db.get_or_create_org_product_profile(conn, org_id, …)`
(ADR 0077). **No new product entity, no `products` table, no `repo_connections → product_profiles`
foreign key.** The section is a property of the product; the repository is not part of its identity
any more.

`tenant_id` is unchanged and still `org_id` (ADR 0067). Because ADR 0077 gives an org exactly one
profile, `product_id` is a **1:1 re-expression of the org at a different name** — it is used rather
than `org_id` because the object it scopes is *the product's* description, and the day an org holds
two products (a new ADR, per ADR 0077) nothing here has to change shape.

### 2. What of ADR 0047 survives — stated so no task re-opens it

| ADR 0047 | Fate |
|---|---|
| §1 — ratification is section-by-section, on demand, **never forced by derivation**; ratifying "the baseline" is not a thing | **Survives unchanged.** This is what makes §5 below possible |
| §2 — per-section monotonic `version`, bumped **iff** the normalized-text content hash changed; no semantic materiality, no agent judgement | **Survives unchanged** |
| §3 — stored hosted-side, derived description text, written only via an authenticated runtime ingest | **The storage/ingest half survives.** Its **connection scoping is superseded** by §1 above |
| §4 — coverage is limited to sections a **built** agent produces; a missing row reads as "not yet derived"; no placeholder rows | **Survives unchanged.** §05 joins the covered set (§4 below); the remaining six uncovered sections still get no row |
| §5 — ratification is an `approvals` gate of type `section_ratification`, outcome denormalized onto the row | **Survives unchanged** |

### 3. Blocks and seams are rows, never individually signed

The **arc42 section, at product scope, is the only thing that is signed, versioned and can go stale.**
`product_blocks`, `product_seams`, `seam_consumers` and `block_realizations` are **data**. Each row
belongs to exactly one arc42 section and **inherits that section's accountable persona and its
staleness**; none of them carries a `status`, a `ratified_by`, or a version of its own, and no
approval gate is ever opened against one. Their shape is [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)'s.

This is the whole cost argument: **roster-level and seam-level staleness at section-level signature
cost.** Signing rows individually would multiply the queue by the number of blocks, which is precisely
the "queue that only fills" [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
and [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) warn against.

### 4. §05 becomes derivable, and its prose is generated *from* the rows

`"05"` joins `agent_core/baseline_deriver.py::BASELINE_SECTIONS`. Its **input document is the block
and seam rows**, assembled deterministically and run through [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)'s
input-gated pass — identical rows produce no LLM call and no version bump; a changed row moves the
input document, re-drafts, moves the content hash, and bumps the version.

**The table and the page therefore cannot disagree**, because the page is a rendering of the table.
This is [ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)'s
one-source/many-renderings discipline applied to a customer's architecture instead of to our build
status. Adding a block stales whoever signed §05, through the **unmodified** unit-D3 mechanism
(`version` moved past `ratified_against_version`) — no new staleness path is built.

**§05 is a derived section like any other.** It is `observed` on derivation and is never queued for a
signature by the act of deriving it (ADR 0047 §1).

### 5. Who signs §05: `architect`, as an assignable slot — and nobody has to, to onboard

- **`architect` is added to `DOSSIER_PERSONAS`** (`agent_monitoring/api/_helpers.py`), making it an
  assignable value in `dossiers.claims_json` through the built admin-assignment route
  ([ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)).
  **That is the entire change: vocabulary, not machinery.**
- **No new dossier gate.** `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate` are untouched. A
  sixth mandatory blocking gate on every dossier would break the two-touchpoint limit
  [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) records
  on its first day.
- **`architect` is *not* added to `ALLOWED_ORG_PERSONAS`.** There is no org-level Architect slot, and
  none is required — the signer is assigned per question, on the dossier, to any persona.
- **No UX persona is added.** [spec-ontology.md](../vision/spec-ontology.md) § *Section ownership*
  makes UX Designer **consulted** on 03 and 08 and **accountable for nothing**; a consulted edge never
  signs, so there is no vocabulary gap to close. [Open questions](../vision/open-questions.md) #12 and
  #15 are untouched by this ADR.
- **An org can onboard with no Architect named.** Because ADR 0047 §1 survives, first import leaves
  §05 `observed` and opens no gate. A §05 signature exists only when someone has a reason to sign —
  a dossier amending it — and that dossier's `claims_json` supplies `assigned_to`. The blocker
  recorded in the 2026-09-05 ledger entry (*"nobody can sign §05 today"*) is therefore **not an
  onboarding blocker**; it is one missing string in one tuple.
- **One latent hole is closed while we are here.** `POST /api/baseline/sections/{id}/ratification`
  validates `body.persona` against **nothing** today, and
  `_require_section_ratification_approver` is a no-op for every persona except `sre_ops`. A
  `SECTION_ACCOUNTABLE_PERSONA` map — read off spec-ontology's § *Section ownership* table, §05 →
  `architect` — is added and validated against. The permission model is **unchanged**: every persona
  except `sre_ops` stays self-service, exactly as D1 built it and D4 ([ADR 0074](0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md))
  narrowed it.

### 6. Existing rows are backfilled, and a colliding pair of signatures fails the migration

The lift's migration maps every existing `baseline_sections` row to its org's product profile. Where
one org holds two connections carrying the same `arc42_section`:

- **at most one is `ratified`** → keep that one, else keep the highest `version`; the losing rows are
  deleted and **named in the migration's output**;
- **two or more are `ratified`** → **the migration fails**, loudly, naming the org, the section and the
  colliding rows. A human resolves it before upgrading.

A ratified row is a human signature with a `ratified_against_version`.
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) is explicit that
*"nothing may quietly clear a decision"*; a silent collision-resolution that discards one would do
exactly that. Failing an upgrade is the cheaper error.

### 7. Realization is generalized across repos; `section_correspondence_edges` is retired into it

`section_correspondence_edges` (per connection, repo-relative `artifact_path`) is replaced by
`block_realizations` (connection ↔ block ↔ path). Migration 0024 already declared that table a
**disposable projection**, so this is the retirement it anticipated, not a data loss.
[ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
carries the shape.

## What this is relative to `spec-ontology.md` — three statements, so this does not read as a new subsystem

**This unit closes a gap between the ontology's model and what was built. It does not add a layer
beneath, above, or beside it.** Precisely:

1. **It CUTS one of the ontology's three relationship types.** *Correspondence* (authored section ↔
   section) is removed. Pages flag each other only when they **share a block**. Accepted, permanent
   loss: amending §01 no longer stales §04 — the ontology's 01→04→05 chain does not survive in its
   authored form. [ADR 0093 §3](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
   owns this and states why.
2. **It ADDS two entity kinds the ontology does not have.** The ontology's entities are **Persona**,
   **Section** and **Stage**. **Blocks** and **seams** are new — and deliberately *below* the Section,
   not beside it: each belongs to exactly one section and is never signed, so the ontology's
   "agents draft, personas ratify" rule is untouched.
3. **It GENERALIZES Realization across repos.** The ontology's *Realization* (section → artifact) was
   built as one connection's `section_correspondence_edges`. `block_realizations` makes it
   many-to-many across connections: one block may span repos, one repo may own several blocks. This
   is the edge the ontology always described (*"the mechanism that already exists in this repo …
   pointed at a customer's product"*), at the size it always claimed.

*Review* (section → persona, blocking/advisory/informed) is **unchanged**. The **Feature Dossier** is
unchanged as the work object ([ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)),
only re-scoped ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)).
The **Stage projection** is untouched. No new agent is created (ADR 0048's `BaselineDeriver` gains a
sixth section and no capability card).

## Rejected alternatives

- **A new `products` table, separate from `product_profiles`.** Rejected: ADR 0077 already decided the
  org is the product boundary and auto-provisions exactly one profile. A second product entity would
  be the first with a different name, and would immediately raise the association question ADR 0077
  deliberately left unbuilt.
- **Key `baseline_sections` by `org_id` and skip `product_id` entirely.** Cheaper today (they are 1:1)
  and rejected: it hard-codes the assumption that an org can never hold two products, which ADR 0077
  explicitly reserved as revisitable on evidence. The column name is the whole cost of keeping that
  door open.
- **Keep per-connection sections and add a product-level "roll-up" view.** Rejected: two objects
  describing the same thing at two scopes is the drift [ADR 0051](0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
  exists to eliminate, and a signature on a roll-up would not know which underlying row it signed.
- **Sign blocks and seams individually.** Rejected: the queue grows with block count rather than with
  section count, and a block is not a claim anybody can meaningfully stand behind in isolation —
  §05's text is.
- **Author §05 by hand instead of generating it from the rows.** Rejected — it re-creates the
  table-vs-page disagreement, and it is the authored-baseline failure ADR 0034 ruled out.
- **Drop and re-derive existing `baseline_sections` rows instead of backfilling.** Rejected: derived
  text is cheap to regenerate, but `ratified` / `ratified_against_version` are human signatures and
  the anchor D3's staleness hangs on. Losing them silently contradicts ADR 0035 and ADR 0039.

## Consequences

- **Unit D8 is buildable.** Spec [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
  is written against this ADR and its three companions.
- **Three migrations, in this order:** the `baseline_sections` re-key + backfill; the four roster
  tables + dropping `section_correspondence_edges`; the dossier re-scope + `dossier_touches`. All
  additive except the two re-keys and the one drop, all named in the spec.
- **`section_correspondence_edges` and every reader of it disappear**, including the `correspondence`
  argument on the baseline-ingest path. Migration 0024's own docstring already calls it a disposable
  projection.
- **Unit D3's staleness mechanism is unmodified and inherits §05 for free** —
  `recompute_section_staleness` reads `baseline_sections.version` against
  `approvals.ratified_against_version` and neither changes shape. Roster staleness costs no new code.
- **Unit D4's release sign-off is unmodified.** Its section-07 gate and its evidence attachment
  ([ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md),
  [ADR 0074](0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md))
  ride the same `section_ratification` gate at the new scope.
- **Unit D5's authored vision sections** ([ADR 0076](0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md))
  become product-scoped with everything else; the `authored:` `produced_by` prefix is unaffected.
- **`spec-ontology.md` § *Structures* / § *Entities* / § *Relationships* gain the three statements
  above**, and § *Section ownership*'s §05 → Architect row stops being aspirational for the
  accountable-persona half.
- **Open question #11 (Architect as a built persona) is narrowed, not closed.** `architect` becomes an
  assignable dossier persona here; whether it is an org-level slot with eligibility remains open.
- **This is a v1 scoping call in the same sense ADR 0077 is.** If a customer needs two products in one
  org, `product_id` already carries the grain and the change is a create route, not a re-key.
