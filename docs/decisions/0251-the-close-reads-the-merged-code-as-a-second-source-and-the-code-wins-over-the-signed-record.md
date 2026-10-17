# 0251. The close reads the merged code as a second source, and the code wins over the signed record

**Status:** Accepted — decided 2026-10-04, code built the same day
**Date:** 2026-10-04
**Stream:** `agent-context`
**Request:** [10-dossier-flow-fixes-after-sms-request](../constitution/requests/10-dossier-flow-fixes-after-sms-request/request.md)
**Builds on:** [ADR 0235](0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) (the close-update reads "what was merged"), [ADR 0237](0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md) (the proposal lives on its card), [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) (GitHub read-only), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced, not enforced), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (never cut silently).
**Amends:** spec [phase-b/86](../constitution/specs/phase-b/86-a-shipped-feature-updates-only-what-it-changed/spec-plan.md) VD9 (its evidence rule: "verbatim in the signed-record input") — VD9 now carries a dated note pointing here. ADR 0235 stands; this adds one input to its brain half.

## Problem
At close, the web app opens one sign-off card per brain section it wants to change. The model wrote each proposal from the signed record only: the decision record, the signed feature spec and the session digest. It never saw the merged code. When the build differed from the spec, the brain kept the spec's words and the signer ratified a false line. Example from the SMS request: the spec's scope-out said "default SIM"; design chose every SIM; the code reads every SIM; the close wrote "only the default SIM".

## Decision
1. **The brain half reads a second source: the merged code.** It is, per repo, the changed files with status and their diffs (`patch` from the same read-only `/pulls/{n}/files` call the close already makes), plus the repo-docs pages the same close re-read rewrote. No second GitHub read.
2. **The code wins.** When the merged code and the signed record disagree, the proposal says what the code does. The spec's intent stays as one short sentence, only where it differs.
3. **Evidence may be a line from either source.** An op is kept when its evidence is a line of the signed record or of the merged code. A name in backticks is accepted when it appears in either.
4. **The size limit is fixed and never silent** (ADR 0244 §7). At most 60,000 characters of diff and 20,000 characters of rewritten pages per call. Files named in the signed record come first. A file is never cut in the middle: one that does not fit, or has no diff (binary or very large), is listed in the prompt under "Not shown" and in the job output.
5. **No merged PR → unchanged.** With nothing merged, the proposal uses the signed record only, as before.
6. **Unchanged:** the proposal still lives only on its card (ADR 0237 §1); nothing is written to `baseline_sections`; nothing blocks a sign-off (ADR 0039, 0234); the claim check, its sections and the candidate list stay as they are.

## Rejected alternatives
- **Whole changed files instead of diffs.** Needs more GitHub reads and far more text; the re-read repo-docs pages already describe the file as it is now.
- **Several calls so no file is left out.** More cost and more ways to fail. Owner chose the cap with named omissions (2026-10-04).
- **A hard block when code and record disagree.** ADR 0039 and 0234: flag, never block.

## Consequences
- The close proposal prompt pack goes to `prompt_version: 2`.
- A real model's choice of code over the spec is not proven by tests; it shows on the next real close.
- Next session: widen the claim check to the merged code, and a Claude Code correction run.
