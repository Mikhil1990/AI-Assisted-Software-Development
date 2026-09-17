# Task 03 — Our servers never change customer code; one GitHub token path

**Spec:** [phase-d/30](../spec-plan.md) · **ADR:** [0153](../../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
**Session:** B. **Migration:** none. **New tests:** none unless asked.

---

## ⚠️ Before you start

- Read ADR 0153 in full, VD8, VD9, Review Note 11.
- Read `_github_pr_write` (`_helpers.py:766`), `_approve_patch_approval` (`:867`), the fallthrough
  merge in `approve_approval` (`:3969`), `pipeline.py::_model_b_installation_token` (`:97`) and its two
  callers, `integrations/pipeline_query_github.py::_resolve_token`, `integrations/github_pr.py::open_draft_pr`,
  `git_credentials.py::_github_adapter` / `resolve_git_credential`, and `JobWorkerPool._run_job` in
  `orchestrator.py`.
- **Nothing here widens the App's permissions in code.** The permission change is made on GitHub's
  App settings page by the owner (Step 7) — you record whether it was done; you do not do it.
- `open_draft_pr` stays callable from a developer's machine. Do not delete it or the `--open-pr` flag.

## Steps

1. **No merge:** remove the `merge` parameter and branch from `_github_pr_write` (comment only). The
   `approve_approval` fallthrough for `feature_build_pr` / `code_correction_pr` resolves the approval
   `approved` and makes no GitHub call.
2. **No patch apply:** `_approve_patch_approval` resolves `approved`, sets
   `patch_data.ready_for_developer = true` (through the existing patch-data update function, or add one
   on both backends), and does not import or call `apply_and_propose_patch` or create a PR approval.
3. **No hosted PR:** `JobWorkerPool._run_job` launches every job with
   `env={**os.environ, "AGENT_PLATFORM_HOSTED_WORKER": "1"}`; `open_draft_pr` raises
   `RuntimeError("Our servers never open pull requests (ADR 0153 §4) — run this from your own Claude Code session")`
   when that variable is `"1"`.
4. **One token path:** `_model_b_installation_token` resolves the repo connection for
   `repo_full_name` in the tenant's org (the same match `_github_pr_write` uses) and returns
   `resolve_git_credential("github", org_id, connection, conn)`'s token. `_resolve_token` in
   `pipeline_query_github` does the same from its context's org and repo; delete the
   `GITHUB_APP_INSTALLATION_ID` branch.
5. **Loud 403:** where the sticky comment and the blocking comment are posted
   (`integrations/github_api.py`), a `403` raises VD9's `RuntimeError`; the `impact-pr-publish` job
   records it on the run (`error`) and on the approval (`reason`) instead of swallowing it.
6. **Docs:** `architecture/07` App row — permissions become the four of ADR 0153 §1 with a
   "decided 2026-09-17; accepted on GitHub: yes/no" marker, delete `GITHUB_APP_INSTALLATION_ID` rows;
   `blocks/code-correction.md` gate table (approval no longer applies); `architecture/06` merge step;
   `map/03` rows for merge/patch; `claude_plugin/skills/devops/SKILL.md` — one sentence that `--open-pr`
   uses the developer's own git credentials and is refused on our servers.
7. **Owner action, recorded not performed:** ask the user whether *Pull requests: write* and
   *Actions: read* were added on `https://github.com/settings/apps/vyomgrid-sdlc/permissions` and
   accepted on installation `161611809`. Record the answer in the log and in `architecture/07`.

## Evaluation Criteria

1. `grep -rn "merge=True\|/merge\"" agent_monitoring agent_core` → empty; `grep -rn "apply_and_propose_patch" agent_monitoring` → empty.
2. Scratch script: approve a seeded `feature_build_pr` as the Tech Lead with `_github_pr_write` and
   `requests` monkeypatched to record calls → **zero** HTTP calls recorded; approval `approved`.
3. Approve a seeded `code_correction_patch` → `approved`, `patch_data.ready_for_developer` is `true`,
   no new approval rows, no subprocess started (monkeypatched `subprocess.run` records zero calls).
4. `AGENT_PLATFORM_HOSTED_WORKER=1 uv run python -c "from agent_core.integrations.github_pr import open_draft_pr; open_draft_pr(...)"`
   exits with the ADR 0153 §4 message; without the variable it reaches the injected runner.
5. A job launched through `JobWorkerPool` with action `doctor` prints `AGENT_PLATFORM_HOSTED_WORKER=1`
   when its argv runs an env dump (or: inspect the `Popen` call's `env` via monkeypatch — print it).
6. `grep -rn "GITHUB_APP_INSTALLATION_ID" agent_core agent_monitoring docs/architecture` → empty.
7. With `resolve_git_credential` monkeypatched to record its arguments, `_model_b_installation_token`
   for a connection that has its own `github_installation_id` passes that connection (print it).
8. A stubbed `403` on the comment POST → the run's `error` and the approval's `reason` contain
   `"Pull requests: write"` (print both).
9. Step 7's answer recorded. `uv run pytest` count recorded; updated tests named.
