# Spec Plan: Feature Build Agent



**Status:** `built` · 2026-08-16 · draft PR only, never merges

---

## Start here

- Feature Build Agent generates code from a task file, runs tests in a sandbox, and if they pass pushes a draft PR.
- It reuses the shared apply/test/push/PR path and adds a Change Impact self‑check on its own diff.
- A RepoLock serializes git‑mutating operations to avoid repository corruption.
- Draft PRs are never marked ready for review, providing a safety boundary for this risky capability.
- Sandbox execution strips credentials and can run via Docker (opt‑in) or a constrained subprocess.

---

## Review Notes

Two invariants to verify on any change here: the PR is still created as a draft, and
`apply_and_propose_patch()`'s defaults still reproduce Code Correction's original
behavior — this function is shared by three callers and its defaults are load-bearing.

## Success Criteria

- [x] Task file → patch → tests → draft PR, end to end
- [x] Test failure blocks the PR
- [x] Concurrent invocations serialize instead of corrupting the tree
- [x] Credentials are stripped from the test environment
- [ ] Run against a real onboarded repo with a real model and a real push

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
