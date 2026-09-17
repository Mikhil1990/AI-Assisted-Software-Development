# Task 05 — Every hosted repo-reading job runs against the per-run clone

**Spec:** [phase-d/30](../spec-plan.md) · **ADRs:** [0149](../../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1 and § Changed, [0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) (never at-rest)
**Session:** D. **Migration:** none. **New tests:** none unless asked.

---

## ⚠️ Before you start

- Read VD11, Review Note 7, and audit findings F2, F3, F5 (`deployment-model-workflow-audit-report.md`).
- Read `RepoOnboarder._clone` (`agent_core/agents/onboarding.py:535`), `cmd_open_dossier`'s clone use
  (`agent_core/cli/dossier.py:60–80`), `git_credentials.resolve_git_credential`, and every enqueue site:
  `_helpers.py` level-2 (`~:3569`), replay (`~:3818–3908`), recycle (`~:4140`), `_app.py` open-dossier
  (`~:4089`), the ADO webhook (`cloud_deployment/.../ado_boards_webhook.py:80–94`), and the scheduler's
  action argv (`agent_core/orchestrator.py`, schedules).
- **Do not run a customer's commands in the clone** (ADR 0153 §5). Agents read files; nothing executes.
- **`build` and `correct` are not in this list** — they never run hosted after `tasks/02`/`03`.

## Steps

1. **Helper:** `agent_core/cli/_clone.py::per_run_checkout(org_id, repo_connection_id)` — a context
   manager: loads the connection, resolves the credential, clones into `tempfile.mkdtemp`, yields the
   path, and `shutil.rmtree`s it in `finally`. Reuses `RepoOnboarder._clone`; no second clone implementation.
2. **Commands:** `plan`, `level-2`, `audit`, `sre-digest`, `infra-audit`, `pipeline-audit` accept
   `--repo-connection-id`; when given (and `--repo-path` is not), they run inside `per_run_checkout`.
   `open-dossier` switches from its inline clone to the helper.
3. **Enqueue sites:** every site in Before-you-start emits `--repo-connection-id <id>` and never
   `"--repo-path", "."`. Replay/recycle read the connection id from the stashed argv; a stashed argv
   with only a local path (from a pre-R19 native run) is refused with a logged reason and the approval's
   `reason` set — **not** replayed against `/app`.
4. **ADO webhook:** resolve the ticket's repo connection the way the handler already resolves the
   tenant; with no connection, return `ignored` with a reason instead of enqueueing.
5. **Docs:** `architecture/06` Scenarios B and H (per-run clone), `map/03` job rows, `architecture/07`
   (clone lifetime, disk).

## Evaluation Criteria

1. `grep -rn '"--repo-path", "\."' agent_monitoring cloud_deployment agent_core/orchestrator.py` → empty.
2. Scratch script against a local bare git repo registered as a connection (file URL, credential
   resolution monkeypatched): `per_run_checkout` yields a directory containing the repo's `README`,
   and the directory does not exist after the block — **including when the block raises** (print both).
3. Enqueue level-2 by approving a seeded level-1 → the job's `args_json` contains
   `--repo-connection-id` (print it).
4. A replay whose stash has only `--repo-path /home/dev/x` → no job created; approval `reason` set (print).
5. ADO webhook with a ticket whose project maps to no connection → response `ignored`, zero jobs.
6. Running `agent-cli plan --repo-connection-id <id> --dry-run` (or the command's no-LLM path if one
   exists; otherwise with the LLM client stubbed) reads the clone's files — the printed context names a
   file from the fixture repo — and leaves no temp dir behind (`ls /tmp | grep` count before = after).
7. `uv run pytest` count recorded; updated tests named.
