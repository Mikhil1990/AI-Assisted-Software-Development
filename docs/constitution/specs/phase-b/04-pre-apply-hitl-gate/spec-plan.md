# Spec Plan: Pre-Apply HITL Gate

**Status:** `built` · pauses before the repo is touched

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-11
**Origin:** Gap 5 of the 2026-08-10 review — the OpenAI Agents SDK pattern of pausing *before* the risky action
**Depends on:** [03-approval-inbox](../03-approval-inbox/spec-plan.md), [phase-3/02-code-correction-agent](../../phase-3/02-code-correction-agent/spec-plan.md)

---

## Problem

v1's only human gate was at PR-merge — *after* the patch had been applied to the working
tree, tested, committed, and pushed. Every comparable agent framework pauses before the risky
action, not after it.

The gap was reviewed on 2026-08-10 and deliberately **not** built in v1's first pass; it was
designed into the schema then (the reserved column) and built the next day.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Optional pause after patch generation, before any repo write | ✅ Built | `agent-cli correct --require-patch-approval`; pauses once a patch exists and a `--test-command` is available |
| 2 | Patch handed to an approval sink rather than straight to apply | ✅ Built | `agent_core/cli.py::_patch_approval_sink` → `create_patch_approval()` |
| 3 | New approval type, additively | ✅ Built | `code_correction_patch` + a `patch_data` JSON column — no reshape needed, `type` was already free-text |
| 4 | Run marked `pending_approval`, CLI exits 0 without touching the repo | ✅ Built | |
| 5 | Apply/test/push/PR extracted so it can run from either path | ✅ Built | `apply_and_propose_patch()` — the extraction that later let Feature Build reuse it |
| 6 | Resume through the **existing** approval API, not a new command | ✅ Built | `POST /api/approvals/{id}/approve` branches by type; runs from persisted `patch_data`, no live `ContextBus` |
| 7 | Success chains a `code_correction_pr` approval | ✅ Built | The merge gate still applies afterwards |
| 8 | Failure resolves `apply_failed` with detail, run marked failed | ✅ Built | |
| 9 | Reject needs no `gh` call | ✅ Built | No branch or PR exists at that stage |
| 10 | UI renders the pending diff and relabels the action | ✅ Built | "Approve & apply" rather than "Approve & merge" |
| 11 | Threshold-based automatic gating | ✅ Built (2026-08-16) | `--require-patch-approval-if-blast-radius-exceeds N`, alongside the all-or-nothing flag |
| 12 | Tests | ✅ Built | `test_cmd_correct_require_patch_approval_pauses_before_apply`; API success/failure/reject cases |

---

## Functional Behavior

```
generate patch
  → gate active?  ── no ──→ apply → test → push → PR → merge approval
        │ yes
        └→ persist patch_data, run = pending_approval, exit 0   ← repo untouched
             operator approves → apply_and_propose_patch() from persisted data
                 ok   → approval approved → chain a PR approval
                 fail → apply_failed (+ reason) → run failed
```

Resuming through the approval API rather than a new CLI command is the design choice worth
preserving: one resume mechanism, which [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md)
should reuse rather than duplicate.

---

## Contracts

- **Nothing touches the repository while an approval is pending.** That is the entire point.
- Resume works from persisted data alone — no in-memory state may be required, since the
  approving process is a different process from the generating one.

---

## Risks & Open Questions

- Opt-in: the gate is off unless a flag is passed. The default remains apply-then-approve.
- Approving from the API means whoever can reach localhost can apply a patch to the checkout.
- The gate requires a `--test-command`; without one, the pause doesn't engage.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | The riskiest action in the platform gains a pre-action gate |
| **Anti-bloat** | Reserved column and extracted function — designed for, then filled in |

---

## Success Criteria

- [x] With the gate on, the repo is provably untouched while pending
- [x] Approve applies, tests, pushes, and chains the merge approval
- [x] Apply failure is recorded with detail, not swallowed
- [x] Reject leaves no branch or PR behind

---

## Review Notes

The one thing to verify on any change: the gate returns **before** the first filesystem
write. A patch written to disk "just to compute the diff" before the pause would silently
void this spec's core guarantee.
