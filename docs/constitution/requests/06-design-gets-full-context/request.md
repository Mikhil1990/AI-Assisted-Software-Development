# Request 06 — Design gets full context

**State:** `accepted` 2026-10-01 by the owner (statement #19) — the live demo and the full pytest were not run first; spec phase-b/87 stays `partial`
**Opened:** 2026-10-01 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"B1 Design gets full context — brief, intake answers, learnings, session digests, repo docs, repo profile"
(statement #1); "use ledger line and also use items 9 10 16 plus how claude code recieves repo docs"
(statement #3).

## Scenario — the done condition

> "I sign the Analysis on a request, open the request, and on its Design step I see what the Design
> run read — brief, intake answers, learnings, session digests, repo docs, repo profile, code facts —
> each with its version and size, or why it was left out; and in Claude Code, `agent-cli plan-context`
> for the same request prints the same repo docs." (decider proposed; owner ticked 2026-10-01, #7)

**Shown on:** app.vyomgrid.com → the request page → Design step, "What this run read" panel; plus
`agent-cli plan-context` output in a developer's Claude Code. (ticked 2026-10-01)
**Walk:** (1) open a request with a brief, an answered intake question and one learning; (2) sign
section 12; (3) the Design run finishes; (4) the Design step shows all seven inputs with source and
size, none blank; (5) the spec cites at least one repo-docs page and one learning; (6) on a repo with
no repo-docs set the panel shows "repo docs — none: not generated yet" and the run still finishes;
(7) `plan-context` with the request's ids shows `repo_docs`. (ticked 2026-10-01)

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/87](../../specs/phase-b/87-design-gets-full-context/spec-plan.md) (unit U44) | the whole scenario: the Design run reads all seven inputs and records them (session A); the Design step shows "What this run read", and `plan-context` prints the same repo docs (session B); demo covers Walk 1–7 | decisions-closed 2026-10-01 |

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [06-design-gets-full-context](../../../requests/06-design-gets-full-context/request.md)` under its Status line.

**Not yet covered:** nothing — phase-b/87 covers the whole scenario

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
