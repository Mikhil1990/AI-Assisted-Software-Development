# Task 01 — the shared rules block, the renderer, and one agent proved end to end

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D14 · **Session:** A (with `tasks/02`) · **Governing ADR:** [0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) · **Migration:** none

## ⚠️ Before you start

- Read **ADR 0106 in full** — §2 (where the source lives), §3 (markers + `--check`), §4 (byte-identical,
  plumbing moves out), §5 (a `SKILL.md` may not author agent behaviour).
- Read the spec's **Review Notes 1 and 2**. Note 1 is the failure this task is most likely to ship:
  a `--check` that passes because it is comparing nothing to nothing.
- Read `agent_core/agents/change_impact.py` (`DEFAULT_SYSTEM_PROMPT`, `DEFAULT_USER_TEMPLATE`, and the
  `prompt_dir` / `sys_file.is_file()` override precedence — **do not touch the override**) and
  `claude_plugin/skills/change-impact/SKILL.md` (the quoted block, currently lines 64–82).
- Read `scripts/spec_status_rollup.py` — this task's script follows its `--write` / `--check` shape and
  its `<!-- BEGIN/END GENERATED: … -->` marker convention deliberately. Do not invent a second one.
- Read `.claude/settings.json`'s Stop hook to see how `spec_status_rollup.py --check` is wired.
- **`change_impact` is the pilot** because it has the largest quoted block (18 lines) and the clearest
  rules/mechanics split. Do not do all four here — `tasks/02` is the fan-out and it is a separate step
  precisely so the mechanism is proved before it is replicated.
- **VD8: do not touch admission.** `admit-packet`, `require_admitted_packet` and Step 0 of any skill are
  out of scope and already correct.
- Record `uv run pytest` before your first edit. Expected **653 passed, 12 skipped**.

## Steps

1. **Capture the before-state for Review Note 2.** Write `agent_core.agents.change_impact.DEFAULT_SYSTEM_PROMPT`
   to a file before any edit. You will diff against it in step 3.

2. **Factor the shared rules out of `change_impact.py`.** Introduce a module-level `SHARED_RULES`
   constant holding **only the behavioural rules** — the bullets under `Rules:` that describe how the
   agent should reason. Compose `DEFAULT_SYSTEM_PROMPT` from it.
   **What stays out of `SHARED_RULES`** (VD2, ADR 0106 §4): the role framing line, and the output
   mechanics — the `Required sections (use these exact headings)` list, which exists for the subprocess
   parser.

3. **Prove the re-composition is pure.** Diff the composed `DEFAULT_SYSTEM_PROMPT` against the file from
   step 1. It must be **byte-identical**. If it is not, either fix it or show the diff and justify it
   explicitly — a stray newline silently changes `effective_prompt_hash` for every future run
   ([ADR 0046](../../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)).

4. **Write `scripts/render_agent_rules.py`.** A registry mapping each in-scope agent to its module,
   its `SHARED_RULES` symbol, and its target `SKILL.md`. `--write` renders each agent's rules between
   `<!-- BEGIN GENERATED: agent-rules <agent> -->` / `<!-- END GENERATED: agent-rules -->` in the target
   file; `--check` exits **non-zero** on any difference, naming the agent and the file. Register
   `change_impact` only; `tasks/02` adds the rest.
   **Guard Review Note 1 inside the script itself:** refuse to write, and fail `--check`, if an agent's
   extracted rules block is empty or shorter than a stated minimum. A renderer that can emit nothing
   is a renderer whose check means nothing.

5. **Render into `change-impact/SKILL.md`.** Replace the hand-typed quote with the generated block.
   **Move the plumbing out** (VD3): the JSON field names the old quote used — `product_understanding`,
   `modified_files`, `past_incidents`, `matched_files` — go into the skill's own surrounding prose,
   outside the markers, where the skill says what `agent-cli context` produced. The generated block
   itself must be byte-identical to `SHARED_RULES`.
   Add a line above the block saying it is generated and must not be hand-edited, matching the wording
   used elsewhere in the repo for generated regions.

6. **Wire `--check` into the Stop hook**, alongside `spec_status_rollup.py --check`.

7. **Docs.** `map/05-surface-map.md` — a row for `scripts/render_agent_rules.py` (`--write` / `--check`).
   `map/02-module-graph.md` — the new generated-artifact dependency
   `claude_plugin/skills/*/SKILL.md` ← `agent_core/agents/*.py` via the script.
   Reconcile whatever else the `docs_sync` hook names.

## Evaluation Criteria

Each needs a real signal — the command and its actual output.

1. **`DEFAULT_SYSTEM_PROMPT` is unchanged.** `diff` of the step-1 capture against the composed constant
   → **no output**, exit 0. If non-empty, the diff is shown and justified in the log.
2. **The generated block is non-empty and carries the rules** (Review Note 1). Show the rendered block
   in `change-impact/SKILL.md` and show it contains, verbatim, both rules that were missing before:
   the stack-agnostic rule and the repo-profile-wins rule. A count of lines alone does not satisfy this.
3. **`--check` passes clean:** `uv run python scripts/render_agent_rules.py --check` → exit 0.
4. **`--check` actually detects drift — the negative control.** Hand-edit one line inside the generated
   block, re-run `--check`, show it exits **non-zero** and names `change_impact` and the file. Restore
   the file and show `--check` back at exit 0. **A criterion-3 pass without this one is not evidence.**
5. **The renderer refuses to emit an empty block.** Show the guard firing — e.g. point the registry at a
   symbol with no rules, or invoke the guard directly — with a non-zero exit and a message naming the
   agent. Restore.
6. **Exactly one authored copy for this agent:** `grep -n "never assume a framework" agent_core/ claude_plugin/`
   shows the phrase in `agent_core/agents/change_impact.py` and inside the generated block only — and
   `grep` for a `> ` -quoted rules block in `change-impact/SKILL.md` shows the hand-typed one is gone.
7. **The per-repo override is untouched:** `git diff` on `change_impact.py` shows no change to
   `prompt_dir` or the `sys_file.is_file()` precedence check.
8. **`uv run pytest`** at or above the recorded baseline (**653 passed, 12 skipped**).

## Out of scope

The other three agents (`tasks/02`). Anything in `tasks/03` — no `report-run` change, no migration.
Admission (VD8). The five non-native skills (VD5 / Review Note 7). Adding tests (K7).
Any plugin version bump — `tasks/02` closes the plugin-facing change for session A and bumps once.

## Close the loop

This task is **not** a session boundary — `tasks/02` follows it in session A, and may not start until
every criterion above is verified. Do not write the implementation-log entry yet; carry the signals
forward and write **one** dated entry for session A at the end of `tasks/02`
([ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md) —
one diary home). If you must stop here, write the entry for `tasks/01` alone and say plainly that
`tasks/02` is unstarted.
