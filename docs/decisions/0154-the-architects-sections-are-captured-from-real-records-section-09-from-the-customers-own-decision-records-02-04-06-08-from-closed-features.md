# 0154. The Architect's sections are captured from real records: §09 from the customer's own decision records, §02/04/06/08 proposed by closed features

**Status:** Accepted (decision recorded; nothing built — unit D19, spec not yet written)
**Date:** 2026-09-17
**Upholds:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) (the baseline is derived current state), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a human ratifies; derived text is `observed`), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)/[0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) (per-section storage, input-gated drafting), [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md) (the docs mirror), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §6–§7 (code wins the text and a person is asked; two mandatory stops), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced, not enforced), [ADR 0112](0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) (capture at a work item's terminal state), [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) (an empty corpus writes no row), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) (one owner per step).

**Raised by:** the R19 Mode A brief, Part B (2026-09-17). The product owner answered B1–B3 in the same session.

## Context

Today §01/03/12 are drafted from mirrored READMEs, §05 from the block roster, §07 from cloud reads, and §11 from mirrored incidents (`baseline_deriver.PRODUCED_BY`). **§02 Constraints, §04 Solution Strategy, §06 Runtime View, §08 Cross-cutting Concepts and §09 Architecture Decisions have no source.** A dossier amends only its own sections (01/03/10/11/12), so what a finished feature taught — a new constraint, a changed strategy — never reaches the product brain. `SECTION_ACCOUNTABLE_PERSONA` already puts 02/04/05/06/08/09 on the Architect.

The docs mirror (ADR 0075) already stores every file under a repository's `docs/` and `constitution/` trees, so a customer's `docs/adr/` or `docs/decisions/` folder is already on our side. A top-level `adr/` folder is not.

## Decision

### 1. §09 is drafted only from the customer's own decision records

One product-scoped, input-gated pass (ADR 0048's shape, the same trigger as §01/03/12/11 — ADR 0135) reads the decision-record files in every connection's mirror and drafts §09 as a list of **their** recorded decisions: title, status, date, and a link to the mirrored file. It is `observed` until the Architect ratifies it.

- **Nothing is invented.** A decision appears only if a record for it exists. The pass does not infer decisions from code.
- **No records anywhere in the product → no §09 row.** A truthful absence, as ADR 0136 does for §11.
- **When code contradicts a record, the record is not rewritten.** The contradiction is attached to the §09 ratification request for the Architect to see — surfaced, never enforced (ADR 0039). A decision record is a record of what was decided, not a description of the code, so ADR 0094 §6's "code wins the text" does not apply to it.

### 2. A closed feature may propose text for §02, §04, §06 and §08

When a dossier reaches its terminal close — the same moment ADR 0112 writes its experience entry — one bounded pass reads **what was signed for that feature** (its ratified dossier sections and signed packets) and the current text of 02/04/06/08. It proposes an amendment to a section **only if the feature's signed record states a change** to what that section says. No stated change → no proposal.

- A proposal opens a `section_ratification` request for the **Architect**: the org-scoped Architect slot, else the admin (ADR 0151 §2).
- **It never blocks the feature.** The dossier has already closed; the proposal is a product-brain change waiting for its owner. ADR 0094 §7's two mandatory stops are unchanged, because this is a conditional request that holds nothing up.
- Rejecting it leaves the section unchanged. Approving it writes the proposed text as the section's new ratified version.

### 3. §06 has no deriver; it grows only from features

No agent derives the runtime view from code or traces. A call graph is not a runtime view, and an invented one is worse than none (spec-ontology, "a thin true baseline"). §06 gets text only through §2's proposals and the existing hand-authoring route (ADR 0076 §1). It stays empty until then.

### 4. What is not decided here, and belongs to D19's spec

Implementation shape only, for the synthesis session:
- which mirrored paths and file shapes count as decision records;
- where the close-time pass hooks in;
- the pass's workload class, within ADR 0069/0116's non-code classes;
- the proposal's diff rendering on the approval card (ADR 0113).

## Consequences

- One new product-scoped derivation (§09) and one close-time proposal pass (02/04/06/08). No new persona, gate type or packet type.
- An Architect's queue gains product-level section requests that are not tied to one dossier — which needs the org-scoped Architect slot ADR 0151 introduces (R19 `tasks/01`). **D19 depends on R19 `tasks/01`.**
- A customer whose ADRs sit in a top-level `adr/` folder gets no §09 until the mirror scope covers it. Widening the mirror scope is D19's spec decision, not a default.

## Rejected

- **Draft §09 from code and commit history.** It would invent decisions the customer never recorded.
- **Write an empty "no decisions recorded" §09.** An empty section reads as a finding; no row is the honest state.
- **Make the §02/04/08 proposal block the feature's close.** It adds a stop to every feature that touches architecture; the owner chose never-blocking.
- **Derive §06 from the code graph or observability traces now.** A graph shows possible calls, not runtime scenarios, and trace coverage exists only for orgs with a connected observability source.
- **Let a dossier amend 02/04/08 directly without the Architect.** Only a human ratifies (ADR 0035), and the section is the Architect's (ADR 0151).
