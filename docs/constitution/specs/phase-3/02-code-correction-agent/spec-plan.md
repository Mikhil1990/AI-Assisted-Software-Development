# Spec Plan: Code Correction Agent



**Status:** `built` · tests gate the push, a human gates the merge

---

## Start here

- The Code Correction Agent automatically generates a narrow patch for a given finding.
- It runs the patch on a new branch, executes sandboxed tests, and only pushes a PR if tests pass.
- A pre‑apply human‑in‑the‑loop gate pauses before any repository changes.
- The agent never merges; merging is left to a separate approval inbox.
- Rejection of a patch is reported back to the PR as a blocking comment (ADR 0013).

---

## Review Notes

Highest-value checks: no `gh pr merge` anywhere in this agent's path; the pre-apply gate
exits **before** any filesystem write; and `apply_and_propose_patch()`'s default arguments
still match Code Correction's pre-generalization behavior.

## Success Criteria

- [x] Failing tests block the PR
- [x] Agent never merges
- [x] Pre-apply gate leaves the repo untouched when approval is pending
- [x] Concurrent callers serialize on the lock
- [ ] Patch narrowness is enforced rather than requested

---

## Governing ADRs

- [0013-rejection-pushes-back-to-the-pr-as-a-blocker](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
