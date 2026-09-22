# Spec Plan: The RICE estimate is go/no-go advice — no number at intake, complete at the closing go/no-go, the product's own words on the intake card

**Status:** `built` · 2026-09-22 · unit U14 · tasks/01 + tasks/02 both built, one grouped Mode B session — see `docs/status/phase-b-implementation-log.md` 2026-09-22 entry
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U14 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** nothing — independently startable. Additive on spec
[phase-b/58](../58-the-dossier-page-shows-the-work-object/spec-plan.md) (U10, built): the §01 card,
its artifact plumbing and the empty-state contract this spec extends are U10's shipped work — this
spec **adds to it, it does not rework it**.
**Governing ADR:** [0192](../../../../../decisions/0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)
(read in full before any task). Also binding:
[0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4/§5 (advisory, never a threshold — stands unamended) ·
[0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) ·
[0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md) ·
[0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§3/§4 (the empty-state contract and provenance links bind everything below) ·
[0136](../../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
§1 · [0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) ·
[0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 · [0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) ·
[0162](../../../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md) ·
[0006](../../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)

## Problem

The advisory RICE block (unit D12, ADR 0102 §4/§5) renders on the §01 card at the Business
Stakeholder's **first** decision — the intake `feature_scope` gate — when every derived input is at
its floor by construction (no spec packet → Effort 1; no PR diff/blast radius → Impact 1; no packets
→ Confidence 5; Reach human-only). A score minted there is noise, not advice, and on a no-PR request
no row is even written while the card claims "the pass that opens the request writes it". The same
stakeholder decides **again** at the closing go/no-go (the second `feature_scope` approval, on the
§01 card, "Approve (go/no-go)") — by which time the estimate is fully formed and actually
informative. The estimate renders at the wrong decision, the intake card is empty of true content,
and a no-PR request's §11 sits at `waiting_for_pr` forever — which, since §11's text is
product-scoped (ADR 0136 §1), wedges the Tech Lead's sequence step with no verb and makes the
closing gate unreachable. ADR 0192 §1–§4 decide the fix.

## Existing System Fit

Everything this spec needs already exists — verified, not assumed:

- **The estimate and its versioning:** `feature_scores` (migration `0046`, both backends) — versioned
  per dossier, every write an INSERT, `rice` NULL until a human Reach (`compute_rice` returns `None`
  without it). `feature_score.rescore` / `edit_feature_score` / `as_response` are the only writers
  and shapers; no new scoring code.
- **The go/no-go:** `_maybe_open_closing_gate` (`api/_helpers.py:3725`) opens the second
  `feature_scope` approval when every required section is `ratified`/`not_required`, no persona gate
  is pending, the sequence is exhausted and every live hand-off's merge decision is recorded. This
  is where the estimate's last write-time version is minted.
- **The §01 baseline read:** `db.get_baseline_section(conn, org_id, product_id, "01")` — the same
  product-scoped read `dossier_section_artifacts` already composes for §12/§11
  (`api/_helpers.py:1919`), including the last-signed snapshot and `prose_diff`.
- **The card anatomy:** `FeatureScoreBlock` (`Dossier.tsx:815`) — inputs, source split, Reach entry,
  risk line — and `BaselineArtifact` (`Dossier.tsx:314`) render today; both move/re-use as-is.
- **The §11 guard:** `api_ratify_dossier_section` (`_app.py:5148`, the `pending_review` 409 at
  `:5204`) and `canActDirectly` (`Dossier.tsx:521`) — the two places `waiting_for_pr` blocks a
  direct ratify.

## Functional Behavior

Per ADR 0192 §1–§4. The §01 card renders the RICE block **only** at the closing go/no-go and on
closed requests — never at intake, never as a partial. While §01 is `pending_review` the card shows
the product-scoped §01 baseline text (read-only, delta lead as on §12/§11) plus the honest framing
"the value estimate is completed when the closing go/no-go opens, where it is decided", linked to
the bound session. The Reach entry lives inside the go/no-go block; `_maybe_open_closing_gate`
minted the version it completes. §11 on a no-PR request is `pending_review` from open and ratifiable
whenever its sequence step is live; §10 keeps `waiting_for_pr` with its honest copy. Nothing new
blocks on a score (ADR 0039); no threshold appears anywhere (ADR 0102 §4).

## API Contract

**No new route, no route removed, no request/response shape change beyond one additive map entry**
(guardrail K3 untriggered):

- `GET /api/dossiers/{id}`'s `section_artifacts["01"]` gains the baseline fields the §12/§11 entries
  already carry (`text`, `version`, `last_signed`, `prose_diff`) — `source` stays `"request"`;
  fields are omitted when the product has no §01 baseline row (`"absent on older API responses"`
  convention, the phase-b/58 precedent).
- `feature_score` / `risk_score` response keys and the three `/feature-score` routes are unchanged.

## Data Changes

**None.** Verified: `feature_scores` exists and is versioned (migration `0046_feature_scores`,
both backends); the §01 baseline row is an existing `baseline_sections` read; the rescore hook
writes the next version of an existing table. No migration in either backend; no
`db.py`/`db_sqlite.py`/`db_postgres.py` change at all.

## Decisions Required Before Implementation

All closed 2026-09-22 — the four product decisions were made by the owner in the 2026-09 dossier
review and are **bound** (recorded in ADR 0192 Context; not re-asked); the four DECIDE items
closed from repo evidence in the same session, with recommendations as recorded. Struck through —
**never re-opened, never taken as a fork**:

| # | Decision | State |
|---|---|---|
| 1 | ~~What shows on the pre-ratification §01 card instead of the score; does Reach move to the go/no-go card~~ | closed — ADR 0192 §1: honest-copy framing, **no** live partial input view (a partial is the floor noise in another costume); the product's own §01 words beside it (§3); **Reach moves** — the score renders only at the go/no-go, so its only entry point moves with it |
| 2 | ~~Auto-rescore mechanics: write-time versioning vs read-time composition; which events write~~ | closed — ADR 0192 §2: write-time versioning kept (ADR 0102 §4's record survives); events named in VD2 — the closing-gate-open hook replaces intermediate per-input hooks, read-time composition rejected |
| 3 | ~~§11/§10 pre-PR state wording: is `waiting_for_pr` honest, or `not_required` until a PR exists~~ | closed — ADR 0192 §4, from code: §11's `waiting_for_pr` is a gap-G4b leftover that **wedged** the sequence (the ratify route and `canActDirectly` both require `pending_review`) — §11 goes `pending_review` at open on the no-PR path and is ratifiable whenever its step is live; §10 keeps `waiting_for_pr` (its evidence genuinely needs a PR; its gate is decidable at its turn); `not_required` rejected — it is the level-1 prune word (ADR 0100 §3) and feeds the close condition |
| 4 | ~~Is the §01 inline baseline text already shipped by U10~~ | closed — **verified NOT shipped**: `dossier_section_artifacts` composes `"01"` as `{"source": "request"}` only (`api/_helpers.py:1922`), and the §01 card renders only `FeatureScoreBlock`; the baseline fields ship here (VD3). ADR 0187's rejected alternative is narrowly superseded by the owner's bound decision (ADR 0192 §3) |

**No open rows.** No stop-and-ask fired: ADR 0102's advisory-only/no-threshold rule and ADR 0039's
surface-never-enforce boundary are untouched — the closing go/no-go is itself a `feature_scope`
gate, so the move stays inside ADR 0102 §4's own wording.

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **The §01 RICE render condition (SPA).** `FeatureScoreBlock` renders on §01 only when
   (a) §01's gate is a **pending `feature_scope` while §01 is NOT `pending_review`** — i.e. the
   closing go/no-go (§01 is `ratified`, or `not_required` when `business_stakeholder` was pruned and
   the PM fallback signs), or (b) `dossier.status === "closed"` (the record of what was decided).
   While §01 is `pending_review` — the intake scope gate live or awaiting it — the block never
   renders. `findGateApproval`'s most-recent-pending pick and the `approveLabel` logic
   (`Dossier.tsx:789`) are untouched.
2. **The rescore hook and its events (write-time versioning).** One new call:
   `feature_score.rescore(conn, org_id, dossier_id, created_by="system:closing_gate")` in
   `_maybe_open_closing_gate`, immediately after the closing approval is created — the version the
   go/no-go reads, all inputs at their most-real, and the guarantee that a **no-PR request has a
   score row** by go/no-go time (so `edit_feature_score`'s no-row `LookupError` is unreachable from
   the go/no-go card). The existing PR-path open-run rescore (`dossier.py:192–207`) and the human
   paths (Reach entry, input edits, manual Re-estimate) are unchanged. No rescore at packet
   signatures or mark-ready — those intermediate versions would have no reader; no read-time
   composition — it would delete the versioned record and put a derivation into the 3s-polled read.
3. **`section_artifacts["01"]` gains the baseline read.** In `dossier_section_artifacts`, the
   `"01"` entry composes `get_baseline_section(conn, org_id, dossier["product_id"], "01")` exactly
   as the §12/§11 loop does — `text`/`version`/`last_signed`/`prose_diff` (the shared `prose_diff`
   helper, no second diff implementation), fields **omitted** when the row or product_id is absent
   (never `null`-filled, never a 500 — the U10 VD4 pattern). `source` stays `"request"`.
4. **§11's no-PR lifecycle, both paths.** (a) `cmd_open_dossier`'s no-PR branch sets
   `state["11"] = "pending_review"` (beside §12's, `dossier.py:116`) instead of
   `waiting_for_pr`, and its run-report wording drops "11 … waiting for a PR" for §11 — §10's half
   stays true. The PR path (`dossier.py:207`, post-CIA flip) is unchanged. (b) For **in-flight**
   no-PR dossiers already stuck at `waiting_for_pr` (no backfill, no migration): §11 becomes
   ratifiable from `waiting_for_pr` too — the ratify route accepts `pending_review` **or**
   `waiting_for_pr` for section `"11"` only (the 409 guard at `_app.py:5204`), and
   `canActDirectly` accepts the same pair for §11 — in both places gated by the existing sequence
   guard (a live step only at its turn, ADR 0185) so nothing is signable early. §12 and the
   other sections keep the `pending_review`-only guard.
5. **The Reach entry lives in the go/no-go block — and nowhere else.** The intake card exposes no
   Reach control, no input control, no estimate copy; the block's existing internal empty state
   ("RICE needs a reach, which only a person can enter.") stays for a go/no-go whose Reach is not
   yet entered. The `/feature-score` routes are unchanged and remain advisory-only.
6. **Green-field Impact is labelled honestly at the go/no-go.** On a request with no `pr_url` whose
   latest version has `impact_source === "derived"`, the block renders one muted line — Impact has
   no PR-diff basis to derive from; set it yourself (the input is human-editable per ADR 0102
   §4). Never rendered on a PR request; never a default, never a floor presented as derived
   evidence.
7. **The pre-go/no-go §01 card's copy.** With baseline `text`: the `BaselineArtifact` block (delta
   lead included, per U10's shipped pattern) plus the framing line "The value estimate is completed
   when the final go/no-go opens, where it is decided." With `session_id`: "Follow the work in the
   session." linked; without: the honest why-line only — no dead link (the U10 Review Note 8
   pattern). No input fields, no numbers, no "first-pass" wording anywhere.
8. **No migration, no store change — verified, not assumed.** The three writes this spec adds or
   moves compose existing tables (`feature_scores` INSERT, `dossier` sections flip, no schema
   change); `git diff` on `db.py` / `db_sqlite.py` / `db_postgres.py` / `migrations/` must be EMPTY.
9. **Test close-out — the suite runs once, at the end of this session** (owner instruction,
   2026-09-22, superseding the phase-b/53/phase-b/58 "owed" posture for this unit — the phase-b/51
   precedent instead). In-session verification for each task is `npx tsc -b` + `npm run build`
   (exit 0), tasks/01's throwaway TestClient round-trip script (deleted after — the phase-b/30
   precedent), and the source-level checks each task names. After **both** tasks are done, the
   session runs `uv run pytest` and `npx vitest run` once, and reports the real counts against the
   baseline (**691 passed, 12 skipped**; **60 passed / 8 files** — CLAUDE.md §8) rather than
   recording them as owed.

## Review Notes

The regressions a naive reading of the success criteria would ship. **Read at implementation
time, not at review time.**

1. **The legacy-request regressions.** A grandfathered (`sequenced: false`) request must keep
   working on every path: intake §01 `pending_review` → no RICE block; after the intake gate
   approves, the closing `feature_scope` opens on the same card → the RICE block renders there;
   §11's dual-status ratify must work for a legacy request with no sequence guard (the route's
   `seq["sequenced"]` branch is skipped — the `waiting_for_pr` acceptance must not depend on the
   sequence existing). Test both shapes.
2. **§01 `not_required` still gets its go/no-go estimate.** When `business_stakeholder` was pruned
   at level-1, §01 is `not_required` (not `ratified`) and the PM fallback signs the closing gate.
   A render condition written as `status === "ratified"` loses the estimate exactly there. The
   condition is "pending `feature_scope` while §01 is not `pending_review`" (VD1).
3. **The §11 acceptance is §11-only.** Widening the ratify guard's status pair to any section
   re-opens §12's "sign before the content exists" hole; narrowing the open-flip to §11's branch
   must not disturb §01/§03/§12's `pending_review` writes or §10's `waiting_for_pr`/
   `waiting_for_build` vocabulary.
4. **The closing-gate rescore must never fail the gate-open.** `_maybe_open_closing_gate` runs
   inside approval-resolve paths; wrap nothing in a swallow-everything try that could hide a real
   store failure, but equally a scoring exception must not leave the closing approval created and
   the resolve route 500ing — mirror the benchmark bookkeeping pattern already beside the close
   (`_approve_dossier_gate`'s `except … logger.exception`, surfaced-not-blocking, ADR 0039).
5. **The closed page must not re-derive.** A closed request's §01 renders the stored latest
   version (`get_latest_feature_score`) — never a fresh derivation client- or server-side; the
   number shown is the one the decision was made on (ADR 0102 §4's whole point).
6. **The poll must not thrash the new blocks.** The 3s poll recomputes `section_artifacts` and the
   score per read; the §01 card's baseline block and delta disclosure keep their collapse/scroll
   state across polls (U10 Review Note 9's rule, extended to the new renders), and the
   closing-gate-open transition renders the estimate block without resetting the page.
7. **"Approve (go/no-go)" without a score row must be impossible to strand.** If the rescore hook
   ever fails ([Review Note 4]), the go/no-go card still renders — with the block's honest
   no-estimate state — and the Reach entry's submit is the thing that reports the failure. The
   card must never render the estimate as `0` or `—` from a missing row.
8. **The green-field Impact line is conditional on both facts.** `pr_url` absent **and**
   `impact_source === "derived"` — a PR request whose human edited Impact shows nothing, and a
   no-PR request whose human set Impact shows nothing either (it is already honest).
9. **The honest-copy line renders on BOTH intake shapes.** A PR request's pre-ratification §01
   card (baseline text exists, estimate suppressed) and a no-PR request's (same) must both show
   the framing — the suppression is of the *estimate*, not of the card's content. A naive
   "render FeatureScoreBlock only when score exists" reading of U10's code reverts this to the
   old unconditional block or empties the card entirely.

## Start here

| Task | Session | What it does | Depends on |
|---|---|---|---|
| [tasks/01](tasks/01-server-closing-gate-rescore-section-01-baseline-and-section-11-lifecycle.md) | A | The closing-gate rescore hook; `section_artifacts["01"]` baseline composition; §11's no-PR lifecycle (open flip + dual-status ratify) | — |
| [tasks/02](tasks/02-spa-the-gonogo-card-carries-the-estimate-the-intake-card-carries-the-products-words.md) | A (same grouped session) | The §01 render condition, the go/no-go block with the Reach entry, the intake card's baseline + honest copy, the green-field Impact line | tasks/01's criteria verified in full |
