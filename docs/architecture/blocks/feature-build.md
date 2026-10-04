# Block: Feature Build Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/feature_build.py`.*

## Purpose

Implement an approved Task File — code **and tests together** — self-check the result, and open a
**draft** PR. This is what closes the loop on itself instead of ending at "here's a report."

## Trigger

`agent-cli build` (headless/CI) or the `feature-build` skill, which reuses `agent-cli apply-patch`.
The skill's Step 0 starts with `agent-cli ready-work` (unit R19, [ADR 0152](../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §5, spec phase-d/30 `tasks/07`) —
`GET /api/runtime/ready-work` scoped to the personas/dossiers the caller holds — rather than the
user naming a packet id by hand: `ready` (a signed plan with no successful build against it yet,
computed from a `runs` row with `action='feature-build' status='succeeded'` carrying the packet id,
never from approval status alone), `sent_back` (rejected, with the Tech Lead's reason — revised in the web app — the skill tells the developer the reason and does not build it), `fix_ready`,
`waiting_on_questions`. The skill reads or branches on none of this to change *what* it builds by
work kind (ADR 0107 §4) — it only picks which admitted packet to build.

## Inputs

`ContextBus.task_file_content` (from Feature Planning), Product Understanding context,
`ContextBus.past_incidents` (Incident Learning now runs on this path too — its self-check *is* a
Change Impact call, and Change Impact is given incidents everywhere else;
[ADR 0122](../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5),
and a `--test-command`.

## Output — `ContextBus.feature_build`

`FeatureBuildResult.status`: `no_patch_proposed | dry_run | apply_failed | tests_failed | proposed`,
plus `branch`, `patch`, `explanation`, **`self_check_report`**, **`self_check_error`**,
`tests_passed`, `test_output`, `pr_url`.

## Algorithm

1. `_generate_patch()` — one unified diff implementing the task file. Standing rule: **include
   tests for the new behaviour in the same diff — never ship an implementation without them**, and
   only touch files plausible given the task file and repo context.
2. `_self_check()` — instantiates `ChangeImpactAnalysisAgent` and runs it **against its own diff**.
   The agent that judges other people's changes judges this one too, on the same scale; the result
   is stored as `self_check_report` and is visible to the reviewer. A self-check that *raises* is
   still non-fatal — a build that produced a patch is not discarded because its commentary pass
   fell over — but it is no longer silent: `self_check_error` carries the exception text and is
   non-empty exactly in that case, so an empty `self_check_report` no longer reads as a clean check
   ([ADR 0122](../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4).
3. `apply_and_propose_patch(..., draft=True, pr_title=..., commit_message=...)` — the *same*
   apply/test/push/PR path Code Correction uses, generalized with optional params whose defaults
   preserve Code Correction's behaviour. The draft PR is deliberate: it is a proposal awaiting
   human review, and the draft→ready transition is the visible trace of a dashboard approval.

**Nothing here is a fork of Code Correction.** Different trigger, different scope, one shared
apply/test/push implementation — which is why `RepoLock` guards the function rather than a caller.

## HITL

Its draft PR is what rows 5–7 of the
[decision model](../../product/hitl-decision-model.md) act on:

| Gate | Persona | Signal | Status |
|---|---|---|---|
| Test coverage adequate? | QA / Test Owner | signed `test_plan` packet admitted before `feature_build_pr` opens | ✅ built (unit D13, [ADR 0103](../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4) |
| UI/UX respected? | UX Designer | `ui_review` gate on the produced diff — opened by `cmd_build` when `ux_designer` is ratified **and** the diff is UI-touching by the frozen `agent_core.ui_touching` rule; approving it creates the merge gate, rejecting leaves the PR draft | ✅ built (unit D17, [ADR 0109](../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4, 2026-09-08) |
| Escalate before merge? | Tech Lead | `self_check_report`'s blast-radius score | ⚠️ routes, not labelled |
| Merge? | Developer | `feature_build_pr` approval + `pr_url` | ✅ built |

The QA and UX gates are **conditional and dossier-scoped** (they fire only when the persona is in
the ratified set, and the UX one additionally only when the diff touches UI paths). A build with no
`--dossier-id` still creates `feature_build_pr` unconditionally.

## Known gaps

- Scoped narrow on purpose — single repo, draft PR only, human approves — rather than competing with
  general coding agents ([../04-solution-strategy.md](../04-solution-strategy.md)).
- No iteration: a rejected build does not re-plan or retry against the rejection reason.
- Self-check uses the same model that wrote the patch; there is no independent reviewer.
