# 0208. A feature's risks start from product incidents and are filled in for the feature at spec writing and after the build

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U21**, stream `agent-context`). Spec
[phase-b/71](../constitution/specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md).
**Date:** 2026-09-24
**Builds on:** [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
(§11 is derived per product from mirrored incidents, and it is refreshed only when a repo is read),
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
(an artifact's content is written in the call that produces it, with no second call),
[ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
§1 (producing calls append to the brief), [ADR 0202](0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)
(the hosted post-build QE job).

## Context

A feature's Risks card (§11) is empty and tells the reader that "an org admin re-runs understanding
on Product". That is wrong: §11 is drafted automatically from the product's incident records
whenever a repo is read, and re-running understanding does not produce it. The card also only
ever shows *product* risks. The owner's ruling, 2026-09-24:

- risks start from incidents;
- if there are none, the card says so and says the section is filled in as the spec develops;
- the feature's own risks are defined **after spec writing** (Mode A, i.e. Feature Planning) and
  **after the build** (Mode B).

## Decision

### 1. The card has three layers, in order

1. **Product incidents** — the product's §11 as today (ADR 0136), unchanged.
2. **Risks found while writing the spec** — the `risks` list in the feature's `feature_spec`
   payload.
3. **Risks found after the build** — the `risks` list in the hosted QE job's brief append.

Each layer that is absent is stated plainly, never hidden:

- product layer empty → *"No incidents recorded for this product yet."*
- feature layers empty → *"Risks for this feature are filled in when its spec is written, and
  again after it is built."*

The admin instruction is deleted.

### 2. Risks are written in the calls that already run — no new model call

- **Feature Planning's class-A call** (`plan` / `level-2`) emits `risks`: a list of
  `{risk, why, source}` entries, where `source` names an incident, a touched block or a spec
  section. It is an optional payload key on `feature_spec` under the ADR 0114 payload-key
  precedent, and it is signed with the spec.
- **The hosted QE call** (ADR 0202) emits `risks` from the actual diff in the same reply that
  drafts the test plan, and writes them into its brief append entry. They are informational.
  They are not signed, because the brief is never signed (ADR 0196).

Both prompts receive the product's incidents, which planning already reads; the QE job reads the
§11 text. Each risk must name its source. A risk with no source is dropped at parse time, not
shown.

### 3. §11 stays product-scoped

Feature risks are shown on the feature's card only. They never write back into the product's
baseline §11, which remains derived from incidents (ADR 0136). Promoting a feature risk into the
product baseline is a human edit, as it is today.

## Rejected alternatives

- **A separate risk agent or call.** The two producing calls already hold the inputs.
- **Writing feature risks into the product §11.** That would mix a derived section with
  per-feature content and churn the baseline hash on every feature.

## Consequences

- One SPA change to the empty state and the three layers, which can ship alone as the first task.
  Two prompt/payload additions. No migration.
