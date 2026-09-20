# tasks/02 — backend: the dossier-scoped clarifying-question registry

**Stream `agent-context`. No migration. No new tests (K7).** Touches
`agent_monitoring/plan_submissions.py` (`_open_planning_question_gates` — the only opener) and
`agent_monitoring/api/_helpers.py` (`_approve_planning_question`, `_reject_planning_question`,
`_maybe_resume_planning`). No SPA change (tasks/03); no level-1 change (tasks/01). A new
`_normalize_question_text` helper lives in `plan_submissions.py` beside the opener — no new module
(A5).

## ⚠️ Before you start

- Read [ADR 0177](../../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
  §3 in full, plus the spec's §Verified Decisions (VD6–VD8) and §Review Notes (notes 3, 4, 6, 7).
  **Closed, not choices:** linking is LLM-free normalized-text equality — a non-match asks again
  (today's behaviour, zero cost); answering a linked question **auto-resolves its open duplicates**
  with the same answers and resolver (VD7); every replay is pre-seeded with the **dossier's** prior
  answers, not just the run's (VD8); ADR 0108's shape is preserved edge to edge — routed approvals,
  answers on `approve`, 422 on empty, uncapped surfaced rounds, `recycle` refused.
- Read `plan_submissions.py::_open_planning_question_gates` (`:53–111`) in full — note the round
  counter already spans the dossier via `find_planning_question_approvals(dossier_id=…)`; the
  registry joins that same dossier-scoped read, not a new one.
- Read `_helpers.py::_approve_planning_question` (`:4153`), `_reject_planning_question` (`:4175`),
  and `_maybe_resume_planning` (`:4198`) in full. Understand the per-**run** resume condition before
  touching anything: Review Note 3 (no double-enqueue) is the trap this task exists to avoid.
- Read the `db.find_planning_question_approvals` implementations in `db_sqlite.py`/`db_postgres.py`
  — you may need its results filtered in the helper, not a widened store seam (A7: if a store
  change is unavoidable, all three files change together).

## Steps

1. **Normalizer.** `_normalize_question_text(text) -> str`: trim, casefold, collapse whitespace,
   strip punctuation. Deterministic, no model, no locale.
2. **Link on open.** In `_open_planning_question_gates`, before creating each persona-grouped
   approval: fetch the dossier's **open** `planning_question` approvals; for each new question,
   find the first open approval carrying an equal normalized question text; when found, write
   `duplicates_approval_id` (and the matching question index) into the new approval's `patch_data`.
   Unlinked questions write nothing new. The round counter, routing and assignment logic are
   untouched.
3. **Auto-resolve on answer.** In `_approve_planning_question`, after recording the answers on the
   answered approval: resolve every open `planning_question` whose `patch_data.duplicates_approval_id`
   names **this** approval (walk the dossier's open set — the link is written on the duplicate and
   points at the answered one), recording the **same** `answers`, the same `resolved_by`, and
   `resolved_via = answered approval id` on each. Mirror the same resolution in
   `_reject_planning_question`'s `reject` path (the reason is the answer of record there). **Do not
   call `_maybe_resume_planning` per resolved sibling** — resolve them, then let the answered
   approval's existing resume call stand; the *siblings'* runs need their own resume evaluation
   exactly once per run, so after the batch resolution evaluate the resume condition for each
   distinct affected `run_id` once (a set, not a loop-with-side-effects).
4. **Pre-seed the replay.** In `_maybe_resume_planning`, the answers file is built from **all
   resolved `planning_question` approvals on the dossier** — the current run's rows plus every
   earlier round's resolved rows, ordered by `created_at`, each line still labelled with its
   persona. Killed runs' unanswered questions contribute nothing; withdrawn/superseded rows
   contribute nothing. The replay argv still comes from the resolved rows of the run being resumed
   (never a sibling's argv — different repo).
5. Confirm the headless path is untouched: a non-dossier `agent-cli plan` never reaches any of this
   (ADR 0108 §7 — the gates only open for dossier-bound runs).
6. Run the verification below; then append the dated `phase-b-implementation-log.md` entry.

## Evaluation Criteria

- `grep -n "_normalize_question_text" agent_monitoring/plan_submissions.py` → **≥ 2 hits** (def +
  use in the opener); the function body contains no model/client import and no network call.
- `grep -n "duplicates_approval_id\|resolved_via" agent_monitoring/plan_submissions.py
  agent_monitoring/api/_helpers.py` → hits in the opener (write) and in both resolvers
  (`_approve_planning_question`, `_reject_planning_question`).
- `grep -n "dossier_id" agent_monitoring/api/_helpers.py` shows `_maybe_resume_planning` (or its
  called helper) resolving the dossier id for the pre-seed walk; its answers-file builder iterates
  the dossier's resolved question rows, not only `run_id`-scoped ones (VD8).
- `grep -rn "client\|LLM\|http" agent_monitoring/plan_submissions.py | grep -i normaliz` → **0
  hits** — the join stays LLM-free (closed constraint).
- `uv sync --extra dev --extra monitoring && uv run pytest` → **all tests pass**; count reported
  against the tasks/01 after-count (level or better; drift reported, never absorbed).
- The duplicate path is demonstrated in the session notes with real rows: two level-2 runs on one
  dossier asking the same normalized question, one `approve` with answers, and the paste showing
  the sibling resolved with the same answers + `resolved_via` — and **exactly one** new level-2 job
  per affected run (no double-enqueue, Review Note 3).

## Close the loop

- One dated entry in **`docs/status/phase-b-implementation-log.md`** naming the stream, the
  before/after pytest counts, files touched, and that tasks/03 closes the spec (SPA + reconcile).
- No `direction-wedge.md` write; no map/workflow edits (tasks/03's set).
