# Block: Feature Build Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/feature_build.py`.*

## Purpose

Implement an approved Task File — code **and tests together** — self-check the result, and open a
**draft** PR. This is what closes the loop on itself instead of ending at "here's a report."

## Trigger

`agent-cli build` (headless/CI) or the `feature-build` skill, which reuses `agent-cli apply-patch`.

## Inputs

`ContextBus.task_file_content` (from Feature Planning), Product Understanding context, and a
`--test-command`.

## Output — `ContextBus.feature_build`

`FeatureBuildResult.status`: `no_patch_proposed | dry_run | apply_failed | tests_failed | proposed`,
plus `branch`, `patch`, `explanation`, **`self_check_report`**, `tests_passed`, `test_output`,
`pr_url`.

## Algorithm

1. `_generate_patch()` — one unified diff implementing the task file. Standing rule: **include
   tests for the new behaviour in the same diff — never ship an implementation without them**, and
   only touch files plausible given the task file and repo context.
2. `_self_check()` — instantiates `ChangeImpactAnalysisAgent` and runs it **against its own diff**.
   The agent that judges other people's changes judges this one too, on the same scale; the result
   is stored as `self_check_report` and is visible to the reviewer.
3. `apply_and_propose_patch(..., draft=True, pr_title=..., commit_message=...)` — the *same*
   apply/test/push/PR path Code Correction uses, generalized with optional params whose defaults
   preserve Code Correction's behaviour. The draft PR is deliberate: it is a proposal awaiting
   human review, and the draft→ready transition is the visible trace of a dashboard approval.

**Nothing here is a fork of Code Correction.** Different trigger, different scope, one shared
apply/test/push implementation — which is why `RepoLock` guards the function rather than a caller.

## HITL

Its draft PR is what rows 5–7 of the
[decision model](../../product/hitl-decision-model.md) act on:

| Gate | Persona | Signal that already exists | Status |
|---|---|---|---|
| Test coverage adequate? | QA / Test Owner | `tests_passed`, `test_output` from the sandbox run | ⬜ no screen |
| UI/UX respected? | UX Designer | none — nothing classifies a diff as UI-touching | ⬜ no mechanism |
| Escalate before merge? | Tech Lead | `self_check_report`'s blast-radius score | ⚠️ routes, not labelled |
| Merge? | Developer | draft PR + `pr_url` | ✅ built |

Two of these need only a screen over data that already exists; the UX one needs a classification
mechanism first. That asymmetry is why the build order in
[hitl-decision-model.md](../../product/hitl-decision-model.md) matters.

## Known gaps

- Scoped narrow on purpose — single repo, draft PR only, human approves — rather than competing with
  general coding agents ([../04-solution-strategy.md](../04-solution-strategy.md)).
- No iteration: a rejected build does not re-plan or retry against the rejection reason.
- Self-check uses the same model that wrote the patch; there is no independent reviewer.
