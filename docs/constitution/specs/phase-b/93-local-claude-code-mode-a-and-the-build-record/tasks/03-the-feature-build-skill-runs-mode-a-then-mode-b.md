# Task 03 — The `feature-build` skill runs Mode A then Mode B; the `feature-planning` skill is retired

**Spec:** [phase-b/93](../spec-plan.md) · VD1, VD6, VD8–VD12 · session B · no migration · plugin + docs

## ⚠️ Before you start

- Session A (`tasks/01`, `tasks/02`) must be logged done with every criterion verified.
- Read the spec's VD1, VD8–VD12 and Review Notes 4, 6, 7. Read the whole of
  `claude_plugin/skills/feature-build/SKILL.md` before editing. Its generated block (`:139-151`) is regenerated,
  never hand-edited.
- The question rule is the owner's (Q3): skill text only, no route change, no new persona. Do not add a check
  on the server.
- No polling, sleep or wait loop (owner Q2).
- No new test (K7). No commit, no release (K8). The release is `/release-pair`, the owner's act.

## Steps

1. Rewrite `claude_plugin/skills/feature-build/SKILL.md`'s steps outside the generated block to VD1's loop:
   - **Step 0:** read the repo's `CLAUDE.md` if present (VD10). Then run `agent-cli ready-work`. If
     `asked_pending` has an entry for the chosen request, name each question and who has it, then stop. Read
     `answered_questions`.
   - **Step 1:** `admit-packet --packet-id … --expected-type feature_spec --approval-id … --print`; open the work
     file.
   - **Step 2 (Mode A):** for each evidence item, search the local code and write a result under
     `## Mode A results`: confirmed / wrong (`path:line` and what the code does) / not testable (why). If the
     work file says "No claims to check", say so and go on (VD6). Show the developer the results. Ask the
     developer to confirm each `wrong`.
   - **Step 3 (questions):** VD8's rule, worded as it is there. After any `ask`, write the question into the work
     file and stop.
   - **Step 4 (Mode B):** keep the existing code, self-check, test and `apply-patch` steps.
   - **Step 5:** write `build-record.json` from the work file (tech answers, evidence results, changes, routed
     question ids). Run `report-run ... --build-record build-record.json`. Tell the developer that nothing more
     comes back to the session.
   - On `sent_back`: tell the reason and that revising happens in the web app (VD9). Remove the feature-planning
     offer.
2. Delete `claude_plugin/skills/feature-planning/`. Remove its target from `scripts/render_agent_rules.py`
   (`:71-77`). Run `uv run python scripts/render_agent_rules.py` and then `--check`.
3. `claude_plugin/.claude-plugin/plugin.json` → `0.7.0`. Update the plugin README's skill list if it names
   feature-planning (`grep -rn "feature-planning" claude_plugin`).
4. `docs/help/local-setup-and-integration-qa.md`: apply VD12. Run `uv run python scripts/render_help_docs.py --check`.
5. Update every live doc that tells a reader to use the feature-planning skill: run
   `grep -rln "feature-planning" docs --include=*.md | grep -v archive | grep -v decisions | grep -v "implementation-log"`,
   and fix each hit to point at the web app's Design run. Also update map/01 and map/05 rows for the skills.
6. Flip the spec-plan `**Status:**` line to `partial`, naming what is not verified (the release, a live
   customer run). Run `uv run python scripts/spec_status_rollup.py`.
7. Append the implementation-log entry.

## Evaluation Criteria

1. `claude plugin validate --strict claude_plugin` exits 0 (or the repo's documented plugin validate command,
   `docs/status/plugin-packaging.md`).
2. `uv run python scripts/render_agent_rules.py --check` exits 0, and `ls claude_plugin/skills` shows no
   `feature-planning`.
3. `grep -n "sleep\|poll\|while true\|wait-answer" claude_plugin/skills/feature-build/SKILL.md` prints nothing
   (Review Note 4).
4. The SKILL.md names, in this order: `ready-work`, `asked_pending`, `admit-packet … --approval-id`,
   `## Mode A results`, `agent-cli ask`, `apply-patch`, `report-run … --build-record`. Check with
   `grep -n` for each and paste the line numbers in increasing order.
5. `grep -rn "feature-planning" claude_plugin docs/help` prints nothing.
6. **Old plugins (Review Note 7).** `git diff HEAD -- agent_core/cli/native.py | grep -n "def cmd_submit_plan"`
   shows no change to `cmd_submit_plan`, and the `submit-plan` route is unchanged (`git diff` on its handler is
   empty).
7. `uv run python scripts/render_help_docs.py --check` and `uv run python scripts/spec_status_rollup.py --check`
   exit 0.
8. **Dry run.** In a scratch checkout of this repo, with a stubbed `ready-work`/`admit-packet` (or a local
   `serve`), walk the skill to Step 2 on a work file with 2 evidence items. The results are written under
   `## Mode A results`. Record what was done and what was not.
9. **Owner demo.** After the owner releases the pair, a real request is built with the skill and its digest shows
   the build record. Waits for the owner; record as not verified until then.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md`.
- map/01 and map/05 rows updated; help re-rendered.
- Spec Status flipped and the rollup run.
