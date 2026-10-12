# Task 02 — The server copies the fields; Claude Code asks with options; skills, map and help

**Spec:** [phase-b/98](../spec-plan.md) · VD1, VD3, VD5, VD6, VD8, VD9 · session B · no migration

## ⚠️ Before you start

- tasks/01's criteria are all met and logged. Read the spec's Review Notes 3, 4, 5, 7, 8 now.
- Read before editing: `agent_monitoring/plan_submissions.py:325`–`:410`, `:520`–`:560`;
  `agent_core/cli/native.py:655`–`:690`; `agent_core/cli/_main.py:910`–`:935`;
  `claude_plugin/skills/feature-build/SKILL.md:140`–`:160`; `scripts/render_agent_rules.py:1`–`:40`.
- The SPA line (Step 4) goes into the panel phase-b/97 builds. If phase-b/97 tasks/01 is not built yet,
  put the line in the current question header (`Approvals.tsx` question thread) — the panel reuses it.
- `agent-cli ask` is a CLI surface (Ask-First): VD1 is the recorded ask; the `map/05` row is required.
- No new test (K7). No commit (K8). No `/release-pair` (the owner's).

## Steps

1. **Open rows keep options.** In `submit_plan`, after `_ledger_rows` reduces the open rows (`:535`) and on
   the supersede carry (`:553`), attach `options` from the source row when it is a non-empty list — the
   same pattern as `delegated_to_ai` on verified rows (`:540`–`:548`).
2. **Spec-decision questions copy them.** In `_ask_spec_decisions` (`:385`–`:398`), add `why_blocks` and,
   when present, `options` to each question dict.
3. **`agent-cli ask --questions-file`** per VD1: a mutually exclusive, required group with `--question`;
   load the JSON, check persona/kind (same vocabulary), check options, send as read.
4. **The `why_blocks` line** per VD5 in the question header: the option type parse keeps `why_blocks`
   (string) from the question dict; render one muted text line.
5. **Skills.** Run `uv run python scripts/render_agent_rules.py`; in `feature-build/SKILL.md` Step 3, the
   product/business and complex-tech `ask` calls write a questions file with options and a recommendation
   (and `flow` / `users` / `trade_off` per the rendered rules) and pass `--questions-file`. Bump plugin and
   wheel to 0.7.5 (VD8).
6. **Map and help.** `map/04`: option shape everywhere it is named (line 342, `:353`–`:365`, `:810`), the
   `decisions_required` row shape (`:1175`) and the spec-decision question keys (`:1046`); `FeaturePlanResult`
   (`:51`). `map/05`: the `POST /api/runtime/questions` row (`options` keys), the CLI `ask` row
   (`--questions-file`), the `feature-build` row. `map/03:165`. Help `roles-and-reviews.md` "Where do I
   actually decide?": one paragraph — "When an option changes how the work flows, the question shows a
   small diagram of the workflow if you pick it." Then `uv run python scripts/render_help_docs.py`.
7. Append the implementation-log entry.

## Evaluation Criteria

Scratch SQLite migrated by Alembic and `TestClient` / real `uvicorn` as in the phase-b log recipe; scratch
scripts, not tests.

1. `uv run python scripts/render_agent_rules.py --check` exits 0; `claude plugin validate --strict
   claude_plugin` exits 0; `grep -n '"version"' claude_plugin/.claude-plugin/plugin.json` shows `0.7.5`
   and `pyproject.toml` shows `version = "0.7.5"`.
2. A `submit_plan` body whose `feature_spec.decisions_required` has one row with 3 options and one bare row
   → the stored packet's rows: the first carries `options` (length 3, `flow` byte-equal), the second has
   exactly 3 keys. A supersede submission that omits the first row carries it forward with its `options`.
3. Answering that spec-decision question moves its row to `decisions_verified` (Review Note 5): open rows
   go 2 → 1.
4. **(A15)** The spec-decision question's `patch_data.questions[0]` carries `why_blocks` equal to the row's
   and `options` equal to the row's options; and `agent-cli ask --questions-file q.json` against a live
   `serve` with one question carrying 3 options (one with a 60-column `flow`) opens one approval whose
   `patch_data.questions[0].options` equals the file's, byte for byte.
5. `agent-cli ask --question "[product_manager|product_intent] X"` sends the same body as before (diff the
   request body against `HEAD` code) — Review Note 7. Bad files exit 1 naming the question: no `text`,
   two `recommended`, `flow` a number.
6. The `why_blocks` line shows on a spec-decision question and not on a plain one (Playwright or the visual
   harness); `npx tsc --noEmit` and `npm run build` exit 0.
7. `uv run python scripts/render_help_docs.py --check` and `uv run python scripts/spec_status_rollup.py --check` exit 0.
8. `uv run pytest` on the test files that import the changed modules — result recorded.
