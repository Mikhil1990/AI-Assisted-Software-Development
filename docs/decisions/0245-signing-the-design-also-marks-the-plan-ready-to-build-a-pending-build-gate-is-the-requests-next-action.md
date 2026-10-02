# 0245. Signing the design also marks the plan ready to build; a pending build gate is the request's next action

**Status:** Accepted — code built 2026-10-02, owner demo pending
**Date:** 2026-10-02
**Stream:** `agent-context`
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) (§11/§12 as real signatures), [ADR 0222](0222-the-server-computes-the-requests-one-clickable-item-and-refuses-anything-else.md) (one clickable item), [ADR 0243](0243-a-specs-own-open-decisions-are-asked-through-the-one-question-channel-and-hold-its-sign.md) (open spec decisions hold the sign), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4–§5.

## Problem
After the Tech Lead signed section 11 the request reached `implementation` with no live signer; the
`feature_spec_build` gate was pending but never the `next_action`, so the page greyed it, Home said nothing
waited, and Claude Code listed no plan to build (requests 6467c069 and e9d3ed35).

## Decision
1. **D1.** Signing §11 is also "mark ready to build": the same act signs the Design `feature_spec` packet and
   resolves the pending `feature_spec_build` gate, through `_approve_feature_spec_build_approval` (so ADR 0243's
   hold still refuses while spec decisions are open; then the §11 sign stands and the gate stays pending).
2. **A pending build gate is the next action** when the request has reached `implementation` (or has no live
   stage) and nothing earlier is open — `compute_request_action_state` offers it (`kind: "build"`) and
   `feature_spec_build` joins `_TURN_CHECKED_GATE_TYPES`, so the page, Home/Inbox "waiting on you" and the
   server's approve refusal all use the one rule. This repairs requests that signed §11 before D1.
3. **D6.** `ready-work` gains `waiting_on_tech_lead` (drafted plan, gate pending) and lists no plan of a closed
   request in any bucket.
4. Design and level-2 jobs record `initiated_by`; a brief part that is a folder yields the files git tracks under it.

## Consequences
No migration. No new item for the Tech Lead: one click, one act. Plugin 0.6.18.
