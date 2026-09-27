# Task 02 — left/live lock, right absence, the Implementation line, and register widening

**Spec:** [phase-b/79](../spec-plan.md) · **Unit:** U36 · **Request:** 04, step S6
**Depends on:** `tasks/01` (every question now carries a resolved `target_stage`)

## ⚠️ Before you start

- Read the spec plan's **Verified Decisions VD3–VD6, VD8** and **Review Notes** in full — the storage
  shape, the single collapsed guard, and the Implementation-line attachment point are decided.
- Confirm `tasks/01`'s Evaluation Criteria all still pass before starting (its `target_stage` field is
  this task's only input).
- Record the test baseline again if it changed after `tasks/01`.
- `REQUEST_STAGES`'s own key order (`agent_monitoring/api/_helpers.py:1454`) IS the stage order — do
  not add a second ordinal table. Use `list(REQUEST_STAGES).index(key)` wherever an index is needed.
- The left-lock and live-block rules are **one guard**, not two (VD4) — do not implement them as
  separate code paths that could drift apart.

## Steps

1. **Add the `pending_stage_questions` dossier-meta queue (VD3).** One list per `target_stage` key
   inside the existing free-form meta blob (`merge_dossier_meta`, `agent_monitoring/api/_helpers.py`),
   alongside `intake_question_error` etc. Each entry carries everything
   `_open_planning_question_gates` needs to open later: `questions` (the persona-grouped list),
   `replay_action`, `replay_argv`, `stage` (producing mechanism), `asked_by`.
2. **Branch at every caller of `_open_planning_question_gates`** (the intake path `dossier.py:463-482`,
   `plan_submissions.submit_plan`'s `questions` branch): before opening, split the incoming questions
   by whether their `target_stage` is already live (per the dossier's current `request_sequence`) or
   in the past — open those now, exactly as today — versus strictly in the future — queue those via
   step 1 instead of calling `_open_planning_question_gates` for them. "Live or past" for a question
   means: the question's own `target_stage` is `<=` the dossier's current live stage in
   `REQUEST_STAGES` order (a question about a stage that already resolved is still "left," per §2 —
   it still opens now, it just also locks, which step 3 handles).
3. **Extend `_open_next_sequence_step`** (`_helpers.py:4761`) to flush the newly-computed live stage's
   `pending_stage_questions` entries — call `_open_planning_question_gates` for each, then clear them
   from the queue — after (not instead of) its existing signer-gate-opening logic. This is the one
   choke point; do not add a second flush site.
4. **Prepend the collapsed left/live guard to `stage_gate_passed`** (`_helpers.py:1662`, VD4): before
   its existing `release_readiness` branch and its generic signer loop, read every **pending**
   `planning_question` approval on this dossier (`db.find_planning_question_approvals`); if any
   carries a `target_stage` whose index is `<=` the stage being asked about, return `False`
   immediately. Resolved (approved/rejected) rows never block — only pending ones.
5. **Append the answer to the earlier stage's handover on resolution** — confirm (do not rebuild) that
   the existing answer-appends-to-brief path (ADR 0198, already wired through `submit_plan`'s replay/
   append branch) already fires for a `planning_question` answered after its `target_stage`'s own
   gate has passed; if it does not already cover this case, extend it minimally to append rather than
   silently drop. Do **not** build a "changed after signing" stale flag (VD5 defers it — no reader
   exists yet).
6. **Add the Implementation-line refusal to `cmd_build`** (`agent_core/cli/plan_build.py:854-872`,
   VD6): immediately after the existing `require_admitted_packet` check, when `args.dossier_id` is
   set, read every pending `planning_question` on that dossier; if any has `target_stage` in
   `{intake, triage, analysis, design}` (strictly before `"implementation"` in `REQUEST_STAGES`
   order), print a `PacketAdmissionError`-shaped refusal and return `1` before anything else runs. A
   pending question tagged `verification` or `release_readiness` must **not** block the build.
7. **Wire the persona register into the four sections' drafting prompts (VD8).** For the prompt that
   drafts dossier section `01` (business_stakeholder), `03` (product_manager), `11` (tech_lead), `12`
   (domain_expert), include that section's owning persona's `PERSONA_QUESTION_REGISTER` entry
   (`agent_monitoring/personas.py:182-248`) as framing context, rendered the same
   `ast.literal_eval`-extractable way `GATE_QUESTION_RULES_TEXT` already is. Section `10` is out of
   scope (test evidence, not AI-drafted prose).

## Evaluation Criteria

1. A fixture dossier live at `"design"` with a newly-drafted question tagged `target_stage="analysis"`
   opens its `planning_question` gate immediately (it is "left," per §2) — `db.list_approvals` shows
   one new pending row.
2. The same live-at-`"design"` dossier with a newly-drafted question tagged
   `target_stage="verification"` produces **zero** new rows in `db.list_approvals` at draft time —
   confirmed by row count, not by an Inbox-side filter.
3. Advancing that fixture dossier's live stage to `"verification"` (via its normal resolution path)
   triggers `_open_next_sequence_step` to open exactly one `planning_question` approval for the
   previously-queued question, and the queue entry is cleared from dossier meta.
4. With a pending `planning_question` tagged `target_stage="analysis"` on a fixture dossier,
   `stage_gate_passed("analysis", …)`, `stage_gate_passed("design", …)` and
   `stage_gate_passed("verification", …)` all return `False`; resolving that question (approve or
   reject) returns each to its otherwise-computed value, with no other stage affected.
5. A pending `planning_question` tagged `target_stage="design"` does not block
   `stage_gate_passed("triage", …)` (design is after triage, not before or at it) — the guard is
   directional, not "any pending question blocks everything."
6. `cmd_build` on a fixture dossier with a pending `planning_question` tagged `target_stage="design"`
   exits non-zero with a `PacketAdmissionError`-shaped message and writes no run record; the same
   dossier with only a `target_stage="verification"` question pending, or none pending, proceeds to
   its existing admission check unchanged.
7. The rendered prompt text for each of sections `01`, `03`, `11`, `12`'s drafting call contains that
   section's owning persona's `PERSONA_QUESTION_REGISTER` sentence — a fixture/script check per
   section, not a manual read.
8. `uv run pytest` passes at the recorded baseline count plus any new fixtures; any pre-existing
   failure is named, not silently absorbed.
