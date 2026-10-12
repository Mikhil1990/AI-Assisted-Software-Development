# Request 12 — Pages learn of changes by push, not pull

**State:** `open`
**Opened:** 2026-10-12 · **Stream:** `frontend-ux` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

The web app learns of changes by push, not pull: a page updates when its data changes, not when a
timer fires. (Owner's framing of the review of 2026-10-12; the exact words are rows #1–#2 of
[statements.md](statements.md).)

## Scenario — the done condition

> "I start a repo connection on the Product page and the checklist updates without me waiting on a
> timer; I open a request and see a teammate's decision appear without refreshing." — offered by
> the Mode A session, owner picked it 2026-10-12 (#3)

**Shown on:** app.vyomgrid.com after the owner's deploy (decider proposes)
**Walk:** (1) one repo connection started on Product, checklist steps appear as the job writes them;
(2) two browsers on one request, a decision in one appears in the other; (3) the stream cut (network
off, then on) — the page says "Reconnecting…", keeps its data, and catches up (decider proposes)

It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) | "the checklist updates without me waiting on a timer"; "see a teammate's decision appear without refreshing" — the org change stream, the change record written by the database, and the three pages switched to it | partial 2026-10-12 — both sessions built, uncommitted, migration `0074`: the stream reads the trigger-written `change_log`; the three pages on it; verified on a local stack (and the triggers on a throwaway Postgres); the owner's Walk on app.vyomgrid.com (A8) waits for a deploy the owner asks for |

**Not yet covered:** nothing. Contract: [contract.md](contract.md).

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
