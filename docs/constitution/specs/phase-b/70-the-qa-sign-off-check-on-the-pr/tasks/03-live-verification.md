# Task 03 — Live verification on a real PR

**Spec:** [phase-b/70](../spec-plan.md) · **ADR:** [0207](../../../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) · **Session:** B (separate; needs production and the GitHub App owner) · **Depends on:** `tasks/01`–`02` built and deployed · **Migration:** none

## ⚠️ Before you start

1. **`tasks/01` and `tasks/02` are built, committed and deployed** to the hosted app (ask before
   any commit, push or deploy: K8). Confirm the deployed image contains `cli/qa_check.py`.
2. **The App owner accepts Checks: write** on App `vyomgrid-sdlc` (id `4939544`) and on
   installation `161611809`. Only a human can do this in GitHub. Ask the owner to do it and wait
   for confirmation. Do not script around it.
3. You need one test repo on that installation, one dossier on it that ratifies `qa_test_owner`,
   and a developer's Claude Code session able to run `feature-build` against it.
4. This task writes no code. If something fails, record it and stop; a fix belongs in a new
   session under `/tech-change`.

## Steps

1. **Before protection.** Build the feature in Claude Code so the session reports the PR. In
   GitHub, confirm the PR shows *VyomGrid · QA sign-off* as in progress with the plan summary.
2. **Make it required.** Follow the help page from `tasks/02` on the test repo, word for word.
   Record any step the page got wrong and correct the page.
3. **Blocked until signed.** Confirm the merge button is blocked. Sign the test plan in the app
   as the QA owner. Confirm the check turns green and the merge is allowed.
4. **A push re-blocks.** Push one more commit to the PR. Confirm the new head shows the required
   check as expected and the merge is blocked again.
5. **A send-back.** On a second PR, send the test plan back with a reason. Confirm the check shows
   "action required" with the reason.
6. **Close out.** Flip this spec's Status line to `built` with the date and the evidence, append
   the implementation-log entry, and update the `deployment` status line from `tasks/02` Step 4.

## Evaluation Criteria

1. **The permission is live.** Screenshot or `gh api /app/installations/161611809` output showing
   `checks: write`.
2. **The check appears.** A screenshot of the real PR with *VyomGrid · QA sign-off* in progress,
   and the `qa-check` / `qe-draft` run rows from `uv run agent-cli logdigest` for that window.
3. **The block holds.** Screenshots: merge blocked before signing, allowed after signing, and
   blocked again after the extra push.
4. **Send-back shows.** A screenshot of `action_required` with the reason.
5. **Honest close.** Any step that could not be done is named in the implementation log, and the
   Status line stays `🟡 Partial` until all four criteria are met.
