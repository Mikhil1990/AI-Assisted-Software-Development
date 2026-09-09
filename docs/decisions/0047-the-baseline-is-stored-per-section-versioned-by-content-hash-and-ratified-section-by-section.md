# 0047. The baseline is stored per-section, versioned by content hash, and ratified section-by-section

**Status:** Accepted
**Date:** 2026-08-29
**Closes:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)'s three
"deliberately not decided" items.
**Builds on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify; `observed` vs `ratified`; `ratified_against_version`),
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (hosted app holds derived
descriptions, never at-rest source), [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md).
**Scopes:** unit **D1** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md).

> **Amended 2026-08-29 by [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md).**
> §3 below assumes "the drafting agents already produce prose, not code dumps". They do not —
> `ProductUnderstandingAgent` produces a structured context with no LLM call, Change Impact produces
> one free-form narrative, and nothing emits text keyed to an arc42 section. ADR 0048 names the
> actual producer: a thin `BaselineDeriver` helper in the runtime runs an **input-gated LLM drafting
> pass** per section (identical deterministic inputs → no LLM call, no version bump), and
> `agent-cli onboard-repo` now requires LLM credentials. The content-hash version-bump rule (§2) and
> the backend's receive-and-store role are unchanged.

## Context

[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) settled that the
Product Architecture Baseline is **derived current state, maintained by agents, never authored**, and
then left three questions open — one of them flagged load-bearing:

1. **When, and by whom, is a derived baseline ratified?**
2. **What "material change" means** for re-deriving a section.
3. **Whether the baseline is stored hosted-side, and in what form.**

[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) answered the
*principle* of (1) — only a human ratifies, a signature records the version it was signed against —
but not the *grain*: is "version" a property of the whole baseline or of one section? And it did not
touch (2) or (3). Unit **D1** cannot be specified without all three, because the schema it writes
encodes the answers.

`phase-d/06` built the Feature Dossier that *amends* a baseline, but no baseline object exists: dossier
section status lives in a `dossiers.sections_json` blob, there is no `Section` entity, and "the thing
amended is what is missing".

## Decision

### 1. Ratification is section-by-section, on demand, never forced by derivation

A baseline section an agent derived or refreshed is **`observed`** — it records that it describes the
system and nothing more (ADR 0035). It is **not** queued for a signature on derivation. A section
becomes **`ratified`** only when a named human signs *that section*, and the signature records the
**section version** it was signed against (`ratified_against_version`).

