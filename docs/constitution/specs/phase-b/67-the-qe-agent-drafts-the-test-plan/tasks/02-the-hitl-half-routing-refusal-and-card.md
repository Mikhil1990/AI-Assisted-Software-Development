# Task 02 — The HITL half: the routing row, the auto refusal, and the card (session B)

**Spec:** [phase-b/67](../spec-plan.md) · **ADR:** [0201](../../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §1–§2, [ADR 0200](../../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) §1 (drafting-only) · **Depends on:** `tasks/01` verified in full — its packet (`produced_by='qe'`), its failure marker and its brief append are this task's inputs · **Migration:** none

## ⚠️ Before you start

Read, in this order:

1. **ADR 0201 in full.** Two settled decisions this task implements — neither is a fork:
   - **Auto coverage never approves a model-drafted test plan** (§2). The refusal is the ADR 0198
     §3 shape — a visible skip with its reason, the gate left `pending`, the job exiting without
     resolving. It keys on **the packet's stored producer identity** (`produced_by='qe'`) — not on
     a new flag, not on a backfill (Review Note 4: existing rows without the identity are left as
     stored; no migration anywhere in this spec).
   - **Fail-open stays fail-open.** This task renders the marker; it does not promote it to a
     block, an owed-evidence ritual, or a new pending state (ADR 0188 §3 was considered and
     rejected — do not re-take it here).
2. The spec's §Verified Decisions VD6–VD9 and §Review Notes 3 and 5 (the marker renders where the
   human actually looks; the routing row is keyed by **stage**, not approval type).
3. The code you are changing: `agent_monitoring/personas.py` (`GATE_QUESTION_ROUTING` — read the
   existing rows' shape first), `agent_core/cli/dossier.py::cmd_auto_persona_decision` (the
   pending-question refusal your refusal sits beside, byte-for-byte the same posture), and the
   `test_coverage` card render path in `agent_monitoring/api/_helpers.py` (the payload composer)
   + the SPA card component (ADR 0113 §4's one-card rule — find it via the existing
   `BaselineArtifact` / evidence rendering, never a persona-keyed branch).
4. **Test baseline:** session A's recorded count (`691 passed, 12 skipped` unless the log says
   otherwise). **No new tests** (K7).

## Steps

1. **The routing row** — `agent_monitoring/personas.py::GATE_QUESTION_ROUTING` gains the row
   phase-b/66 parked for this spec (VD6): the QE producer's stage key (the stage the drafting call
   runs under — match how `cmd_build`'s stage is already named by the existing rows, Review Note 5)
   → `test_adequacy` → `qa_test_owner`. One row in one module; the parser and the rendered rules
   read it automatically (ADR 0197 §5 — no second vocabulary list anywhere). No other producer's
   rows are pre-written.
2. **The auto refusal** — beside ADR 0198 §3's pending-question check in
   `cmd_auto_persona_decision`: when the persona is `qa_test_owner`, the gate is `test_coverage`,
   and the dossier's current draft `test_plan` packet has `produced_by == "qe"`, print the skip —
   `{"skipped": "model-drafted test plan awaits its human signer", ...}` — leave the gate
   `pending`, exit without resolving. Fail-closed like the rest of this job: any error reading the
   packet state leaves the gate pending too. Also record the same narrowing where the covered-auto
   roster is documented (ADR 0053's map rows if the docs_sync hook names them).
3. **The card** — the `test_coverage` gate's payload (and the dossier §10 view that shows the
   marker when no gate exists, Review Note 3) renders, in one card for every viewer (ADR 0113 §4):
   - the packet contents — the `cases` list, the `coverage_notes`, the `plain_summary` (absent
     fields said plainly, never hidden — ADR 0114 §2's rule for an absent summary);
   - the build evidence it already carries (`_test_coverage_build_evidence` — untouched, still the
     same lookup);
   - the composed "what happened so far" log (U15's `_compose_feature_brief_log` — a read-time
     join, never a second composition);
   - the **`test_plan_error` marker** when a draft failed (rendered in the same card body — an
     honest empty state, not an error modal).
   Rendering never changes what is signed: the SPA renders payload fields verbatim; no
   recomputation, no persona-keyed variant, no new route.
4. **Docs reconcile** — `map/05`'s `test_coverage` card-surface row (the four render groups),
   `map/03`'s approvals-table row if the routing row changes the question surface, and
   `docs/product/hitl-decision-model.md` **only if** a HITL row was added (it should not be —
   VD4/VD9: the QE agent opens no gate; its human's gate is the existing `test_coverage` one).

## Evaluation Criteria

Verify each with the real signal; paste outputs into the implementation log.

1. **The routing row admits and rejects correctly.** `uv run python -c "from agent_monitoring.personas import GATE_QUESTION_ROUTING as r; import json; print(json.dumps(r, default=str, indent=1))"` → the new stage row is present, mapping `test_adequacy` → `qa_test_owner` only; a question of a different kind at that stage (e.g. `ux`) is refused `422` by the existing open-time validation — show one accepted and one refused request (or module-level validation call) per phase-b/66 `tasks/01`'s harness.
2. **The auto refusal, as a named command's observable output.** On a seeded dossier with a QE-drafted draft `test_plan` and an enabled `qa_test_owner` delegation: `uv run agent-cli auto-persona-decision --org-id <org> --dossier-id <id> --approval-id <test_coverage gate> --persona qa_test_owner` prints `{"skipped": "model-drafted test plan awaits its human signer", ...}`, exits 0, and the approval row is still `pending` afterward (paste the output and the row). The ADR 0198 §3 pending-question refusal on the same gate still prints its own, different skip when a question is pending instead.
3. **The card payload carries the four groups.** The `test_coverage` gate's (or dossier §10 view's) rendered payload contains: the packet's `cases`/`coverage_notes`/`plain_summary` (with an absent field said plainly), the `build_evidence` object, the composed log entries, and — on a forced-failure dossier from session A's criterion 5 — the `test_plan_error` text. Paste the payload JSON for one signed-packet dossier and one failed-draft dossier.
4. **One card, no persona branches.** `grep -n "persona" <the new/changed card component>` in the SPA shows no viewer-persona conditional added by this task (the one-card rule); the SPA builds (`npx vitest run` unaffected, or the SPA build command the log records — state which you ran).
5. **Nothing else moved.** `uv run pytest` → session A's count unchanged (no new tests, K7); `git status` shows no migration file, no new route family, no new approval type (grep `approvals` type literals for a `qe`-prefixed new type → no matches); `claude plugin validate --strict claude_plugin` still passes (A11).
6. **The close-loop artifacts exist:** the spec's Status line flipped to `built` **only when the
   last criterion is verified**, the phase-b implementation-log entry appended (dated, steps by
   number, criteria by signal, files touched, the user decisions of record — VD5 and VD4's
   drafting-only ruling — named with where they live), and the rollup regenerated
   (`uv run python scripts/spec_status_rollup.py --write`).
