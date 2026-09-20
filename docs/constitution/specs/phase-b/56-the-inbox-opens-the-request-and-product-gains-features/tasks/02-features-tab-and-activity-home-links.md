# Task 02 — Product → Features (absorbing BenchmarkPanel, the digest on the entry), Activity and Home request links; docs reconcile

**Spec:** [phase-b/56](../spec-plan.md) · **Session:** one session, two grouped tasks — this is task 02
**Governing ADRs:** [0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2/§4, [0164](../../../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md) (amended), [0163](../../../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)
**Depends on:** task 01's Evaluation Criteria are met and verified **in full** before this file starts.

## ⚠️ Before you start

- Task 01 is done and verified in the browser per persona. If any criterion is unverified, stop and
  finish it first.
- **Every SPA criterion is verified in a real browser against a live dev server, signed in as each
  persona** (plain member, PM slot holder, admin non-requester, admin-requester, requester) — recipe
  in task 01's Before-you-start.
- `BenchmarkPanel` **moves, it is not rewritten**: same read (`fetchProductBenchmark` by product
  profile id), same per-feature figures; only placement (Features, not Connections) and the empty
  state (honest copy, not `null`) change (Review Note 8). The digest shown on the entry comes from
  the read phase-b/55 shipped (`GET /api/sessions`' joined fields) — no second read, no migration.
- No new tests unless asked (K7); no commit/push (K8); land on `main` (N18).

## Steps

1. **Features tab (VD3):** add `features` to Product's `?tab=` set (ADR 0164 §3's view set grows;
   the four steps and their states untouched): one entry per closed request — heading (fallback for
   a null title, Review Note 7), kind label, when closed, and how it fared (`BenchmarkPanel`'s
   came-back figures per feature) — each entry linking to the request page. Honest empty state
   ("No finished features yet…", pointing at nothing fake, ADR 0162).
2. **Move `BenchmarkPanel`** under the Features tab with its new empty state; Connections loses it.
   Its per-feature links already go to `/orgs/:orgId/dossiers/:dossierId` — kept.
3. **Digest on the entry and the request page (VD3):** the Features entry (and the request page's
   Evidence area) show the ADR 0049 digest for a closed request — "what was learned" — read from
   the session's joined fields; "no summary" said plainly when absent.
4. **Activity links (VD6):** `WorkRow`'s row (and the Activity page's waiting rows) gain a link to
   the bound request — the dossier the server already resolves (`_app.py:3484–3489`) — and the
   derived "what this run was for" line built from stored data (agent, action, bound request
   heading). "Waiting on a person"/"Waiting on you" wording unchanged; the waiting rows' "Open the
   decision" now goes to the request page (the gate's section), consistent with task 01.
5. **Home links (VD6):** Home keeps its three ADR 0163 sections; "Needs you" rows and "Working
   now"/finished rows gain the same request links. No new section.
6. **Docs reconcile** (one fact, one place): `map/05` (the Features view row, sessions/approvals
   routes, the moved panel), `map/03` (the request→decision flow row: decisions happen on the
   request page), `map/01` (feature-map rows for Inbox/Sessions/Product), the ADR 0164 amendment is
   already recorded in ADR 0184 — link it, don't restate it;
   `docs/architecture/workflows/02-persona-work-cycle.md` (the decide step),
   `docs/product/approval-model.md` (where decisions are made), `docs/help/*` where menus or tabs
   change. Then flip this spec's `**Status:**` line and run
   `.venv/bin/python scripts/spec_status_rollup.py --write`; confirm `--check` is clean.
7. Append **one** dated diary entry to `docs/status/phase-b-implementation-log.md` (spec lane,
   naming stream `frontend-ux`; it is the session's only diary write) — spec, task files, steps,
   criteria verified with signals, test counts before/after, files touched, decisions made and
   where recorded, where the next session starts.

## Evaluation Criteria

All verified in the live browser, per persona, with the real screens observed:

1. **Close a request in the scratch org** (all gates resolved, the closing go/no-go decided): the
   request leaves Sessions (its row shows the closed state per phase-b/55's stage) and appears in
   Product → **Features** with heading, kind, closed date — exactly once, not duplicated as a still-
   open Sessions row (Review Note 6).
2. **Features entry links to the request page**; the page shows the digest ("what was learned");
   the entry shows it too. A closed request with no digest says so plainly.
3. **BenchmarkPanel moved:** with benchmark data seeded, the Features tab shows "How often finished
   features came back" with the three tiles and per-feature figures; the Connections tab no longer
   renders it. **Empty state:** with no benchmark data, Features still lists closed requests and
   says plainly that outcome figures appear once features come back — the panel never silently
   vanishes (the `null` regression is gone).
4. **Legacy closed request** (pre-`0062`, title null): its Features entry renders the derived
   fallback heading — never blank.
5. **Plain member** opens Activity: a run row that belongs to a request shows a link to that
   request's page and a "what this run was for" line; a `waiting_on_human` row links to the pending
   decision on the request page. Signed in as each persona, the same rows render (data-filtered,
   never role-branched).
6. **Home:** the three sections are unchanged in order and content; "Needs you" rows and
   "Working now"/finished rows link to their requests. No fourth section.
7. `npx tsc --noEmit` clean; `npm run build` clean; the existing suite passes with real counts.
8. Docs: every reconcile row of step 6 is updated; this spec's Status line is flipped; the rollup
   `--check` exits 0; the diary entry exists (one, phase-b log).

## Close the loop

The diary entry of step 7 is the one write (ADR 0066). Anything the `docs_sync` hook names beyond
step 6's list is reconciled too. **Stop when this task closes: the spec is done — do not implement
anything further in this session.**
