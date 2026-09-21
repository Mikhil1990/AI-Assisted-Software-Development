# Task 01 — The ledger keys and the planning write path

**Spec:** [../spec-plan.md](../spec-plan.md) · **Stream:** `agent-context` · **Session:** A (grouped — this task's criteria are verified in full before tasks/02 starts)

## ⚠️ Before you start

1. Read the spec's §Start here, §Review Notes and §Verified Decisions, and
   [ADR 0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
   in full. The traps are Review Notes 1 (not a second U12), 3 (planning never invents a
   closure) and 7 (`owner_persona` routes nothing).
2. Read `agent_monitoring/packet_types.py` (the frozen registry and its header contract) and the
   payload composition at `agent_core/cli/plan_build.py:504–514` plus the hosted planning side
   that composes `dossier_learnings` (`agent_monitoring/api/_app.py:4514` region) — the two keys
   ride the same composition, not a new one.
3. Record the test baseline before the first edit:
   `uv sync --extra dev --extra monitoring && uv run pytest`. Expected at close-out: **691
   passed** (see the spec's Start here). If yours differs, say so before starting.
4. No migration, no route, no gate, no test (K7). No `map/` edit in this session.

## Steps

1. **Widen the registry.** In `agent_monitoring/packet_types.py`, append
   `"decisions_required"` and `"decisions_verified"` to `feature_spec`'s `optional_fields`,
   after `dossier_learnings`, with a comment naming ADR 0190 §1 and the payload-only rule.
   Nothing else in the `PacketTypeSpec` changes — producer/consumer call sites, subject and
   admission are untouched.
2. **Emit open rows at draft.** Widen planning's structured result with an optional
   `decisions_required` list (`{question, owner_persona, why_blocks}` per row, exactly these
   three keys). In the payload composition, add the key only when the list is non-empty —
   omitted, never `[]`/`null` (VD2). The prompt change that asks planning for the rows is part
   of this step; a model that returns none produces a payload byte-identical to today's.
3. **Move cited rows at re-draft.** When planning re-drafts (a `planning_question` answer's
   replay via `_maybe_resume_planning`, a recycle's regeneration, a re-cut), the composition
   moves each prior open row that the recorded answers settle into `decisions_verified`:
   `{question, answer, closed_by_persona, origin_id}` — the answer verbatim from the cited
   record, `origin_id` the structured reference (the `planning_question` approval id or the
   learning's origin reference). A row with no citable recorded answer **stays in
   `decisions_required` unchanged** (VD3, Review Note 3). The key is added only when non-empty.
4. **Prove admission is untouched.** With a scratch script against a temp DB (delete it after —
   the phase-b/30 precedent), create and sign a `feature_spec` packet whose payload carries both
   keys and confirm the existing admission path accepts it identically to one without them
   (VD7). No admission code changes in this task.

## Evaluation Criteria

- [ ] `uv run python -c "from agent_monitoring.packet_types import get_packet_type_spec as g; print(g('feature_spec').optional_fields)"` prints a tuple ending `..., 'dossier_learnings', 'decisions_required', 'decisions_verified')` — `required_fields` unchanged (`('summary', 'acceptance_criteria')`).
- [ ] `uv run python -c "from agent_monitoring.packet_types import verify_packet_wiring; print(len(verify_packet_wiring()))"` prints `6` (exit 0) — the completeness invariant still resolves every type.
- [ ] The scratch draft run with no open questions produces a `feature_spec` payload whose keys are exactly today's set — neither new key present (VD2, Review Note 5's producer side).
- [ ] The scratch draft run with rows emits `decisions_required` as a list of objects each carrying exactly `question`, `owner_persona`, `why_blocks`.
- [ ] The scratch re-draft with one resolved `planning_question` and one unresolved row emits the resolved row in `decisions_verified` (with `origin_id` = that approval's id, `answer` verbatim from the resolution's stored answers) and leaves the unresolved row in `decisions_required` (VD3, VD4).
- [ ] The scratch admission check admits the both-keys packet exactly as the without-keys packet (VD7) — and `git diff` shows no change under any `admit`/`_admit_ratified_set` code.
- [ ] `grep -rn "dossier_learnings" agent_monitoring/packet_types.py agent_core/cli/plan_build.py` shows this task added no `dossier_learnings` write or key (Review Note 1's producer side).
- [ ] `uv run pytest` exit 0 with the same count as the recorded baseline (no new tests; nothing broken).
