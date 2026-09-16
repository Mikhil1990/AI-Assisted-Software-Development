# 0144. A derived baseline section cannot be hand-overwritten — only re-derived, or nudged through an instruction the model uses

**Status:** Accepted
**Date:** 2026-09-17
**Supersedes in part:** [ADR 0076](0076-a-vision-section-is-a-baseline-sections-row-authored-instead-of-derived-ratified-the-same-way.md)
§1, which stamped `produced_by="authored:<email>"` on any cookie-session write to
`POST /api/baseline/sections` without asking whether the row being overwritten was already derived.
**Builds on:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) (the
baseline is derived current state, not an authored ideal), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(input-gated drafting), [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
(clarifying questions are an input the model consumes to redraft, not a direct edit — cited by
number in the frontend-ux 2026-09-17 review).
**Raised by:** the `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md` review,
finding D12, confirmed in the same day's `/product-change` session (`docs/status/frontend-ux.md`
2026-09-17 entry).

## Context

`VisionSections.tsx` lists all twelve arc42 sections, including the ones an agent derived (§01, §03,
§11, §12), each with an **Edit** button opening a raw `<textarea>` over the current text. Saving calls
`POST /api/baseline/sections`, which — per ADR 0076 §1 — stamps `produced_by = "authored:<email>"`
server-side on any cookie-session write and ignores what the client sent. That stamp was written to
solve a different problem (a human founding a *vision* section that has no derivation to overwrite);
it does not check what `produced_by` the row already carried. The effect: opening any derived
section's edit box and clicking save permanently converts that row to hand-authored, with no warning,
no confirmation, and no way back except a fresh understanding pass overwriting it again — at which
point the human's edit is silently lost the other way.

No decision on record settles whether a derived row may be hand-overwritten this way. ADR 0076
decided the *vision* case (a section founded by hand because nothing exists to derive from) and
never extended that reasoning to sections that already have a derivation.

The user separately recalled a design intent — "don't allow direct edit; give an input box the model
uses to update the document" — which matches ADR 0140's clarifying-questions mechanism but was never
applied to the derived sections themselves. This ADR closes that gap.

## Decision

### 1. `POST /api/baseline/sections` rejects a hand-write over a currently-derived row

When a section's stored `produced_by` does **not** start with `authored:` and is not empty (i.e. the
row currently holds agent-derived text), a cookie-session request to overwrite it is rejected —
`409 Conflict`, with a message naming the two ways to change it (below). This is a guard on the
existing route; no new column, no migration. A row with no `produced_by` yet, or one already
`authored:*`, is unaffected — the vision-founding case ADR 0076 covers keeps working exactly as
built.

### 2. Two ways to change a derived section, neither of them a raw overwrite

- **Re-run understanding.** The existing drafting pass (`POST /api/products/{id}/understanding`)
  regenerates the section from the current repository state and any answered questions. This is
  already buildable with no new field (see the same day's frontend-ux entry, decision 1).
- **An instruction, not a replacement.** A future control lets a person hand the model free-text
  guidance — "we've pivoted to X", "this section is out of date on Y" — which becomes input to the
  next drafting pass, the same way ADR 0048's input-gated drafting already treats answered questions.
  This ADR authorizes that shape; it does not design the input's storage or the prompt wiring — that
  is implementation work for whichever session builds it, following ADR 0048's existing pattern.

### 3. Reading stays free

Nothing here restricts reading a derived section's text. The read-only view raised in the same
decision session (frontend-ux 2026-09-17, decision 3) is unaffected and is built separately.

## Consequences

- A person can no longer silently destroy a derivation by editing it. The failure mode moves from
  "irreversible data loss with no warning" to "the write is refused and the two real paths are
  named" — consistent with ADR 0110/0113's fail-open-on-display, fail-closed-on-mutation asymmetry.
- Section founding for a product with no derivation yet (ADR 0076's original case) is unchanged.
- The instruction-input mechanism (§2, second bullet) is **not built by this ADR** — it is a
  follow-on implementation task, unscoped here beyond "reuses ADR 0048's input-gated drafting."
- `VisionSections.tsx`'s Edit button, as built, needs its own follow-on fix once the API returns
  409 for derived rows — today it would show a raw failed-save with no explanation. That is a UI
  task, not a further decision.

## Verified Decisions

- **VD1** — the guard is keyed on the existing `produced_by` prefix, no new column: closed above.
- **VD2** — ADR 0076's vision-founding path (`produced_by` empty or already `authored:*`) is
  untouched: closed above.
- **VD3** — the instruction-input mechanism's storage and prompt wiring are explicitly deferred to
  implementation, not decided here.
