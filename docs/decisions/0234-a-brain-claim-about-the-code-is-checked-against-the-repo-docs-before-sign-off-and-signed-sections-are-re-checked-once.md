# 0234. A brain claim about the code is checked against the repo docs before sign-off, and signed sections are re-checked once

**Status:** Accepted — owner rulings 2026-09-30 (discovery session, docs lane, stream `agent-context`); nothing built — unit U42 — §1–§3 amended by [ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) (2026-09-30: the acceptance case is the "one place" half; where/how claims are checked by AI citing repo-docs lines; the re-check runs on the next understanding run; keep/remove is applied by code) **Changed 2026-10-18 (owner review):** Retired by [ADR 0254](0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md): the web app's brain-claim check is removed and its stored marks dropped. Read this ADR as history.
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
**Extends:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
[ADR 0169](0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md) (a drafted
section's code claims carry a check result).
**Supersedes in part:** [ADR 0171](0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)
§9 ("Nothing is automated") — its promise extraction and code checks now also run on drafts; the
manual *Run audit* report is unchanged.
**Relies on:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md),
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §2.

## Context

The brain describes the product as it is today (ADR 0034). "One EventSink all collectors emit into"
was a plan stated as current fact, drafted from the product brief into §12 and signed with no check
against the code ([findings](../status/product-brain-and-repo-docs-correction.md) A2, A3). The
whole-repo audit (ADR 0171) already extracts checkable promises from brain sections and checks them
against the code, but it is manual and has never run for this org (A6).

## Decision

### 1. Every code claim in a drafted section is marked before anyone signs

When sections 01, 03 and 12 are drafted, each claim about the code is checked against the repo docs
and their links (ADR 0233), reusing the audit's promise extraction and deterministic checks. Each
claim is marked **found in code** (with its link) or **from your docs, not found in code**.

### 2. The signer sees the flags first and decides; signing is not blocked

Flagged claims sit at the top of the sign-off card. The signer either keeps a claim reworded as a
plan, or removes it. Signing stays possible with flags open (ADR 0039 — surfaced, never enforced);
only a person makes the brain true (ADR 0035). Nothing is dropped automatically.

### 3. Already-signed sections are re-checked once

When this ships, every signed section is checked once. A section whose claims are all found stays
signed and untouched. A section with a flagged claim returns to its signer as **needs re-signing**
through the existing stale-signature path (ADR 0047 §2, unit D3), with the flags shown. Request
`422e003c`'s §12 (EventSink) is the acceptance case.

### 4. The audit stays manual as a report

The *Run audit* button and its report (ADR 0171 §1–§8) are unchanged. No audit step is added to setup;
its checker runs inside drafting instead.

## Rejected

- *Drop unverified claims automatically*: loses real plans the docs state.
- *Block signing until every flag is resolved*: contradicts ADR 0039.
- *Check only new drafts*: the false §12 stays signed.
- *Add the audit report as a setup step*: a second report nobody reads before signing.

## Consequences

- Likely no migration (the spec decides where the per-claim marks are stored).
- Depends on unit U41 (the repo docs and link index exist).
