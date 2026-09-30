# 0229. A request carries any number of PR links, and QA is always a person

**Status:** Accepted — owner rulings 2026-09-30 (code-lane session, stream `agent-context`).
**Date:** 2026-09-30
**Supersedes in part:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)
(the single `dossiers.pr_url` as "the request's PR", corrections 2026-09-27 / 2026-09-30);
[ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
§3 (`qa_test_owner` among the personas auto coverage may stand in for);
[ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
§3 and [ADR 0201](0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)
§2 (the auto-persona verdict on a `test_coverage` gate — there is no such verdict any more).

## Context

A request's work often lands in more than one pull request — one per repo it touches (a request
with two repo hand-offs is normal), or a second PR after QA sends the first back. The request held
exactly one link (`dossiers.pr_url`, last write wins), so a second build report silently replaced
the first, and every check read that one link.

Separately, an admin could turn the QA / Test Owner to *auto*: a model verdict on the
`test_coverage` gate. The owner: "there is no auto qa can we remove that".

## Decision

1. **A request carries 0..n PR links** ("app should have option to accept multiple pr but dont
   enforce number let either claude code local sends it or manual"). The list lives in the
   request's meta (`claims_json`, key `pr_links`: url, repo, number, source, added_at) — no
   migration. A link arrives from a succeeded Claude Code / hosted build report or by hand
   (`PUT /api/dossiers/{id}/pr-url`, add / change / remove, assigned Tech Lead or org admin).
   An identical link is never added twice. **No count is ever required.**
2. **One reader, one writer.** `_helpers.request_pr_links` is the only reader of "this request's
   PRs"; a pre-0229 row with only `pr_url` reads as a one-link list. `_helpers.set_request_pr_links`
   is the only writer; it keeps `dossiers.pr_url` equal to the newest link solely so single-link
   surfaces (an approval row's `pr_url`, a notification) still have one to show. No flow decision
   reads `pr_url` directly.
3. **Stage checks.** Implementation's must-exist artifact is *at least one* link. Verification's
   is a test plan (or its failure marker, ADR 0201) **and** a succeeded build for at least one of
   the request's links (evidence rules in ADR 0216 correction 2026-09-30 (c)). Every link's build
   is shown on the Verification card.
4. **QA is always a person.** `qa_test_owner` is no longer eligible for auto coverage:
   `POST /api/dossiers/{id}/auto-delegations` refuses it (422, plain words), the SPA does not
   offer it, an existing delegation row for it is ignored (never enqueues, never approves), and
   the `auto-persona-decision` job refuses a `test_coverage` gate. Auto coverage for every other
   covered persona is unchanged.
5. **The test files QA reviews come from the whole PR.** The QE draft finds the PR's changed test
   files deterministically — a path regex over folder or file name, applied to the PR's full diff
   — and hands exactly those files' changes to the QE agent as the tests to review ("look at entire
   pr keep the logic of using regex to look for test in folder name or file name and then review
   those"). Locating is never a model call; drafting the plan stays the QE agent's job (ADR 0200).

## Consequences

- The re-review loop is unchanged: a send-back re-opens Verification; a new or updated PR's
  newest build is read live; the test plan is drafted once and not re-drafted on a rebuild; after
  QA approves, a new link opens nothing.
- Release readiness / the merge-gate ledger does not read the link list; it is unchanged and still
  counts only its own rows (separate, known gap).
