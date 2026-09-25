# Request 03 — A persona signs only what the screen shows them, about this feature, as it stands now

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-09-25 · **Stream:** `frontend-ux` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"Sign-off text must help the persona make the decision on THAT gate. A person must never be asked to
approve something the screen does not show them, in language they understand." (statement #1),
with the dossier about one feature (#2) and what the signer sees current (#3).

## Scenario — the done condition

> I open a feature's request and, at every sign-off, I see what I'm being asked to decide — about
> this feature, in words I understand, as it stands now — and I can't approve anything the screen
> doesn't show me.

**Shown on:** the hosted web app, app.vyomgrid.com — one real feature request in the owner's org, walked from intake to its PR (decider proposed; owner ticked 2026-09-25, statement #12)
**Walk:** every persona sign-off in [ADR 0212](../../../decisions/0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md) §1's table — PM (level 1, spec, profile ratification), Business Stakeholder (scope), Domain Expert (§12), Tech Lead (§11, build spec, build PR, PR review, policy rule), UX (intent, UI review), Security, QA (tests) — each in three cases: (a) the gate goes live before its producer ran, (b) its artifact changes while the gate is pending, (c) a product block shows on the card. Profile ratification, PR review and policy rule are walked where they live (Settings / Inbox), not on the dossier (decider proposed; owner ticked 2026-09-25, statement #12)

Scenario: the owner's words. Shown on / Walk: the decider fills them and the owner ticks them at
read-back. It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner;
tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/73](../../specs/phase-b/73-signers-see-what-they-decide/spec-plan.md) | Every unit (U24–U30) — the whole scenario, one spec grouped into four sessions A→D | `built` 2026-09-25, all four sessions (A→B→C→D), pytest 689/12 skipped throughout, no migration |

Decisions: ADRs [0212](../../../decisions/0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md),
[0213](../../../decisions/0213-a-dossier-is-about-one-feature-product-information-appears-on-it-only-under-its-own-labelled-heading.md),
[0214](../../../decisions/0214-what-a-signer-sees-is-the-artifact-as-it-stands-now-currency-comes-from-re-producing-never-from-summarising-at-render.md).

**Not yet covered:** the close-out demo itself. Every mechanism the Scenario's Walk exercises is
built and verified against real signals (pytest, tsc, scratch `TestClient` scripts reproducing each
of the three named cases — artifact-less at open, artifact changes mid-pending, product block on the
card) — see `docs/status/phase-b-implementation-log.md`'s 2026-09-25 Session A–D entries. **What
remains is the owner's alone**: walking the Scenario for real on app.vyomgrid.com, and ticking
acceptance below once seen (§9) — no session can do either.

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md) (decided 2026-09-25)
