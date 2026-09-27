# Task 01 — wire the build chain's own signals into Implementation, Verification and Release readiness

**Spec:** [phase-b/78](../spec-plan.md) · **Unit:** U35 · **Request 04, step S5**

## ⚠️ Before you start

- Read the spec plan's **Start here** and **Verified Decisions** in full, and ADR 0216's third
  Review section ("§2's Implementation and Release readiness rows closed for spec S5") — it names
  exactly why the Implementation stage's Tech Lead signer is **not** being built in this task, and
  that is not open for reconsideration here.
- Read `section_artifact_ready` and `stage_gate_passed` (`agent_monitoring/api/_helpers.py:1591-1678`)
  end to end before editing either — this task adds to both, it does not restructure either.
- Read `dossier_merge_gate_ledger` and `_maybe_open_closing_gate` (`_helpers.py:4043-4186`) — this
  task reads both, it never edits either.
- Record the test baseline (`uv sync --extra dev --extra monitoring && uv run pytest`) before your
  first edit.

## Steps

1. **Implementation's PR-must-exist check (VD1).** In `section_artifact_ready`, change the
   `"implementation"` branch from an unconditional `return True` to
   `return bool(dossier.get("pr_url"))`. Update the branch's inline comment: it currently says
   "ui_review already only opens on a UI-touching diff" (true, but no longer the whole story) —
   name both facts (the PR-existence check this task adds, and that `ui_review`'s own conditional
   opening is unrelated and unchanged).

2. **Release readiness's bespoke `stage_gate_passed` branch (VD2, VD3).** Add a branch before the
   generic signer loop:
   ```python
   if stage_key == "release_readiness":
       handoffs = dossier_merge_gate_ledger(conn, org_id, dossier["id"])["handoffs"]
       if any(h["merge_gate_state"] != "decision_recorded" for h in handoffs):
           return False
       run_approvals = [
           a for a in db.list_approvals(conn, org_id)
           if a["run_id"] == dossier.get("primary_run_id") and a["type"] == "feature_scope"
       ]
       closing = run_approvals[1] if len(run_approvals) >= 2 else None
       return closing is not None and closing["status"] != "pending"
   ```
   Match `db.list_approvals`'s actual ordering (`_maybe_open_closing_gate` already assumes
   newest-first elsewhere in this file — verify which index is the *closing* (second-created) gate
   against that function's own `existing_scope` handling before assuming list order; adjust the
   index/sort if `list_approvals`'s order does not put the closing gate at `[1]`). Do not change
   `REQUEST_STAGES["release_readiness"]["signers"]` — it stays `[]` (Evaluation Criterion 4).

3. **Confirm Verification needs no change (VD4).** Do not edit `section_artifact_ready`'s
   `"verification"` branch. Write the fixture/script check called for by Evaluation Criterion 3 and
   record its output in the implementation log — this is verification of existing behavior, not new
   code.

4. **Update the recorded-gap comments.** The `REQUEST_STAGES` block comment
   (`_helpers.py:1428-1448`) and the two inline `# ... S5's job` notes (Implementation's signer list,
   Release readiness's signer list) currently say S5 will "wire" these gaps. Correct them to say
   what actually happened: Implementation's PR-check is wired, its Tech Lead signer is reviewed and
   deliberately deferred (link the ADR's third Review section); Release readiness's two signals are
   read via a bespoke `stage_gate_passed` branch, not via the signer list, which stays empty by
   design (VD2).

## Evaluation Criteria

(verify each against a real signal before moving to the next step — see spec plan for the full text)

1. `section_artifact_ready("implementation", …)` — `False`/`True` before/after `pr_url` is set.
2. `stage_gate_passed("release_readiness", …)` — `False` while unresolved, `True` once every live
   repo's decision is recorded (approved or rejected) and the closing gate is resolved (approved or
   rejected/killed), including the zero-handoff case.
3. `stage_gate_passed("verification", …)` confirmed already build-order-correct (no code change).
4. `grep -n "signers: \[\]" agent_monitoring/api/_helpers.py` — Release readiness's list unchanged.
5. `uv run pytest` at the recorded baseline count; name any pre-existing failure.
