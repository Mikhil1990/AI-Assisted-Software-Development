# Spec Plan: Code Correction Agent

**Phase:** 3 — Production Diagnostics & Remediation (pulled forward into the wedge)
**Case:** 9 — "Fix It For Me" (Automatic Patch Proposals)
**Depends on:** [01-incident-learning-agent](../01-incident-learning-agent/spec-plan.md), Phase 1 Spec 02 (Change Impact)
**Blocks:** [phase-b/04-pre-apply-hitl-gate](../../phase-b/04-pre-apply-hitl-gate/spec-plan.md)
**Status:** `built` · tests gate the push, a human gates the merge

---

## Problem

Closing the loop means the platform does not stop at describing a problem. Case 9 takes an
approved finding and proposes a narrow, targeted patch.

Everything difficult here is about restraint. An agent that edits code has to be prevented
from: fixing more than the finding, shipping an untested patch, merging its own work, and
racing another process on the same checkout.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Narrow, targeted edits that solve a specific error output | ✅ Built | Patch generated against the finding plus PU/incident context |
| 2 | Apply on a new branch, never on the working branch | ✅ Built | `apply_and_propose_patch()` |
| 3 | Run a caller-supplied test command before proposing | ✅ Built | `--test-command` required for anything past `--dry-run` |
| 4 | Push and open a PR only if tests exit 0 | ✅ Built | `gh pr create`; **never merges** |
| 5 | Sandboxed test execution | ✅ Built (2026-08-16) | `agent_core/sandbox.py` — Docker (opt-in, network off, capped) or subprocess fallback with timeout, rlimits, credential-stripped env |
| 6 | Pre-apply HITL gate | ✅ Built (2026-08-11) | `--require-patch-approval`; see [phase-b/04](../../phase-b/04-pre-apply-hitl-gate/spec-plan.md) |
| 7 | Blast-radius-threshold gating | ✅ Built (2026-08-16) | `--require-patch-approval-if-blast-radius-exceeds N` |
| 8 | Repo lock around the git-mutating sequence | ✅ Built (2026-08-17) | `RepoLock`; 5-minute wait, then `status="apply_failed"` rather than an exception |
| 9 | Native Claude Code skill | ✅ Built (2026-08-12) | `claude_plugin/skills/code-correction/SKILL.md` + `agent-cli apply-patch` |
| 10 | Follow Constitutional Implementation Mode — no drift, no bloat | 🟡 Partial | Stated in the prompt and skill; nothing mechanically enforces patch narrowness |
| 11 | PR ↔ ticket linkage | ❌ Not built | See [phase-2/03-ticketing-intake](../../phase-2/03-ticketing-intake/spec-plan.md) |
| 12 | Rejection pushes back to the PR as a blocker | ❌ Not built | Decided 2026-08-22, [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) |

---

## Functional Behavior

```
finding (incident, RCA, or error output)
  → generate patch
  → [optional] pause for pre-apply approval  ← the gate; nothing has touched the repo yet
  → RepoLock
  → apply on a new branch
  → run tests in the sandbox
      fail → stop; propose nothing
      pass → push + open PR (never merge)
```

`apply_and_propose_patch()` is extracted as a standalone function precisely so the same
sequence runs from the CLI, from Feature Build, and from the approval-resume path in the API
— three callers, one implementation.

---

## Contracts

- **Never merges.** The approval inbox merges, on a human's action.
- Lock timeout returns a result status, never raises — callers' contract is stable.
- The extracted apply function's defaults must preserve original behavior; Feature Build
  passes `--draft` explicitly rather than changing the default.

---

## Risks & Open Questions

- "Narrow" is a prompt instruction, not a constraint — nothing rejects a patch that touches
  30 files.
- Subprocess sandbox mode has no real network isolation; Docker mode is opt-in.
- A rejected patch leaves no trace on the PR it came from ([ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Tests gate the push; a human gates the merge; both gates are real |
| **Simplicity** | One apply path shared by three callers |
| **Repo Fit** | Patches follow the target repo's existing patterns, per the constitution it reads |

---

## Success Criteria

- [x] Failing tests block the PR
- [x] Agent never merges
- [x] Pre-apply gate leaves the repo untouched when approval is pending
- [x] Concurrent callers serialize on the lock
- [ ] Patch narrowness is enforced rather than requested

---

## Review Notes

Highest-value checks: no `gh pr merge` anywhere in this agent's path; the pre-apply gate
exits **before** any filesystem write; and `apply_and_propose_patch()`'s default arguments
still match Code Correction's pre-generalization behavior.
