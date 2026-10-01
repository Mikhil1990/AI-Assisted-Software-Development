# Task 01 — Every question carries one recommendation

**Spec:** [phase-b/88](../spec-plan.md) · VD1, VD2 · contract rows A1–A3 · session A · no migration

## ⚠️ Before you start

- Read VD1, VD2 and Review Notes 1 and 6.
- **The rule is authored once**, in `GATE_QUESTION_RULES_TEXT` (`agent_monitoring/personas.py:362`).
  Never edit the SKILL.md generated block by hand; render it.
- **Every question carries one recommendation; an open-ended question carries one proposed answer**
  (ADR 0239 §1). This replaces ADR 0114 §4(a)'s "leave an open-ended question with none" in all three
  Format A blocks.
- A question without a recommendation still opens. Nothing here rejects a question.
- Verify on a local stack (scratch SQLite, `agent-cli serve`, built SPA) with a stub `LLMClient`
  returning fixed text, the same way phase-b/87 session B did (its log entry, 2026-10-01). Screenshot
  each browser criterion into the implementation log.
- No new test (K7). No commit (K8).

## Steps

1. `agent_monitoring/personas.py`: append VD1's bullet, verbatim, as the last bullet of
   `GATE_QUESTION_RULES_TEXT`.
2. `agent_core/agents/feature_planning.py`: in each of the three Format A blocks (`:69-73`,
   `:148-152`, `:225-229`), replace the open-ended sentence with VD1's replacement.
3. `agent_core/agents/product_understanding.py`:
   - the schema's `options` line (`:77`) becomes VD1's object shape;
   - the rule sentence at `:122-123` becomes VD1's wording;
   - `_clean_decision_needed` (`:248-249`) parses per VD2.
4. `agent_monitoring/frontend/src/types.ts:914`: the `decisions_needed` options type becomes
   `(string | { text: string; recommended: boolean })[]`.
5. `agent_monitoring/frontend/src/pages/Dossier.tsx:523`: print each option's `text` (a legacy string
   as itself), joined by ` / ` (Review Note 1).
6. `uv run python scripts/render_agent_rules.py --write`, then `--check`.
7. Build the SPA.

## Evaluation Criteria

1. **(A1)** The intake prompt and the planning prompt both ask for exactly one recommended answer per
   question, and an open-ended question gets a single proposed answer:
   - `grep -c "Give every question your one recommended answer" agent_monitoring/personas.py` → `1`;
   - the same sentence appears in the rendered intake system prompt and in all three rendered
     planning prompts (print them with `python -c`; paste the four matching lines);
   - `grep -c "leave an open-ended question with none" agent_core/agents/feature_planning.py` → `0`;
   - `grep -c "Give every question your one recommended answer" claude_plugin/skills/feature-planning/SKILL.md` → `1`.

   Then one stub-model intake run on the local stack: the stub's reply holds an open-ended
   `decisions_needed` item with one option marked recommended. Paste the stored brief's
   `decisions_needed` entry and the opened `planning_question`'s `patch_data.questions[0]`. Both show
   `options: [{"text": …, "recommended": true}]`.
2. **(A2)** An intake option is `{text, recommended}`, never a bare string, and the card shows its
   text. Run a stub intake whose reply mixes one bare-string option and two object options, one of
   them marked. Then:
   - the stored question's options are all objects (paste them);
   - in the browser, the question card shows three buttons, each with its text, and the
     "recommended" badge on exactly one (screenshot);
   - no button is empty;
   - the brief's "Decisions" list on the request page shows the three texts, not `[object Object]`.
3. **(A3)** A question without a recommendation still opens, with no button. A stub run with one
   question and no options opens a gate (paste the approval row). Its card shows only the text box
   (screenshot).
4. A stub reply marking two options recommended stores one marked and logs the "keeping the first"
   warning (paste the log line).
5. `uv run python scripts/render_agent_rules.py --check` exits `0`. The SPA build exits `0` with no
   TypeScript errors.
