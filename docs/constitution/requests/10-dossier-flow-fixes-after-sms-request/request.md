# Request 10 — Dossier flow fixes after the SMS request

**State:** `open`
**Opened:** 2026-10-03 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"when i say lets AI decide that means AI looks at the question and feature request and decides what should be the answer" — and "please dont cut it keep it" (statements #1, #7).

*Drafted, not owner's words:* the fixes the owner chose after the review of commit 9ad08cf (ADRs 0245–0247): the signer sees the AI's pick, a typed "AI can decide, but …" reaches the design run, no text past a cap is dropped from what a run reads, and Claude Code planning gets the same inputs as the hosted Design run.

## Scenario — the done condition

> *Drafted, not owner's words:* "I click **AI can decide** on a question, or type 'AI can decide, but keep it on the device'. I open the build gate of the spec and see what the AI chose, and my condition, on that decision's row. The spec obeys my condition."

**Shown on:** decider proposes — app.vyomgrid.com after the owner's deploy
**Walk:** decider proposes — a bare "AI can decide" answer and a typed one; a repo whose profile is longer than its cap

It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| — (plain /tech-change, [ADR 0248](../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md)) | the AI's pick and the typed condition on the build-gate row; nothing cut from what a run reads; plan-context inputs | code built 2026-10-03, not demoed |
| — (plain /tech-change, [ADR 0249](../../../decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md)) | opening a request no longer loses every part to one 90 s timeout: two parallel calls, a read timeout that fits the output | code built 2026-10-03, not demoed |

**Not yet covered:** nothing — waits for the owner's deploy and demo.

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · no evidence.md or contract.md: the work came from a code review of 9ad08cf, and the owner closed each item in the review.
