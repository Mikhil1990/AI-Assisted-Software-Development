# Spec Plan: The dossier page shows the work object — the artifact on every section card, honest empty states, reachable provenance

**Status:** `built` · 2026-09-21 · unit U10 · tasks 01–02 done in one session; `tsc -b` + `npm run build` exit 0, round-trip script and browser walkthrough verified; **pytest/vitest NOT run (owner's instruction) — the suite run is owed by the user** · stream `frontend-ux` · no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U10 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux` (→ `agent-context` read-side)
**Depends on:** nothing — independently startable. Built on top of spec
[phase-b/57](../57-gates-open-in-sequence-one-live-step-per-request/spec-plan.md) (the sequence
payload this page reads) — built 2026-09-21.
**Governing ADR:** [0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
(read in full before any task). Also binding:
[0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1/§2/§5 ·
[0110](../../../../../decisions/0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md) §3 ·
[0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §8 ·
[0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) ·
[0168](../../../../../decisions/0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md) ·
[0145](../../../../../decisions/0145-product-is-one-five-step-guided-flow-and-a-derived-section-is-changed-by-a-note-the-model-reads.md) ·
[0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md) ·
[0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) ·
[0136](../../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1/§2 ·
[0162](../../../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md) ·
[0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2

## Problem

The request page renders the *governance* of a dossier correctly but not the *work object*
(2026-09-20 review, read against all 1773 lines of `Dossier.tsx`). Four of the five section cards
show no document at all; §12/§11 signers sign a title. Empty states are dead ends; run, session
and baseline provenance is unreachable; the collapsed Evidence card hides what is owed; one
tautological line and two stacked strips. ADR 0187 §1–§4 decide the fix.

## Existing System Fit

Everything this spec renders **already exists and is already stored** — this is a read-shape +
render spec, per ADR 0176 (the page reads, never drafts):

- §12/§11 text: `db.get_baseline_section(conn, org_id, dossier["product_id"], "12"|"11")`
  (`db_sqlite.py:2823`) — product-scoped rows, drafted by the phase-d/28 machinery.
- §10 evidence: the `test_coverage` gate's `patch_data.build_evidence`
  (`_helpers.py:4099::_test_coverage_build_evidence` — run_id, status, pr_number, report), riding
  the dossier payload's `approvals` today, unrendered.
- §11/§12 delta source: the section's latest resolved `section_ratification` snapshot
  (`db.list_resolved_section_ratifications`, `db_sqlite.py:769`) — the delta route's own
  pending-gate fallback (`_app.py:4099–4106`), and the same 5-line `difflib.unified_diff` call
  (`_app.py:4111–4118`) to lift, not copy.
- Bound session: `db.get_session_by_dossier_id` (`db_sqlite.py:4646`) — already resolved on every
  dossier read for `digest_markdown`; its id is the only missing bit.
- Provenance routes: `/orgs/:orgId/runs/:runId` (RunDetail) and
  `/orgs/:orgId/sessions/:sessionId` (SessionDetail) both exist in `App.tsx`.
- SPA renderers: `PacketContents` (S7), `Markdown`, `SectionDelta`'s pattern (load-on-open, 404
  means "nothing to compare", failures said inline, verbs unaffected).

## Functional Behavior

Per ADR 0187 §1–§4. Each of the five section cards renders its artifact before any control:
§01 request text + RICE (exists); §03 the spec packet (exists); §12/§11 the product baseline
section text, led by a delta when the section moved since its last product-level signature; §10
the `test_coverage` gate's build evidence. Every empty state names its actor and links the
producer (or says honestly why there is no affordance). The page links the primary run, the bound
session, and each baseline section's Product-page anchor. The collapsed Evidence header leads with
the owed documents (`EVIDENCE_GAP` wording). §03's ratified line states the consequence, not the
state. A sequenced open request renders one strip — the sequence's.

## API Contract

Read-only, additive on `GET /api/dossiers/{dossier_id}` (Verified Decisions VD1–VD2):

```
section_artifacts: {                       // absent on older API responses
  "01" | "03" | "12" | "11" | "10": {
    source: "request" | "packet" | "baseline_section" | "build_evidence",
    // baseline-backed sections only:
    text?: string, version?: number,
    last_signed?: { version: number, at: string, by: string } | null,
    prose_diff?: string | null,            // only when a last-signed snapshot exists
  },
}
session_id: string | null                  // the bound session, for the transcript link
```

No new route family, no store change, no migration. The §10 artifact needs no new field — it
renders from the `test_coverage` gate's `patch_data` already in `approvals`.

## Data Changes

**None.** Verified: `baseline_sections`, resolved `section_ratification` snapshots, the
`test_coverage` gate's `patch_data`, the dossier↔session join and both provenance routes all
exist. A task that finds it needs a write has found a gap in ADR 0187's premise and stops.

## Decisions Required

All closed 2026-09-21 with the product owner (one batch; recorded in
[ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)).
Struck through — **never re-opened, never taken as a fork**:

- ~~**Q1 — The artifact per card.**~~ **Closed:** §01 request text + value estimate (exists);
  §03 the spec packet (exists); §12/§11 the product-scoped baseline section text; §10 the
  `test_coverage` gate's attached build evidence (ADR 0187 §1). The §11/§12 delta's "before" is
  the product's last signature (product-level resolved `section_ratification` snapshot), not a
  per-dossier snapshot — the only derivable source, no migration (ADR 0187 §2).
- ~~**Q2 — Transport.**~~ **Closed:** extend `GET /api/dossiers/{id}` with an additive
  `section_artifacts` map (+ `session_id`); no new route, no store change, no migration (VD1–VD2).
- ~~**Q3 — The empty-state contract.**~~ **Closed:** every empty state names the actor who can
  change it and links where it is produced; an actor with no in-product affordance gets an honest
  why-line. Enumeration tabled in ADR 0187 §3 (five states, actor + link each).
- ~~**Q4 — Provenance.**~~ **Closed:** run detail (primary run + §10's build-evidence run), the
  bound session transcript, and the Product-page baseline anchor are links from the page; all
  routes exist (ADR 0187 §4).
- ~~**Q5 — Collapsed Evidence summary.**~~ **Closed:** the collapsed header leads with the owed
  documents from required-packets entries + `dossier.yellow.reasons`, reusing `EVIDENCE_GAP`
  wording; "N documents" stays as the count of what exists (VD6).
- ~~**Q6 — Copy and strips.**~~ **Closed:** §03's ratified line states the consequence (no
  separate spec sign-off exists — the scope decision ratified the section); on a sequenced open
  request only the sequence strip renders — ADR 0185 §8's whole-sequence surface; the five-stage
  feature strip remains for grandfathered (`sequenced: false`) and closed requests (VD7–VD8).

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **`section_artifacts` is composed server-side on the dossier read route** (`api_get_dossier`,
   `_app.py:4417`), from four existing reads: `get_baseline_section` (§12/§11),
   `list_resolved_section_ratifications` (the last-signed anchor),
   `_test_coverage_build_evidence`'s already-stored `patch_data` (§10 — read from the gate row,
   not recomputed), and the dossier's own `request_text`/`feature_score` (§01 — no new field; the
   map's `01` entry carries `source: "request"` only). Additive, `"absent on older API responses"`
   convention, mirroring the five precedents on this same route.
2. **No migration — verified, not assumed.** The map composes `baseline_sections` rows, resolved
   `section_ratification` snapshots, gate `patch_data`, and the dossier↔session join
   (`get_session_by_dossier_id`) — all existing stores. `session_id` is a new response key only.
   Both backends are untouched (no `db.py`/`db_sqlite.py`/`db_postgres.py` change at all).
3. **The prose diff is lifted, not duplicated.** Extract the delta route's `difflib.unified_diff`
   block (`_app.py:4111–4118`, including the no-final-newline split) into one shared helper
   (`_helpers.py`), called by both the delta route and the artifacts map — one diff
   implementation, per the anti-greenfield rule (N10).
4. **A missing baseline row is a rendered empty state, not a 500.** The map omits the entry (or
   carries `source` with no `text`) when `get_baseline_section` returns `None` — the SPA then
   renders ADR 0187 §3's "not derived yet" state with the Product link. A `feature_spec` packet
   fetch failure changes nothing on cards other than §03 (fail-open display, ADR 0110 §3).
5. **§10 renders from `gate.patch_data.build_evidence` when the gate exists**; in
   `waiting_for_build` / `waiting_for_pr` states there is no gate row, and the card renders the
   ADR 0187 §3 empty state for that state instead. The build-evidence report renders as
   markdown through the existing `Markdown` component, with the run link beside it.
6. **The collapsed Evidence header's owed list** is derived client-side from the already-fetched
   `fetchRequiredPackets` response (`required.entries` where `packet === null`) joined with
   `dossier.yellow.reasons` (the unsigned/thin conditions `EVIDENCE_GAP` names), each item
   "«label» («persona») — «condition»". The badge keeps its icon + count (ADR 0145 — never colour
   alone); the owed list must be readable without opening the card or hovering the tooltip.
7. **One strip on a sequenced open request:** the `sequenceStages` strip renders; the
   `featureStages` strip does not (its Request/Scope rows are visible in the sequence; Built/Closed
   are `todo` while open). Grandfathered (`sequenced: false`) requests render only
   `featureStages`, as today; closed requests render only `featureStages`, as today.
8. **Copy:** `Dossier.tsx:470` becomes a consequence statement — e.g. "There is no separate spec
   sign-off — the scope decision ratified this section." Exact wording is task-level, but it must
   not restate the `Ratified` badge.
9. **Provenance links:** header (or §01 card) links `primary_run_id` →
   `/orgs/:orgId/runs/:runId`; the bound `session_id` → `/orgs/:orgId/sessions/:sessionId`; each
   baseline-backed card links the Product page section anchor
   (`/orgs/:orgId/product#section-<key>`); §10's card links `build_evidence.run_id` → run detail.
   Product's section list gains matching `id` anchors (read-only SPA change, same spec).
10. **Test close-out — no suite run in-session (owner's instruction 2026-09-21, the phase-b/53
    precedent).** Both tasks build in one session; **no test suite is run** (no pytest, no
    vitest) — the run is owed by the user and recorded as owed, never claimed verified. In-session
    verification is: `npx tsc -b` and `npm run build` exit 0, tasks/01's throwaway round-trip
    script against a real TestClient (a verification script, not a test run — deleted after, the
    phase-b/30 precedent), the source-level checks in the task files, and the real-browser
    walkthrough (the phase-b/54 standing rule: exercise each persona's path in and out of a
    request). Suite baseline for reference: **691 passed** (CLAUDE.md §8).

## Review Notes

The regressions a naive reading of the success criteria would ship. **Read at implementation
time, not at review time.**

1. **The legacy-request regressions.** Every card change must hold for a grandfathered
   (`sequenced: false`) request, where §11/§12 render controls with no sequence guard, and §03's
   gate may be the old PM-owned `feature_spec` type. A build verified only against a sequenced
   request breaks the coexistence ADR 0185 §7 committed to. Test both shapes.
2. **A §11/§12 delta must never gate.** The delta is a lead-in, not a version check: a failed diff
   load, a missing snapshot, or a version mismatch leaves the sign controls exactly as usable as
   before (ADR 0113 §1, ADR 0110 §3). A "section moved — cannot sign" reading is the ADR 0047
   fail-closed rule misapplied to display; the server's ratify route does not check versions
   either.
3. **The delta's "before" is the product's last signature, not the dossier's open time.** Do not
   add a version stamp at dossier-open "to make the delta accurate" — that is the rejected
   alternative in ADR 0187 §2 (a migration or a new claim).
4. **The §10 card in `waiting_for_build` must not render a stale build.** `build_evidence` rides
   the *gate's* patch_data; a prior build run for the same PR number is matched by
   `_test_coverage_build_evidence` at gate-open time. Render only what the live gate carries —
   never re-run the PR-number lookup client-side or against a non-live gate.
5. **The section-03 tautology fix must not fire while the gate is open.** The line at :470 renders
   only when §03 is ratified with no gate; a reworded line that also renders for a pending
   `feature_spec` gate tells the signer their decision doesn't exist. Keep the render condition,
   change only the words.
6. **The owed-evidence list must not double-count.** `required.entries` (missing) and
   `yellow.reasons` (missing/unsigned/thin) overlap by construction; joining them naively lists
   one owed document twice. Derive one list — entries first, then yellow conditions that add a
   *different* condition for an already-listed or existing document.
7. **"0 documents" was true, and can be again.** A request closed before any evidence ran holds
   no packets and owes some — the owed list and the count must both still render for that shape
   (the 2026-09-20 review's own example), not disappear because the empty path changed.
8. **Session link only when a session is bound.** Legacy dossiers have no bound session
   (`get_session_by_dossier_id` → `None`); `session_id: null` must render no link, not a dead
   anchor. Same for `primary_run_id` on pre-run requests.
9. **The poll must not thrash the diff.** The page polls every 3s while open; the artifacts map is
   recomputed server-side per read. Keep the SPA's rendering stable (no collapse-state reset, no
   flash) across polls, and keep the map's per-read cost bounded to the four reads it composes —
   no per-poll model call, no per-poll run listing beyond what `list_runs` already serves the
   page.

## Start here

| Task | Session | What it does | Depends on |
|---|---|---|---|
| [tasks/01](tasks/01-section-artifacts-on-the-dossier-read.md) | A | `section_artifacts` map + `session_id` on `GET /api/dossiers/{id}` (read-only composition, shared diff helper) | — |
| [tasks/02](tasks/02-the-page-renders-the-work-object.md) | A (same grouped session) | The five cards render their artifacts, delta, empty states, provenance links, owed-evidence header, copy + one strip | tasks/01's criteria verified in full |
