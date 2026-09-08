# Spec Plan: The clarifying question is a routed gate

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D16 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** nothing unbuilt. It consumes D10's ratified persona set ([ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md), built 2026-09-06), D12's decision verbs ([ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md), built 2026-09-06) and D15's widened level-1 signer set ([ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5, built 2026-09-07). **Independent of D17** ([phase-d/26](../26-ui-review-and-security-compliance-gates/spec-plan.md)) — either may be built first.
**Governing ADR:** [0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md). **Read it in full before writing anything — §5 is the place this task will look like it may take the more faithful-sounding branch and may not.**
**Status:** `built` · 2026-09-08 · unit D16 · [ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md); VD1–VD11 all verified. Three task files in two sessions (A: `01`+`02`, 2026-09-08; B: `03`, 2026-09-08), **no migration**. Session B: the `planning_question` Inbox card (thread, persona, assignee, round, one answer field per question; `approve` disabled until every answer filled; `recycle` hidden; reject path legible), server-side 422s verified independently against the HTTP routes, `npm run build` exits 0, docs reconciled. Closes [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows **2** and **3** (⬜ since that table was written). pytest `653 passed` (effective baseline; unchanged — frontend/docs only).

---

## Start here

- **What this delivers, in one sentence:** when Feature Planning asks a clarifying question on a
  dossier-bound run, that question reaches a named persona as a `planning_question` approval instead
  of a worker's stdout, and their answer re-invokes planning as a new job.
- **What is genuinely absent today, verified 2026-09-08:**
  1. **Nothing routes the questions.** `FeaturePlanningAgent._parse` already returns
     `FeaturePlanResult(status="needs_clarification", questions=[…])`
     (`agent_core/agents/feature_planning.py:98`), and `cmd_plan` already prints them and finishes
     the run as `pending_clarification` (`agent_core/cli/plan_build.py:339`). No human is told, no
     persona is assigned, and no answer can re-enter the run.
  2. **No question carries a target persona.** Row 2 routes to Product Manager and row 3 to Domain
     Expert; the agent emits one undifferentiated list.
  3. **`planning_question` is reserved and unbuilt.** `docs/product/approval-model.md` carries the
     row — *"Product Manager / Domain Expert · question text + context excerpt · Feeds the answer
     back into planning · ⬜"* — and names the blocker: *"would still need a payload column + screen:
     the agent-side data already exists in `ContextBus`."*
- **What is emphatically NOT absent, and must not be rebuilt.** The re-entry path is built:
  `agent-cli plan --clarifying-answers <file>` reads a file into
  `context.metadata["clarifying_answers"]` (`agent_core/cli/plan_build.py:241`) and the prompt already
  renders it under its own heading (`agent_core/agents/feature_planning.py:67`). The resume-on-approval
  pattern is built twice: `_approve_feature_spec_build_approval` enqueues the next job with argv, and
  `_regenerate_recycled_packet` (`agent_monitoring/api/_helpers.py:3153`) threads a reviewer's free
  text into a stashed `_recycle_action`/`_recycle_argv` and re-enqueues. **A task that finds itself
  writing a new re-invocation mechanism has gone wrong** — copy the one that exists.
- **Read before writing anything:**
  [ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  in full; [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §1/§2; [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §4/§5; [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7; [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
  (any agent rule text you add is **generated** into `SKILL.md`, never hand-written there); this
  spec's **Review Notes**; the task file for the step you are on; and the last two entries of
  [status/direction-wedge.md](../../../../status/direction-wedge.md).
- **Three task files, grouped into two sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md) permits a
  spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` + `02` | none | `01` opens a gate; `02` is the only way to resolve it and resume. **`01` alone ships an approval a human can see and cannot act on, which strands a run** — that is a worse half-built state than a refactor, so the two go together. **`01`'s Evaluation Criteria are verified in full before `02` starts** |
  | **B** | `03` | none | The SPA thread, the round counter and the doc reconcile. Separate because it depends on the real payload shape `01`+`02` settle, and because rendering an answer form before the 422 rule exists invites a UI that submits empty answers |

  **The group is the session unit — do not take more than the group.**
- **No migration anywhere in this spec.** Everything rides `approvals.patch_data`, which already
  carries structured payloads on `cloud_change`, `seam_change`, `drift_check` and S6's auto
  recommendation. **If you reach for `alembic revision` in any task here, stop and report it.**
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before your
  first edit. D14 closed at **653 passed, 12 skipped** (2026-09-07). If yours differs, say so before
  starting rather than absorbing it.
- **Out of scope, named so a task does not drift into it:**
  - **Any change to `agent_core/orchestrator.py`.** No suspended-job state, no resume cursor, no
    mid-run channel, no "what runs next" resolver. `JobWorkerPool._run_job` stays
    `subprocess.Popen(["agent-cli", <action>, *argv])`. ADR 0108 §5 rejects this on the record and
    ADR 0104 §8 rejected the layer it belongs to one week earlier. **This is the single most likely
    drift in this spec.**
  - **A seventh packet type.** The six are frozen (ADR 0099 §3); `packet_types.py` and
    `verify_packet_wiring()` are not edited by any task here (ADR 0108 §8).
  - **Making the general, non-dossier planning path persona-gated.** ADR 0022's explicitly separate
    decision; ADR 0108 §7. The headless `agent-cli plan` behaviour is unchanged and criterion-tested.
  - **A cap, timeout or auto-abandon on clarification rounds** (VD8, ADR 0039).
  - **Extending tier-3 auto coverage** (ADR 0053 §3) to this gate (VD10).
  - **Touching the admission boundary.** No task calls, wraps or bypasses `require_admitted_packet`
    or `_admit_ratified_set`.
  - **A new mandatory human stop.** ADR 0094 §7's two are preserved, not raised (VD7).
  - **Hand-writing agent behaviour into a `SKILL.md`.** ADR 0106: rules are authored in the agent
    module and rendered by `scripts/render_agent_rules.py`.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-questions-carry-a-persona-and-open-a-gate.md) — Feature Planning tags each question with a target persona; `cmd_plan` opens one `planning_question` approval per persona on a dossier-bound run, with the replay argv stashed and the fallback assignment chain | none |
| [`02`](tasks/02-the-answer-resolves-the-gate-and-re-invokes-planning.md) — `approve` carries an `answers` payload (422 without it); `recycle` refused; the reject path; planning re-enqueued when the last `planning_question` on the run resolves | none |
| [`03`](tasks/03-the-question-thread-in-the-spa.md) — the question/answer thread on the Approvals inbox and the Dossier page, the round counter, and every doc section reconciled | none |

---

## Verified Decisions

All closed 2026-09-08 with the user, in session. **A task file states these; it never re-opens one as
a fork.**

| # | Decision |
|---|---|
| **VD1** | **The clarifying question is a post-hoc routed gate, not a mid-run pause.** The agent runs to completion, its questions become a routed approval, and the answer re-invokes planning as a **new job**. The orchestrator does not learn to suspend or resume a live subprocess ([ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §5). The alternative was named, costed and rejected: a resumable-job state in two backends, a cursor, and a second "what runs next" decision site — the resolver ADR 0104 §8 refused — bought to preserve a process object no human and no artifact can observe. |
| **VD2** | **One `planning_question` approval per target persona.** Not one carrying every question (`approvals.persona` and `assigned_to` would be inaccurate for half the content, against [personas.md](../../../../product/personas.md)'s "no decision routes to a generic approver"), and not one per question (four questions, four gates). |
| **VD3** | **Feature Planning tags each question with the persona it is for**, and that is routing, not oversight reduction. The distinction from [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §1 (the work kind is human-set, never derived) is exact: the kind decides *whether and by whom* work is reviewed; a question's tag decides only *who reads a question being asked either way*. A mis-route is visible and cheap. |
| **VD4** | **The assignment chain is the one that already exists**: the ratified persona's claim → an eligible `level_1_decision` signer (`architect · product_manager · tech_lead`) → unassigned, resolved by an org admin as tier-1b substitute. A question with no possible answerer is a stall, and under ADR 0100 §5 a persona outside the ratified set owes nothing — so without the chain, a feature ratifying neither PM nor Domain Expert would produce questions nobody could ever resolve. |
| **VD5** | **The answer arrives as an `answers` payload on `approve`**, stored on `patch_data.answers`. `approve` on a `planning_question` **with no answers is a 422**. [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1's `conditions` free-text is the precedent that a verb may carry text. **Rejected:** overloading `approve_with_conditions`'s `conditions` array (its documented meaning is "nothing verifies a condition", not "the input the agent re-runs on"), and a separate answers route (two round-trips and a partially-answered third state). |
| **VD6** | **Planning re-enqueues when the LAST pending `planning_question` on the run resolves**, from argv stashed on the approval — the same shape `_regenerate_recycled_packet` uses. Waiting for the last one mirrors `_maybe_open_closing_gate`'s existing "no persona gate is still pending" condition. |
| **VD7** | **No third mandatory touchpoint.** The gate opens only when the agent actually asks; a planning run that produces a spec opens none. [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's two unconditional stops are unchanged. |
| **VD8** | **Rounds are surfaced, never bounded.** Each approval carries which round it is and the SPA shows it. No cap, no auto-abandon — a counter that governs behaviour is what [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) rejected. A human who judges it is going nowhere uses `kill`. |
| **VD9** | **Dossier-scoped.** The gate opens only for a run carrying `--dossier-id`. A headless or CI `agent-cli plan` keeps printing its questions and exiting 0, byte-for-byte as today ([ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §2, [ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s scoping). |
| **VD10** | **Tier-3 auto coverage does not reach this gate.** [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §3 names three gate types and this is not one; extending it needs an ADR amending 0053. A model answering a clarifying question on a human's behalf is a materially different act from a model ratifying an artifact, which is why it is not a one-line addition. Recorded as a deferral, not an omission. |
| **VD11** | **`recycle` is refused (422) on `planning_question`**, following the precedent already set for `repo_handoff` and `feature_intent`: re-running the producer with no new input just re-asks the same question. The other five verbs work — `approve` (with answers), `approve_with_conditions`, `reject` (the reason becomes the answer of record and planning re-runs with it), `hold`, `kill`. |

---

## Review Notes

**Read these now, not at review time.** Each is a regression that passes a naive reading of the
success criteria.

1. **The orchestrator is the drift, and it will look like the honest implementation.** The table's
   own wording — *"during Feature Planning"* — reads like a mid-run pause, and a task that adds a
   `paused` job status or a resume cursor will feel more faithful. It is VD1's rejected branch and
   ADR 0104 §8's rejected layer. **A reviewer greps the diff for `agent_core/orchestrator.py` and
   fails the task if it appears.**
2. **The headless path must be verified as *unchanged*, not merely as "still works".** A run with no
   `--dossier-id` that asks questions must still print them, finish `pending_clarification`, and exit
   **0** — no approval, no error, no new stderr. This is the case CI and every non-dossier caller
   exercise, and it is the first thing to verify, not the last (VD9).
3. **A question with no answerer must never be possible.** The fallback chain (VD4) has three links
   and all three must be exercised: ratified persona claimed; ratified persona *unclaimed*; persona
   not in the ratified set at all. A criterion that only tests the happy path has verified nothing —
   the second and third links are the ones that fire on a real dependency-bump dossier.
4. **`approve` with no answers must be a 422, not a silent success.** The failure this prevents is
   the worst one available here: the gate resolves, planning re-runs with an empty answers file, the
   agent asks the same questions again, and the loop looks like the agent malfunctioning rather than
   the API accepting a meaningless approval.
5. **The resume must fire on the LAST gate, not the first** (VD6). A run with a PM question and a
   Domain Expert question that re-enqueues planning when the PM answers has thrown away the Domain
   Expert's answer and will ask again. Verify with a two-persona run, resolving them in both orders.
6. **The persona tag must survive a model that ignores it.** `compute_required_personas` already
   drops out-of-vocabulary personas with a warning (`product_understanding.py:441`); the question
   parser needs the same discipline — an untagged or bogus-tagged question is routed by the VD4
   fallback, never dropped and never silently assigned to whoever came first in a dict.
7. **Agent rule text is generated, never hand-written into a `SKILL.md`** ([ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md),
   D14, built 2026-09-07). If `feature_planning.py`'s `SHARED_RULES` changes, run
   `scripts/render_agent_rules.py --write` and confirm `--check` exits 0. A hand-edited block passes
   every test in this spec and fails the Stop hook.
8. **`patch_data` is load-bearing for resume, and this gate adds a second consumer of it.** S6 already
   writes `{auto: true, …}` there and D12 reads `_recycle_action`/`_recycle_argv` off a packet. Keep
   the `planning_question` payload keys distinct and namespaced; a collision is silent and only
   surfaces as a wrong replay.
9. **The reject path must be defined and tested**, per `approval-model.md`'s own rule 5. `reject`
   with a reason re-runs planning with that reason as the answer of record — it does not kill the
   run. `kill` is what abandons it. A task that leaves `reject` as "the run dies" has repeated the
   omission that ADR 0013 was written to fix.
