# 0184. A request can be found, followed and decided: Sessions is the live view, the Inbox opens the request page, Product → Features is the archive

**Status:** Accepted
**Date:** 2026-09-21
**Unit:** gap **G13** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `frontend-ux`
**Scopes:** spec [phase-b/56](../constitution/specs/phase-b/56-the-inbox-opens-the-request-and-product-gains-features/spec-plan.md)
**Amends (does not supersede):** [ADR 0164](0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md)
§3 — the Product page's top-level views gain a **Features** tab; the four steps, their states and
ADR 0145's substance are unchanged. [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
as amended is untouched: the shell's location list does not grow — Product, Sessions and Inbox keep
their places and gain jobs inside the same locations.
**Builds on:** [ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
(the short kind-prefixed heading every surface shows), [ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-and-its-digest-is-written-in-two-stages.md)
(the 1:1 session↔dossier binding and the two-stage digest), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (a sign control never renders without the artifact it signs), [ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
(the level-1 gate opens at intake; its card links out), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1/§2 (one owning persona; the requester never resolves their own), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§5 (the admin substitute), [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
/ [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) (one shell, same content
for every member), [ADR 0163](0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)
(Home's three sections), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§5 (the closing go/no-go is the second mandatory stop), [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
/ [ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
(content-first, honest empty states).

## Context

Phase-b/54 ([ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md))
made submitting a request open the level-1 sign-off, and it works. The product owner then used it
end-to-end on the hosted app and found that the *surroundings* defeat it: a person cannot **find**,
**follow** or **decide** a request.

Verified against the code on 2026-09-21 (full evidence in the spec):

- **Find:** the request page (`pages/Dossier.tsx`, route `dossiers/:dossierId`, `App.tsx:275`) is
  reachable only by the redirect right after submission (`RaiseRequestModal.tsx:71`) and
  `pages/product/BenchmarkPanel.tsx:77` — which renders **nothing** unless finished features carry
  benchmark data. No menu entry, no list, no link from Sessions, Activity or Home. The Sessions row
  carries `dossier_id` on the wire (migration 0019) but the SPA's `Session` type drops it.
- **Follow:** Sessions shows `title = pr_url or "Dossier <8 chars>"` (`_app.py:4374`), a
  Closed/Still-open badge and a digest preview. There is no stage, no "waiting on", no link to the
  request. Activity's run rows do say "Waiting on you"/"Waiting on a person" (`WorkRow.tsx:36–61`)
  but link to the run and the approvals list — never to the request the run is for.
- **Decide:** the Inbox audit (2026-09-21) found 11 card branches and 7 types with none;
  `security_review` shows one static sentence, `feature_scope`, `ux_intent`, `test_coverage`,
  `feature_build_pr` and `pr_review` fall to a generic "This needs your decision" with blind
  Approve/Send-back buttons. Only `level_1_decision` (in the kept sketch) and `feature_spec_build`
  show any of the underlying request. Approving level-1 from the Inbox sends no
  `ratified_personas`/`ratified_repos`, so the server fills computed defaults — an approve-blind
  path that skips the persona/repo ratification ADR 0177 built.

The structural miss: phase-b/54's spec exercised only the dossier page's own card. No task looked at
how a person *arrives* at a request or *decides it from the Inbox*. The product owner decided the
purpose of each surface (2026-09-21): **Sessions is what is happening with each request right now;
the Inbox is where you go to decide; Product → Features is where finished work lives; Activity stays
the audit log** (closed, not re-asked).

## Decision

### 1. Sessions is the live view of every request in flight — same record, new face

The hidden `sessions` row stays exactly what ADR 0049 made it: one per request, 1:1, the anchor for
runs and the two-stage digest. What changes is the **list**: each Sessions row is re-faced as the
request's live status — the request's **heading** (ADR 0183), its **kind**, its **stage** (the
request page's stage strip: Request → Scope agreed → Sign-offs → Built → Closed), a **"waiting on
\<who\>"** line computed from the same data `yourTurn()`/`waitingOnSomeoneElse` already use, and its
**age** — newest first, with a **"waiting on me"** filter. Every row links to the request page.
Requests visible in Sessions are visible to every member (ADR 0018/0037).

**A request that is stuck stays visible.** There is no "abandoned" state and nothing auto-archives
(decided 2026-09-21): a request whose gate was sent back or dropped stays in Sessions with its
waiting-on line showing where it is stuck and since when. A stuck request is something the org
should see, not something the system should tidy away.

### 2. Complete means closed: the Features tab is the archive

A request leaves Sessions and appears in **Product → Features** when its dossier is **closed** —
the closing go/no-go decision (ADR 0094 §5) is the single moment a request is complete (decided
2026-09-21). `dossiers.status` is `open`/`closed` today and gains no new state. The Features tab —
a new top-level view on the Product page, amending ADR 0164 §3's view set, *not* under Connections
(decided 2026-09-21) — lists one entry per closed request: **heading, kind, when it was closed**,
and how it fared (the benchmark came-back figures once they exist). It **absorbs
`BenchmarkPanel`**, which moves out of Connections — where it currently renders `null` until data
exists (BenchmarkPanel.tsx:47–50) — into an honest empty state (ADR 0162). The ADR 0049 digest
("what was learned") is shown on the Features entry and on the request page, not on Sessions.

### 3. The Inbox is a summary surface: every request-bound decision happens on the request page

Every Inbox card **names its request** — the heading (ADR 0183) and kind, the requester by name
(ADR 0181), what is being decided, and who is next — drawn from the approval's stored payload
(kept-sketch pattern, generalised). Then, decided by the product owner 2026-09-21: **every
request-bound gate decides on the request page** — the card's action buttons are replaced by
"Open the request to decide" for **all** gate types tied to a dossier, exactly as the level-1 sketch
already does (`Approvals.tsx:984–993`). The request page already renders per-gate controls behind
`canAct`/`canResolve` (ADR 0182 §2's shape) and is where the persona/repo ratification, the artifact
and the requester bar all live — one place that always honours ADR 0151's owner rule, instead of two
places where one of them approves blind.

The rule's boundary: **request-bound** means the approval carries a `dossier_id`. The two
product-level gates with no request page — `profile_ratification`, `policy_guardrail` — are not
requests; they keep their ADR 0113 §1 cards and in-place controls, and their cards say "not tied to
a request" in the request line. ADR 0113's rule still holds everywhere: a card that links out must
still say *what* is being decided on the page it opens.

### 4. Activity and Home: connect what exists, store nothing new

Activity stays the audit log (closed). Run rows gain a link to the request they belong to — the
bound dossier is already resolved server-side (`_app.py:3484–3489`), the SPA just never shows it —
and "waiting on a person" rows link to the pending decision. The **run report text is not
persisted** (decided 2026-09-21): Activity shows a derived "what this run was for" line built from
already-stored data (the run's agent, action and bound request heading). Home keeps ADR 0163's
three sections — "Needs you" already is the "waiting on me" view — and gains the same request links
on its rows. No new section, no new route, no second migration.

## Rejected alternatives

- **Sessions reads dossiers directly; the session record becomes invisible plumbing.** Rejected
  (decided 2026-09-21): it rebuilds what works and risks ADR 0049's digest losing its anchor. One
  record, re-faced.
- **A request is complete when its PR merges.** Rejected: Features would hold things the closing
  go/no-go has not finished, and "complete" would mean two things.
- **A "closed without shipping" ending for dropped requests, or auto-archiving stale ones.**
  Rejected: it invents a state to hide what Sessions exists to surface, and punishes the org for
  its own stalled work.
- **In-place decisions everywhere the card can technically render controls; only level-1 links
  out.** Rejected by the product owner — the uniform rule is "everything on the page": one deciding
  place per request, where the artifact, the persona set and the requester bar are all in view.
  (The sketch's inline fallback for an unparseable level-1 payload — `Approvals.tsx:995` — is
  replaced by this rule: the link renders with a "summary unavailable" note instead of buttons.)
- **A "Dossiers" menu entry or a `/dossiers` list route.** Rejected for now: Sessions *is* the list
  of in-flight requests; a second list would drift from it. Revisit by ADR if closed-request
  discovery outside Product → Features becomes a need.
- **Persisting run report text** (a second migration). Rejected — see ADR 0183 § Rejected.

## Consequences

- **The Inbox stops being a deciding surface for requests and becomes a routing surface** — the
  decision verbs (`POST /api/approvals/{id}/decision`) remain server-side for the product-level
  gates and every gate's page-side callers; no route changes shape.
- **The request page becomes the one place every request-bound gate is resolved.** Each request-bound
  gate type must be resolvable there with its artifact shown (ADR 0113 §1); `planning_question`'s
  answer threads and `ui_review`'s approve-opens-next-gate chain move their entry points to the
  page. The Inbox card for each type is a summary + link, in the kept sketch's shape.
- **Sessions' old filters (repo, actor) and the digest-preview list view are replaced** by the live
  view; the digest moves to the Features entry and the request page. `GET /api/sessions` gains the
  joined request fields (or the SPA reads the dossier through `dossier_id`) — a read-shape change,
  not a schema change.
- **Product's tab set grows to six** (overview, setup, repos, writeup, connections, features) —
  the ADR 0164 amendment; `BenchmarkPanel` renders under Features with an empty state instead of
  `null` under Connections.
- **The personas-relevant regressions the specs must cover are named in phase-b/56's Review Notes**
  — a request reachable only by URL, approve-blind from the Inbox, a member seeing a blank page
  instead of a read-only one, the requester-admin deadlock still visible, Features duplicating
  rather than moving closed requests, legacy requests rendering blank without a stored title.
- **Docs reconcile set moves with the build** (spec phase-b/56's task files): `map/05` (sessions,
  approvals, Product routes), `map/03` (the request→decision flow), `map/01` (feature map),
  `docs/architecture/workflows/02-persona-work-cycle.md`, `docs/product/approval-model.md`,
  `docs/help/*` where menus or tabs change, and the ADR 0164 amendment recorded here.
