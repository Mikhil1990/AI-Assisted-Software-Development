# Task 01 — Questions carry a persona, and open a gate

**Spec:** [The clarifying question is a routed gate](../spec-plan.md) · unit **D16** · session **A** (with `02`)
**Migration:** none. There is no migration anywhere in this spec — everything rides
`approvals.patch_data`. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- Read [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §1, §2, §4, §5, §7 **in full**; [ADR 0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §4/§5; [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §1 and §5; [ADR 0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md);
  and the spec's **VD1–VD4, VD7, VD9** and **Review Notes 1, 2, 3, 6, 7**.
- **Settle first — this task edits an LLM prompt and an approval-opening path in one sitting.** Do
  them as two checkpoints: steps 1–3 are the agent, steps 4–7 are the gate. Verify Checkpoint A's
  criteria in full before starting Checkpoint B.
- **Read these before touching the agent:** `agent_core/agents/feature_planning.py` —
  `SHARED_RULES` (line ~23), the system prompt (line ~43), `CLARIFY_RE` and `_parse` (line ~90–106),
  and `FeaturePlanResult`. Note the agent **already** returns questions; this task adds a routing tag
  to each, it does not add the concept of a question.
- **Read these before touching the gate:** `agent_core/cli/plan_build.py` — `cmd_plan`'s
  `needs_clarification` branch (line ~339) and the `feature_spec_build` approval creation just below
  it (line ~392–420), which is the **shape to copy** for stashing replay argv on `patch_data`.
  Then `agent_monitoring/api/_helpers.py` — `RATIFIED_PERSONA_APPROVAL_GATE` (line ~1124),
  `dossier_required_personas`, `dossier_persona_claims`, `LEVEL_1_ELIGIBLE_PERSONAS` (line ~1080),
  and `_maybe_open_closing_gate`'s fallback-signer logic (line ~2313) — that fallback is the
  precedent for VD4's chain, reuse its shape rather than inventing one.
- **`planning_question` is NOT added to `RATIFIED_PERSONA_APPROVAL_GATE` or `DOSSIER_GATE_TYPES`.**
  Those drive `_open_ratified_persona_gates` (level-1 approval) and `_maybe_open_closing_gate`'s
  pending-gate check. This gate opens from the **runtime**, mid-feature, when the agent asks — adding
  it to either constant would open it at level-1 for every dossier, which is the third mandatory stop
  VD7 forbids. It is closer to `feature_spec_build` than to `feature_scope`.

## Steps

### Checkpoint A — a question knows who it is for

1. **`FeaturePlanResult.questions` becomes a list of `{question, persona}`**, not a list of strings.
   Keep the change contained: `_parse` is the only producer and `cmd_plan` the only consumer today.
2. **The prompt asks for the tag** — extend the clarifying-questions output format so each question
   names one of `product_manager` (product intent — row 2) or `domain_expert` (business rule or edge
   case — row 3). Tell it what the two mean; **do not enumerate rules mapping question topics to
   personas beyond those two one-line definitions** — the same discipline ADR 0104 §2 requires of the
   work kind.
   - Any rule text that belongs to the agent's behaviour goes in `SHARED_RULES` and is rendered into
     `claude_plugin/skills/feature-planning/SKILL.md` by `scripts/render_agent_rules.py --write`
     ([ADR 0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)).
     **Never hand-edit the generated block** (Review Note 7).
3. **An untagged or out-of-vocabulary tag is not dropped** (Review Note 6). Mirror
   `compute_required_personas`'s discipline (`product_understanding.py:441`): log a warning naming the
   bad value, and leave the question's persona **unset** so Checkpoint B's fallback chain routes it.
   A question is never discarded because the model mislabelled it.

**Verify criteria 1–3 below in full before starting Checkpoint B.**

### Checkpoint B — the questions become routed approvals

4. **`cmd_plan`'s `needs_clarification` branch opens one `planning_question` approval per distinct
   persona present** (VD2), each carrying only that persona's questions. It keeps printing the
   questions and finishing the run `pending_clarification` — that behaviour is added to, not replaced.
   - **Only when `--dossier-id` was given** (VD9). Without it: no approval, same stdout, exit **0**,
     byte-for-byte as today. This is Review Note 2 and it is verified first, not last.
5. **`patch_data` carries everything the answer will need**, under namespaced keys so it cannot
   collide with S6's `auto` payload or D12's recycle keys (Review Note 8). At minimum: the questions
   for this persona, the dossier id, the **round number** (VD8 — 1 for the first, incrementing per
   subsequent `needs_clarification` on the same dossier), and the **replay argv** for re-invoking
   `plan`, stashed exactly as `feature_spec_build`'s `build_argv_extra` is stashed today.
   - **Stash the argv, never reconstruct it later.** `_regenerate_recycled_packet` raises rather than
     guess when `_recycle_argv` is missing; do the same here.
6. **Assignment follows VD4's three-link chain**, in order: the ratified persona's `claims_json`
   entry; else an eligible `level_1_decision` signer's claim (`architect · product_manager ·
   tech_lead`, `LEVEL_1_ELIGIBLE_PERSONAS`); else unassigned, which an org admin resolves as tier-1b
   substitute. `approvals.persona` records the **question's** target persona in every case — the
   fallback changes who is *assigned*, never what the question is *about*.
7. **Notify.** `notify_approval_created` on each opened approval, the same call every other gate
   makes.

## Evaluation Criteria

**Criteria 1–3 are Checkpoint A and are verified before Checkpoint B begins.**

1. **A question carries its persona.** Drive `_parse` against a captured model response containing
   one product-intent question and one business-rule question. Paste the returned
   `FeaturePlanResult.questions` showing two entries with `persona="product_manager"` and
   `persona="domain_expert"`.
2. **The prompt asks for the tag and contains no topic→persona rule table** (Review Note 6, ADR 0104
   §2's discipline). Paste the clarifying-questions section of the prompt. Then
   `grep -c "product_manager" agent_core/agents/feature_planning.py` and the same for
   `domain_expert` — each **≤ 2** (the definition and the allowed-values list). Paste both counts.
3. **A bogus tag is routed, not dropped.** Feed `_parse` a response tagging a question
   `"platform_admin"`. The question **is** in the returned list with its persona unset, and the
   warning names the bad value. Paste the result and the log line.
4. **The headless path is unchanged** (Review Note 2 — verify this FIRST in Checkpoint B). Run
   `agent-cli plan` with **no** `--dossier-id` against a stub client that returns questions. Paste:
   the stdout (the `=== CLARIFYING QUESTIONS ===` block, as today), the exit code (**0**), the run's
   status (`pending_clarification`), and `SELECT count(*) FROM approvals WHERE type='planning_question'`
   ⇒ **0**.
5. **A dossier-bound run opens one gate per persona.** Same stub, now with `--dossier-id`. Paste the
   `approvals` rows: exactly **two**, types `planning_question`, personas `product_manager` and
   `domain_expert`, each `patch_data` containing only its own persona's questions. Paste both
   payloads.
6. **All three links of the assignment chain fire** (Review Note 3). Three runs, pasting
   `assigned_to` and `persona` for each:
   (a) `product_manager` ratified **and** claimed ⇒ assigned to that user;
   (b) `product_manager` ratified but **unclaimed** ⇒ assigned to the claimed level-1-eligible signer;
   (c) `product_manager` **not in the ratified set** ⇒ same fallback, and if no eligible signer is
   claimed, `assigned_to` is NULL and `persona` is still `product_manager`.
7. **The replay argv is stashed and complete.** Paste the `patch_data` replay argv from criterion 5
   and show it reproduces the original `plan` invocation (same repo, same request, same
   `--dossier-id`), with no `--clarifying-answers` yet.
8. **The round number is present and starts at 1.** Paste it from criterion 5's payload. Then drive a
   second `needs_clarification` on the same dossier and paste round **2**.
9. **No third mandatory stop** (VD7). A planning run that succeeds (returns a spec, not questions)
   opens **zero** `planning_question` approvals. Paste the approvals rows for one such run.
10. **The orchestrator is untouched** (Review Note 1). Paste
    `git diff --stat -- agent_core/orchestrator.py` ⇒ empty.
11. **The generated rule blocks are in sync** (Review Note 7).
    `uv run python scripts/render_agent_rules.py --check` exits **0**. Paste the exit code. If
    `SHARED_RULES` changed, show the `--write` run that produced the block.
12. **Test suite.** `uv run pytest` — report the real count against the baseline recorded before your
    first edit. No new tests (K7).
