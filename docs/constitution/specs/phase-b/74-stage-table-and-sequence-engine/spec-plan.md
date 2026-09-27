# Spec Plan: one stage table replaces the scattered persona step lists

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U31** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S1** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0216](../../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)
§1–§2 (reviewed and closed for this spec 2026-09-26 — see the ADR's own Review section; §3–§5 stay
Proposed and are out of scope here). **Builds on** [ADR 0185](../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
(the sequence engine and grandfathering this spec refactors, not replaces) and its scoping spec
[phase-b/57](../57-gates-open-in-sequence-one-live-step-per-request/spec-plan.md).
**Status:** `built` · 2026-09-26 · unit U31 · one session, `tasks/01` done, no migration.
Criteria 1, 2, 3 and 5 verified with real signals (grep, `tsc`, a before/after fixture diff of
`request_sequence`, and `uv run pytest` at the recorded baseline — see the implementation log).
**Criterion 4 (a grandfathered dossier's browser walkthrough) is not verified** — neither local
dev database has a seeded dossier to click through; verify this before treating the spec as fully
closed. ADR 0209's read-back is done — every row in
[statements.md](../../../../requests/04-dossier-states-and-question-order/statements.md) carries a
`✓ 2026-09-26`. Two corrections surfaced during read-back (statements #24, #25): ADR 0216 §5's
"one document" is confirmed itemized via named typed sections (no text change needed); ADR 0218 §7's
register wording was wrong and is corrected — the register follows the answering persona, tech/
non-tech names what that persona's register is, it does not narrow ADR 0203. Neither correction
touches this spec's own scope (ADR 0216 §1–§2).

---

## Start here

- **What this delivers, in one sentence:** the persona-keyed step vocabulary (`SIGNOFF_STEPS`,
  `DEFAULT_SIGNOFF_ORDER`, `_REQUEST_SECTIONS` in `_helpers.py`, `SECTIONS` in `Dossier.tsx`)
  becomes one server-owned stage table — Intake, Triage, Analysis, Design, Implementation,
  Verification, Release readiness (ADR 0216 §2) — and `request_sequence` and every SPA reader of
  the step list read that one table. **No behavior changes for an in-flight request or for which
  gate opens when** — this is a consolidation, not a new sequence. New gate-question copy, per-stage
  grouping in the UI, must-exist enforcement, multi-signer sign-off and the build chain joining the
  sequence are **not** in scope — those are S2/S3/S5.
- **The session unit is the whole spec — one task file, one session.**
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-26 against source:**
  - `SIGNOFF_STEPS` (`_helpers.py:1422`) keys six personas to `(kind, gate_type, section)`;
    `DEFAULT_SIGNOFF_ORDER` is just `tuple(SIGNOFF_STEPS)`; `_REQUEST_SECTIONS` is a separate
    parallel tuple of arc42 section keys used by `request_summary`. Three lists, one meaning.
  - `Dossier.tsx`'s `SECTIONS` (line 163) and `featureStages` (line 2152) hold a fourth, SPA-side
    copy of the same grouping, used only to render the stage strip and section cards — this is the
    R19-orphan failure mode ADR 0216's Context section names.
  - `request_sequence` (`_helpers.py:1482`) already computes "which step is live" from
    `SIGNOFF_STEPS` + the stored/default order; it is the one function this spec repoints, not
    rewrites — its live-step, park-on-send-back and grandfathering behavior (ADR 0185 §3, §5, §7)
    is unchanged.
  - There is **no backing gate today** for the Implementation stage's "Tech Lead: the change"
    signer ADR 0216 §2 names — `feature_build_pr` is the *merge* decision, mapped below to Release
    readiness. The table carries that slot with `signers: []`; S5 wires it. This is a recorded gap,
    not a bug this spec introduces.

## Verified Decisions

Implementation-shape only — ADR 0216 §1–§2 already closed the product-shape questions (see the
ADR's Review section). These are this spec's own calls, editable in place with a dated note if S2
needs to revise one.

- **VD1 — the table is a Python data structure, not a migration.** `SIGNOFF_STEPS` was never a DB
  table either — it is a fixed vocabulary read by server code. The new `REQUEST_STAGES` stays the
  same shape (a module-level dict in `_helpers.py`), because nothing about it is per-tenant or
  user-editable data. **No migration in this spec.**
- **VD2 — stage → today's gates, the only mapping this spec makes:**

  | Stage | Signers (persona, kind, gate/section) mapped from today | Notes |
  |---|---|---|
  | Intake | none — machine check: `dossiers.primary_run_id` is set (ADR 0185 Amendment, "step zero") | no approvals row, as today |
  | Triage | `business_stakeholder` (`gate`, `feature_scope`, `01`); PM's level-1 direct-ratify (section `03`, no approvals row, ADR 0151 §1) | both already precede everything else today |
  | Analysis | `domain_expert` (`section`, `12`) | unchanged |
  | Design | `tech_lead` (`section`, `11`); `ux_designer` (`gate`, `UX_INTENT_GATE`) when conditional; `security_compliance` (`gate`, `SECURITY_REVIEW_GATE`) when conditional | unchanged, still conditional per ADR 0100/0109 |
  | Implementation | `ux_designer` (`gate`, `ui_review`) when the diff touches UI; Tech Lead "the change" — **`signers: []`, not built** (see above) | first stage where the table's shape outruns today's gates — recorded, not filled |
  | Verification | `qa_test_owner` (`gate`, `test_coverage`, `10`) | unchanged |
  | Release readiness | Tech Lead via `feature_build_pr` (merge decision); `business_stakeholder`/admin via the closing go/no-go | unchanged |

  **Correction, 2026-09-26 (implementation session):** "unchanged" describes the *gates themselves*
  (`feature_build_pr` and the closing go/no-go still fire exactly as before) — it does not mean
  `REQUEST_STAGES`'s `release_readiness` entry carries them as signers. Neither gate is, or ever
  was, one of `request_sequence`'s sequenced turns (they run at the build chain, outside this
  table), so `release_readiness["signers"]` is `[]`, same treatment as Implementation's recorded
  Tech Lead gap. Wiring them into the table is S5's job ("Build chain as stages").

  This mapping is a **relabeling of the existing order**, not a reorder: `request_sequence`'s
  output order for any given request is byte-for-byte the same before and after this spec. Only
  each step's `stage` attribution is new.
- **VD3 — `_REQUEST_SECTIONS` and the SPA's `SECTIONS`/`DIRECT_RATIFY_SECTIONS` are deleted, not
  kept in parallel.** `request_summary` and `Dossier.tsx`'s section cards both read
  `REQUEST_STAGES` (server) / its `GET`-served projection, `section_signers` (SPA), instead.
  **Correction, 2026-09-26 (implementation session, `tasks/01`):** this row originally said "the
  stage strip groups by the new 7 stages instead of by 5 arc42 sections" — that overstated what
  this spec's own Start Here/Review Notes actually scope. `featureStages()` keeps rendering the
  coarse 5-value pipeline strip (Request/Scope/Sign-offs/Built/Closed) unchanged; only the
  *section-persona-signer* mapping (`SECTIONS`/`DIRECT_RATIFY_SECTIONS`) is consolidated onto the
  server, via the new `section_signers` field. The server also serves a 7-stage `stages` field
  (`request_stages_view`) for a future strip, but **no SPA page reads it yet** — it is deliberately
  inert payload until S2/S7 builds the stage-grouped UI this VD originally described. Card-level
  rendering inside a stage was, and remains, unchanged.
- **VD4 — must-exist stays advisory metadata in this spec.** Each stage entry carries a
  human-readable `must_exist` string (from ADR 0216 §2's table) for future display, but **nothing
  reads it to gate opening** — that enforcement is S2's job (ADR 0216 §3). Today's opening
  conditions (ratified persona set, conditional-gate presence, step-zero) are unchanged.

## Steps

1. **`tasks/01`** — add `REQUEST_STAGES`, repoint `request_sequence` and `request_summary` to it,
   delete `SIGNOFF_STEPS`/`DEFAULT_SIGNOFF_ORDER`/`_REQUEST_SECTIONS`, add a `GET` field (or extend
   an existing response) carrying stage grouping to the SPA, repoint `Dossier.tsx`'s `SECTIONS`/
   `featureStages` to read it, delete the SPA-side copy.

## Review Notes

A naive read of "one table" can pass while missing the real regressions:

- **Reordering personas inside a stage is not this spec's job.** `request_sequence`'s per-request
  live-step order must stay identical to today's for every existing and new request — VD2's mapping
  preserves order; do not "clean up" the order while relabeling.
- **A legacy (grandfathered, ADR 0185 §7) dossier must render exactly as before** — its `SECTIONS`
  keys (`01`,`03`,`12`,`11`,`10`) still need to resolve through the new table; do not special-case
  legacy dossiers out of the stage grouping, map them into it.
- **Do not wire the Implementation stage's Tech Lead signer** by reusing `feature_build_pr` early —
  that changes when the merge decision is asked for, a behavior change out of scope here (see VD2).
- **`_REQUEST_SECTIONS`, `SECTIONS`, `featureStages` must actually be deleted**, not left as unused
  dead code beside the new table — the acceptance criterion is a grep returning zero hits outside
  the new table's own readers.

## Evaluation Criteria

1. `grep -rn "SIGNOFF_STEPS\|DEFAULT_SIGNOFF_ORDER\|_REQUEST_SECTIONS" agent_monitoring/` returns no
   hits (all removed, replaced by `REQUEST_STAGES`).
2. `grep -rn "^const SECTIONS" agent_monitoring/frontend/src/pages/Dossier.tsx` returns no hits; the
   stage grouping used by `featureStages` comes from the server-provided stage list.
3. `request_sequence`'s live-step output for a request with a stored order and for a request with no
   stored order (default order) is identical before and after this spec — verified by re-running the
   function (or the existing tests that exercise it, K7 permitting) against the same fixture dossier
   and approvals list and diffing the output.
4. A grandfathered (legacy, no stored sequence) dossier, walked locally, renders the same stage strip
   and section cards as before this spec — browser walkthrough on the local app, not a screenshot claim.
5. `uv run pytest` passes at the recorded baseline count (no new failures); any pre-existing failure
   is named, not silently absorbed.
