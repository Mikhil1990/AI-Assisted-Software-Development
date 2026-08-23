# Task 01: Connect, Ephemeral Indexing, and the Onboarding Checklist

**Spec:** [Onboarding & First-Run Experience](../spec-plan.md) — Implementation Plan steps 1–5
(onboarding as a job, per-step progress, checklist endpoint, connect + checklist UI, product-rules
bootstrap)

**Depends on:** [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md) (`repo_connections`,
Alembic chain, `Identity`/org membership) and
[phase-d/04](../../04-workspace-shell-and-navigation/spec-plan.md) (SPA-only shell — this task's UI
lives in the SPA, no server-rendered page).

**Session split:** this spec's ten Implementation Plan steps are two sessions. This task is the
connect/index/checklist half — verifiable end-to-end without the Feature Dossier machinery.
[Task 02](02-feature-dossier-and-ratification.md) is the dossier/ratification half and depends on
this task's job-action and checklist plumbing existing first.

All decisions answered — see spec-plan.md § Verified Decisions D1–D4, D6. This task covers D1, D2,
D3, D6. (D4 is "no demo repo" — nothing to build. D5's dossier work is task 02.)

**Progress: Step 1 done and verified live (2026-08-23)** — see
[phase-d-implementation-log.md](../../../../../status/phase-d-implementation-log.md) 2026-08-23 for
the full account, including two findings that changed this task's approach mid-session (both
recorded in this file's Before-you-start #1 and #2 below, and confirmed with the user before
proceeding). **Steps 2–6 are not started.** Next session picks up at Step 2.

---

## ⚠️ Before you start — address these first

**1. `agent-cli deploy` is Phase 0's guinea-pig test-fixture pipeline, not general onboarding —
confirmed by reading `scripts/bootstrap_repo.py` in full before writing any code here.** `cmd_deploy`
(`agent_core/cli.py:155`) → `DeploymentAgent.run` (`agent_core/agents/deployment.py`) shells out to
`bootstrap_repo.py`'s `main()`, which: (a) `setup_fork_and_clone()` forks the target repo to the
*operator's own* GitHub account via `gh repo fork` and clones that fork — not the connecting org's
repo; (b) `commit_all_changes()` hardcodes a specific developer's git identity
(`git config user.name "Mikhil1990"` / `user.email "shetty.mik@gmail.com"`) into every commit;
(c) `select_and_apply_breaking_change()` deliberately injects a synthetic breaking change via an LLM
call and commits it on a `test/breaking-change` branch — a fixture for exercising the Change Impact
CI workflow, never something to do to a real customer's repository; (d) `setup_ci_workflow()` points
at a composite Action under `{operator_username}/{repo}`. **None of (a)–(d) is reusable for web
onboarding**, and running them against a connected org's real repo would be wrong, not just
non-compliant with D1/D2's no-durable-clone rule.

What *is* reusable, unchanged: `generate_codebase_map(clone_dir, scan_root)`
(`bootstrap_repo.py:147`) and `generate_product_constitution(clone_dir, codebase_map_path,
repo_name, llm_config)` (`bootstrap_repo.py:180`) are already generic — they take a plain
`clone_dir` path and have no fork-specific state. The web onboarding job calls these two functions
directly (import them from `scripts/bootstrap_repo.py`, or promote them into `agent_core/` if
`scripts/` isn't meant to be imported as a library — check for a reason it's under `scripts/` before
moving anything). It does **not** call `cmd_deploy`/`DeploymentAgent`/`bootstrap_repo.py main()`.

This means Step 1 below is new code — a small, ephemeral clone helper (plain `git clone`, no fork,
temp dir, deleted after) that the onboarding job uses to produce a `clone_dir` for those two
functions to run against — not a `--ephemeral` flag bolted onto the existing fixture pipeline.
`bootstrap_repo.py`'s own Phase-0 workflow is untouched by this task.

