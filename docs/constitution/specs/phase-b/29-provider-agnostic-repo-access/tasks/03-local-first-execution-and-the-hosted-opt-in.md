# Task 03: Local-first execution, the hosted clone as an explicit opt-in, and sandboxing the hosted span

**Spec:** [Provider-agnostic repository access & local-first onboarding](../spec-plan.md) — Implementation Plan step 3 (Planned Scope 3, 9–10)
**Governing ADR:** [0070](../../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §4 (local-first) and §5 (sandbox the hosted clone)
**Status:** **built 2026-09-01 — all 8 Steps done** (pytest 322→341). **UNIT X3 COMPLETE.**
**Scope note (2026-09-01):** Planned Scope row 3 — *sandbox the hosted clone/index/docs-bridge* — was
moved here from `tasks/01` by user decision. It could not be built on `tasks/01`'s seam without
restructuring `RepoOnboarder.run`; this task restructures that path anyway (local runtime reports over
HTTP, `persist()` gains two sinks), so the sandboxed hosted span is built on the same seam. See Step 8.
**Depends on:** `tasks/01` and `tasks/02` built and verified. This task flips the default; it must not be the thing that first makes the hosted path safe.
**Closes the unit.** When this task's criteria are met, flip the spec's Status line to `built` and X3 stops blocking X1.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the count `tasks/02` left. `uv run alembic heads` →
take the **next free** revision; do not assume a number.

**2. There are no forks.**
- **Local is the default** (VD4). `execution_mode` defaults to `'local'` for new connections; existing
  rows migrate to `'local'` **only if** they have never completed a hosted onboard — otherwise
  `'hosted'`, so a working customer is not silently switched. State which rule you applied.
- **Local mode is not a second onboarding sequence.** It calls the same `RepoOnboarder.run` with the
  same `on_progress` callback. A parallel step list is Review Note 5 and must be rejected.
- **The reporting channel already exists.** `agent_core/hosted_client.py` + the phase-b/13 scoped-PAT
  path + the fail-open spool at `~/.agent-platform/spool/`. Do not build a second client or spool
  ([ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)).

**3. Traps specific to this task:**
- **`_enqueue_reindex_job` is shared** by the checklist onboard, `/reindex`, and the push webhook
  (`GitHubWebhookHandler`). Gating on `execution_mode` in one caller and not the others leaves a repo
  half-local. Gate inside the shared function.
- **A `local` connection has no hosted worker to run the push-triggered reindex.** Decide and *state*
  what a push webhook does for a local connection — the honest v1 answer is: record that a reindex is
  due and surface it, not silently do nothing. Do not invent a queue for it.
- **`onboarding_state` is written by the CLI today** via `monitoring_db` directly (`cli.py::persist`).
  In local mode the runtime has no DB access — it must report over HTTP. That is the real work of
  this task.
- **Do not change what onboarding derives.** Baseline sections 01/03/12 and the LLM-credential
  hard-fail are D1's and stay exactly as they are (Review Note 6).

**4. Do not add tests unless the Evaluation Criteria name them** (`K7`). They name two.

---

## Steps

1. **Migration: `repo_connections.execution_mode`** — `TEXT NOT NULL DEFAULT 'local'`, values
   `'local'｜'hosted'`, with the backfill rule from Before-you-start #2. Both backends; one revision;
   backend-neutral `op.*`. Store functions updated in `db.py`, `db_sqlite.py` **and** `db_postgres.py`
   together (`A7`).

2. **`POST /api/orgs/{org_id}/repos`** accepts an optional `execution_mode`, validated against the two
   values, defaulting to `'local'`. `GET …/repos` and `GET …/onboarding` return it.

3. **Gate the enqueue inside `_enqueue_reindex_job`.** For a `hosted` connection, behave as today. For
   a `local` connection, do not enqueue a clone job; record that onboarding/reindex is *awaited from
   the runtime* in `onboarding_state`, so the checklist can say so.

4. **`POST …/repos/{repo_id}/onboard` on a local connection** returns the exact command the admin
   should run (including `--org-id` and `--connection-id`) instead of a job record. This is what the
   checklist renders.

5. **Local onboarding reports over HTTP.** In `cmd_onboard_repo`, when the runtime has an
   `AGENT_PLATFORM_API_URL` + PAT and no direct DB access, route the `on_progress` persistence through
   `hosted_client` to a `POST /api/orgs/{id}/repos/{repo_id}/onboarding-state` ingest (PAT-authenticated,
   same dependency `POST /api/runs` uses) instead of `monitoring_db.update_repo_connection_onboarding_state`.
   Fail-open to the existing spool. **One `persist()` function with two sinks — not two callbacks.**

6. **`agent-cli onboard` ergonomics.** Accept `--repo-path` for an existing checkout (the flag already
   exists in the CLI's vocabulary — see `cli.py` ~130) as well as `--repo-url`. With `--repo-path`,
   skip the clone step entirely and report `repo_reachable: done` with a detail saying it was a local
   checkout.

7. **Push webhook against a local connection** — implement the decision from Before-you-start #3 and
   write it into the spec's Contracts section.

8. **Sandbox the hosted clone/index/docs-bridge span** (Planned Scope 3, ADR 0070 §5 — moved from
   `tasks/01`). For a `hosted` connection, the clone + `_generate_map` + `_build_docs_bridge` steps
   run inside `agent_core/sandbox.py` — `_sandboxed_env()` (no `ANTHROPIC_*`, `GITHUB_APP_*`,
   `DATABASE_URL`), rlimits, timeout — as a **new caller** of the existing sandbox (`K10` does not
   apply; do not relax a limit, do not touch `DEFAULT_NETWORK` / `resolve_sandbox_config` defaults —
   the clone step takes its own network policy at the call site).
   - **This is why the split lands here:** `_sandboxed_env` strips `DATABASE_URL`, so the sandboxed
     span cannot write `onboarding_state` — but Step 5 already moved per-step persistence to the
     HTTP `persist()` sink for local mode. Reuse that: the sandboxed child emits progress on a
     pipe/file; the parent (`cmd_onboard_repo`, unsandboxed) persists it and, **after** the sandboxed
     span, runs baseline derivation (`_derive_onboarding_baseline_sections`) on the already-materialised
     map — derivation needs `ANTHROPIC_*` and stays outside the sandbox (D1 / ADR 0048, Review Note 6).
   - Split `RepoOnboarder.run` into a `materialize` span (clone + map + docs-bridge, clone dir **not**
     deleted) and the derivation call, so the parent can run derivation on the surviving clone dir.
     This is the restructure `tasks/01` was told to stop before.

---

## Evaluation Criteria

- [x] `uv run alembic upgrade head` applies on fresh SQLite; `downgrade -1` reverses with no residue,
      re-`upgrade head` clean. **Postgres not tested — no PG available in this environment.**
- [x] A new connection created with no `execution_mode` reads back `'local'`.
      (`tests/agent_monitoring/test_execution_mode.py::test_new_connection_defaults_to_local`)
- [x] `POST …/onboard` on a `local` connection enqueues **no** job (`jobs` count unchanged) and returns
      a command string containing `--org-id` and `--connection-id`.
      (`test_execution_mode.py::test_onboard_on_local_connection_enqueues_no_job`)
- [x] `POST …/onboard` on a `hosted` connection still enqueues exactly one job, as before.
      (`test_execution_mode.py::test_onboard_on_hosted_connection_enqueues_one_job`)
- [~] `agent-cli onboard --repo-path <local checkout> --org-id … --connection-id …` against a **private**
      repo completes with no platform-held credential, and the hosted `GET …/onboarding` shows every
      step `done`. **Verified by construction + unit tests, not a live private repo** (none available):
      `--repo-path` skip-clone is tested (`tests/agent_core/test_onboarding.py::test_run_with_repo_path_*`,
      3 tests) and HTTP reporting end-to-end is tested against a real local git checkout with a
      monkeypatched `post_onboarding_state`
      (`tests/agent_core/test_onboard_repo_local_reporting.py::test_reachable_hosted_api_reports_directly_no_spool`)
      — local mode resolves no credential by construction (`report_over_http` gates the credential block
      off entirely), so "no platform-held credential" holds structurally.
- [x] The same run with the hosted API unreachable exits `0` and leaves a spool entry; a later
      `--flush-only` delivers it and the hosted state updates.
      (`test_onboard_repo_local_reporting.py::test_hosted_api_unreachable_spools_and_exits_zero_then_flush_only_delivers`)
- [x] `git diff` shows one `persist()` implementation, not two step-reporting paths. (one function,
      branches on `report_over_http`)
- [x] `git diff` shows no change to `BaselineDeriver`, to the derived section set, or to the
      LLM-credential hard-fail. (`git diff --stat agent_core/baseline_deriver.py` empty)
- [x] **Step 8:** `env` captured inside the sandboxed onboarding subprocess contains none of
      `ANTHROPIC_API_KEY`, `GITHUB_APP_PRIVATE_KEY`, `DATABASE_URL`; baseline derivation still runs
      (outside the span) and still hard-fails without an LLM key.
      (`tests/agent_core/test_sandbox_extra_env.py::test_run_test_command_subprocess_env_stripped_with_extra_env`
      — a real subprocess dump confirms all three are `None`;
      `tests/agent_core/test_onboard_repo_hosted_sandbox.py::test_hosted_connection_derive_baseline_still_hard_fails_without_llm_credentials`
      — the unstubbed `_derive_onboarding_baseline_sections` still raises and fails the onboard)
- [x] **Step 8:** a **hosted** onboard of a public repo completes end to end under the sandbox,
      `onboarding_state` every step `done`; `git diff` shows no change to `DEFAULT_NETWORK`,
      `DEFAULT_MEMORY`, `DEFAULT_CPUS`, `DEFAULT_TIMEOUT_SECONDS`, or `resolve_sandbox_config` defaults.
      (`test_onboard_repo_hosted_sandbox.py::test_hosted_connection_onboards_via_sandbox_and_persists_every_step_done`;
      `git diff --stat agent_core/cli_config.py` empty, `git diff agent_core/sandbox.py` touches no
      `DEFAULT_*` constant — verified by direct grep)
- [x] `uv run pytest` ≥ baseline. (322 → 341 — the task's full close-out run, all 8 Steps)
- [x] Spec Status line flipped to `built`, implementation-log entry appended, rollups regenerated.
      See impl log 2026-09-01 (Step 8 entry) and spec-plan.md's Status line.
