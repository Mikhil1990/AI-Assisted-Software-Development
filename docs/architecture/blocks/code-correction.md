# Block: Code Correction Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/code_correction.py`, `agent_core/sandbox.py`.*

## Purpose

When Change Impact Analysis flags a diff against a past incident, propose the **safeguard as a
patch** rather than only warning. Narrow and incident-triggered by design — it is not a general
code writer (that's [feature-build.md](feature-build.md)).

## Trigger

The `code-correction` skill — only when a matched incident exceeds the configured severity. The
subprocess twin `agent-cli correct` and the `CodeCorrectionAgent` class were **retired by
[ADR 0180](../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)**
(spec phase-b/52); the skill is the one entry point.

## Inputs

`ContextBus.git_diff`, `.product_understanding`, `.past_incidents` (with `matched_files`), plus a
caller-supplied `--test-command`, which is **required** for anything past `--dry-run`.

## Output — `ContextBus.code_correction`

`CodeCorrectionResult.status` is the state machine:
`skipped_no_incident | no_patch_proposed | dry_run | pending_patch_approval | apply_failed |
tests_failed | proposed` (historical runs carry these; `CodeCorrectionResult` is what `apply_and_propose_patch` returns), plus `branch`, `patch`, `explanation`, `tests_passed`, `test_output`,
`pr_url`.

## Algorithm

1. The calling session (the skill) reads the pinned context (`agent-cli context`) and writes **a
   minimal safeguard addressing the cited incident's root cause, not a rewrite of the feature**: a
   regression test, guard clause, or validation check, as a single `git apply`-compatible unified
   diff. The rules it follows are `SHARED_RULES` in `agent_core/agents/code_correction.py` — the
   single authored copy (ADR 0106), rendered into the skill by `scripts/render_agent_rules.py`.
   The prompt carries the diff, the impact report, the incident records, the Product Understanding
   context and the repo profile's rules (`.sdlc-agent*/AGENTS.md`), so the patch matches the target
   repo's own test framework and conventions.
2. `agent-cli apply-patch` → `apply_and_propose_patch()` → `_apply_and_propose_patch_locked()`, held
   under `orchestrator.RepoLock`: branch → `git apply` → `sandbox.run_test_command()` → **push and
   `gh pr create` only if the test command exits 0**.
3. The pre-apply approval (`code_correction_patch`) is consumed server-side by
   `_approve_patch_approval`, which only marks `ready_for_developer`; its producer was the retired
   `--require-patch-approval` sink, and no submit step from the skill creates it yet (gap recorded
   in the phase-b/52 implementation log).
4. Never merges. Merging is a human action in GitHub.

## HITL — the reference implementation

This block is where the approval type below lives, and it is the pattern every future gate
should copy:

| Gate | Type | Persona | Effect of approving |
|---|---|---|---|
| Pre-apply | `code_correction_patch` | Tech Lead (ADR 0151 §1) | **No longer resumes execution server-side** (unit R19, ADR 0153 §4) — marks `patch_data.ready_for_developer = true` and resolves; the Tech Lead's own Claude Code applies the patch and runs the test command (ADR 0152 §5) |

`apply_and_propose_patch()` is still the one function Code Correction and Feature Build call, on a
developer's own machine — the approval-resume path into it from the hosted API is gone (R19).

## Known gaps

- The default sandbox backend is a credential-stripped subprocess with **no network isolation**;
  Docker mode is the real boundary and is opt-in.
- PRs carry no link back to a ticket or the incident that motivated them.
- Rejecting a patch records the reason and stops — nothing regenerates a revised patch from the
  reason. See [../../product/approval-model.md](../../product/approval-model.md).
