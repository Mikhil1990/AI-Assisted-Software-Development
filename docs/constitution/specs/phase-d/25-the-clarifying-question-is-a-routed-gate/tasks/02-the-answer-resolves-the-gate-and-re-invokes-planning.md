# Task 02 — The answer resolves the gate and re-invokes planning

**Spec:** [The clarifying question is a routed gate](../spec-plan.md) · unit **D16** · session **A** (with `01`)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- **`tasks/01` must be built and every one of its twelve Evaluation Criteria verified**, with real
  output, before this task starts. This task resolves the gate `01` opens; it creates none.
- Read [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §3, §5, §6, §9 **in full**; [ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §1/§2 (the six verbs, and what `recycle` refuses and why);
  [ADR 0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md);
  and the spec's **VD1, VD5, VD6, VD8, VD10, VD11** and **Review Notes 1, 4, 5, 8, 9**.
- **Read these before writing:** `agent_monitoring/api/_helpers.py` —
  `LEGAL_DECISIONS` / `_REASON_REQUIRED_DECISIONS` (line ~3093–3104), the decision dispatch
  (line ~3236–3250), `_resolve_recycle_packet_id` (line ~3113) and `_regenerate_recycled_packet`
  (line ~3153, **the shape this task copies for the re-enqueue**), `_approve_feature_spec_build_approval`
  (the approve-causes-the-next-thing pattern), `enqueue_job`, and `_maybe_open_closing_gate`'s
  "no persona gate is still pending" check (line ~2300) — **that is the shape for VD6's
  wait-for-the-last-one**, reuse it rather than inventing a second one.
- **This task is the only place the run resumes.** There is one enforcement site and one re-enqueue,
  hosted-side, in the approval handler. Do not add a second one in the runtime.

## Steps

1. **The resolve request gains an optional `answers` payload** for `planning_question`, stored on
   `patch_data.answers` alongside the questions `tasks/01` wrote. Keep it namespaced (Review Note 8).
   Record who answered and when, from the resolving `Identity` — `resolved_by` already carries the
   person, and the answers must be attributable next to the questions they answer.
2. **`approve` on a `planning_question` with no answers is a 422** (VD5, Review Note 4). The message
   names the gate type and says an answer is required. **Not a silent success and not a default empty
   answer file** — that would re-run planning with nothing new and the agent would ask again, which
   reads as the agent malfunctioning rather than the API accepting a meaningless approval.
3. **`recycle` on a `planning_question` is a 422** (VD11), following the precedent already set for
   `repo_handoff` and `feature_intent`. Re-running the producer with no new input re-asks the same
   question. The message says so and points at `approve` (with answers) or `kill`.
4. **`reject` re-runs planning with the reason as the answer of record** (Review Note 9,
   `approval-model.md` rule 5). `reason` is already mandatory on `reject`. It does **not** kill the
   run — `kill` is what abandons it, and `hold` leaves the gate queued and ageing, both unchanged.
   `approve_with_conditions` behaves as `approve` and its conditions ride along as they do everywhere
   else.
5. **The re-invoke fires only when the LAST pending `planning_question` on that run resolves**
   (VD6, Review Note 5). Mirror `_maybe_open_closing_gate`'s condition: if any `planning_question` on
   the same `run_id` is still `pending`, do nothing and return.
6. **Writing the answers and re-enqueuing.** Collect every resolved `planning_question` on the run,
   render its questions and answers into the text file `--clarifying-answers` already reads, and
   `enqueue_job` the stashed replay argv plus `--clarifying-answers <path>`.
   - **Use the stashed argv from `tasks/01`. Never reconstruct it.** If it is missing, raise with a
     message naming the approval — `_regenerate_recycled_packet` already refuses rather than guess
     when `_recycle_argv` is absent, and this follows it.
   - The answers file must reach the runtime the way the recycle payload does; do not invent a second
     transport.
7. **The round number carries forward** (VD8). The re-invoked run's next `needs_clarification`, if
   any, opens round *n+1* — `tasks/01` step 5 already reads it, this step must make sure it is
   readable. **No cap, no timeout, no auto-abandon.**
8. **Nothing in `agent_core/orchestrator.py` changes** (VD1, Review Note 1). The re-invoke is a new
   queued job, which the existing worker picks up unmodified.

## Evaluation Criteria

1. **The answer lands on the approval.** `POST` the approve with an `answers` payload for one
   `planning_question`. Paste `GET /api/approvals/{id}` showing `patch_data` carrying the questions
   **and** the matching answers, plus who answered.
2. **`approve` without answers is a 422.** Paste the request and the response body — the status is
   **422** and the message names the gate type. Confirm the approval is **still pending** afterwards
   (paste the row).
3. **`recycle` is a 422** (VD11). Paste the request and response. Then confirm `recycle` still works
   on a `feature_spec` packet gate exactly as before — paste that call's success — so the refusal is
   scoped to this type and not a regression of D12.
4. **The other four verbs behave.** Paste one call each: `approve_with_conditions` (resolves, carries
   conditions), `reject` with a reason (resolves; the reason is recorded as the answer of record),
   `hold` (row stays `pending` and ageing), `kill` (resolves; **no** planning job enqueued). Paste
   the `jobs` table after `kill` showing no new `plan` row.
5. **The resume fires on the LAST gate, in both orders** (Review Note 5). A run with a
   `product_manager` gate and a `domain_expert` gate:
   (a) resolve PM first ⇒ **no** job enqueued (paste the empty `jobs` delta), then resolve DE ⇒ one
   `plan` job enqueued;
   (b) repeat with the order reversed and show the same result.
   Paste the enqueued job's argv in both cases showing it carries `--clarifying-answers`.
6. **Both personas' answers reach the file.** Paste the contents of the answers file the enqueued job
   points at — it contains the PM questions with their answers **and** the Domain Expert questions
   with theirs. A file containing only the last-resolved persona's answers is criterion 5's failure
   wearing a passing status code.
7. **The replay argv is used verbatim.** Paste the enqueued job's argv beside the argv stashed by
   `tasks/01` criterion 7 — identical, plus `--clarifying-answers`. Then delete the stashed argv from
   a test approval and show the resolve **raises** naming that approval rather than guessing.
8. **The round increments and is unbounded** (VD8). Drive the re-invoked run to ask again; paste the
   new approval's round (**2**). Then `grep -rn` the diff for any cap, max-round or timeout constant
   ⇒ none. Paste the grep.
9. **A rejected question re-runs planning, it does not kill the run.** Paste the `jobs` row enqueued
   after a `reject`, and the run's status — the run is not left dead.
10. **The orchestrator is untouched** (Review Note 1). `git diff --stat -- agent_core/orchestrator.py`
    ⇒ empty. Paste it.
11. **The headless path still has no gate to resolve.** Re-run `tasks/01` criterion 4 unchanged and
    paste exit **0** with zero `planning_question` rows — this task must not have made
    `--dossier-id` effectively required.
12. **Test suite.** `uv run pytest` — report the real count against `tasks/01`'s closing count. No
    new tests (K7).
