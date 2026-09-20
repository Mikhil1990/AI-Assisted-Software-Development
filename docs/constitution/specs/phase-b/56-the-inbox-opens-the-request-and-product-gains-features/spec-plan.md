# Spec Plan: The Inbox opens the request — every request-bound gate decides on the request page; Product gains Features

**Status:** `built` · 2026-09-21 · unit G13 · tests 689 · stream `frontend-ux` · no migration; Inbox cards name the request and link to where it is decided, the request page decides every request-bound gate, Product → Features (`BenchmarkPanel` moved, digest on the entry and page), Activity/Home request links; verified in a real browser as member/PM/admin/admin-requester; **not verified:** Postgres mirror (no live Postgres; additive reads only), a click-through approve of each non-scope gate type on the page (the resolve routes are unchanged), Home's "Needs you" link for an assigned gate, the PM approve from the page after this change
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Depends on:** spec [phase-b/55](../55-a-request-carries-a-short-heading-and-sessions-becomes-the-live-view/spec-plan.md)
(the heading every card shows), the kept-sketch level-1 card ([ADR 0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md),
uncommitted diff at session open), the ADR 0113 card rule, the per-gate resolve machinery on the
dossier page (`canAct`/`canResolve`), and `BenchmarkPanel`'s existing read
(`fetchProductBenchmark`) — all built except phase-b/55.
**Governing ADR:** [0184](../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
[0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-and-its-digest-is-written-in-two-stages.md),
[0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md),
[0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
[0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md),
[0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0162](../../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md),
[0163](../../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md),
[0164](../../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md),
[0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md),
[0181](../../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md),
[0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md),
[0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md).

## Start here

| Session | Task file | Depends on |
|---|---|---|
| One session, two grouped tasks (CLAUDE.md §2: **no migration**; `tasks/01`'s Evaluation Criteria verified in full before `tasks/02` starts; phase-b/55 must be built first — the heading is on every card) | [`01`](tasks/01-inbox-names-the-request-and-links-to-decide.md) — the Inbox card for every gate: names its request, links out for request-bound gates, decision controls move to the request page | phase-b/55 |
| | [`02`](tasks/02-features-tab-and-activity-home-links.md) — Product → Features (absorbing BenchmarkPanel, digest on the entry), Activity/Home request links; docs reconcile; closes the spec | `01` |

## Problem

The request page works; the way to it does not. The request page is reachable only by the
post-submission redirect and a hidden benchmark panel; Sessions' rows link nowhere; Activity links
to runs, never to the request a run is for; and the Inbox renders seven of eighteen gate types as a
generic card with blind Approve/Send-back buttons — including a level-1 approve that skips the
persona/repo ratification. A person cannot find, follow, or honestly decide a request. Full evidence
and the decisions: [ADR 0184](../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md).

## Existing System Fit

Everything reused, nothing new: the kept-sketch level-1 card (parse `patch_data`'s dispatch, render
request text + kind + raiser + suggested sign-offs, swap buttons for "Open the request to decide" —
generalised to every request-bound type), the per-gate resolve machinery already on the dossier page
(`canAct`/`canResolve`, the level-1 ratify controls, ADR 0177's repo set), `BenchmarkPanel`'s read
and per-feature dossier links (moved, not rewritten), `WorkRow`'s waiting-on vocabulary, and
`GET /api/sessions`' digest on the read already shipped by phase-b/55. One route gains a query
field; no route changes shape; no migration.

## Functional Behavior

Every Inbox card names its request — heading (ADR 0183), kind, requester by name (ADR 0181), what is
being decided, who is next — and **every request-bound gate (an approval carrying a `dossier_id`)
decides on the request page**: the card's buttons are replaced by "Open the request to decide"; the
request page renders each gate's artifact and decision controls for the persona whose turn it is.
The two product-level gates (`profile_ratification`, `policy_guardrail`) keep their in-place ADR
0113 cards and say "not tied to a request". Product gains a **Features** tab: one entry per closed
request (heading, kind, closed date, how it fared), absorbing `BenchmarkPanel` — with an honest
empty state — and showing the ADR 0049 digest on the entry and the request page. Activity's run rows
link to their bound request; "waiting on a person" rows link to the pending decision; Home's rows
gain the same links, its three sections unchanged. Run report text is not persisted — a derived
"what this run was for" line is built from already-stored data.

## Decisions Required

None. All rows were asked and closed on 2026-09-21, recorded in
[ADR 0184](../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md):

| # | Decision | Status |
|---|---|---|
| D1 | When a request is complete, and what happens to stuck ones | ~~**Closed 2026-09-21** — ADR 0184 §2/§1: complete = the closing go/no-go closes the dossier (no new state); stuck requests stay visible in Sessions with their waiting-on line. → VD1~~ |
| D2 | What the Sessions list shows, and keep-or-drop the session record | ~~**Closed 2026-09-21** — ADR 0184 §1: same record, new face — heading, kind, stage, waiting-on, age; newest first; "waiting on me" filter; rows open the request page. Built in spec **phase-b/55** (VD6 there), not here; restated for the record. → VD2~~ |
| D3 | What the Features tab holds; BenchmarkPanel; the digest | ~~**Closed 2026-09-21** — ADR 0184 §2: Features absorbs everything — heading, kind, closed date, outcome; BenchmarkPanel moves out of Connections; honest empty state; digest on the entry and the request page. → VD3~~ |
| D4 | Where decisions are made from the Inbox | ~~**Closed 2026-09-21** — ADR 0184 §3: **everything on the page** — every request-bound gate decides on the request page; the Inbox card is a summary + "Open the request to decide"; product-level gates keep their ADR 0113 cards and say "not tied to a request". → VD4, VD5~~ |
| D5 | Activity and Home: the "waiting on" line, report-text storage, a Home requests section | ~~**Closed 2026-09-21** — ADR 0184 §4: links, no storage — run rows link to the request, waiting rows link to the decision, no new Home section, no report-text migration. → VD6~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | A request is complete when its closing go/no-go decision closes the dossier (`dossiers.status = 'closed'` — the only close path today, no new state). Closed requests leave Sessions and appear in Product → Features. Requests that never get there stay visible in Sessions with their waiting-on line. |
| **VD2** | Sessions: same `sessions` record (ADR 0049), list re-faced — heading, kind label, stage, "waiting on \<who\>", age; newest first; "waiting on me" filter; every row links to the request page. (Built by phase-b/55; this spec consumes it — the Features entry and the digest placement are what is new here.) |
| **VD3** | **Product → Features** is a new top-level view on the Product page (the ADR 0164 amendment): one entry per closed request — heading, kind label, when closed, and how it fared (the benchmark came-back figures) — each linking to the request page. `BenchmarkPanel` **moves here** from Connections and renders an honest empty state instead of `null`. The ADR 0049 digest is shown on the Features entry and on the request page. |
| **VD4** | Every Inbox card for **any** gate type renders the request line: the request's heading and kind, the requester by name, what is being decided, who is next — from the approval's stored payload (the kept-sketch parse, generalised). A card whose payload cannot be parsed still renders the link with a "summary unavailable" note — never silent buttons (the sketch's `Approvals.tsx:995` fallback is replaced). |
| **VD5** | **Every request-bound gate (approval carrying `dossier_id`) decides on the request page**: the Inbox card's decision buttons are replaced by "Open the request to decide" → `/orgs/:orgId/dossiers/:dossierId#scope` (level-1) or the gate's own section; the request page renders each gate's artifact (ADR 0113 §1) and its controls behind `canAct`/`canResolve` (ADR 0151). `planning_question`'s answer threads and `ui_review`'s approve-opens-next-gate chain work from the page. `profile_ratification` and `policy_guardrail` are not request-bound: their cards keep in-place controls and show "Not tied to a request". |
| **VD6** | Activity's run rows link to the bound request (the server already resolves it, `_app.py:3484–3489`); `waiting_on_human` rows link to the pending decision; a derived "what this run was for" line comes from stored data (agent, action, bound request heading). Home keeps its three ADR 0163 sections and gains the same request links. The run report is **not** stored — no migration in this spec. |

## Review Notes

The regressions a naive reading of the success criteria would let through:

1. **A request reachable only by URL.** A pass that checks the Inbox link but not Sessions', the
   Features entries', Activity's and Home's will re-create the phase-b/54 miss one surface at a
   time. Each door is a criterion, per persona.
2. **A finished run implying a finished request.** The Features entry appears at **close**
   (`dossiers.status = 'closed'`), not at merge-gate approval, not at a successful run. A check on
   any earlier moment fails.
3. **Approve-blind from the Inbox, surviving through the back door.** Removing buttons for
   request-bound gates but leaving them on the unparseable-payload fallback (or on one forgotten
   type) keeps the skip-the-ratification path alive. The audit's handled/unhandled list — all 18
   types — is the checklist; `feature_spec` (legacy) and `test_coverage` included.
4. **A member seeing a blank page instead of a read-only one.** The request page renders for every
   member (`canAct` false → read-only); a card link that 403s or blanks for a plain member breaks
   ADR 0018/0037. Same for a request in another org — the route must 404, not render an empty shell.
5. **The requester-admin deadlock still visible.** Moving decisions to the page must not hide the
   ADR 0182 §4 deadlock message — the admin-requester sees it on the page, and the Inbox card still
   routes them there.
6. **Features duplicating rather than moving closed requests.** After close, the request appears in
   Features **and still in Sessions as "Still open"** — a state bug. The Sessions row's stage
   follows `dossiers.status`; the two surfaces are two views of one row, never two rows.
7. **Legacy requests rendering blank.** A closed pre-phase-b/55 dossier (title null) renders its
   derived fallback heading on the Features entry — never blank (ADR 0183 §4).
8. **The benchmark panel losing its data in the move.** `BenchmarkPanel` reads by product profile
   id (`fetchProductBenchmark(ensureOrgProductProfile(orgId).id)`) — a move that changes the read's
   timing or parent tab must keep the same data source; only placement and empty state change.
9. **The heading on an unresolved gate's card lying after a level-1 kind correction.** Cards render
   the request's current heading (server-read, phase-b/55's read shape) — never a stale copy cached
   in `patch_data`.

## Constitutional Alignment

No code in this session (N17 — Mode A). The spec keeps the seams: no route changes shape, no
migration, decisions move UI-side onto a page whose server checks already enforce who may act
(ADR 0151 §1 — moving the buttons does not move the authority); one shell for every member
(ADR 0018/0037); content-first, one primary action, honest empty states (ADR 0162); the Product
amendment recorded, not silently taken (ADR 0164).
