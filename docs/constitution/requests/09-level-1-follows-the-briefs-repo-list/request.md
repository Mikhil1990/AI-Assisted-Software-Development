# Request 09 — Level 1 follows the brief's repo list

**State:** `accepted` 2026-10-01 — by the owner's instruction (statement #10), before the deployed Walk 1–7 demo, which is still owed
**Opened:** 2026-10-01 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"create request collect evidence for below use point 12 to get request based on objective
B4 Level 1 follows the brief's repo list	#12	—	folded into B1's Mode A	1" (statement #1).
It points at B4 in [the correction ledger](../../../status/product-brain-and-repo-docs-correction.md):
finding #12, "**Level 1 ignores the brief's own repo list.** The brief said only personalAgent is
touched; level 1 matched by keyword and cut a hand-off for both repos."

## Scenario — the done condition

> "I submit a request on a product with two repos, A and B, whose blocks both match the request text, and the brief names only A. I open the level-1 card and see A ticked and B unticked with the reason it was proposed. I approve, and only A gets a hand-off." — decider proposed, awaiting the owner's tick

**Shown on:** app.vyomgrid.com after deploy → the level-1 card on the request page / Approvals (decider proposed, awaiting tick)
**Walk:** the seven steps in [contract.md § Scenario](contract.md#scenario-decider-proposed--awaiting-the-owners-tick): brief names one repo; brief names both; brief fails; brief names a repo no block maps to; no-block-matched fallback; PM re-ticks a dropped repo; approval before the brief lands (decider proposed, awaiting tick)

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/90](../../specs/phase-b/90-level-1-follows-the-briefs-repo-list/spec-plan.md) | the whole scenario — Walk 1–7: session A writes the brief's repos onto the pending gate (Walk 1–4), session B ticks the card from them and runs the owner's demo (Walk 1–7) | not built — written 2026-10-01, waits on the owner's read-back |

**Not yet covered:** nothing in the scenario. The owner confirmed the read-back (statements #1–#9) and the Scenario / Shown on / Walk on 2026-10-01; spec 90 is `decisions-closed`.

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
