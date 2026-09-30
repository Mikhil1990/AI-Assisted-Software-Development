# 0235. A shipped feature updates only what it changed, in the repo docs and in the product brain

**Status:** Accepted — owner rulings 2026-09-30 (discovery session, docs lane, stream `agent-context`); nothing built — unit U43
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
**Extends:** [ADR 0154](0154-the-architects-sections-are-captured-from-real-records-section-09-from-the-customers-own-decision-records-02-04-06-08-from-closed-features.md)
§2 (its close-time pass widens to every brain section a feature changed, and to the repo docs — one
pass, not a second); [ADR 0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md)
§3 (a shipped close is a further moment for an AI pass; still never a push);
[ADR 0112](0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) /
[ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
(the session digest and its decision record gain a reader).

## Context

Setup-time documents go stale as features ship. The owner ruled: "when a feature is complete from
digest update only the required information both in repo docs and product brain". ADR 0154 §2
already decides one close-time pass for brain sections 02/04/06/08 (unit D19, not built).

## Decision

1. **Only a request closed as shipped updates anything.** A killed request changes nothing.
2. **One close-time pass** reads the request's session digest (including its decision record,
   ADR 0188) and what was merged, and updates **only what the feature changed**.
3. **Repo docs:** the affected sections are rewritten and re-linked (ADR 0233 §1), and the feature's
   code-level decisions are written as repo ADRs linking to their product decision (ADR 0231 §4).
   No sign-off.
4. **Brain:** a change to any affected section goes to that section's accountable person as a
   sign-off card, never applied silently (ADR 0035). It never blocks or reopens the closed request
   (ADR 0154 §2).
5. **This is ADR 0154 §2's pass, widened** — not a second close-time pass. Unit U43 and unit D19 are
   built as one.

## Rejected

- *Apply brain changes at close without a sign-off*: only a person ratifies.
- *Update on killed requests*: nothing shipped.
- *A separate pass beside D19's*: two readers of one close, drifting apart (guardrail N10).

## Consequences

- Depends on U41 (repo docs) and U42 (the claim check runs on the proposed brain text too).
- Likely no migration.
