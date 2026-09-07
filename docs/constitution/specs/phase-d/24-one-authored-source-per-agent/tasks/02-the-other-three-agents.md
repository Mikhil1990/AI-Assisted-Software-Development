# Task 02 — the other three agents, and `feature-planning` gains the rules it never had

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D14 · **Session:** A (with `tasks/01`) · **Governing ADR:** [0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) · **Migration:** none

## ⚠️ Before you start

- **`tasks/01` must be done first, with every one of its eight criteria verified** — including the
  negative control (criterion 4) and the empty-block guard (criterion 5). This task replicates a
  mechanism; replicating an unverified one multiplies the defect.
- Read the spec's **Review Notes 2, 3 and 7**. **Note 3 is the whole difficulty of this task** — the
  other two agents are a mechanical repeat of `tasks/01`, and `feature_planning` is not.
- Read, for each pair: `agent_core/agents/code_correction.py` + `claude_plugin/skills/code-correction/SKILL.md`
  (13 quoted lines); `agent_core/agents/feature_build.py` + `claude_plugin/skills/feature-build/SKILL.md`
  (14); `agent_core/agents/feature_planning.py` + `claude_plugin/skills/feature-planning/SKILL.md`
  (**zero** — Steps 2 and 3, and the `## Output` section).
- **VD5:** exactly these three, plus `tasks/01`'s. The five non-native skills
  (`product-understanding`, `incident-learning`, `infrastructure`, `devops`, `sre`) get **no** block —
  they have no native reasoning step and no second copy to converge (Review Note 7).
- **VD8:** every skill's Step 0 admission block is correct and out of scope. Do not touch it.
- Record `uv run pytest` before your first edit.

## Steps

1. **`code_correction` and `feature_build` — repeat `tasks/01` steps 1–3, 5 for each.** Capture the
   constant, factor `SHARED_RULES`, prove the re-composition is byte-identical, register the agent in
   `scripts/render_agent_rules.py`, render, move that skill's plumbing prose outside the markers.
   For `feature_build`, the ` ```diff ` fencing instruction and the `## Explanation` heading contract
   are **mechanics** and stay out of the shared block (VD2) — the native path writes those to separate
   files rather than emitting them inline.

2. **`feature_planning` — the same, and then reconcile the prose it now contradicts (Review Note 3).**
   Rendering alone is not enough here. Its generated block will state *"scope is settled before you are
   called… ask clarifying questions about **how** to build it, never about **whether** it should be
   built."* Its existing Step 2 says *"if the feature request is vague about scope… ask the user
   directly."*
   **Rewrite Step 2's surrounding prose so the two agree**: clarification is about *how* — unclear
   acceptance criteria, a conflict with the repo profile, an ambiguous interface — and never about
   whether the work is worth doing, which was settled at the level-1 gate
   ([ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)).
   Leave the "read the linked document rather than asking the user to re-type it" guidance — that is
   plumbing and is unaffected.
   Check `## Output` and Step 3 for the same contradiction and reconcile them too.

3. **Add the completeness assertion to the renderer.** It must fail if a skill that declares native
   reasoning has no registered generated block — so a future native skill cannot be added with a
   hand-typed rule set. Choose a detection rule that is stated explicitly in the script and in the log
   (e.g. the registry is the authority and every registered agent must resolve to an existing marker
   pair, plus a named allow-list of the five non-native skills). **State plainly in the log what the
   assertion does and does not catch** — an assertion whose coverage is unstated is a false comfort.

4. **Bump the plugin version** (`claude_plugin/.claude-plugin/plugin.json`) once for session A, and run
   `claude plugin validate claude_plugin --strict`. No locked-pair release re-cut — that is unit R2's.

5. **Docs.** `docs/status/plugin-packaging.md` — a dated entry recording the four generated blocks, the
   `feature-planning` behaviour change (it is a behaviour change, say so), and the no-hand-edit rule.
   `map/05-surface-map.md` §3 skills table. `map/01-feature-map.md` prompt rows if they name the
   quoted copies. Reconcile whatever else `docs_sync` names.

## Evaluation Criteria

1. **Four generated blocks exist**, one per in-scope agent, each non-empty and each byte-identical to
   its module's `SHARED_RULES`. Show the four marker pairs and the comparison result.
2. **All four `DEFAULT_SYSTEM_PROMPT`s are unchanged** — four `diff`s against the pre-edit captures,
   each with no output. Any that differ are shown and justified (Review Note 2).
3. **The four previously-missing rules now reach the native path.** `grep` each of these in the four
   `SKILL.md` files and show it inside a generated block: the stack-agnostic rule (`change_impact`,
   `code_correction`, `feature_build`, `feature_planning`); the repo-profile-wins rule (all four);
   *"do not re-plan, re-scope, or substitute"* (`feature_build`); *"never about whether it should be
   built"* (`feature_planning`).
4. **No hand-typed rules survive:** `grep -c "^> " claude_plugin/skills/*/SKILL.md` shows **0** quoted
   rule lines for the four in-scope skills (or, if a quote remains for another purpose, show what it is
   and why it is not a rule set).
5. **`feature-planning`'s prose no longer contradicts its block** (Review Note 3). Show Step 2 and
   `## Output` as they now read, next to the generated rule, and state in one sentence why they agree.
   This is a judgement criterion — argue it, do not just assert it.
6. **`--check` passes, and still detects drift.** `--check` → exit 0; then hand-edit a block in a
   *different* agent from the one `tasks/01` used, show non-zero and the agent named, restore, show
   exit 0 again.
7. **The completeness assertion fires.** Demonstrate it — register a native skill with no marker pair,
   or remove a marker pair, and show a non-zero exit naming the skill. Restore.
8. **`claude plugin validate claude_plugin --strict`** → passes, exit 0. Show the output.
9. **`uv run pytest`** at or above the session-A baseline.

## Out of scope

Everything in `tasks/03` — no `report-run` flags, no migration, no ingest change. The five non-native
skills (VD5). Admission (VD8). Adding tests (K7). Re-opening which execution model wins (VD1).

## Close the loop

**This closes session A.** Write **one** dated entry in `docs/status/phase-d-implementation-log.md`
covering `tasks/01` **and** `tasks/02` (ADR 0066 — one diary home), stream `agent-context` named in it:
Steps done by number, every criterion from both task files with its real signal, pytest before/after,
files touched, `map/` rows updated, and anything unverified named individually. Do **not** flip the
spec's Status line — `tasks/03` is still open. Say plainly where session B starts.
