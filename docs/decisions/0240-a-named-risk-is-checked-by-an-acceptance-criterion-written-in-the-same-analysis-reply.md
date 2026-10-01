# 0240. A named risk is checked by an acceptance criterion, written in the same Analysis reply

**Status:** Accepted (decision recorded; code built, owner demo pending — see the spec Status line — unit U46, spec [phase-b/89](../constitution/specs/phase-b/89-the-spec-carries-a-checkable-list/spec-plan.md))
**Date:** 2026-10-01
**Request:** [08-spec-carries-checkable-list](../constitution/requests/08-spec-carries-checkable-list/request.md) — contract row C2
**Amends:** [ADR 0208](0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2 (the spec-writing risk entry `{risk, why, source}` gains `criterion`).
**Upholds:** [ADR 0208](0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §3 (feature risks never write to the product's baseline §11), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) (content is written in the call that produces it, no second call), [ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) / [ADR 0221](0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) (Design carries the Analysis lists forward verbatim), [ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) (the PR goal review reads the criteria; unchanged).

## Context

Finding #15 of the [correction ledger](../status/product-brain-and-repo-docs-correction.md) says the spec
of request `422e003c` named two risks and then dropped them. Request 08's
[evidence](../constitution/requests/08-spec-carries-checkable-list/evidence.md) (production snapshot
2026-10-01) shows something narrower:

- The signed spec packet `155e27e6` stored both risks in `risks` — the closed-app exactly-once risk and
  the revoked-permission risk (NME-3). They were not dropped.
- No acceptance criterion checked the revoke risk, and the test plan covered it only as a sentence inside
  one case (NME-5).
- The PR goal review judges acceptance criteria only (ADR 0230), so a risk with no criterion is never
  checked after the build.

A risk today is `{risk, why, source}` (ADR 0208 §2). Nothing links it to the criterion that would check it.

## Decision

1. **Every risk the Analysis phase names carries `criterion`**: the 1-based number of the entry in the
   same reply's acceptance-criteria list that checks it. When no criterion checks a risk yet, Analysis
   adds one to the list. Both lists are written in the same reply; there is no new model call.
2. **Design carries both lists forward verbatim**, `criterion` included, as it already does for
   `risks` and `acceptance_criteria`.
3. **The test-plan case follows from the criterion** through the existing rule that every case names
   the criterion it tests. No case-level field is added.
4. **No new packet key.** `criterion` lives inside each entry of the existing optional `risks` list on
   `feature_spec`; the packet type's required and optional fields are unchanged (K1 noted, no seam).
5. **Nothing is written to baseline §11** (ADR 0208 §3 unchanged).
6. **The after-build risks the hosted QE job writes** (ADR 0208 §2, third layer) stay informational and
   get no `criterion`.
7. **A risk whose `criterion` is missing or out of range is kept** and shown as having no criterion. A
   risk is still dropped only when it has no `source` (ADR 0208 §2).

## Rejected alternatives

- **A test-plan case only.** The case is drafted after the build, it is not part of the signed spec, and
  the PR goal review would never see it.
- **Both a criterion and a separate risk case.** The case already follows from the criterion, so it
  would be a duplicate.

## Consequences

- The Analysis prompt and the risk parser change; the full-run and Design prompts do not.
- The §11 risks card can say which criterion checks each spec-writing risk.
- No migration and no new model call.
