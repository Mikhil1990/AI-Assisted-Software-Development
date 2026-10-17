# Request 13 — Show the repo docs as a file tree in a Product tab

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-10-17 · **Stream:** `frontend-ux` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"display repo docs first … a tab in product page where we show the repo docs as file structure on left side with a drop down to select the repo … and on the right the file viewer which views the selected file" (statement #1). The tree places pages under the code folders they describe, with each folder page's linked source files as GitHub links (statement #3).

## Scenario — the done condition

> "I open Product, pick a repo, see its repo docs as a file tree on the left, and the file I click shows on the right."

**Shown on:** app.vyomgrid.com after a deploy the owner asks for (decider proposed; owner ticked 2026-10-18, #13)
**Walk:** (decider proposed; owner ticked 2026-10-18, #13) (1) an admin and a member open the tab and see the same tree; (2) a repo that was never read, picked in the dropdown; (3) a repo with an out-of-date page; (4) personalAgent's 4 folder pages with no page above them (`src/main`, `java/com/personalagent`, `res/xml`, `src/test/java/com/personalagent/collect`); (5) a repo not on GitHub, where file rows are plain text — shown on a local stack if no such repo is connected in production

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/100](../../specs/phase-b/100-repo-docs-tab-with-a-file-tree/spec-plan.md) | all of it: the tab, the repo dropdown, the tree on the left, the page on the right | partial 2026-10-18 — built, uncommitted; waits for the owner's deploy and demo |

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [NN-slug](../../../requests/NN-slug/request.md)` under its Status line.

**Not yet covered:** nothing

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|
| 2026-10-18 | demo (local stack, not the owner's watch) | Walk (1)–(5) on a copy of the production snapshot: admin and member see the same 188-row tree; `example/never-read` shows "Repo docs appear after this repository is read"; an out-of-date page and file row; the 4 joined folder rows; non-GitHub file rows as plain text | all five pass (Playwright); screenshots in the session scratchpad | — | [phase-b log 2026-10-18](../../../status/phase-b-implementation-log.md) |

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
