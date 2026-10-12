# Task 01 — The rules text asks for the fields; intake and Feature Planning write and parse them

**Spec:** [phase-b/98](../spec-plan.md) · VD2, VD3, VD4, VD6, VD7, VD9 · session A · no migration · no server, CLI or SPA change

## ⚠️ Before you start

- Read the spec's Verified Decisions and all ten Review Notes now.
- Read before editing: `agent_monitoring/personas.py:355`–`:410` (the rules text and its comment);
  `agent_core/agents/product_understanding.py:1`–`:30`, `:100`–`:160` (prompt), `:250`–`:300` (option
  parse); `agent_core/agents/feature_planning.py:55`–`:380` (the three prompts), `:490`–`:530`
  (regexes), `:668`–`:700` (`_parse_decisions`), `:845`–`:960` (`_parse_plan_output`);
  `agent_core/context/context_bus.py:150`–`:190`.
- This changes prompts under `agent_core/agents/` — ADR 0122's budget check applies; VD7 is the estimate.
- No new test (K7). No commit (K8). Do not run `render_agent_rules.py` here — that is tasks/02.

## Steps

1. **Rules text.** Add the VD4 bullet to `GATE_QUESTION_RULES_TEXT`, after the recommendation bullet, as
   part of the same string literal.
2. **Intake prompt.** Insert `_GATE_QUESTION_RULES_TEXT` once into the intake system prompt's Rules, ahead
   of the line that says "per the question rules above". In the JSON shape (`:136`) the option becomes
   `{"text": …, "recommended": …, "flow": "<optional — VD4>", "users": "<optional>", "trade_off": "<optional>"}`.
3. **Intake parse.** In the option loop (`:273`–`:289`), keep `flow`, `users`, `trade_off` when each is a
   non-empty string, as written (VD6); drop a non-string one with a warning naming the question.
4. **Planning prompts.** In Format A of all three prompts, and under `## Decisions required` in the full
   and Analysis prompts, show the VD2 sub-format beneath the option line, once per prompt.
5. **Planning parse — clarifying questions.** In `_parse_plan_output`'s clarify loop, track the fence
   (VD2) before the `startswith("-")` branch; attach `users`, `trade_off`, `flow` to the last option.
6. **Planning parse — open decisions.** In `_parse_decisions`, read option lines and their sub-lines under
   each row into `options` (VD3), with the same fence rule and the same "at most one recommended" repair
   the clarify loop makes. A row with no option lines keeps exactly `{question, owner_persona, why_blocks}`.
7. **Type.** Widen `FeaturePlanResult.decisions_required` to `List[Dict[str, Any]]`; update its comment and
   the `questions` comment to name the new option keys.
8. Append the implementation-log entry (`docs/status/phase-b-implementation-log.md`, stream `agent-context`).

## Evaluation Criteria

Checks run as scratch scripts in the session scratchpad (not tests, K7), calling the real functions.

1. `uv run python -c "from agent_monitoring.personas import GATE_QUESTION_RULES_TEXT as t; print('◀' in t, '48' in t)"`
   prints `True True`; `uv run python scripts/render_agent_rules.py --check` exits 1 (drift expected
   until tasks/02 re-renders) and names only rendered targets.
2. The intake system prompt as built for a call contains the rules text's first line exactly once
   (Review Note 6).
3. **(A14)** A stub reply per producer, run through the real parser, gives the exact dicts:
   (a) intake JSON with one question, 3 options, 2 with `flow`/`users`/`trade_off`, one bare → the 2 keep
   all five keys byte-for-byte, the bare one is exactly `{text, recommended}`; (b) a planning Format A reply
   with a 3-question block where Q1's options have fenced `flow` blocks containing lines that start with
   "-", "*" and "##" → 3 questions (not more), Q1's `flow` strings equal the fenced text minus the fence
   indentation, first-line leading spaces kept; Q3 (a wording question, no sub-lines) → options are exactly
   `{text, recommended}`; (c) an Analysis Format B reply with 2 `## Decisions required` rows, one with 3
   options (one recommended, with `flow`) and one bare → `decisions_required` has 2 rows, the first with
   `options` of length 3, the second with exactly 3 keys; `FeaturePlanResult` validates.
4. An unclosed fence before `## Spec Plan` keeps the diagram and logs one warning; the Spec Plan still parses.
5. A `flow` of 60 columns × 20 lines reaches the parsed dict whole (Review Note 10).
6. `uv run pytest` on the test files that import the changed modules (`grep -rl "product_understanding\|feature_planning\|context_bus\|personas" tests`) — result recorded; any failure also checked on `HEAD` code.
