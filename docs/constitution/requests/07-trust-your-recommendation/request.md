# Request 07 — a real "trust your recommendation" for questions

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-10-01 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"a real "trust your recommendation" for questions" (statement #1), for item #13 of
[the correction ledger](../../../status/product-brain-and-repo-docs-correction.md): ""Trust your recommendation"
means nothing. Questions carry no options, so there is no recommendation to pick. The answer is
stored as free text and not recorded as a delegation." (statement #2)

## Scenario — the done condition

> "I open a request with a waiting question and see the agent's recommended answer on it. I click it,
> approve, and the answered question then says I accepted the recommendation. The brief carries the
> recommended answer's words, not 'I trust your recommendation'." — decider proposed, owner ticked 2026-10-01 (#7)

**Shown on:** app.vyomgrid.com after deploy → a request page → its question cards, and the brief log on the same page (decider proposed, owner ticked 2026-10-01, #7)
**Walk:** (1) open-ended intake question shows one proposed answer marked recommended; (2) multiple-choice Analysis question, one marked; (3) accept the recommendation on one, own words on another; (4) both resolved cards and the brief show which was which; (5) admin substitute shown as substitute; (6) a sign-off card has no recommendation to accept (decider proposed, owner ticked 2026-10-01, #7)

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/88](../../specs/phase-b/88-trust-your-recommendation/spec-plan.md) (unit U45, [ADR 0239](../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md)) | all of it: every question shows a recommendation (`tasks/01`); accepting it is recorded and shown on the card and in the brief (`tasks/02`) | decisions-closed 2026-10-01 |

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [NN-slug](../../../requests/NN-slug/request.md)` under its Status line.

**Not yet covered:** nothing — phase-b/88 moves the whole scenario (not built).

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
