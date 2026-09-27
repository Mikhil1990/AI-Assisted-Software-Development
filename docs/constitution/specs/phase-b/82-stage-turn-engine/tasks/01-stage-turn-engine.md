# Task 01 — stages hand out turns

**Spec:** [phase-b/82](../spec-plan.md) · ADR 0216 §4, ADR 0220 §1/§2/§4/§5

## ⚠️ Before you start

- ADR 0216 §4 is decided — do not re-argue it. phase-b/74 VD2 ends here.
- `REQUEST_STAGES` stays the one table; nothing new hand-copies a stage list (SPA included).
- Keep `stage_gate_passed`'s layer order and Release readiness's "decision recorded" branch as they are.

## Steps

1. Split `stage_gate_passed` into `_stage_locked` / `_stage_skipped` / `_stage_signers_passed` over an approvals list; `_stage_gate_approved` reads the newest row (VD2, VD11). Implementation needs `pr_url`; `ui_review` passes when approved or absent (VD10).
2. `request_sequence`'s sequenced branch walks `REQUEST_STAGES`; returns `live_steps` + `live_stage` (VD1).
3. `_open_next_sequence_step` opens every live gate; `_maybe_open_closing_gate` waits on `live_stage` (VD3).
4. `_open_ratified_persona_gates` marks skipped stages' sections `not_required` (VD5).
5. `cmd_build` and `_approve_ui_review` call `_open_next_sequence_step` (VD10).
6. `request_summary.waiting_on.personas` (VD9); `request_stages_view` adds `skipped` and `gate_types` (S7 carry-over).
7. `_compute_and_store_signoff_order` drops its model call (VD7).
8. SPA: `types.ts` fields; `waitingForLabel` names the stage; `RequestDecisionCard` reads `live_steps`; skipped stage badge/strip; `Sessions.tsx` "Waiting on N people"; `justify-start` on both disclosure toggles.

## Evaluation Criteria

1. `python -m py_compile` on `_helpers.py`, `plan_build.py`, `dossier.py` exits 0.
2. `uv run python -c "import agent_monitoring.api._app, agent_core.cli"` exits 0.
3. `npx tsc -b` in `agent_monitoring/frontend` exits 0.
4. `grep -n "_ORDER_SYSTEM_PROMPT" agent_core/cli/dossier.py` prints nothing.
5. By reading `request_sequence`: after scope with §01 signed, only Analysis signers are `live`; Design's ratified signers are `live` together; Verification's QA is `upcoming` (waiting for `implementation`) until `pr_url` and the UI review; a pending question on stage *S* leaves no stage after *S* live.
6. The walk on a local app (the spec's Definition of done) — **owed**, not run this session.
