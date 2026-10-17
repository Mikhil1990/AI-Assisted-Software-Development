# 0253. The close writes a brain card only for a code-backed behaviour change or a wrong claim, and each section shows when it was last checked against code

**Status:** Accepted — decided 2026-10-04 (Mode A session, no request folder); , code built (open demo: see its spec Status line)
**Date:** 2026-10-04
**Stream:** `agent-context`
**Request:** none — the ADR 0209 §1 exception recorded in [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §11.
**Amends:** [ADR 0235](0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) §4 (when a brain card opens), [ADR 0251](0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md) §3 and §6 (evidence rule; the claim check no longer stays).
**Builds on:** [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §7 (the build record), [ADR 0237](0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md) §1 (the proposal lives on its card), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).

## Problem

The close proposes brain changes from the signed record, so a spec's words become brain text even when
the code differs. Since ADR 0251, the merged diff is read too, but an op backed only by the signed record
is still kept. A brain claim that local Mode A found wrong, in code this feature did not touch, has no
path back to the brain at all. Nothing tells a reader how recently a section was compared with the code.

## Decision

1. **Repo docs: unchanged.** The close always rewrites the stale repo-docs pages, with no sign-off (ADR 0235
   §3). It also rewrites every repo-docs page that a wrong evidence statement in the build record names.
2. **A brain card opens only for one of two reasons:**
   - **Behaviour change** — the merged code changed behaviour that a brain section states. The op's evidence
     must be a line of the merged diff. An op whose only evidence is the signed record is dropped. The
     signed record still supplies wording.
   - **Correction** — the build record marks a brain statement wrong. The op's evidence must be that
     finding's `file:line` and note from the build record. This holds even when the feature did not change
     that code (fault A3).
   
   Each op on the card is labelled behaviour or correction. One card per section per request, as today.
3. **Sections the close may write: 01, 02, 03, 04, 06, 08, 12.** It never writes 05, 07, 09, 10, 11. A wrong
   statement in one of those sections stays recorded in the digest's build record only.
4. **A person signs each card** (ADR 0035). Nothing blocks a sign-off (ADR 0039). A card is never applied
   without a signature.
5. **"Not checked against code since <date>".** Each brain section stores the date it was last checked
   against code. The close sets it for every section that has at least one statement in the build record,
   whatever the result. A section never checked shows "never checked against code". Setting the date never
   changes the section's text, version or signature.
6. **No merged PR → no behaviour card.** Correction cards still open from the build record.

## Rejected alternatives

- **Brain card on every signed-record change (today).** It writes the spec's words over the code's.
- **Recording a wrong claim only in the digest.** Fault A3 stays: the brain keeps a false line. The owner
  chose a correction card.
- **A routed question for each wrong claim during the build.** It adds a stop to the build. The owner chose
  a card at close.
- **Per-claim signing.** Not asked for. Labelled ops with their own evidence give the signer the same view.

## Consequences

- Spec phase-b/95. One migration (the date column).
- The close proposal prompt pack goes to `prompt_version: 3`.
- Sections drafted at setup show "never checked against code" until a request's build record covers them.
