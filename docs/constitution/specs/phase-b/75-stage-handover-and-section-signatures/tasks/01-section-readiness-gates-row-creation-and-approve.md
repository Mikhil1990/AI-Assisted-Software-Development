# Task 01 — a section's row waits for its own artifact; Approve refuses an empty one everywhere, not just four gate types

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U32 · **Request:** 04, step S2

## ⚠️ Before you start

- Read the spec plan's **Start here** and **Review Notes** in full, and ADR 0216's **two** Review
  sections (§1–§2's for S1, §3–§5's for S2) — the second one is what this task implements.
- Read `_require_nonempty_gate_artifact` (`agent_monitoring/api/_helpers.py:5427`) end to end,
  including its exemption set `_EMPTY_GATE_CHECK_EXEMPT` and its call site inside `approve_approval`.
  This task extends it; it does not replace it.
- Read `_compute_and_store_required_personas` (`agent_core/cli/dossier.py:288`) to see exactly when
  and how `ux_intent`/`security_review` rows are created today — this task must not move that
  timing (VD4).
- Read the §11/§12 direct-ratify route(s) (`RATIFIED_PERSONA_SECTION_FLIP`, `_helpers.py:1385`, and
  wherever the actual ratify endpoint lives in `_app.py`) — there is no approvals row for these two,
  so "withhold row creation" becomes "the route refuses before its section's artifact exists."
- Confirm the test baseline: `uv sync --extra dev --extra monitoring && uv run pytest`, record the
  count.

## Steps

1. Write `section_artifact_ready(stage_key: str, section_or_gate: str, dossier: dict, conn, org_id: str) -> bool`
   in `agent_monitoring/api/_helpers.py`, dispatching on `(stage_key, section_or_gate)` per
   ADR 0216 §2's must-exist column:
   - `triage` / `feature_scope` (business_stakeholder) and `triage` / `03` (product_manager): the
     intake handover exists (mirrors today's implicit condition — these already only appear once
     intake has run; make the check explicit rather than inventing new gating).
   - `analysis` / `12`: requirements **and** acceptance criteria are present (read from wherever the
     Analysis run's output already lands — the `feature_spec` packet's `acceptance_criteria`
     required field, per `packet_types.py`, is one candidate; confirm against the actual Analysis
     run's storage before assuming the packet is the only source).
   - `design` / `11` (tech_lead): a spec **and** a task file both exist. This is the one genuinely
     new check (VD5) — read from the design run's stored output, not by shelling into `agent_core`.
   - `design` / `UX_INTENT_GATE` and `design` / `SECURITY_REVIEW_GATE`: unchanged from today's
     `_require_nonempty_gate_artifact` payload-key check (`ux_intent`, `constraints`) — reuse that
     logic rather than re-implementing it, so the two never drift apart.
   - `implementation` / `UI_REVIEW_GATE`: unchanged (today's condition already requires the diff to
     touch UI before this gate opens at all).
   - `verification` / `10` (qa_test_owner): test plan **and** results present (already implicit in
     when the hosted QE job creates this row — make it explicit).
   - `release_readiness`: no required sections in this spec (S1's recorded gap; leave `signers: []`
     alone).
2. Wire `section_artifact_ready` into the two `ux_intent`/`security_review` row-creation call sites
   in `_compute_and_store_required_personas` as a no-op check (they are already ready at the point
   they're created today — the check should evaluate `True` there, proving no behavior change,
   Evaluation Criterion 3 below is the regression guard).
3. Wire `section_artifact_ready` into the §11 direct-ratify route: refuse (with a named reason, not
   a generic 500) when the Design section's artifact (spec + task file) is not yet present.
4. Extend `_require_nonempty_gate_artifact`'s dispatch so a stage section not already in
   `_EMPTY_GATE_CHECK_EXEMPT` and not one of the four hand-coded checks falls through to
   `section_artifact_ready` instead of silently passing. Keep the four existing hand-coded branches
   as they are (do not force them through the new dispatch and risk a subtle behavior change) —
   this step only closes the gap for sections VD1 newly covers.

## Evaluation Criteria

1. A request whose Design run has produced a `feature_spec` packet but no task file: the §11
   ratify route refuses with a named reason (not a 500, not a silent success) — local demo.
2. The same request, once a task file exists (seed one in the fixture/dev data): the §11 ratify
   succeeds — before/after demo.
3. `ux_designer`'s `UX_INTENT_GATE` and `security_compliance`'s `SECURITY_REVIEW_GATE` rows are
   still created at the exact same point in `_compute_and_store_required_personas` as before this
   task (diff the function's behavior on a fixture dossier, or confirm via the existing test suite
   if it exercises this path) — this task must show no reorder.
4. Approve on `ux_intent`/`security_review`/`policy_guardrail`/`profile_ratification` with an empty
   payload still refuses with 409, unchanged from before this task (`uv run pytest`, or a manual
   approve-with-empty-payload call against a local server).
5. `uv run pytest` passes at the recorded baseline count; name any pre-existing failure rather than
   absorbing it.
