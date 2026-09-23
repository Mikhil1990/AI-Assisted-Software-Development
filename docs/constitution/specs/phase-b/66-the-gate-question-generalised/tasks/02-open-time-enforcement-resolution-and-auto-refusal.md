# tasks/02 — Open-time enforcement, resolution semantics, and the auto-coverage refusal

**Unit:** U16 · **Spec:** [../spec-plan.md](../spec-plan.md) · **Session:** A (after `tasks/01`) · **Stream:** `agent-context`
**Governing ADRs:** [0197](../../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§3/§4 · [0198](../../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§1/§2/§3 · [0177](../../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3 · [0195](../../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
§1/§3 (the append contract) · [0053](../../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
(amended by name) · [0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the R19 refusal)

## ⚠️ Before you start

- `tasks/01`'s Evaluation Criteria are **verified in full first** (CLAUDE.md §2's grouping rule) —
  the routing module and the kind tag must exist and parse before enforcement can land.
- Read [ADR 0198](../../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
  in full. The two failure modes are distinct and must stay distinct: a **no-stash question is
  now a legitimate shape** (append + resolve, no job), while a **local-`--repo-path` stash is
  still corruption** (refuse, record the reason, enqueue nothing). Do not merge them back into
  one `ValueError`.
- **No migration, no backfill**: existing rows have no `stage` key — absent means `plan`. Every
  read of `stage` uses the default; nothing rewrites stored rows.
- The brief append rides `db.append_dossier_feature_brief` — the SAME mechanism Session 1 built
  (ADR 0195). A second append path is the drift failure ADR 0066 exists to prevent; do not
  build one.
- The open-time 422 is `HTTPException(status_code=422)` (the `_approve_planning_question`
  precedent), raised from `_open_planning_question_gates` **before** any approval row is created.

## Steps

1. **Open-time validation** (`agent_monitoring/plan_submissions.py::_open_planning_question_gates`):
   - Accept a `stage` parameter (`"plan"` from both `plan` and `level-2` call paths — the
     payload key `stage` written onto every question payload, defaulting to `"plan"`).
   - Before opening any gate: for each question, validate the `(stage, persona, kind)` triple
     against `GATE_QUESTION_ROUTING` — an in-vocabulary persona or kind that the row does not
     admit raises `HTTPException(422)` with the offending triple in the detail. An
     out-of-vocabulary value never reaches here (parse-time degradation already unset it) —
     validate the triple only when both parts are present.
   - The assignment fallback narrows by kind: a persona-unset question whose kind survived
     picks its assignee from the kind's owners' claims at that stage before falling through to
     today's `LEVEL_1_ELIGIBLE_PERSONAS` chain; kind-less questions keep today's chain exactly.
2. **Dedup identity** (`_link_duplicate_questions`): add `stage` to the match — identical is
   now stage + persona + normalized text; everything else (conservative full-group match,
   `duplicates_approval_id` / `duplicates_question_index`, linked-rows-never-targets,
   `resolved_via`) unchanged.
3. **Resolution brief append** (`agent_monitoring/api/_helpers.py`): every `gate_question`
   resolution site (`_approve_planning_question`, `_reject_planning_question`) appends one
   best-effort deterministic entry via `db.append_dossier_feature_brief` — composed from the
   resolution's own strings: stage, persona (or "unassigned"), round, each question and its
   answer (the reject path's answer is the reason), the verb, `resolved_by`. Follow the
   `_record_gate_learning` best-effort shape: a failed append is logged and swallowed, never
   fails the resolution (ADR 0195 §3).
4. **The narrowed stash guard** (`_maybe_resume_planning`): a resolved row with **no** stashed
   replay action contributes its answers to the drain file but does not fail the resume; the
   resume enqueues only when at least one resolved row on the run carries a stash — otherwise
   the resolution stands alone (append-only, §3's record already written). The local
   `--repo-path` refusal keeps its current behaviour verbatim (reason recorded on the trigger
   row, nothing enqueued).
5. **The auto-coverage refusal** (`agent_core/cli/dossier.py::cmd_auto_persona_decision`):
   before the model call, check for a pending `gate_question` on the same dossier targeting the
   same persona — if found, skip visibly (print the skip record naming the pending approval id,
   exit 0, resolve nothing; the gate stays pending for a human). Checked at resolution time,
   not only at enqueue (ADR 0198 §3).
6. **Scratch-verify** (script against a real `TestClient` + real store, deleted after):
   open-time 422 on two fixture triples the row forbids; the `stage` key present with the
   default on a legacy-shaped payload; the brief append landing on approve and on reject with
   the verb and answer recorded; a no-stash resolution resolving with a brief append and
   **no** enqueued job; a local-path stash still refused with the reason recorded; the auto job
   skipping on a pending question and leaving the gate pending.

## Evaluation Criteria

- The scratch script proves, with printed output: **422 raised** on both forbidden triples
  (naming the triple); **no approval row created** in either case (row count before/after).
- A legacy-shaped question payload (no `stage` key) opens with `stage="plan"` recorded and the
  duplicate-link match working across a sibling run (the ADR 0177 mechanics, proven once).
- Approve and reject each land exactly **one** brief append whose text carries the question,
  the answer, the verb and `resolved_by` — and a forced append failure leaves the resolution
  committed (the resolution status is `approved`/`rejected` after the exception is swallowed).
- A no-stash resolution enqueues **zero** jobs (job table count before/after) while a
  stashed-path resolution still replays (existing behaviour proven unchanged); a local-path
  stash records its refusal reason on the approval and enqueues nothing.
- The auto job, run against a dossier with a pending gate question for the same persona,
  prints a skip naming the pending approval id and leaves the gate row `pending`.
- `uv run pytest` exits 0 with the before/after count recorded in the implementation log entry.

## Close the loop

Append **one** dated entry to `docs/status/phase-b-implementation-log.md` — steps, criteria
with signals, test counts, files touched, and exactly where session B starts. One diary entry
per session, never two.
