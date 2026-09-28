# 0225. A ratified persona owes only the documents the flow actually produces — a persona whose contribution is a sign-off step owes no packet

**Status:** Accepted — owner ruling 2026-09-28 (code-lane session, decision-first). Its "ticket door unaffected" consequence is overtaken by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) (the ticket chain is retired).
**Date:** 2026-09-28
**Amends:** [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§1 (the whole-set admission derives what is owed from *every* persona→packet row) and the
persona→packet mapping of [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 as the ratified set reads it. **Leaves unchanged:** ADR 0101 §2 (fail-closed, no override),
ADR 0100 §3 (the empty-set path), ADR 0103 §3 (the ticket ingress produces a `feature_intent` and its
own door still admits it), and the `feature_intent` / `ux_intent` type definitions themselves.

## Context

On 2026-09-28 a Design run (`plan --phase design`) on dossier `dc1f4298-…` refused: *"this agent needs
a signed 'feature_intent' packet … missing"*. The hosted request flow runs staged (ADR 0221 §2,
Analysis first): brief at intake → repo hand-offs at level 1 → signed `feature_spec` at Analysis →
spec + task file at Design → PR → test plan. Nothing on it mints a `feature_intent`, yet the
Business Stakeholder was ratified, and `persona_packet_type_map` makes every ratified persona owe the
packet type it is listed as producing. The same holds for `ux_intent`: no code creates one anywhere,
so ratifying the UX Designer would block Design and Build forever.

On the hosted flow, both personas already contribute through a **sign-off step**: the Business
Stakeholder signs the brief's scope (`feature_scope`, §01); the UX Designer signs the intended look
and behaviour carried in the brief (`ux_intent` gate, Design stage — ADR 0212 §4). The separate
per-persona packet is a remnant of the one-document-per-persona design and duplicates what those
steps already sign. (`deployment_view` is not reachable here: `sre_ops` is outside
`ratifiable_personas()` by the owner's 2026-09-18 call, so the ratified set can never owe it.)

## Decision

1. **A gate does not get a standard document of its own.** A stage's gate checks that its real
   artifact exists (spec, task file, PR, test plan — `REQUEST_STAGES.must_exist`) and that the right
   person signed. The hand-over documents are only the ones the flow produces: the brief, the repo
   hand-offs, the spec (growing into the task file), and the test plan.
2. **A persona whose contribution is a sign-off step owes no packet.** `feature_intent`
   (Business Stakeholder) and `ux_intent` (UX Designer) are removed from what a ratified set owes —
   in the one derivation, `required_packet_types_for_personas`, so the required-packets route, the
   runtime context, Design/Build Step 0 admission and the Required Inputs panel all agree.
3. **Each remaining owed document is checked at the stage that produces it.** `test_plan` stays
   the QA merge gate's input, admitted before `feature_build_pr` opens (VD8, unchanged);
   `feature_spec` stays unconditional on Build. A genuinely owed, stage-current document that is
   missing still refuses fail-closed (ADR 0101 §2).
4. The required-packets read gains one additive field, `persona_assignees` (`{persona: user_id}` for
   the ratified set), so Build still finds the UX Designer to assign the `ui_review` gate to now that
   no `ux_intent` entry carries that assignee. No existing field changes shape.

## Rejected

- **The signed `feature_spec` stands in for `feature_intent`.** Fixes the Business Stakeholder case
  only; a UX-ratified request stays blocked on a packet nobody can make.
- **Intake mints a `feature_intent` for signature.** Adds a signature step that re-signs the brief,
  against ADR 0221 §2's Analysis-first flow.

## Consequences

- Design and Build on the hosted flow no longer wait on documents the flow never makes; the panel
  and the close dialog stop listing them as owed.
- The ticket/ADO door (ADR 0103 §3) is unaffected: it still mints its own `feature_intent` and
  `cmd_plan` still admits it by `--packet-id`. The ticket and developer doors are out of scope for
  this ruling; a separate cleanup session covers them.
- `feature_intent` / `ux_intent` remain registered types — a packet of either kind already stored,
  uploaded, or declared absent still shows and still feeds yellow (ADR 0099 §4).

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.
