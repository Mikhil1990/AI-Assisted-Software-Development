# Spec Plan: Feature Build Agent

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 5 — Move-Fast Code Build (Plan → Draft PR)
**Depends on:** [01-feature-planning-agent](../01-feature-planning-agent/spec-plan.md), Phase 3 Spec 02 (shared apply/test/push/PR path)
**Status:** `built` · 2026-08-16 · draft PR only, never merges

---

## Problem

Case 5 is the phase's riskiest capability: an agent writing code and opening a PR. The
original reason this phase was deferred was solo-build reliability — an agent that writes,
tests, and ships its own work with no check on it.

The wedge's answer is scope, not optimism. Feature Build's own diff goes through a Change
Impact self-check, and it opens a **draft** PR — never merged, never marked ready for review
by the agent itself.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Parse a task file and modify files accordingly | ✅ Built | `agent_core/agents/feature_build.py` |
| 2 | Write corresponding tests | ✅ Built | Part of the generated patch |
| 3 | Run local checks before proposing | ✅ Built | Caller-supplied `--test-command`, required for anything past `--dry-run` |
| 4 | Submit a **draft** PR | ✅ Built | `agent-cli apply-patch --draft --pr-title --commit-message`; `apply_and_propose_patch()` gained optional params, defaults preserve Code Correction's behavior |
| 5 | Reuse the apply/test/push/PR path rather than forking it | ✅ Built | One shared choke point across Code Correction, Feature Build, and approval-resume |
| 6 | Change Impact self-check on its own diff | ✅ Built | Feature Build's output is analyzed before it is proposed |
| 7 | Sandboxed test execution | ✅ Built (2026-08-16) | `agent_core/sandbox.py::run_test_command()` — Docker (opt-in, network off, memory/CPU capped) or subprocess fallback with timeout, rlimits, and a credential-stripped env |
| 8 | Repo lock around the git-mutating sequence | ✅ Built (2026-08-17) | `RepoLock` — see [phase-b/09](../../phase-b/09-orchestrator-job-queue/spec-plan.md) |
| 9 | Native Claude Code skill | ✅ Built | `claude_plugin/skills/feature-build/SKILL.md` |
| 10 | Workspace lifecycle management | 🟡 Partial | Branch-per-run on the shared checkout, serialized by `RepoLock`; no isolated per-run workspace |
| 11 | Automatically trigger CI on the pushed draft branch | 🟡 Partial | Whatever CI the target repo already has fires on push; nothing agent-side triggers or reads it |
| 12 | Dedicated automated tests | ❌ Not built | Smoke-tested end-to-end with a stub `LLMClient` |

---

## Functional Behavior

```
task file
  → generate patch
  → RepoLock acquired (up to 5 min)
  → apply on a new branch
  → run --test-command in the sandbox
  → tests fail → stop, propose nothing
  → tests pass → push + open DRAFT PR
  → Change Impact self-check on the resulting diff
```

The lock is not speculative: `agent-cli serve`'s approval-resume path and a concurrent CLI
invocation can call the same function against the same checkout, and racing two
`git checkout -b` calls corrupts the working tree.

---

## Contracts

- **Never merges, never marks ready for review.** That is the safety boundary the phase's
  deferral was lifted on.
- Timeout on the lock returns `CodeCorrectionResult(status="apply_failed", ...)` rather than
  raising — callers' return-value contract is unchanged.

---

## Risks & Open Questions

- No automated tests of its own; never exercised against a real repo with a real model,
  real `gh`, and a real push.
- The subprocess sandbox fallback has no real network isolation — Docker mode is the actual
  boundary and is opt-in.
- Shared-checkout branch churn: serialized, but not isolated.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Generalized the existing apply path instead of forking a second one |
| **Execution Enforcement** | Draft-only, human-approved; tests gate the push |
| **Simplicity** | No workspace orchestration layer — a lock instead of a workspace manager |

---

## Success Criteria

- [x] Task file → patch → tests → draft PR, end to end
- [x] Test failure blocks the PR
- [x] Concurrent invocations serialize instead of corrupting the tree
- [x] Credentials are stripped from the test environment
- [ ] Run against a real onboarded repo with a real model and a real push

---

## Review Notes

Two invariants to verify on any change here: the PR is still created as a draft, and
`apply_and_propose_patch()`'s defaults still reproduce Code Correction's original
behavior — this function is shared by three callers and its defaults are load-bearing.