Ratifying "the baseline" as a whole is not a thing. There is no moment where all twelve sections are
presented for signature — that is the documentation project [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
ruled out. A section is signed when someone has a reason to sign it (a dossier merges an amendment to
it; a release sign-off needs it — unit D4).

### 2. "Version" is per-section, and a bump is a content-hash change

Each `Section` row carries its **own** monotonic integer `version`. Amending or re-deriving section 11
does not touch section 01's version.

A re-derivation bumps the version **iff the normalized section text changed** —
`sha256(normalized_text)` differs from the stored `content_hash`. A re-derivation that reproduces
byte-identical text is a no-op. There is **no semantic "materiality" threshold and no agent judgement
in the loop**: the drafting agent is an LLM, and putting "is this change material?" on the trust path
of a signature would contradict [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) and
ADR 0035's "agent output is never a signature". "Material change" as ADR 0034 Q2 posed it is therefore
answered as: *the text is different*. A smarter threshold is a later unit if churn proves to be a real
problem.

A whole-baseline snapshot version (a labelled set of section versions, e.g. "the baseline at release
X") is **not built here**. If unit D4 needs one it is additive and gets its own decision.

### 3. Stored hosted-side, as derived description text, written only via the runtime

The baseline lives in the hosted store (`baseline_sections` table, both DB backends). What it holds is
**derived arc42 prose** — a description, which [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
permits — never a durable copy of customer source. Sections **must not** quote large source excerpts;
a short illustrative snippet is fine, a pasted file is not. The drafting agents already produce prose,
not code dumps, so this is a review-note guardrail, not a new mechanism.

Derivation **runs in the execution runtime** (`agent-cli`), never hosted-side (ADR 0015). Derived
section text reaches the backend through an **authenticated ingest call**, the same shape as
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s run reporting —
the hosted app receives and stores, it does not compute.

### 4. Coverage is limited to sections a built agent produces; partial is the normal state

Onboarding derives the sections a *built* agent drafts or evidences. Today that is:

| Section | Derived by | When |
|---|---|---|
| 01 Introduction & Goals | Product Understanding | onboarding (repo only) |
| 03 Context & Scope | Product Understanding | onboarding (repo only) |
| 12 Glossary | Product Understanding | onboarding (repo only) |
| 11 Risks & Technical Debt | Change Impact + Incident Learning | first dossier / PR run |
| 10 Quality Requirements | Feature Build (test-run evidence) | first dossier / PR run |

The other seven sections (02, 04, 05, 06, 07, 08, 09) have **no built drafting agent** and get **no
row** until one exists — a missing row reads unambiguously as "not yet derived". No placeholder rows,
no third status value. This is [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)'s
"partial is a valid state" taken literally.

### 5. The `Section` entity reuses `approvals` for ratification; the dossier flow is not rewired here

- Ratification is a new `approvals` gate type (`section_ratification`), reusing the existing table,
  its `persona` column (ADR 0022, migration `0007`) and `resolved_by` — guardrail A5/A7, extend
  before create. The ratification outcome is denormalized onto the `Section` row
  (`status`, `ratified_against_version`, `ratified_by`, `ratified_at`) so a section's standing is one
  read.
- The **per-stakeholder decision queue** of ADR 0035 is **unit S2**, not this one. D1 delivers the
  object a queue is later built over.
- The dossier keeps `dossiers.sections_json` unchanged. Wiring a dossier amendment to a
  `baseline_sections` row (proposed-new-text against version N, merge-on-ratification) is a follow-on
  unit. D1's job is that the amendable object *exists* and can be read.

## Rejected alternatives

- **One whole-baseline version, bumped on any section write.** Rejected: every section write would
  make every ratification across the baseline look potentially stale, forcing unit D3 to diff to find
  real impact. Per-section versioning scopes staleness precisely at the source.
- **Agent-flagged "material" change.** Rejected — puts an LLM judgement on the signature trust path
  (§2).
- **Every re-derivation bumps the version.** Rejected — guarantees that every re-index staled every
  ratification, which is exactly the "queue that only fills" ADR 0035 warns against.
- **Ratify every section on first derivation.** Rejected by [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  already; restated here because the baseline object makes the temptation concrete.
- **All twelve rows with `no_agent` placeholders for the gap sections.** Rejected: a third status
  value and rows that carry nothing, to represent information a missing row already conveys. Unit D4
  can create section 07 when it needs it.
- **A dedicated `section_ratifications` table.** Rejected — `approvals` already models a
  persona-gated, human-resolved decision with the exact columns needed.

## Consequences

- **Unit D1 is buildable.** Spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
  is written against this ADR.
- **`baseline_sections` is a new table** (both backends), Alembic revision **`0016`**
  (`0015` is reserved by unit P6 / `phase-b/11`), additive, no backfill.
- **A new `agent-cli` reporting path and a `POST` ingest endpoint** carry derived section text to the
  backend, PAT-authenticated, fail-open-spooled in the ADR 0044 style.
- **`observed` and `ratified` are now real stored states**, not just dossier-flow gate flips. Any
  screen or API that flattens them re-opens the hole ADR 0035 closed.
- **Unit D3 (staleness propagation) inherits a concrete trigger**: `Section.version` moved past a
  `ratified_against_version`. D3 still owns the *rendering and routing* of that fact; D1 does none of
  it (no queue, no notification, no auto-clear — ADR 0039).
- **Unit D4 (release sign-off) inherits the ratification mechanism** but must still arrange for
  section 07 to be derived (no built agent).
- **[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)'s three open
  items are closed.** A forward-pointer note is added there.
- **`spec-ontology.md` §Structures / §Entities** gains: the `Section` entity is now partially built
  (baseline side), per-section versioned, content-hash bump rule.

## Amendment (2026-09-08) — §3's connection scoping is superseded by ADR 0092

[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(unit D8) re-keyed baseline storage from the repo connection to the **product**: `UNIQUE(product_id,
arc42_section)`, resolved server-side via `get_or_create_org_product_profile`. This ADR's surviving
decisions — per-section rows, content-hash version bumps, per-section human ratification — are
unchanged; keying new sections by `repo_connection_id` alone is wrong after D8.
