# Spec Plan: Each question option carries its workflow diagram and two lines

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U54** (spec 2 of 2) — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0263](../../../../decisions/0263-each-question-option-carries-its-workflow-diagram-and-two-lines-written-by-the-same-call-that-writes-the-question.md) (all nine decisions, and its 2026-10-12 correction note) ·
[0262](../../../../decisions/0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) (the panel that shows the fields — spec [phase-b/97](../97-questions-and-sign-offs-open-in-a-large-panel/spec-plan.md)) ·
[0239](../../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §1 (one recommendation, one rules text, degrade never reject) ·
[0203](../../../../decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md) (register; no second call) ·
[0243](../../../../decisions/0243-a-specs-own-open-decisions-are-asked-through-the-one-question-channel-and-hold-its-sign.md) (spec decisions become questions) ·
[0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) / [0260](../../../../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md) (ceilings fail loudly; the per-call log line).
**Status:** `partial` · 2026-10-12 · unit U54 · decisions closed 2026-10-12 (read-back of request 11 #27–#29 ✓ 2026-10-12) · `tasks/01` + `tasks/02` built in one session (owner's override, request 11 #32), uncommitted, no migration, no new test; criteria verified with scratch scripts, a scratch SQLite stack, the live CLI and the visual harness. **Open:** `tasks/03` — the owner's deploy and `/release-pair` 0.7.5, the measured first live runs (A16), the owner's Walk (1)–(5) (A17). **Not verified:** a real model's `flow`, Postgres (`plan_submissions` path not run), the spec-decision question opened through its real turn order (the scratch dossier never left intake), the full `uv run pytest` (baseline 691)
**Request:** [11-decisions-show-the-workflow-of-each-option](../../../requests/11-decisions-show-the-workflow-of-each-option/request.md)
**Stream:** `agent-context`.
**Evidence:** [request 11 evidence.md](../../../requests/11-decisions-show-the-workflow-of-each-option/evidence.md) (third pass, items 1–8) · **Contract:** [contract.md](../../../requests/11-decisions-show-the-workflow-of-each-option/contract.md) rows C8–C10, C20–C22, A14–A17.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-rules-text-and-the-producers-write-the-fields.md) | none | the shared rules ask for `flow` / `users` / `trade_off`; intake gets the rules and keeps the fields; the planning parser reads them on clarifying questions and on open decisions |
| **B** | [`tasks/02`](tasks/02-the-server-copies-the-fields-and-claude-code-asks-with-options.md) | none | the server keeps options on open rows and copies `options` + `why_blocks` into spec-decision questions; `agent-cli ask --questions-file`; skills re-rendered, plugin bumped; map and help |
| **C** | [`tasks/03`](tasks/03-measure-the-first-live-runs-and-the-owners-walk.md) | none | the first live runs measured against the ceilings; the owner's demo of Walk (1)–(5) — the request's closing proof |

Order is strict: A → B → C. Each task file's criteria are verified in full before the next starts.
Session C needs the owner's deploy, `/release-pair` (K8) and **phase-b/97 built**.
**Test baseline:** 691 (CLAUDE.md §8). No new test (K7; request 11 #25 covers the request).

---

## Problem

The panel of phase-b/97 can draw one diagram per option, but no producer writes one. An option is
`{text, recommended}` everywhere (`map/04` line 342). Intake drops any other key
(`product_understanding.py:273`–`:289`) and never inserts the shared rules (`:18`, `:155`). Feature
Planning's line format has no place for a multi-line diagram (`feature_planning.py:523`). A spec's open
decision reaches the person with no options at all (`plan_submissions.py:385`–`:398`): all 3 since
2026-10-02 were answered "AI can decide" (evidence KNOWN). Claude Code's `agent-cli ask` sends no options
(`native.py:679`).

## Goal and non-goals

**Goal.** Every model-written question whose option changes a flow of 3+ steps carries, per option, a
`flow` diagram and a `users` and a `trade_off` line, written by the same call. This holds for intake,
Feature Planning's clarifying questions, the Analysis run's open decisions, and Claude Code's `ask`.
The server stores and copies them untouched.

**Non-goals.** Any SPA layout (phase-b/97), except the one `why_blocks` line (VD5). The QE agent (it opens
no question gate — evidence 3rd pass item 2). Back-filling old questions. A second model call. Raising a
ceiling before a measure. The parked context gap (backlog).

## Decisions Required Before Implementation

None open. E1 → VD1 (#27); E2 → VD2 (#28); E3 → VD3 (#29).

## Verified Decisions

**VD1 — Claude Code asks with options (#27).** `agent-cli ask` gains `--questions-file <path>`: a JSON
file `{"questions": [{question, persona, kind, target_stage?, options?: [{text, recommended, flow?,
users?, trade_off?}]}]}`. Exactly one of `--question` (repeatable, unchanged) or `--questions-file` is
given. The CLI checks each question's persona and kind as today, and refuses (exit 1, names the
question) an option without `text`, a non-string `flow` / `users` / `trade_off`, or more than one
`recommended`. It sends the questions as read. No server change: the route already keeps every key
(evidence 3rd pass item 1). Not a seam (K1): the HTTP contract is unchanged. Ask-First (CLI surface) →
`map/05` CLI row and a plugin release the owner runs.

**VD2 — the option sub-format in the planning line format (#28).** Under an option line
(`  * <text>` / `  * <text> (recommended)`), indented deeper, any of, in this order:

```
    users: <one line>
    trade_off: <one line>
    ```flow
    <diagram lines>
    ```
```

The parser: inside a fence (from a line whose stripped text is "```flow" to the next line whose stripped
text is "```"), every line is diagram text — never a question, an option or a heading. Each diagram line
loses the fence line's own leading whitespace, where present, and nothing else; trailing blank lines are
dropped. An unclosed fence ends at the next `## ` heading or the end of the reply and is kept, with a
warning. `users:` / `trade_off:` lines take the text after the colon, stripped. A sub-line before any
option is skipped with a warning (the A7 discipline). An option without sub-lines keeps exactly
`{text, recommended}`.

**VD3 — open decisions carry options (#29).** The Analysis prompt and the legacy full prompt's
`## Decisions required` section allow the same option lines (VD2) under each
`- [persona] <question> — blocks: <why>` line, 2–4 options, one recommended. `_parse_decisions` reads them
into the row as `options`. `FeaturePlanResult.decisions_required` widens to `List[Dict[str, Any]]`. Design
carries the row whole (unchanged). The server keeps `options` on an open row at submit and on the
supersede carry, and `_ask_spec_decisions` copies `options` (when present) and `why_blocks` into the
question. The Design handover still renders only the row line (`plan_build.py:895`–`:900`) — Design does
not re-decide. The sign check is unchanged.

**VD4 — the rules text.** `GATE_QUESTION_RULES_TEXT` gains one bullet, format-neutral (it is read by a
JSON producer and a line-format producer):
- give an option `flow`, `users` and `trade_off` only when picking it changes a workflow of 3 or more
  steps; a wording, naming or yes/no question gets none (ADR 0263 §7);
- `flow`: the workflow as it will be if this option is picked, top to bottom, at most 48 characters wide
  and about 14 lines; mark the changed step with "◀ new" (or "◀ changed", "◀ removed"); **use "◀" only
  for that mark, never as an arrow** — the panel tints every line with "◀" (phase-b/97 VD12);
- `users`: one line, what changes for the people who use it; `trade_off`: one line, what it costs;
- in the answerer's register: no code, file or service for a business persona (ADR 0203; §8);
- never repeat the option text in the diagram; never shorten the question or option text.
Each prompt's format section shows where the fields go: intake's JSON shape (`product_understanding.py:136`)
gains `"flow"`, `"users"`, `"trade_off"` on an option; the planning prompts show VD2.
*Note 2026-10-15 ([ADR 0269](../../../../decisions/0269-every-question-option-carries-its-workflow-diagram-the-only-when-rule-is-reversed.md), request 11 #34–#35):* the first bullet is reversed — every option, in every
question, gets `flow`, `users` and `trade_off`; "workflow" is defined as the steps the answering persona
cares about; an option that adds or removes no step marks the step where the answer shows up "◀ changed";
`users` is written "Before: … After: …". The format sections no longer call the three fields optional.
Plugin and wheel 0.7.5 → 0.7.6.

**VD5 — the person sees why a spec decision blocks.** A question with `origin: decisions_required` and a
`why_blocks` shows one muted line under the question text: "Why this blocks the build: <why_blocks>"
(ADR 0263 §6: "the person sees … the reason the decision blocks the build"). The panel of phase-b/97 does
not render it today. A question without `why_blocks` shows nothing. Text node only.

**VD6 — the text is stored as written.** No producer, parser or route cuts, wraps, trims inside, or
drops a `flow` over the limit (ADR 0263 §2). Intake keeps a string `flow` / `users` / `trade_off` and
drops a non-string one with a warning; an empty string is dropped.

**VD7 — the budget check (ADR 0122).** Expected extra output per diagram with its two lines: 300–600
tokens. A 3-question gate with 4 options each that all qualify: about 7,200 tokens at most; the planning
and intake keys carry `max_tokens` 32000 (ADR 0160). The ceilings stay (ADR 0263 §9). Session C reads the
`llm_call` line (ADR 0260) of the first live intake, Analysis and Design runs and records completion
tokens against the ceiling; a run above 80 % of its ceiling is reported to the owner, not raised here.

**VD8 — plugin release.** `scripts/render_agent_rules.py` re-renders the skills and the QE prompt file
after VD4; plugin and wheel go 0.7.4 → 0.7.5 together. The release is the owner's `/release-pair` (K8).

**VD9 — no new test (K7, #25).**

## Existing System Fit

- `GATE_QUESTION_RULES_TEXT` (`agent_monitoring/personas.py:367`) is a plain string literal read by
  `ast.literal_eval` in `render_agent_rules.py`; keep it a literal. Its import-time register check stays.
- Intake: `product_understanding.py` imports the text as `_GATE_QUESTION_RULES_TEXT` (`:18`); put it in the
  system prompt's Rules where `:155` says "above". Option parse `:273`–`:289`.
- Planning: three prompts with Format A (`feature_planning.py:68`, `:154`, `:332`); `## Decisions
  required` in the full (`:110`) and Analysis (`:198`) prompts; parsers `_parse_plan_output` (clarify loop)
  and `_parse_decisions` (`:668`); `_OPTION_LINE_RE` (`:523`).
- Server: `_ledger_rows` (`plan_submissions.py:331`) stays the shape filter; options ride beside it the way
  `delegated_to_ai` does on verified rows (`:540`–`:548`). `_open_planning_question_gates` passes question
  dicts into `patch_data` unchanged (`map/04` line 357).
- CLI: `cmd_ask` (`agent_core/cli/native.py:655`), parser `agent_core/cli/_main.py:917`–`:930`.
- Skill: `claude_plugin/skills/feature-build/SKILL.md` Step 3 (`:140`–`:160`) names the `ask` call.

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C8, C9, C21 | A14 | tasks/01 | 3 |
| C10, C20, C22 | A15 | tasks/02 | 4 |
| ADR 0263 §9 | A16 | tasks/03 | 1 |
| scenario | A17 | tasks/03 | 2 |

4 acceptance rows (A14–A17) → 4 criteria. A1–A13 belong to phase-b/97.

## Review Notes — regressions that pass a naive reading of the criteria

1. A diagram line that starts with "-" or "*" inside a fence must not become a question or an option.
2. `.strip()` on a whole `flow` removes the first line's leading spaces and breaks the alignment. Only the
   fence indentation and trailing blank lines go.
3. An option with no sub-lines must keep exactly `{text, recommended}` — no `flow: ""` keys (old questions
   and wording questions open one column, ADR 0263 §3).
4. `_ledger_rows` drops any row missing a required key; a row with `options` must still pass and keep them —
   on submit **and** on the supersede carry (`:553`).
5. The answer that closes a spec decision still moves the row by question text (`db_sqlite.py:1067`,
   `db_postgres.py:1018`); adding `options` must not change that match.
6. Intake must insert the rules text **once**; check that the rendered system prompt contains the rules'
   first line exactly once.
7. `agent-cli ask --question` must behave exactly as before (same body, same output).
8. The rules text must stay a string literal, or `render_agent_rules.py --check` fails.
9. A recommendation is still never preselected (unit A7); the new fields change nothing about answers.
10. A `flow` over 48 columns must reach `patch_data` whole.

## Files and map rows Mode B must edit

- `agent_monitoring/personas.py` (rules text) · `agent_core/agents/product_understanding.py` ·
  `agent_core/agents/feature_planning.py` · `agent_core/context/context_bus.py` (type, comment) ·
  `agent_monitoring/plan_submissions.py` · `agent_monitoring/packet_types.py` (row-shape comment) ·
  `agent_core/cli/native.py`, `agent_core/cli/_main.py` · the SPA question header line for VD5
  (`agent_monitoring/frontend/src/pages/Approvals.tsx` question parse, and the panel from phase-b/97) ·
  rendered skill blocks + `agent_core/prompts/test_plan/system.md` (by the script) ·
  `claude_plugin/.claude-plugin/plugin.json`, `pyproject.toml` (0.7.5) · `claude_plugin/skills/feature-build/SKILL.md`.
- Docs: `map/04-data-contracts.md` (option shape line 342, `:353`–`:365`, `decisions_required` row
  shape `:1175`, `FeaturePlanResult` `:51`, intake `:810`); `map/05-surface-map.md` (`POST /api/runtime/questions`
  row `:191`, the CLI `ask` row, the `feature-build` row `:1550`); `map/03-runtime-flows.md:165`;
  `docs/help/roles-and-reviews.md` "Where do I actually decide?" (one paragraph on the diagram).

## Constitutional Alignment — contradiction check (2026-10-12)

No seam (K1): the HTTP contract, the `LLMClient` protocol and storage are unchanged; the CLI change is
Ask-First, recorded here (VD1) and in `map/05`. No migration. No closed decision is phrased as a fork.
ADR 0263 is amended only by its dated correction note.
