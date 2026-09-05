Long-term vision, split out of [objective.md](objective.md) on 2026-08-22, reworked 2026-08-22 — same
status as the rest of that document: **not** the near-term build spec, and never written as though it
were built (see [docs/README.md § Conventions](../README.md#conventions)). Where this doc names
something concrete that already exists in the near-term system —
[product/personas.md](../product/personas.md),
[product/hitl-decision-model.md](../product/hitl-decision-model.md),
[product/approval-model.md](../product/approval-model.md) — it says so explicitly; treat everything
else here as aspirational framing, not a roadmap item.

---

## Why this exists

The argument this document is the mechanism for — why specs rather than code become the unit
stakeholders manage — is [product-vision.md](product-vision.md). This document assumes it and gets
concrete. **Where** those documents sit (hosted product brain vs git vs our process) is
[knowledge-placement.md](knowledge-placement.md) — vision only, 2026-08-29, not built.
This file is the shape of the **product brain**. The **product constitution** is a different
object: a **set of files** every repo of that product uses, not a graph and not this arc42 model —
[future-activities.md](future-activities.md) B2.

The rest of this vision describes ~20 **agents**. This document describes the layer those agents sit
inside: not code review or build automation as the product, but a **live architecture description per
feature**, owned section by section by the personas who are accountable for those sections. Coding
tools, doc systems, and cloud deployment are executors that operate *inside* this structure — they are
not the structure itself. The deployment half of the cycle — sections 07 and 11, the SRE / Ops and
Security personas, the Release stage projection — is a first-class part of this model, not an
afterthought bolted on after "build": getting a built feature live is one of the two sync problems the
platform exists to absorb ([product-vision.md §1](product-vision.md)).

The long-term bet: stakeholders increasingly work by authoring, negotiating, and ratifying documents,
not by writing code directly. Code is one output of a settled document set, not the unit anyone
reasons about. If that's right, the platform's job is to make the document set — who owns which part,
what depends on what, what goes stale when something upstream moves — a first-class, queryable thing,
the same way `codebase-map.json` makes the code dependency graph a first-class, queryable thing.

## Use the standards that exist

This is deliberately **not** modeled as a coding-tool artifact. The vocabulary below is borrowed from
architecture-description and configuration-management practice, which has already solved most of it.
Exactly one term is new.

| Concept | Existing standard / practice | Used here for |
|---|---|---|
| Stakeholder → concern → viewpoint → view, plus **correspondence rules** between views | **ISO/IEC/IEEE 42010** (architecture description) | The meta-model. Persona = stakeholder; arc42 section = view; "requires review from" = a correspondence rule with an accountable human |
| The concrete section set | **arc42** (already this repo's own structure, [docs/architecture/](../architecture/01-introduction-and-goals.md) 01–12) | What a document set actually contains |
| Decision records | **ADR / MADR** (already [docs/decisions/](../decisions/)) | Section 09's unit |
| **Baseline** + **change set** against it | Configuration management (IEEE 828, ISO 10007) | A live product-level description, plus per-feature amendments proposed against it |
| Traceability matrix | Requirements traceability (SWEBOK, ISO/IEC/IEEE 12207) | Feature → sections → code → tests, and therefore feature ↔ feature collision |
| Responsible / Accountable / Consulted / Informed | **RACI** | Why a review edge is blocking, advisory, or notification-only |
| **Feature Dossier** | *(new — no good industry name)* | The single object a feature *is*: its change set against the baseline. Alternatives considered: "feature baseline", "architecture delta", "change proposal" |

## The model

**Two long-lived structures, three entity types, three relationship types.**

### Structures

**Product Architecture Baseline** — one per product. The full arc42 set (01–12) describing the system
as it is *today*, ratified. Long-lived, versioned, never owned by a single persona: each section has
its own accountable persona (table below). This is the "live set" — it is never finished, only
re-baselined. **One object per product**, not one copy per repository — a product may span many
repos; the baseline is not duplicated into each
([knowledge-placement.md](knowledge-placement.md)).

> **A baseline is current state, never an ideal reference**
> ([ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)).
> Nothing in this model holds "what the architecture ought to be." It is **derived from what exists and
> maintained by agents**, per section, using the drafting-agent mapping below — not authored by hand as a
> precondition for using the product. Two entry modes, one object: for an **existing product**, agents
> derive it from the code, the codebase graph, and whatever documentation is there, and a new feature
> arrives as a dossier amending it; for a **greenfield** product, it starts from the documentation that
> comes with the intent and grows as the product does. A thin true baseline beats a rich aspirational
> one, and partial is a valid state — four sections (02, 04, 08, 09) have no drafting agent at all
> today. Where reality and intent disagree, the gap lives in a *dossier* or in section 11, never in a
> second competing baseline.
>
> **Ratification (closed 2026-08-27):** only a human decision ratifies; agent-derived content is
> `observed` — [question #21](open-questions.md), [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md).
> **Placement (vision 2026-08-29, not built):** the baseline is the hosted product brain, not a file
> copied into every connected repo — [knowledge-placement.md](knowledge-placement.md).
> Onboarding today still drafts a **per-repo** snapshot (01/03/12). One brain that later repos
> join is [future-activities.md](future-activities.md) D — not built.

**Feature Dossier** — one per feature, and the single object the feature *is*. Not a copy of arc42;
a **change set against the baseline**: the subset of sections this feature amends, each with proposed
new text, plus the sections it merely depends on (read-only). Opens at Ideation, stays live through
Go-to-market, and merges into the baseline at ratification. A feature that touches nothing structural
still has a dossier — it just amends sections 01 and 10 only.

> **Assumption, flagged:** arc42 is a system-level template, so "an arc42 set per feature" is read
> here as a delta against one product baseline rather than N standalone copies. This is also the only
> shape in which two features amending the same section is a detectable collision rather than two
> unrelated documents. See [open-questions.md](open-questions.md) #14 if the intent was a fuller copy.
> **Update 2026-08-27:** `phase-d/06` built the delta shape, so this assumption is now the built
> shape — #14 remains formally open only because it has not been closed on the record.

### Entities

| Entity | What it is |
|---|---|
| **Persona** | A *role* accountable for one or more arc42 sections — never a named person. One human commonly plays several (Tech Lead and Architect); one persona is commonly a team. Assignment of a real human to a persona-edge is a separate, per-feature act. [product/personas.md](../product/personas.md) names eight built ones; this vision needs four more — **Architect**, **Security / Compliance**, **SRE / Ops**, and **Customer Success / Marketing** (see the ownership table). |
| **Section** | One arc42 section *instance* — either the baseline's or a dossier's amendment of it. Carries: accountable persona, drafting agent, status (`draft` / `pending-review` / `ratified` / `stale` / `superseded`), and the baseline version it was written against. **Partly built (2026-08-29, unit D1 / [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md), [ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)):** the *baseline* side is a `baseline_sections` table — per-section monotonic `version` (bumped on a normalized-text content-hash change), `observed` vs `ratified` status, `ratified_against_version`. Coverage is the 5 sections a built agent derives (01/03/12/11/10); the dossier-amendment side, correspondence edges, and `stale`/`superseded` are still unbuilt (units D2/D3). |
| **Stage** | A projection, **not** a cursor. A feature has no single stage; its stage is read off which sections are still unratified. Several stages are live at once whenever their sections are. The stage table below is a rendering of the model, not the model. |

### Relationships

| Relationship | Meaning |
|---|---|
| **Correspondence** (section ↔ section) | Two sections must stay consistent — 04 Solution Strategy with 05 Building Block View, 07 Deployment View with 11 Risks. Ratifying one while the other contradicts it is the error condition this relationship exists to detect. Spans dossiers, which is how **cross-feature impact** is expressed: two dossiers amending or corresponding on the same baseline section are in contact, whether or not their owners know it. |
| **Review** (section → persona), typed **blocking / advisory / informed** | Who must weigh in before ratification, who may, and who is merely told. Untyped, this deadlocks: with twelve personas and "a decision in one area often needs feedback from others," the default becomes everyone signs everything — the failure mode that killed heavyweight SDLC process. Blocking edges are the scarce resource and are named per section, not per persona. |
| **Realization** (section → artifact) | The code, PR, test run, or deployment that makes a ratified section true. This is the join to [`codebase-map.json`](../architecture/05-building-block-view.md) and the Phase C docs↔code bridge index (`.agent-docs-bridge.db`) — the mechanism that already exists in this repo for exactly this edge, pointed at a customer's product instead of at ours. |

### Who drafts, who ratifies

**Agents draft; personas ratify.** Every section has both a drafting agent and an accountable persona,
and they are different fields. A persona is never expected to type an arc42 section from a blank page
— an agent proposes it from the baseline, the dossier's upstream sections, and the codebase graph; the
persona edits, questions, or signs. Accountability sits entirely with the human; authorship does not.

Agents also supply **evidence on review edges** without satisfying them: Change Impact Analysis
attaches a blast-radius score to the Tech Lead's blocking edge on section 11, Feature Build attaches a
sandboxed test run to QA's edge on section 10. Evidence informs a decision; it never closes one. A
blocking edge is closed by a human or it is not closed.

## Section ownership

The persona ↔ arc42 mapping. "Drafting agent" names the nearest agent in
[objective.md](objective.md)'s catalog; *(gap)* means nothing in the catalog produces it today.

| arc42 section | Accountable persona | Typically consulted (blocking) | Drafting agent |
|---|---|---|---|
| 01 Introduction & Goals | Product Manager | Business Stakeholder, Customer Success / Marketing | Product Understanding |
| 02 Constraints | Architect | Security / Compliance, SRE / Ops | *(gap)* |
| 03 Context & Scope | Product Manager | Architect, UX Designer | Product Understanding |
| 04 Solution Strategy | Architect | Tech Lead | *(gap)* |
| 05 Building Block View | Architect | Developer | Frontend / Backend Architecture, Database |
| 06 Runtime View | Architect | Developer, SRE / Ops | Frontend Runtime |
| 07 Deployment View | SRE / Ops | Infrastructure, Security / Compliance | Infrastructure, DevOps |
| 08 Cross-cutting Concepts | Architect | Security / Compliance, UX Designer | *(gap)* |
| 09 Architecture Decisions | Architect | Tech Lead, Domain Expert | *(gap)* |
| 10 Quality Requirements | QA / Test Owner | Business Stakeholder, SRE / Ops | Feature Build (test run as evidence), PR Review |
| 11 Risks & Technical Debt | Tech Lead | Security / Compliance, Architect | Change Impact Analysis, Incident Learning |
| 12 Glossary | Domain Expert | Product Manager | Product Understanding |

Two things this table makes visible that a flat persona list did not:

- **Architect is not one owner of one artifact.** Sections 02, 04, 05, 06, 08, 09 are architecture, and
  `objective.md` already splits their drafting across Frontend Architecture, Backend Architecture,
  Database, and Infrastructure agents. Architecture specs are domain-typed; the accountable persona is
  singular, the drafting is not.
- **Tech Lead's real job is routing, and it isn't a section.** Deciding *which sections this feature
  amends, and who must sign them* is a judgment made per dossier, before any section is drafted. It is
  the one persona function that is not section ownership. Tech Lead is additionally accountable for 11.

**Built (2026-09-05, unit D8 / [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md) `tasks/05`, [ADR 0092](../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §4/§5):**
This whole table is now enforced code. `agent_monitoring/api/_helpers.py::SECTION_ACCOUNTABLE_PERSONA`
transcribes the *Accountable persona* column, and `POST /api/baseline/sections/{id}/ratification`
rejects a `persona` that does not match the section being ratified. **§05's accountable persona,
Architect, is a built, assignable value** — `architect` joined `DOSSIER_PERSONAS`, so a dossier that
amends §05 assigns its signer through the existing admin-only assignment route. It is *not* an
org-level slot (`ALLOWED_ORG_PERSONAS` is still `sre_ops`-only) and there is still **no UX Designer
persona** — the *consulted* column never signs, so a consulted-only persona has nothing to record.
§05 itself is derived from the block/seam roster and lands `observed`; nobody is asked to sign it
until a dossier gives them a reason to.

> **How "drafting agent" actually works (built 2026-08-29, [ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)).**
> None of the six loop agents emit arc42 prose — Product Understanding produces a structured context,
> Change Impact one free-form narrative, etc. For the baseline side (unit D1), the "Drafting agent"
> column means: a thin `BaselineDeriver` helper assembles that agent's *output* into a deterministic
> per-section input document and runs an **input-gated LLM pass** over it (identical inputs → no LLM
> call, no version bump). The helper is not a seventh agent and has no capability card. The
> dossier-amendment side and sections without a source agent are still unbuilt.

Personas not in the table own dossier-level artifacts rather than baseline sections: **Business
Stakeholder** and **Customer Success / Marketing** (see the stage projection), **Developer** (the
realization edge — code satisfying a ratified section), **Platform Admin** (the section templates and
drafting-agent prompts themselves, across tenants — a meta-level owner, per
[vision/components/platform-operations.md](components/platform-operations.md)).

## Staleness is the point

The single capability that a document graph has and an approval queue does not:

> When a section changes, every section that corresponds to it, and every realization derived from it,
> becomes **stale** — not rejected, not re-opened from scratch, but marked as ratified against a
> version that no longer holds, with its accountable persona notified and the delta shown.

This is [Change Impact Analysis](../architecture/blocks/README.md)'s blast-radius calculation run over
the correspondence graph instead of the call graph, and it is the same shape as the existing
`codebase-map.json` scoring. Concretely: `01 Introduction & Goals` is amended → `04 Solution Strategy`
goes stale → `05 Building Block View` goes stale → the merged PR realizing 05 is flagged as
unverified. Re-ratification is a **delta review** against what actually changed, not a full re-read;
without that distinction the graph produces more work than it saves.

Three statuses do different jobs and must not collapse into one: **amended** (new version proposed,
old still ratified), **stale** (still ratified, but against a superseded upstream), **superseded**
(replaced, kept for audit). [approval-model.md](../product/approval-model.md) already identifies the
missing `supersedes` column and open question 3 — "the difference between a gate and a conversation" —
as the built system's version of exactly this problem. Note that **none of the three statuses is
built**: `phase-d/06`'s dossier gates are a plain ratified/rejected flip, and the "staleness indicator"
that shipped with it is a codebase-map freshness flag, not document staleness.

## Stage projection

Not a pipeline. This is what you get when you group unratified sections by when their personas
typically first engage — useful as a view, misleading as a gate sequence. Several rows are commonly
live simultaneously; a dossier moves backwards routinely.

| Projection | Personas engaged | Dossier sections in play | Nearest agent |
|---|---|---|---|
| **Ideation / Intent** | Business Stakeholder, Product Manager, Customer Success / Marketing, **UX Designer** | 01, 03, 12 + market-fit / GTM-feasibility note | Product Understanding |
| **Architecture & Design** | Architect, Tech Lead, Security / Compliance | 02, 04, 05, 06, 08, 09 | *(gap)* |
| **Planning / Breakdown** | Tech Lead, Product Manager, Domain Expert | task breakdown against 05 | Feature Planning |
| **Build** | Developer, UX Designer | realization edges on 05, 06 | Feature Build |
| **QA / Validation** | QA / Test Owner | 10 | Feature Build sandbox (evidence), PR Review |
| **Business validation** | Business Stakeholder | go/no-go against ratified 01 and 10 | *(gap)* |
| **Release** | SRE / Ops, Developer, Tech Lead | 07, 11 | Infrastructure, DevOps |
| **Go-to-market** | Customer Success / Marketing | adoption-readiness note | *(gap)* |
| **Incident / Learning** | Domain Expert, Product Manager, Architect, SRE / Ops | 09, 11, 12 re-amendment; re-baseline | Incident Learning |

**UX Designer engages at Ideation, not only at Build.** Interaction intent belongs upstream of
architecture — as a consulted owner on 03 and 08 — not as a diff review after code exists. That is the
correction this projection makes against
[hitl-decision-model.md](../product/hitl-decision-model.md) row 6, which is the only place UX appears
in the built routing today.

**Bookending is the general shape, not two special personas.** Business Stakeholder gives priority
intent at Ideation and go/no-go after QA; Customer Success / Marketing gives market-fit feasibility
before build cost is spent and adoption readiness after release; Product Manager owns 01 at Ideation
and accepts against it at validation; QA sets 10's targets at Architecture & Design and validates
against them at QA. Every one of these is the same mechanism — **one persona, two engagements with the
same section at different ratification points** — not a persona that appears once.

## What this changes about the built system

**One slice of this document is now built** — [phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)'s
guided first run, authorized by [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md):
a Feature Dossier amending baseline sections **01/03/12/11/10**, with **blocking persona ratification**
on each and a Business Stakeholder go/no-go closing it. The *dossier* and the *review edges*, for that
one flow. Explicitly **not** built by it: the `Section` entity, correspondence edges, staleness
propagation, the Architect / Security-Compliance / SRE-Ops / Customer-Success personas, sections
02/04/05/06/08/09, and the Architecture-&-Design / Business-validation / Go-to-market / **Release**
stage projections — i.e. the whole after-code half. Nothing else here is built or scheduled by being
written down.

What this document reframes:

1. **`hitl-decision-model.md` is a queue over agent output; this is a graph over documents.** Both are
   correct at their own scope. The queue's rows become review edges on sections — row 5 is QA's
   blocking edge on 10, row 6 is UX's on 03/08, row 7 is Tech Lead's on 11.
2. **`approval-model.md` is already converging on this from below.** Its "What the schema does not
   have" table — `persona`, `decided_by`, `assigned_to`, `expires_at`, `payload`/`thread`,
   `supersedes` — is a list of what a document graph needs, arrived at by building an approval inbox
   and hitting the limits. That is a stronger argument for this model than any of the reasoning above.
3. **The realization edge is the near-term-shaped piece.** Sections pointing at the code that satisfies
   them is `.agent-docs-bridge.db` and `codebase-map.json`, which this repo already runs against its
   own arc42 docs. The vision is that mechanism pointed at a customer's product.
4. **Personas are roles; the system can now express one, narrowly.** `approvals.persona` was built by
   [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
   (migration `0007`) for the dossier flow, and persona↔human assignment there is **self-service** —
   any org member claims an open slot, because there is no role system to assign through. So the
   role-vs-assignee split this model needs exists in exactly one flow and by the weakest possible
   mechanism. `assigned_to`, `expires_at`, `payload`/`thread` and `supersedes` remain missing.

## What ADRs 0092–0095 do to this model (2026-09-05 — decided, still not built)

Unit **D8** implements this document at the product size it always claimed, and in doing so changes
it in three specific ways. Recorded here so a reader of this file is not surprised by the ADRs, and so
the change reads as a narrowing of *this* model rather than as a parallel subsystem.

1. **One of the three relationship types is CUT.** Authored section↔section **Correspondence** is
   removed ([ADR 0093 §3](../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)):
   it has no evidence source and would be hand-maintained. Pages flag each other only when they
   **share a building block**. **Accepted, permanent loss:** the 01 → 04 → 05 chain in
   § *Staleness is the point* above does not survive in its authored form — that worked example
   describes a mechanism that will not be built. *Review* and *Realization* are unaffected.
2. **Two entity kinds are ADDED that this model does not have** — **blocks** and **seams**
   ([ADR 0093 §1/§2](../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)).
   They sit **below** the Section, not beside it: each belongs to exactly one arc42 section, is never
   individually signed, and inherits that section's accountable persona and its staleness. A seam is a
   **node** (one provider, N consumers), not an edge. "Agents draft, personas ratify" is untouched.
3. **Realization is GENERALIZED across repositories.** `block_realizations` (connection ↔ block ↔ path)
   replaces the per-connection `section_correspondence_edges` unit D2 built: one block may span repos,
   one repo may own several blocks
   ([ADR 0092](../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)).

Also decided: the **Product Architecture Baseline is finally stored at the scope this document always
described** — `UNIQUE(product_id, arc42_section)`, superseding
[ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§3's per-connection scoping while its §1/§2/§4/§5 survive. § *Section ownership*'s **§05 → Architect**
row gains a built, assignable persona value (`architect` in `DOSSIER_PERSONAS`) — **not** an org-level
slot, and **no** UX persona, because this table makes UX Designer *consulted* and never accountable.
Spec: [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md).

## Open questions

Tracked in [open-questions.md](open-questions.md), not decided here: #11 (Architect as a built
persona), #12 (QA/UX authoring upstream), #13 (Customer Success / Marketing, and Business-validation /
Go-to-market agents), #15 (Security / Compliance and SRE / Ops as built personas), #16 (blocking-edge
budget and what breaks a review deadlock). **#14 — dossier as a delta against one baseline vs. a fuller
per-feature set — is still formally open, but was answered in practice**: `phase-d/06` built the delta
shape, so the assumption flagged in §*The model* is now the built shape. Closing the question on the
record is pending.
