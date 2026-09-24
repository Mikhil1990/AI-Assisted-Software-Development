# Request NN — <objective in the owner's words>

**State:** `open` | `accepted <YYYY-MM-DD>` — only the owner flips this to accepted
**Opened:** YYYY-MM-DD · **Stream:** `<stream>` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

<One or two sentences: what the owner wants to be true. Owner's words, not ours.>

## Scenario — the done condition

> "I open <X> and see <Y>."

**Shown on:** <local app | app.vyomgrid.com after deploy | CLI output | a job's result>
**Walk:** <the personas and cases the demo covers, e.g. "admin and member; the no-PR case">

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [NN-slug](../../../requests/NN-slug/request.md)` under its Status line.

**Not yet covered:** <the part of the scenario no linked step moves yet, or "nothing">

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
