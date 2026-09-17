# Block: Code Correction Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/code_correction.py`, `agent_core/sandbox.py`.*

## Purpose

When Change Impact Analysis flags a diff against a past incident, propose the **safeguard as a
patch** rather than only warning. Narrow and incident-triggered by design — it is not a general
code writer (that's [feature-build.md](feature-build.md)).

## Trigger

`agent-cli correct`, the `code-correction` skill, or the webhook path — only when a matched incident
exceeds the configured severity.

## Inputs

`ContextBus.git_diff`, `.product_understanding`, `.past_incidents` (with `matched_files`), plus a
caller-supplied `--test-command`, which is **required** for anything past `--dry-run`.

## Output — `ContextBus.code_correction`

`CodeCorrectionResult.status` is the state machine:
`skipped_no_incident | no_patch_proposed | dry_run | pending_patch_approval | apply_failed |
tests_failed | proposed`, plus `branch`, `patch`, `explanation`, `tests_passed`, `test_output`,
`pr_url`.

## Algorithm

1. `_generate_patch()` — the LLM is told to produce **a minimal safeguard addressing the cited
   incident's root cause, not to rewrite the feature**: a regression test, guard clause, or
   validation check, as a single `git apply`-compatible unified diff in a fenced block. The
   prompt carries the diff, the impact report, the incident records, and — since 2026-09-07 —
   the Product Understanding context (`{{PU_CONTEXT}}`) and the repo profile's rules
   (`{{PRODUCT_RULES}}`, `.sdlc-agent*/AGENTS.md`) so the patch matches the target repo's own
   test framework and conventions instead of guessing from the diff; both degrade to `(none)`
   when `execute()` was reached without Product Understanding.
2. `extract_patch()` (shared from `agent_core/agents/base.py` with Feature Build, whose
   output contract is identical) pulls the diff and the explanation apart.
3. If a pre-apply gate is active (`--require-patch-approval`, or the blast-radius-triggered
   variant), stop at `pending_patch_approval`, persist the patch into a
   `code_correction_patch` approval, and **return without touching the repo**.
4. Otherwise `apply_and_propose_patch()` → `_apply_and_propose_patch_locked()`, held under
   `orchestrator.RepoLock`:
   branch → `git apply` → `sandbox.run_test_command()` → **push and `gh pr create` only if the test
   command exits 0** → chain a `code_correction_pr` approval.
5. Never merges. Merging is a dashboard action by a human.

## HITL — the reference implementation

This block is where the two built approval types live, and it is the pattern every future gate
should copy:

| Gate | Type | Persona | Effect of approving |
|---|---|---|---|
| Pre-apply | `code_correction_patch` | Tech Lead (ADR 0151 §1) | **No longer resumes execution server-side** (unit R19, ADR 0153 §4) — marks `patch_data.ready_for_developer = true` and resolves; the Tech Lead's own Claude Code applies the patch and runs the test command (ADR 0152 §5) |
| Pre-merge | `code_correction_pr` | Tech Lead | Records the decision only — **no merge call** (ADR 0153 §4); the merge happens in GitHub under the customer's own branch rules |

`apply_and_propose_patch()` is still the one function Code Correction and Feature Build call, on a
developer's own machine — the approval-resume path into it from the hosted API is gone (R19).

## Known gaps

- The default sandbox backend is a credential-stripped subprocess with **no network isolation**;
  Docker mode is the real boundary and is opt-in.
- PRs carry no link back to a ticket or the incident that motivated them.
- Rejecting a patch records the reason and stops — nothing regenerates a revised patch from the
  reason. See [../../product/approval-model.md](../../product/approval-model.md).
