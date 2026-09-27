# Task 02 — an answered earlier-stage question re-opens the sign-offs AI picks

**Spec:** [phase-b/82](../spec-plan.md) · ADR 0220 §3 · VD12

## ⚠️ Before you start

- `tasks/01` must be in place (newest-row rule, `_stage_locked`).
- Re-sign runs only when the question is **answered** (approved), not when it arrives (#44). Later stages keep their signatures.
- Triage is out of scope (level-1 re-cut covers it); legacy requests are out of scope (VD6).

## Steps

1. `_approve_planning_question` calls `_maybe_queue_resign`: per target stage in Analysis/Design/Verification with at least one signed signer, set `resign_pending[stage]` and enqueue `resign-pick`.
2. `agent-cli resign-pick --dossier-id --org-id --stage --question-approval-id` (`agent_core/cli/dossier.py`): one model call through `build_llm_client`, subset of the signed personas; fail-closed to all.
3. `_helpers.reopen_stage_signoffs`: sections → `pending_review` (signature moved to `section_signatures_history`), fresh `ux_intent`/`security_review` rows, one feature-brief line, lock released, `_open_next_sequence_step`.

## Evaluation Criteria

1. `uv run agent-cli resign-pick --help` lists the four required flags.
2. `_stage_locked` returns true for a stage (and every later one) named in `resign_pending` — by reading.
3. `reopen_stage_signoffs` only re-opens personas returned by `resign_candidates` for that stage — by reading.
4. A live model call and a job run end to end — **owed**, not run this session.