**2. "Isolated per-run `codebase-memory-mcp` instance" (D2) is a `HOME` override, not a DB-path
flag — confirmed against the installed binary.** `codebase-memory-mcp cli index_repository --help`
offers no storage-path override; `strings` on the binary shows it resolves `.codebase-memory/` and
`.codebase-memory.json` relative to `$HOME` and errors "HOME not set" with no fallback. Each
onboarding job's map-generation subprocess call must run with `env={**os.environ, "HOME":
str(tmp_home_dir)}` (or a minimal explicit env, not a full copy, if that's cleaner) — giving it a
completely fresh, isolated storage root, never the real dev-machine `$HOME`'s `.codebase-memory/`
that a live MCP server in this session might hold open. Delete `tmp_home_dir` after the job, win or
fail. Do not attempt to pass a DB path as a CLI flag — it doesn't exist on this tool.

**3. `JobWorkerPool._run_job` (`agent_core/orchestrator.py:203`) already runs *any* `agent-cli`
subcommand as a job** — `cmd = agent_cli_command + [job["action"]] + ["--initiated-by", ...] + argv`.
Step 1 does not need new orchestrator machinery; it needs `enqueue_job(action="deploy", argv=[...,
"--ephemeral"])` (or equivalent) wired from a new API route, plus `--ephemeral`'s onboarding-specific
follow-on steps (checklist persistence, docs-bridge indexing) sequenced after it — either as
additional queued jobs chained on completion, or steps inside one job's argv. Prefer chaining discrete
jobs (repo-reachable → map → product-rules-check → docs-bridge) over one monolithic job, since the
checklist's per-step granularity (Implementation Plan step 2) needs a natural place to update between
them.

**4. Per-step progress needs a place to live.** `repo_connections` (from spec 01) is the natural home
per this spec's Data Changes section — add nullable per-step status/timestamp/count/error columns (or
one JSON `onboarding_state` column, whichever `db_sqlite.py`/`db_postgres.py`'s existing column
conventions favor — check how `jobs` or `runs` already store structured per-step data before
choosing) via a **new Alembic revision** chained after `0005_actor_attribution` (down_revision points
to it), per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) —
`init_db` is retired as a DDL author, do not add raw `CREATE`/`ALTER` to `db_sqlite.py`/`db_postgres.py`.

**5. Any store function touching `repo_connections` goes in three places together (A7):**
`agent_monitoring/db.py` (the router), `db_sqlite.py`, and `db_postgres.py`. `list_repo_connections`
already exists in both backends (`db_sqlite.py:551`, `db_postgres.py:606`) as the pattern to extend,
not replace.

**6. Product rules bootstrap (step 5) reads `ProductRules` (`agent_core/context/codebase_map.py:154`),
which already degrades to `""` and logs a warning when `rules_path` doesn't exist** — the "optional,
degrade don't block" behavior (D3) is already the *default* when the file is simply absent. This
task's actual work is surfacing that state on the checklist (not silently absent) and offering a
template-seed action — not building new fallback logic that already exists.

**7. Re-check the baseline.** `uv sync --extra dev --extra monitoring && uv run pytest` before your
first edit. This spec's `Start here` records 81 passed as of spec 01's close-out — confirm the current
count, don't assume it still holds after specs 02–04.

---

## Steps

1. **New `agent-cli onboard-repo` subcommand** (new function, new `cli.py` entry — not a flag on
   `cmd_deploy`): plain `git clone --depth 1 <repo_url> <tempdir>` (no fork, no `gh` call); a fresh
   `tmp_home_dir` per invocation; calls `generate_codebase_map(clone_dir, scan_root)` with the
   `codebase-memory-mcp` subprocess launched under `HOME=tmp_home_dir` (Before-you-start #2 — either
   thread an `env` override through `generate_codebase_map`/`codebase_memory_to_codebase_map.py`'s
   `run_tool`, or wrap the call at this new subcommand's level if threading it through is a larger
   diff than warranted); calls `generate_product_constitution(...)` if requested; deletes `clone_dir`
   and `tmp_home_dir` after, success or failure (`try`/`finally`).
2. **New API route to start onboarding**, e.g. `POST /api/orgs/{id}/repos/{repo_id}/onboard` —
   membership-checked like every other `/api/orgs/{org_id}/...` route, calls
   `enqueue_job(action="onboard-repo", argv=[repo_url, ...], ...)`, returns the job id.
3. **Per-step onboarding state**, persisted via the new Alembic revision from Before-you-start #4 and
   the matching `db.py`/`db_sqlite.py`/`db_postgres.py` functions: mark repository-reachable,
   map-built (with counts), product-rules (found/missing/skipped), docs-bridge-indexed (with counts),
   updated as each stage of the job completes.
4. **`GET /api/orgs/{id}/repos/{repo_id}/onboarding`** — returns the checklist state from step 3.
5. **Connect + checklist UI** in the SPA (`frontend/src/pages/`): a form to connect a repo, and a
   checklist view polling the endpoint from step 4, showing per-step ☑/☐/⚠️ with counts and errors.
6. **Product-rules bootstrap UI**: when the checklist shows product rules missing, offer "start from a
   template" (writes a starter `product-rules.md` into the connection's onboarding record — check
   where `codebase_map.py::ProductRules` expects to find the file for a hosted/ephemeral repo, since
   there is no durable server-side clone to write it into permanently) or "skip" (explicit
   acknowledgment, recorded, never blocking).

---

## Evaluation Criteria

- [x] `agent-cli onboard-repo <url>` run against a real small repo leaves no durable clone or
      `codebase-memory-mcp` DB behind afterward — **verified live 2026-08-23** against the installed
      binary, isolated `.db` file confirmed and confirmed absent from the real `$HOME`'s store
- [ ] `agent-cli deploy` (the existing Phase-0 command) is untouched — a quick local run against the
      eShop fork still forks to the operator's account, injects the breaking change, and commits
      exactly as before this task
- [ ] `POST /api/orgs/{id}/repos/{repo_id}/onboard` enqueues a job and returns its id; the job appears
      via the existing `GET /api/jobs/{id}` (or equivalent) with status transitioning
      pending → running → succeeded/failed
- [ ] `GET /api/orgs/{id}/repos/{repo_id}/onboarding` reflects each step's real status as the job
      progresses — not all-or-nothing
- [ ] A repo connected with no `product-rules.md` completes onboarding (does not block), and the
      checklist shows the missing-rules warning
- [ ] The template-seed action produces a starter file the next agent run's `ProductRules` picks up
- [ ] `uv run pytest` passes at the pre-change baseline count or higher
- [ ] `docs/status/backend-ui.md` and any `map/` rows for the new routes/columns are reconciled (A3/A4)
