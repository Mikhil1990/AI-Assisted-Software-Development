# tasks/03 (session B) — constraints and ux_intent from both producers, opened onto the gate, and the 409

**Stream `agent-context`. No migration.** Touches `agent_core/agents/product_understanding.py`,
`agent_core/cli/dossier.py`, `agent_core/agents/feature_planning.py`, `agent_core/cli/plan_build.py`,
`agent_monitoring/api/_helpers.py`. **Depends on session A having shipped** — this extends the same
two producer calls session A already touched.

## ⚠️ Before you start

- Read the spec's VD5–VD7, VD14 and Review Notes 1, 2, 4, 7. ADR 0212 §1 and §3 in full.
- Read `_open_persona_gate` (`_helpers.py:4373-4396`) — `test_coverage`'s `build_evidence`/`test_plan`
  attach pattern is what `constraints`/`ux_intent` copy.
- Read `approve_approval` (`_helpers.py:5243-5280`) — the owner check at `:5254-5256` is where the
  new empty-gate check goes, right after it, before the type dispatch.
- Confirm the route wraps `ValueError` as 409 already (`_app.py:4251`) — no new exception type needed.
- Record the test baseline. Do not add tests (K7).

## Steps

1. Add `constraints` and `ux_intent` as a fourth and fifth independent output half on
   `compute_required_personas`, same drop-unsourced rule as `terms`. Store both in dossier meta via
   `_compute_and_store_required_personas`.
2. Add `## Constraints` and `## UX intent` to Feature Planning's Format B, same parse-and-carry
   pattern as `## Terms`; `plan_build.py` gains the two optional payload keys.
3. In `_open_persona_gate`, when `gate_type in ("security_review", UX_INTENT_GATE)`, read the
   matching key from dossier meta and set it as `extra_patch_data`, the same way `test_coverage`
   already does for `build_evidence`.
4. In `approve_approval`, right after the existing owner check, add one shared emptiness check for
   every gate type except `level_1_decision` and the "as today" row
   (`cloud_change`/`seam_change`/`drift_check`/`planning_question`/`code_correction_patch`): for
   `security_review`/`ux_intent`, empty list; for `policy_guardrail`, candidate missing/unparseable;
   for `profile_ratification`, `target_versions` empty. On empty, `raise ValueError("nothing to
   approve yet — <producer> produces it")`. This check runs only in `approve_approval`, never in a
   reject/send-back path.

## Evaluation Criteria

Scratch script, fake `LLMClient`s, temp DB.

1. `uv run pytest` identical before/after.
2. A malformed `constraints`/`ux_intent` half in a `compute_required_personas` reply still returns a
   good persona set, brief and terms.
3. A `security_review` gate opened with a stored constraints list of 1 sourced entry → its
   `patch_data` carries it; approving a `security_review` gate opened with an **empty** list → 409
   with "nothing to approve yet"; rejecting the same gate → 200.
4. Same for `ux_intent`.
5. `policy_guardrail`/`profile_ratification` approve still succeeds normally when their existing
   producer-stored data is present (no regression — their emptiness case is theoretical, verify the
   check does not false-positive on real data).
6. `level_1_decision` and `cloud_change` approve are unaffected by the new check (no 409 introduced).
7. `git diff --stat` matches this task's Touches list.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (steps, criteria + signals,
test counts, files, where tasks/04 starts). Update `map/` rows the `docs_sync` hook names. Do not
flip the spec Status line.
