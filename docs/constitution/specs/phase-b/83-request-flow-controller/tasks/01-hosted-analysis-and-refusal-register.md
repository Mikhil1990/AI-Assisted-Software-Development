# Task 01 — hosted planning runs Analysis first; every request refusal in the reader's register

**Spec:** [phase-b/83](../spec-plan.md) · ADR 0221 §2–§3 · VD5–VD8 · session A · no migration

## ⚠️ Before you start

- ADR 0217 §3 is decided. This task wires it to the hosted entry point; it does not reopen it.
  `full` stays for `plan` runs outside a request (VD5).
- **Stuck requests are not repaired** (VD6, statement #52): no re-run job, no migration, no change
  to §12's Send back.
- Do not touch `stage_gate_passed`'s layer order, the four question-flush points, or
  `REQUEST_STAGES` (spec phase-b/82, verified intact 2026-09-27).
- The refusal wording is a fixed map. **No model call** anywhere in this task.
- No new tests (K7). No `pytest` run unless the owner asks. No commit or push: a push deploys (K8).
- This is the first hosted run of the Analysis → §12 → Design chain (Review Note 1). If a step needs
  a product call, stop and raise it.

## Steps

1. **Enumerate the refusal scope (VD7).** List every `HTTPException(status_code=403|409)` raised by
   the five routes VD7 names, plus every `DossierGateForbidden` / `ValueError` message those routes
   surface through `str(exc)`, excluding input-shape errors. Trace the `str(exc)` ones through their
   helpers in `_helpers.py`. Write the list, one row per message (current text | raise site | new
   key), into this spec's Verified Decisions under a dated **VD7 list** heading **before** editing
   any code.
2. **The map.** In `agent_monitoring/personas.py`, add `REQUEST_REFUSALS` (one entry per VD7-list
   row, each with a `tech` and a `plain` wording) and `refusal_text(key, persona)` (`tech` iff
   `persona in TECHNICAL_PERSONAS`). Add an import-time check that raises when any entry lacks either
   wording or has an empty one.
   Wording rules (C12 / ADR 0218 §7):
   - `plain`: says what is missing and what happens next, in outcome words. No code identifiers,
     field or table names, section numbers alone, or "artifact". Example for §12: "The requirements
     and what counts as done haven't been written yet — you can sign once they are."
   - `tech`: precise, and may name the section and the missing input.
   - Both: one sentence, at most 20 words.
3. **Wire it.** Every VD7-list raise site returns `refusal_text(<key>, <the gate's or section's
   persona>)`. Where a helper raises `ValueError(str)`, the helper raises with the key's text for the
   persona it already has in scope. Do not add a new exception class unless the persona is genuinely
   not in scope, and then say so in the log. Delete `SECTION_ARTIFACT_MISSING_REASON` and its one
   reader at `_app.py:~5507`.
4. **Hosted planning runs Analysis (VD5).** In `cmd_level_2`, change `planning_phase="full"` to
   `planning_phase="analysis"`. Follow the analysis branch of `_run_feature_planning` through the
   hosted DB-direct submit path (`analysis_only=True`, `plan_build.py:~436`). Confirm by reading that
   it writes a `feature_spec` packet with non-empty `acceptance_criteria` and opens no
   `feature_spec_build` gate.
5. **The Design enqueue names its repo (VD8).** In the §12 ratify handler (`_app.py:~5550`), add
   `"--repo-connection-id", (packet.get("repo_connection_ids") or [None])[0]` to the `plan --phase
   design` argv when that value is non-empty. When it is empty, log it and enqueue nothing — never let
   Design run on `/app`. Confirm by reading that the worker supplies `args.org_id` for `plan` jobs, as
   `cmd_plan`'s `per_run_checkout(args.org_id, …)` needs it. If it does not, add `--org-id` the same way.
6. **Docs.** Append the dated reconcile the `docs_sync` hook names. Update `map/` rows for the
   `level-2` flow (it now runs Analysis) and the §12 → Design job argv. Append one implementation-log entry.

## Evaluation Criteria

1. `grep -rn "SECTION_ARTIFACT_MISSING_REASON" agent_monitoring/ agent_core/` → 0 hits.
2. `grep -n 'planning_phase="full"' agent_core/cli/plan_build.py` → 0 hits inside `cmd_level_2`.
   Paste the `cmd_level_2` call showing `planning_phase="analysis"`.
3. `uv run python -c "from agent_monitoring.personas import REQUEST_REFUSALS, refusal_text; print(len(REQUEST_REFUSALS)); print(refusal_text('<the §12 key>', 'domain_expert')); print(refusal_text('<the §12 key>', 'tech_lead'))"`
   prints a count equal to the VD7 list's row count, then two different sentences, each ≤ 20 words.
   The first contains none of `acceptance`, `artifact`, `packet`, `§`.
4. The import-time check fires: temporarily blanking one `plain` value makes
   `uv run python -c "import agent_monitoring.personas"` exit non-zero. Revert, and paste both outputs.
5. For every VD7-list row, `grep -n "<its old literal text>" agent_monitoring/` → 0 hits, as a table
   of old text | hits. Each row's raise site is shown calling `refusal_text`.
6. `grep -n '"--phase", "design"' -A4 agent_monitoring/api/_app.py` shows `--repo-connection-id` in
   the same argv list.
7. `python -m py_compile agent_monitoring/personas.py agent_monitoring/api/_app.py agent_monitoring/api/_helpers.py agent_core/cli/plan_build.py`
   exits 0. `uv run python -c "import agent_monitoring.api._app, agent_core.cli"` exits 0.
8. The spec's invariant greps are still empty or unchanged: `SIGNOFF_STEPS|DEFAULT_SIGNOFF_ORDER|_REQUEST_SECTIONS` → 0;
   `"signers": []` in `_helpers.py` → exactly 2.
   `uv run python scripts/spec_status_rollup.py --check` exits 0.
9. **Owed, named individually if not run:** a local or hosted walk of a new request from scope agreed
   → Analysis → §12 signed → Design job runs on the connection's clone (job log shows the clone path,
   not `/app`) → §11 appears.
