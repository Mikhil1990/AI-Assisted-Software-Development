# 0250. The close asks no drift question: what the work did not meet goes into the digest, and the two human stops are level 1 and go/no-go

**Status:** Accepted — decided 2026-10-03, code built (open demo: see its spec Status line)
**Date:** 2026-10-03
**Stream:** `frontend-ux`
**Request:** [10-dossier-flow-fixes-after-sms-request](../constitution/requests/10-dossier-flow-fixes-after-sms-request/request.md)
**Builds on:** [ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) (the release-readiness review and the closing go/no-go), [ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) and [ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) (the session digest and its deterministic decision record), [ADR 0235](0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) (the close-update reads the digest), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) (no invented score), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced, not enforced).
**Supersedes in part:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §6 (the close-time question to the section's signer, and "only a human-classified *something wrong* counts as a miss") and §7 (the close-time drift check as the second mandatory touchpoint). §5 stands: the benchmark still compares predicted with actual, and it is still a measurement, never a gate.

## Problem
The SMS request closed on 2026-10-03, but it stayed in the Inbox. The close opened 5 `drift_check` cards ("Did the code do what we predicted?"). The request page shows them with no answer buttons, because the page acts only on the server's one next step, and that step never names a drift check. The Inbox opens the request, so no screen can clear them. In production these 5 are the only drift checks ever opened, and no person has ever answered one.

The owner does not want a human question after close. The release-readiness review already checks the PR against the request, and the go/no-go is the decision. What the work did not meet belongs in a record, not in a sign-off.

## Decision
1. **The close opens no `drift_check`.** The closing go/no-go still writes the actual touches (`dossier_touches.actual`), still queues `close-update` and `write-session-digest`, and still writes the experience entry.
2. **The session digest records what the work did not meet.** Its deterministic decision record gets a `### Not met at close` part with two lists:
   - **Planned vs actual:** the parts the work reached that were not predicted, and the parts that were predicted but not reached. These are the same sets the benchmark computes.
   - **The release-readiness review:** for each PR link with a finished review, every acceptance criterion whose verdict is not `met` (`partly_met`, `not_met`, `cant_tell`), with the verdict label.

   It is rendered from stored rows. It adds no model call. When both lists are empty, it reads `_none recorded_`. Only a shipped close carries this part: a killed request writes no actual touches. The close-update reads it because it already reads the whole digest.
3. **The benchmark shows the difference, marked "not classified".** A closed feature whose predicted and actual parts differ, with no human answer, reads `not_classified`. It never reads "pending". The benchmark counts no misses for such a feature. Historical drift-check answers (`fine`, `something_wrong`) read as they did.
4. **Drift checks still pending are withdrawn on deploy.** A data migration sets every `pending` `drift_check` to `status = 'withdrawn'`, `decision = 'stale'`, with a plain reason. This is the status and decision a superseded section sign-off already uses. The withdrawn rows read `not_classified` in the benchmark. The SMS request then leaves the Inbox. Nobody runs a one-off.
5. **Old drift-check rows stay readable.** History, the Inbox "All" tab and the experience entries still show them. The store functions that read them stay. Only the opening stops.
6. **Exactly two mandatory human touchpoints per feature: the level-1 decision and the closing go/no-go.** ADR 0094 §7's guard stands: a third stop that every feature passes through needs an ADR that supersedes this one. A gate that fires only on a condition is still not a third touchpoint.

"Drift can never be silent" (ADR 0094 §6) still holds. The difference is written into the digest and shown on the benchmark. It is not put to a person.

## Rejected
- **Make the drift check answerable on the request page.** The owner chose against it ("Stop opening them"). It keeps a third stop after the decision is made.
- **Count a PR review "not met" as a miss.** This is a new score with no agreed meaning (ADR 0006).
- **Put the items in the experience entry or in a new digest.** The close-update does not read the experience entry, and a new digest needs a new store and a new screen.
- **A one-off script, or leaving the 5 rows for hand answers.** A script needs an extra step from the owner. No screen can answer the rows.

## Consequences
One data migration, no schema change. The Product page's benchmark panel replaces "Not reviewed yet" with "Not classified". `benchmark.open_drift_checks` has no caller and is removed. `db.create_drift_check_approval` stays, and so do the drift-check answer paths for old rows. The miss count that ADR 0094 §6 defined is gone. A future measure of misses needs its own ADR.
