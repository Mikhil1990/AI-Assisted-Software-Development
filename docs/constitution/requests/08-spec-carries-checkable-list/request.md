# Request 08 — the spec carries a checkable list

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-10-01 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"check b3 @docs/status/product-brain-and-repo-docs-correction.md point 14 and 15 for requests"
(statement #3). It points at B3 in [the correction ledger](../../../status/product-brain-and-repo-docs-correction.md):
"**B3** The spec carries a checkable list — acceptance criteria, risks turned into criteria". The two findings are
#14, "The acceptance-criteria field is empty … the test plan and the PR review have no list to check against",
and #15, "Named risks get no criterion or test."

## Scenario — the done condition

> "I open a request whose spec named risks. The spec card lists its acceptance criteria. Each risk
> on the risks card says which criterion checks it. Once the test plan is drafted, its sign-off card
> shows every criterion with its test cases, and says plainly when a criterion has none." — decider proposed, owner ticked 2026-10-01 (#6)

**Shown on:** app.vyomgrid.com after deploy → a request page → the spec card (§03), the risks card (§11) and the test-coverage sign-off card (decider proposed, owner ticked 2026-10-01, #6)
**Walk:** the six steps in [contract.md § Scenario](contract.md#scenario-decider-proposed--owner-ticked-2026-10-01-6): two risks each "checked by criterion N"; criteria on the spec card; each criterion with its cases; an uncovered criterion labelled and still signable; a request with no risks; a Claude Code submit keeps its list (decider proposed, owner ticked 2026-10-01, #6)

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/89](../../specs/phase-b/89-the-spec-carries-a-checkable-list/spec-plan.md) (unit U46, [ADR 0240](../../../decisions/0240-a-named-risk-is-checked-by-an-acceptance-criterion-written-in-the-same-analysis-reply.md)) | the whole scenario: session A (`tasks/01`) — each risk names its criterion, a Claude Code submit keeps its list (Walk 1, 2, 6); session B (`tasks/02`) — the risks card and the test-coverage card (Walk 1–5); demo A8 | decisions closed 2026-10-01; not built |

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [08-spec-carries-checkable-list](../../../requests/08-spec-carries-checkable-list/request.md)` under its Status line.

**Not yet covered:** nothing — every Walk step is on phase-b/89. The request closes on the owner's demo (A8).

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
