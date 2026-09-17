# Spec Plan: The clarifying question is a routed gate

**Unit:** D16 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-08 · unit D16 · [ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md); VD1–VD11 all verified. Three task files in two sessions (A: `01`+`02`, 2026-09-08; B: `03`, 2026-09-08), **no migration**. Session B: the `planning_question` Inbox card (thread, persona, assignee, round, one answer field per question; `approve` disabled until every answer filled; `recycle` hidden; reject path legible), server-side 422s verified independently against the HTTP routes, `npm run build` exits 0, docs reconciled. Closes [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows **2** and **3** (⬜ since that table was written). pytest `653 passed` (effective baseline; unchanged — frontend/docs only).

---

## Start here

When Feature Planning needs clarification on a dossier‑bound run, the question is routed as a `planning_question` approval to the appropriate persona instead of being printed to stdout. The persona answers via the approval, and the answer payload triggers a new planning job. This replaces the current un‑routed, unanswered question flow, ensuring the run can resume automatically after human input. It preserves the existing resume‑on‑approval pattern without adding a new orchestrator pause.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` + `02` | none | `01` opens a gate; `02` is the only way to resolve it and resume. **`01` alone ships an approval a human can see and cannot act on, which strands a run** — that is a worse half-built state than a refactor, so the two go together. **`01`'s Evaluation Criteria are verified in full before `02` starts** |
  | **B** | `03` | none | The SPA thread, the round counter and the doc reconcile. Separate because it depends on the real payload shape `01`+`02` settle, and because rendering an answer form before the 422 rule exists invites a UI that submits empty answers |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-questions-carry-a-persona-and-open-a-gate.md) — Feature Planning tags each question with a target persona; `cmd_plan` opens one `planning_question` approval per persona on a dossier-bound run, with the replay argv stashed and the fallback assignment chain | none |
| [`02`](tasks/02-the-answer-resolves-the-gate-and-re-invokes-planning.md) — `approve` carries an `answers` payload (422 without it); `recycle` refused; the reject path; planning re-enqueued when the last `planning_question` on the run resolves | none |
| [`03`](tasks/03-the-question-thread-in-the-spa.md) — the question/answer thread on the Approvals inbox and the Dossier page, the round counter, and every doc section reconciled | none |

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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
