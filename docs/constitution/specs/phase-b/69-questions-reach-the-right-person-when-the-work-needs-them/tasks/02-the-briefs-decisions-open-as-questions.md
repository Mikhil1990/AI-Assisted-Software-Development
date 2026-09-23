# Task 02 — The brief's "decisions this feature needs" open as routed questions

**Spec:** [phase-b/69](../spec-plan.md) · **ADR:** [0206](../../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) · **Session:** A (second of two) · **Depends on:** `tasks/01` criteria all verified · **Migration:** none

## ⚠️ Before you start

1. **`tasks/01`'s Evaluation Criteria are all verified.** This task relies on the `intake`
   routing row and the register lines in the prompt rules.
2. **Read ADR 0206 in full.** These points are decided and not open for a build session:
   - **There is one question channel.** A brief decision becomes a `planning_question` approval
     through `_open_planning_question_gates`, the only place a gate opens. No second opening path,
     and no list that is rendered but never routed (Review Note 1).
   - **Intake never fails over a question** (VD6, Review Note 3). A broken tag or a 422 routing
     mismatch costs that question, never the brief.
   - **`for:` becomes `persona` plus `kind`.** Old stored briefs keep `for:` and render as stored;
     there is no backfill.
3. Read this spec's VD5, VD6 and VD9 (the `asked_by` key, which intake passes).
4. Read the code this task changes:
   - `agent_core/agents/product_understanding.py`: the brief schema (~line 66), the guidance
     paragraph (~line 93), and the parse (~lines 538–544);
   - `agent_core/cli/dossier.py`: the `set_dossier_feature_brief` call (~line 374);
   - `agent_monitoring/plan_submissions.py::_open_planning_question_gates` (line 96), its
     signature and its routing check.

## Steps

1. **The prompt.** In the persona pass's brief schema, each `decisions_needed` item becomes
   `{"question", "persona", "kind", "blocking", "options"?}`, with `persona|kind` drawn from the
   rendered vocabulary. The guidance paragraph tells the model to word each question in that
   persona's register (the rendered `GATE_QUESTION_RULES_TEXT` lines from `tasks/01`), and to
   leave out any decision a later stage will know better (ADR 0204 §1).
2. **The parse.** Keep `persona`, `kind`, `blocking` (default `true`) and `options`. Degrade an
   out-of-vocabulary persona or kind to unset, as the planning parser does. Never raise.
3. **`asked_by` on the gate opener** (VD9). Give `_open_planning_question_gates` the keyword-only
   parameter `asked_by: Optional[str] = None`, and write it into `patch_data` beside `dossier_id`.
   Pass it from the existing planning callers (the run's `initiated_by` when known, else `None`).
4. **Open at intake** (VD6). In `dossier.py`, right after `set_dossier_feature_brief`, convert
   every `decisions_needed` item that carries both `persona` and `kind` into the question shape
   and call `_open_planning_question_gates(conn, org_id, run_id, dossier_id, questions,
   replay_action=None, replay_argv=None, stage="intake", asked_by=<the dossier's initiated_by or
   None>)` through a lazy import inside the function body (the ADR 0131 edge, already sanctioned in
   map/02). Wrap the call in `try/except Exception`: on any exception, call `merge_dossier_meta`
   with `{"intake_question_error": f"{type(e).__name__}: {e}"}` and carry on. Items with no tag
   stay in the brief and open nothing.
5. **Docs reconcile.** `map/03` (the intake flow now opens gates), `map/02` if the lazy import is
   new to `cli/dossier.py`, and whatever the `docs_sync` hook names.

## Evaluation Criteria

1. **One approval per tagged question.** Run intake on a temp DB with the persona pass stubbed to
   return three decisions: two for `product_manager` and one for `domain_expert`, each with a
   valid kind. Paste the rows showing three `planning_question` approvals, each with
   `stage == "intake"`, assigned by the existing chain, and `patch_data.asked_by` set as in Step 4.
2. **A mismatch costs only the question.** Stub one decision as a business persona with a
   technical kind. The brief is stored (paste `get_dossier_feature_brief`), no approval opens for
   that question, and the dossier meta carries `intake_question_error` naming the mismatch (paste
   it). The intake command exits 0.
3. **No second path.** `grep -rn "create_planning_question_approval" agent_core agent_monitoring |
   grep -v tests/` shows only the existing call inside `_open_planning_question_gates` (and the
   db definitions).
4. **Old briefs still read.** A stored brief whose items carry `for:` loads through
   `get_dossier_feature_brief` unchanged (paste it).
5. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file.
