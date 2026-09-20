# Spec Plan: Submitting a work request opens the level-1 gate — at the intake route, not the job; the scope button becomes its re-open

**Status:** `built` · 2026-09-20 · unit G11 · stream `agent-context` · no migration; two grouped tasks in one session · pytest 689 passed (12 skipped; baseline 689, the spec expected 691) · verified: routes + real job on SQLite, live-browser pass on all five task-02 screens · not verified: Postgres run of the refresh helper, hosted app · also fixed the silent persona-suggestion failure since phase-b/49 · governing ADR [0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Depends on:** the product-scoped intake built by phase-b/49 (`POST /api/orgs/{org_id}/dossiers`,
`cmd_open_dossier`'s clone-free default path), the level-1 route and dispatch
(`agent_monitoring/api/_app.py:4521`, `agent_monitoring/level_1.py::compute_level_1_dispatch`), the
superseding-level-1 machinery (`_helpers.py:4066`, ADR 0100 §6) and the resolve-side owner/requester
checks (`_require_level_1_eligible_or_substitute`, `_require_not_requester`) — all built.
**Governing ADR:** [0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md),
[0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
[0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0176](../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md),
[0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md).

## Start here

| Session | Task file | Depends on |
|---|---|---|
| One session, two grouped tasks (§2 of CLAUDE.md: one migration max — none here; 01's Evaluation Criteria verified in full before 02 starts) | [`01`](tasks/01-the-intake-route-opens-the-level-1-gate.md) — backend: the route opens the gate at submission, server-derived description, the pending-approval 409, the job's persona refresh, the run-report/suggestion-error surfacing | none |
| | [`02`](tasks/02-spa-reopen-button-surfacing-and-docs-reconcile.md) — SPA: the re-open button, the deadlock and suggestion-failure messages; the docs reconcile set; closes the spec | `01` |

## Problem

A submitted work request never opens the level-1 sign-off: the only creator of the approval is a
route whose only UI caller demands a hand-retyped description, so the gate exists only when someone
re-types the request they can already see. And the open-dossier run drops the request text — its
report never names the request it is for, and a persona-suggestion failure dies in a log line. Full
evidence, and the decisions that close it: ADR 0182.

## Existing System Fit

Everything reused, nothing new: `compute_level_1_dispatch` + `db.create_level_1_decision_approval`
(the one open path, now shared by two callers), `db.find_level_1_decisions` (the 409 guard's read),
`store_dossier_proposed_personas` + `_compute_and_store_required_personas` (the job's best-effort
pass, gaining a failure note), `finish_run_record`'s report, and the SPA's existing level-1 card,
decision actions and requester-barred handling. One new narrow store helper (refresh a still-pending
approval's `dispatch.required_personas`) through the `db.py` seam, both stores.

## Functional Behavior

Submitting a work request (`POST /api/orgs/{org_id}/dossiers`) creates the dossier, the bound
session, the open-dossier job **and the pending `level_1_decision` approval** in one request; the
response names the approval. The dispatch's `feature_description` is the stored `request_text`,
server-derived. The proposed persona set starts empty and is refreshed onto the still-pending
approval when the job computes it; a suggestion failure lands as a named note on the payload, the
run report and the card. The dossier page's button becomes "Re-open the level-1 decision" — no
textarea, visible when eligible and no gate is pending, covering both never-opened legacy dossiers
and resolved-gate re-cuts. An admin-requester sees the deadlock message naming the release valve:
assign a Product Manager slot.

## Decisions Required

None. All four rows were asked and closed on 2026-09-20, recorded in
[ADR 0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md):

| # | Decision | Status |
|---|---|---|
| D1 | Who opens the sign-off automatically (route vs end of job), and what `feature_description` it uses | ~~**Closed 2026-09-20** — ADR 0182 §1: the intake route, synchronously with dossier creation; `feature_description` is the stored `request_text`, server-derived; the job refreshes the still-pending approval's proposed-persona set. End-of-job rejected — it re-couples the touchpoint to the queue/worker/persona pass. → VD1, VD2~~ |
| D2 | Does the "Work out the scope" button stay | ~~**Closed 2026-09-20** — ADR 0182 §2: repurposed as "Re-open the level-1 decision" — no textarea, visible when eligible and no gate is pending, covering never-opened legacy dossiers and resolved-gate re-cuts; a 409 guards a second pending approval. Both-roles and drop-it rejected on the record. → VD3~~ |
| D3 | Surfacing the request text and a persona-suggestion failure on the run/dossier page | ~~**Closed 2026-09-20** — ADR 0182 §3: the run report opens with the request (text, kind, PR ref); the suggestion failure lands in the stored payload (`suggestion_error`), the run report, and the level-1 card as "suggestion failed: \<reason\> — ratify by hand". Fail-open stands; nothing blocks. → VD4~~ |
| D4 | Sign-offs stuck on requests the admin raised | ~~**Closed 2026-09-20** — ADR 0182 §4: the requester bar stays absolute; the deadlock is surfaced on the level-1 card ("the requester cannot resolve their own request — assign a Product Manager slot"); slot assignment is the release valve. No exception, no auto-kill, no migration. → VD5~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | The intake route `POST /api/orgs/{org_id}/dossiers` opens the `level_1_decision` approval **in the same request** as dossier creation, session and job enqueue, through **one shared server-side helper** that `POST /api/dossiers/{dossier_id}/level-1` also calls. The intake response names the created `level_1_approval_id`. The human gate never depends on a job running. |
| **VD2** | `feature_description` is **server-derived from the dossier's stored `request_text`** on both routes — never a caller field, never a retype. The level-1 route's body no longer requires it (an empty body is legal). At gate-open time `required_personas.proposed` is legitimately **empty**; the `open-dossier` job, after `store_dossier_proposed_personas`, **refreshes the still-pending approval's** `dispatch.required_personas` through a new narrow store helper (SQLite + Postgres, the `db.py` seam). A resolved or superseded approval is never touched. The dispatch join stays LLM-free (ADR 0100 §3); the proposed set stays best-effort fail-open. |
| **VD3** | The "Work out the scope" button and its "Describe the feature" textarea are deleted. In their place: **"Re-open the level-1 decision"**, shown exactly when `canAct` **and** the dossier's latest level-1 gate is not pending — `level_1` is `null` (never-opened legacy dossiers; no migration, no data fix-up) or the gate is resolved (a superseding re-decision, ADR 0100 §6; ADR 0177 §1's re-cut). The SPA's `openLevel1Decision` loses its description argument and posts an empty body. The route answers **409** when a pending `level_1_decision` approval already exists for the dossier. Opening is not resolving — the requester bar (ADR 0151 §2) is untouched by a re-open. |
| **VD4** | The `open-dossier` **run report opens with the request it is for**: the request text, the kind, and the PR reference when one was given — before the section/impact content, on both the no-PR and PR paths. A persona-suggestion failure is recorded in three places: the stored proposed-personas payload (`suggestion_error`), the run report, and the level-1 card, rendered as "suggestion failed: \<reason\> — ratify by hand". Nothing new blocks; ADR 0100 §3's fail-open and ADR 0039's surface-don't-enforce stand. |
| **VD5** | The requester-admin deadlock is **surfaced, never excepted**. When the viewer is the requester, an org admin, and no Product Manager slot is assigned, the level-1 card shows: the requester cannot resolve their own request — assign a Product Manager slot. Any other non-eligible viewer keeps the generic "Waiting on the product manager or an org admin". No exception path, no new state, no migration; the bar is ADR 0151 §2's and stands. |
| **VD6** | **The docs reconcile set moves with the build, in `tasks/02`:** `map/05` §2's intake row (`POST /api/orgs/{org_id}/dossiers`) and level-1 row (`POST /api/dossiers/{dossier_id}/level-1` — the shared open path, the server-derived description, the 409, the refresh), `map/03`'s request→level-1 flow row, `docs/architecture/workflows/02-persona-work-cycle.md` rows 1–3, and `docs/product/approval-model.md`'s level-1 open description. Status ledgers get dated entries, never rewrites. |

## Review Notes

The regressions a naive reading of the success criteria would let through:

1. **Empty-at-open is correct, not a bug.** A check asserting the proposed persona set is populated
   at gate-open will fail — and should. VD2: empty at open, refreshed by the job while pending.
2. **The refresh must not resurrect.** A resolved or superseded approval's payload is never
   rewritten; the refresh filters on `status='pending'` and the dossier's newest gate only.
3. **The 409, not a second gate.** Two clicks of re-open (or the intake route racing a re-open) must
   produce one `409`, never two pending `level_1_decision` approvals on one dossier. Note the
   resolve-side superseding path (ADR 0100 §6) is unaffected — it acts on resolved gates.
4. **The body is optional now.** The re-open call posts no `feature_description`; a route that still
   422s on its absence breaks the button in the same commit that broke the intake.
5. **Re-open is open-only.** The re-open button must not confer resolve rights — an admin-requester
   who re-opens sees the VD5 deadlock message immediately, not an actionable approval.
6. **Legacy dossiers are covered by the button, not a migration.** A pre-fix dossier with `level_1:
   null` must show the re-open control to an eligible actor — a check only exercising the fresh
   intake path misses the backfill case entirely.

## Constitutional Alignment

Simplicity guardrails: one open path, one narrow store helper, no new module, no migration, no new
route. The two-stop cap (ADR 0094 §7) is preserved by construction — this mints the first stop
sooner, never adds a third. Surfacing-only failure handling follows ADR 0039; the fail-open persona
pass follows ADR 0100 §3. No tests are added (K7); verification uses the existing suite plus real
route/job signals per task file.
