# 0263. Each question option carries its workflow diagram and two lines, written by the same call that writes the question

**Status:** Accepted — decided 2026-10-12, code built (open demo: see its spec Status line); request 11 read-back ✓ 2026-10-12 (#23)
**Date:** 2026-10-12
**Stream:** `agent-context`
**Request:** [11-decisions-show-the-workflow-of-each-option](../constitution/requests/11-decisions-show-the-workflow-of-each-option/request.md) — statements #4, #16–#20
**Builds on:** [ADR 0262](0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) (the panel that shows it);
[ADR 0239](0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §1 (one recommendation; the rule lives in one place; degrade, never reject);
[ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md) §3 (no render-time rewrite, no second model call).
**Widens:** ADR 0239 §1's option shape `{text, recommended}`.

## Problem

An option is `{ text, recommended }` only (`agent_monitoring/frontend/src/pages/Approvals.tsx:696`).
Nothing tells the person what the workflow becomes if they pick it, so the panel of ADR 0262 has
nothing to draw.

## Decision (owner-closed 2026-10-12)

1. **An option is `{ text, recommended, flow?, users?, trade_off? }`.**
   - `flow`: an ASCII diagram of the workflow as it will be if this option is picked, top to bottom,
     at most 48 characters wide and about 14 lines. The changed step is marked in words ("◀ new").
   - `users`: one line, what changes for users. `trade_off`: one line, what it costs.
   - `text` and `recommended` are unchanged; the question and option text are never shortened (#4).
2. **The limit is an instruction to the writer, never a filter** (#17). The server stores what the
   model wrote. A diagram over the limit is shown whole in a box that scrolls; no line is wrapped,
   cut or dropped.
3. **Fail-open, as ADR 0239.** A question with no `flow` on any option opens in a one-column panel.
   An option with no `flow` among options that have one shows "No diagram for this option". A
   missing `users` or `trade_off` shows nothing in its place. No question is refused for a missing
   field.
4. **The same model call that writes the question writes the three fields** (ADR 0203 §3). There
   is no second call and no render-time drawing.
5. **The rule lives in the one place every producer already reads**, `GATE_QUESTION_RULES_TEXT`
   (`agent_monitoring/personas.py`), as ADR 0239 §1 placed the recommendation rule. That reaches
   intake, Feature Planning
   (`agent_core/agents/feature_planning.py:68`, `:154`, `:332`), the QE agent
   (`agent_core/agents/qa_engineering.py:51`), and Claude Code through the rendered skills
   (`scripts/render_agent_rules.py:85`). No producer gets its own copy. **Intake does not read it today:** it imports the text
   (`agent_core/agents/product_understanding.py:18`) and its prompt says "per the question rules
   above" (`:155`), but the text is never put into the prompt. The build puts it in; that is the
   fix, not a new copy.
6. **A spec's open decision carries options too** (#18). Each `decisions_required` row the Design
   run writes gains `options` in the shape of §1 — 2–4 options, one recommended, each with `flow`,
   `users`, `trade_off` — under the same rules text. The server copies the row's `options` and its
   `why_blocks` into the question it opens (`agent_monitoring/plan_submissions.py:374`), so the
   person sees the full panel and the reason the decision blocks the build. A row without options
   still opens, one column (§3).
7. **An option gets a diagram only when it changes a flow of 3 or more steps** (#19). A wording,
   naming or yes/no question carries no `flow` and opens in one column (§3). `users` and `trade_off`
   follow the same rule. No diagram repeats the option text.
8. **The diagram is in the answerer's register** — closed from ADR 0203, not asked: a business
   persona's diagram shows user and business steps and never names code, a file or a service.
9. **The output ceilings stay as they are** (#20). The first live runs that write diagrams are
   measured from the per-call log line (ADR 0260); a ceiling is raised only when a run comes close.
   ADR 0122's rule stands: a call that hits the ceiling fails loudly, nothing is cut. Estimate before
   any measure: 300–600 output tokens per diagram with its two lines.

## Rejected

- **Drop a diagram over the limit** (#17) — it hides what the model wrote; the owner's standing rule
  is "please dont cut it keep it" (request 10 #7).
- **The panel draws the diagram from a list of steps** — the owner chose ASCII (request 11 hand-over §4).
- **A second model call that adds diagrams to finished questions** — ADR 0203 §3.
- **Raise intake's ceiling before any measure** (#20) — a guess; ADR 0160 raised ceilings from measures.
- **A diagram on every option** (#19) — a diagram that only repeats the text teaches people to stop
  looking at diagrams.
- **Spec-decision questions stay bare, showing only the question and `why_blocks`** (#18) — the person
  has nothing to push back on; all 3 since 2026-10-02 were answered "AI can decide".

## Consequences

- Old questions have no `flow`; they open in the one-column panel. Nothing is back-filled.
- The spec's `decisions_required` row shape widens (§6); the sign check that reads open rows is
  unchanged — it reads `question`, `owner_persona`, `why_blocks` only.

## Correction note — 2026-10-12 (request 11 session 2, spec phase-b/98)

A note on two facts, not a change of decision. Evidence: request 11 evidence.md, third pass.

- **§5:** the QE agent opens no question gate — its one `question` string goes into the coverage
  notes (`agent_core/cli/qe_draft.py:217`), so no QE option reaches the panel. Claude Code reaches
  the panel through `agent-cli ask`, which gains the option shape (request 11 #27; phase-b/98 VD1).
- **§6:** the Analysis run (and the legacy full run) writes the `decisions_required` rows, as one line
  each; the Design run carries them forward whole (`agent_core/cli/plan_build.py:725`). "The Design
  run" in §6 means that chain. The option lines sit under each row line (#29; phase-b/98 VD3).
