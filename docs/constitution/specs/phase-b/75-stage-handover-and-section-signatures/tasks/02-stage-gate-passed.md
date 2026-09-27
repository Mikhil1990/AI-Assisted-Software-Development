# Task 02 — a stage's gate is derived, not stored: it passes only when every required section has signed

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U32 · **Request:** 04, step S2
**Depends on:** `tasks/01` (reads the same must-exist vocabulary; does not depend on its code paths)

## ⚠️ Before you start

- Read `request_stages_view` and `request_section_signers` (`agent_monitoring/api/_helpers.py`,
  spec phase-b/74 `tasks/01`) — this task adds a field to the first, and reads the same
  `REQUEST_STAGES` structure both already read.
- Read `request_sequence` (`_helpers.py:1482`) fully before touching anything near it — the spec's
  Review Notes are explicit that this task must not change its existing per-persona output.
- Confirm the test baseline: `uv run pytest` (reuse `tasks/01`'s count if run in the same session).

## Steps

1. Write `stage_gate_passed(stage_key: str, dossier: dict, conn, org_id: str) -> bool` in
   `_helpers.py`: for every `(persona, kind, gate_type, section, conditional, order)` tuple in
   `REQUEST_STAGES[stage_key]["signers"]`, resolve whether that signer's row is
   resolved-approved (approvals-row case) or ratified (the §11/§12 direct-flip case, read via
   whatever the ratify route already stores as "ratified" today). A conditional signer that was
   never required (e.g. UX not attached) counts as satisfied, mirroring `_SECTION_RESOLVED_FOR_CLOSE`'s
   existing `("ratified", "not_required")` treatment. A stage with an empty `signers` list (Intake,
   Release readiness) is `True` by definition — it has nothing left to wait on in this spec's scope.
2. Add a `passed: bool` key to each stage entry `request_stages_view()` returns, computed via
   `stage_gate_passed`. Do not change the function's existing `key`/`label`/`gate_question` keys.
3. Do **not** touch `request_sequence`'s live/resolved/upcoming computation. If there is a separate
   existing place that infers "is this stage effectively done" ad hoc (check for one before assuming
   there is), repoint it to call `stage_gate_passed` instead of re-deriving the same fact; if no such
   place exists, this step is a no-op beyond `request_stages_view`.

## Evaluation Criteria

1. `stage_gate_passed("design", …)` returns `False` on a fixture dossier where `tech_lead`'s §11 is
   ratified but `security_compliance`'s `SECURITY_REVIEW_GATE` is still pending, and `True` once all
   three Design signers are resolved — exercised directly (script or REPL), not through the SPA
   (nothing renders this field yet).
2. `stage_gate_passed("intake", …)` and `stage_gate_passed("release_readiness", …)` both return
   `True` unconditionally (empty signer lists) — a one-line check.
3. `GET` output that includes `request_stages_view()`'s payload carries a `passed` boolean per stage
   alongside the existing `key`/`label`/`gate_question` fields, with no existing key removed or
   renamed.
4. `request_sequence`'s output for a fixture dossier is byte-for-byte identical before and after this
   task (diff the function's return value on the same fixture, same as phase-b/74 `tasks/01`'s own
   Criterion 3 did).
5. `uv run pytest` passes at the recorded baseline count; name any pre-existing failure rather than
   absorbing it.
