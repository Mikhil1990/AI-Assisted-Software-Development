# Spec Plan: a stage's row opens only once its own section's artifact exists, and a stage passes only when every required section has signed

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U32** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S2** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0216](../../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md)
§3–§5 (reviewed and closed for this spec 2026-09-26 — see the ADR's own second Review section).
**Builds on:** [phase-b/74](../74-stage-table-and-sequence-engine/spec-plan.md) (`REQUEST_STAGES`,
`request_stages_view`, `request_section_signers` — this spec reads that table, it does not add a
second one) and [phase-b/73](../73-signers-see-what-they-decide/spec-plan.md) (ADR 0212 §3's
`_require_nonempty_gate_artifact`, which this spec generalizes from "refuse Approve" to "withhold
the row").
**Status:** `built` · 2026-09-27 · unit U32 · one session, `tasks/01` → `tasks/02`, no migration.
All six Evaluation Criteria verified with real signals (a `TestClient`-driven script against a
scratch sqlite db, `npx tsc -b --noEmit`, and `uv run pytest` at the recorded baseline — see the
implementation log). Two deviations from the task text's literal wording, both recorded in the
log: the `ux_intent`/`security_review` row-creation call site is `_open_persona_gate`, not
`_compute_and_store_required_personas`; `stage_gate_passed` resolves every section-carrying signer
(including `feature_scope`'s) via the section's own state rather than a gate/section kind split,
which also closes a real gap the literal split would have left open for a dropped
`business_stakeholder`.

---

## Start here

- **What this delivers, in one sentence:** each of a stage's required sections (ADR 0216 §2's
  "must exist" column) gets its own readiness check against the artifact that already backs it
  (a packet, a payload key, a stored evidence blob, a repo-side file); a section's approval row is
  **not created** until its own check passes (extends ADR 0185 §3's absence rule), Approve on a
  section whose check fails is **refused** with 409 (extends ADR 0212 §3's
  `_require_nonempty_gate_artifact` from four gate types to every stage section), and a stage's gate
  **passes** only once every one of its required sections has a resolved-approved row. No new packet
  type, no new "handover" document row, no new DB table (ADR 0216's Review closes this: the handover
  is a computed view over artifacts that already exist, the same way `request_stages_view` is a
  computed view over `REQUEST_STAGES`).
- **The session unit is the whole spec — one task file group, one session** (two tasks, no
  migration, so the two-condition grouping rule in CLAUDE.md §2 does not bind a split).
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-26 against source:**
  - `_require_nonempty_gate_artifact` (`_helpers.py:5427`) already refuses **Approve** (not row
    creation) on four gate types (`security_review`, `ux_intent`/`UX_INTENT_GATE`,
    `policy_guardrail`, `profile_ratification`) when their `patch_data` payload key is empty. It
    runs inside `approve_approval`, before any type-specific branch.
  - `ux_designer`'s `UX_INTENT_GATE` and `security_compliance`'s `SECURITY_REVIEW_GATE` rows are
    both created eagerly, at intake, by `_compute_and_store_required_personas`
    (`dossier.py:288`) — well before Feature Planning runs, and therefore before Design's spec or
    task file exist. Both are attributed to the Design stage in `REQUEST_STAGES`
    (`_helpers.py:1462-1467`), so a blanket per-stage lock ("nothing in Design opens until spec +
    tasks exist") would delay these two gates past where they fire today — a reorder this spec does
    **not** make (ADR 0216's Review, and S1's Review Notes, both rule this out).
  - `tech_lead`'s §11 and `domain_expert`'s §12 sections ratify by a direct status flip with **no**
    approvals row at all (`RATIFIED_PERSONA_SECTION_FLIP`, `_helpers.py:1385`) — there is nothing
    today to "withhold creating"; for these two, the equivalent of "row not created" is "the ratify
    route itself refuses before spec/tasks exist," which is a route-level check, not a row-creation
    check.
  - Design's must-exist artifact ("spec and task file", ADR 0216 §2) has no existing presence check
    anywhere in `agent_monitoring/`; `plan-context`/`agent-cli` check task-file existence
    repo-side, in `agent_core/`, for a different purpose (feeding a build) — this spec needs its own
    read, not a reuse of that CLI path from inside the API process.
  - Implementation's must-exist artifact ("an actual PR") already has a value to check:
    `dossiers.pr_url` — set once `feature_build_pr` opens. The Tech Lead "the change" signer itself
    stays unbuilt (S1's recorded gap, S5's job) — this spec does not fill that slot.

## Verified Decisions

Implementation-shape only — ADR 0216 §3–§5 already closed the product-shape questions (see the
ADR's second Review section). These are this spec's own calls, editable in place with a dated note
if a later step needs to revise one.

- **VD1 — one `section_artifact_ready(section, dossier, conn, org_id) -> bool` per must-exist
  section, not a generic "handover completeness" object.** Each stage's must-exist column
  (ADR 0216 §2) already names a distinct, unrelated check per section (scope brief present /
  requirements + acceptance criteria present / spec + tasks present / PR present / test plan +
  results present). A single dispatch function keyed by `(stage, section_or_gate_type)` is enough;
  no new table, no migration. The function reads what already exists (packet payload keys, dossier
  columns, a repo-side file check) — it never re-derives an artifact.
- **VD2 — readiness gates row *creation* for a section that has no row yet, and gates *Approve*
  (generalizing `_require_nonempty_gate_artifact`) for a section whose row already exists but is
  still empty.** These are the same two cases ADR 0216's Review names for `ux_intent`/
  `security_review` (created early, possibly empty) versus §11's spec+tasks section (no row until
  Feature Planning has produced something to point at). Both paths call the same VD1 function; they
  differ only in *when* each section's row gets created today, which this spec does not change.
- **VD3 — a stage "passes" is a derived read, not a stored flag.** `stage_gate_passed(stage_key,
  dossier, conn, org_id) -> bool` returns true iff every required section listed in that stage's
  `REQUEST_STAGES` entry is either resolved-approved (an approvals row) or ratified (the §11/§12
  direct-flip case). No new column, no migration — this mirrors how `request_sequence` already
  derives "live/resolved/upcoming" without a stored per-stage flag.
- **VD4 — the Design stage's per-section readiness stays per-section, not a blanket lock**
  (ADR 0216's Review, restated as this spec's own commitment so a future reader does not have to
  re-derive it from the ADR): `ux_designer`'s and `security_compliance`'s Design-stage sections keep
  opening at intake, on their existing timing; only `tech_lead`'s §11 section is gated on spec +
  tasks existing. The **Design stage's gate** (VD3) still cannot pass until all three have signed —
  readiness and stage-completion are different checks, and this spec must not conflate them.
- **VD5 — the "task file exists" check is a direct DB/repo read inside `agent_monitoring/`, not a
  call into `agent_core`'s CLI.** The two packages stay decoupled (seam already in place elsewhere in
  this codebase); this spec adds one narrow read (does the dossier's design run have a stored task
  file reference / a `feature_spec` packet's linked tasks path) rather than shelling out.
- **VD6 — no migration.** Every readiness check reads data that already exists (packets, dossier
  columns, `patch_data` payload keys). If task-file presence turns out to need a new stored pointer,
  that is a scope surprise to report at session close, not to quietly add.

## Steps

1. **`tasks/01`** — write `section_artifact_ready` (VD1) covering every must-exist column in
   ADR 0216 §2 except Implementation's unbuilt Tech Lead slot (out of scope, S5); wire it into row
   creation for `ux_intent`/`security_review` (no behavior change expected — both are ready at
   intake today) and into the Design §11 ratify route (a real change: refuse before spec + tasks
   exist); extend `_require_nonempty_gate_artifact`'s dispatch (or an equivalent check reached from
   the same call site) so Approve is refused on any must-exist section that fails VD1, not only the
   four gate types it covers today.
2. **`tasks/02`** — write `stage_gate_passed` (VD3) and surface it: `request_stages_view`
   (`_helpers.py`) gains a `passed: bool` per stage for the SPA to read later (S7's job to render;
   this spec only serves the field), and the sequence's own "is this stage done" question (wherever
   `request_sequence` currently infers stage completion from individual persona resolution) reads
   this function instead of re-deriving it ad hoc. No change to `request_sequence`'s per-persona
   live/resolved/upcoming output — VD3 is an additional read, not a replacement of the existing one
   (Review Notes below).

## Review Notes

A naive read of "handover + section signatures" can pass while missing the real regressions:

- **Do not turn Design's `ux_designer`/`security_compliance` sections into blanket-locked sections
  that wait for spec + tasks.** That is the exact reorder ADR 0216's Review and S1's Review Notes
  both rule out — verify by confirming a request with no Design spec yet still shows/creates these
  two sections' rows exactly as before this spec (VD4).
- **`request_sequence`'s existing per-persona output must not change for any currently-passing
  request.** `stage_gate_passed` is a new, additional read (`tasks/02`); it must not replace or
  reorder the function this spec's own Start Here says stays untouched.
- **The §11/§12 direct-ratify routes have no approvals row to "not create."** The correct
  enforcement point for `tech_lead`'s Design section is the ratify route itself refusing before
  spec + tasks exist — do not invent a phantom approvals row just to reuse the same code path as
  `ux_intent`/`security_review`.
- **Do not wire the Implementation stage's Tech Lead signer.** It stays `signers: []`
  (phase-b/74's recorded gap) — S5's job, not this spec's.

## Evaluation Criteria

1. A request whose Design run has produced a `feature_spec` packet but **no task file** shows/creates
   no `tech_lead` §11-section row (or the ratify route refuses it with a named reason) — local demo,
   per the contract's proof: "planning with no task file → no Design gate row."
2. The same request, once a task file exists, allows the §11 ratify to proceed — local demo,
   before/after.
3. Approve on `ux_intent` or `security_review` while its `patch_data` payload key is still empty is
   refused with 409, exactly as today (`uv run pytest` — the existing `_require_nonempty_gate_artifact`
   tests, if any exist, keep passing; K7 — no new tests required, but the behavior must not regress).
4. `stage_gate_passed("design", …)` returns `False` while any of the three Design sections is
   unresolved, and `True` only once all three are resolved-approved/ratified — exercised against a
   fixture dossier at each intermediate state (script or REPL check, since no SPA reads this field
   yet).
5. `request_stages_view()`'s output gains a `passed` key per stage with no change to its existing
   `key`/`label`/`gate_question` keys — a shape check, not a behavior check (no SPA consumer yet).
6. `uv run pytest` passes at the recorded baseline count; any pre-existing failure is named, not
   silently absorbed.
