# 0254. The web app's brain-claim check is retired and its stored marks are dropped

**Status:** Accepted — decided 2026-10-04 (Mode A session, no request folder); code built (open demo: see its spec Status line)
**Date:** 2026-10-04
**Stream:** `agent-context`
**Request:** none — the ADR 0209 §1 exception recorded in [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §11.
**Supersedes:** [ADR 0234](0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md) §1–§3, [ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md).
**Amends:** [ADR 0237](0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md) §3, [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §6, [ADR 0251](0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md) §6, and [ADR 0171](0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md) §9 as far as 0234/0236 narrowed it.

## Problem

The web app's claim check (`agent_core/brain_claims.py`) compares brain claims in sections 01, 03, 12 and
09 with repo docs, not with the code. A weak result looks like "found". The same claim's verdict flipped
four times in three days, and false flags sent unchanged signatures back for re-signing. Under ADR 0252 the
code check happens in local Mode A, where the code is open.

## Decision

1. **The check is removed everywhere.** That covers:
   - the module and its prompts;
   - its calls at setup, at understanding and at close;
   - the claim-actions route and the `claim_checks` field on a section read;
   - the sign-off card panel;
   - its store functions on both backends;
   - its config key;
   - its map rows and help text;
   - its one test file.
   
   Partial removal is not allowed, because it leaves dead screens.
2. **The table `section_claim_checks` is dropped** in one migration. The old marks are lost on purpose. They
   were checked against docs and were not reliable.
3. **What replaces each job:**
   - the date a section was checked → the per-section date of [ADR 0253](0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md) §5;
   - the per-claim marks → the per-statement results in each request's build record (ADR 0252 §7);
   - flag and send back → the correction card of ADR 0253 §2.
4. **The ADR 0171 whole-repo audit is not touched.**
5. **No signature returns because of this removal.** Sections already signed stay signed.

## Rejected alternatives

- **Keep the table, unused.** A dead table stays in the schema. The owner chose to drop it.
- **Keep the check next to local Mode A.** Two checkers that can disagree, one of them reading docs only.

## Consequences

- Spec phase-b/94. One migration (the drop).
- Sections drafted at setup show "never checked against code" until a build record covers them.
- The deletion of `tests/test_brain_claims_leave_sections_alone.py` is part of the removal the owner
  approved (2026-10-04).
