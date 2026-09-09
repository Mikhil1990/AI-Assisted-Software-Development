# 0111. The cbm 0.10.x account daemon retires onboarding's per-job cache isolation

**Status:** Accepted — 2026-09-10
**Date:** 2026-09-10

## Context

phase-d/06 Verified Decision **D2** made each onboarding / reindex job spawn its
`codebase-memory-mcp` (cbm) `index_repository` subprocess with `HOME` pointed at a fresh
temp directory, so the target repo indexed into a throwaway per-job cache instead of the
dev machine's shared one. Two worries motivated it, both framed against cbm **0.9.0**:

- **(a) pollution** — a customer repo indexed on a dev machine would appear in the dev's
  shared graph;
- **(b) corruption** — `cli index_repository` wrote the SQLite graph directly, and two
  writers against a single-writer DB corrupt it (the same premise behind
  [ADR 0010](0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)'s
  "single-writer rule" and `guardrails.md` N2).

The mechanism is `agent_core/context/codebase_map_project.py::run_tool`'s `home_override`
parameter, threaded through `generate_map_file` / `server_running` and the
`--home-override` CLI flag, and set by `agent_core/agents/onboarding.py::RepoOnboarder._generate_map`
and `agent_core/cli/onboard.py`.

**The local toolchain moved cbm 0.9.0 → 0.10.8 on 2026-09-09.** 0.10.x introduced an
exclusive **account daemon**: while any cbm server or daemon holds a cache directory, any
command run against a *different* cache dir — via `HOME` override or the new
`CBM_CACHE_DIR` / `CBM_RUNTIME_DIR` env knobs — hard-exits with *"CBM could not start
because the active account daemon uses a different cache directory."* Verified live: same
cache as the daemon works; any isolated cache is refused. D2's mechanism is therefore
**dead** on 0.10.x, and the 3 onboarding integration tests
(`tests/agent_core/test_onboard_repo_hosted_sandbox.py`,
`tests/agent_core/test_onboard_materialize_sandboxed.py::…_public_repo_end_to_end`) fail
on every `uv run pytest` where the MCP server is up (suite at **650 passed**, 653 − 3).

The full diagnosis is the 2026-09-10 entry in `docs/status/agent-context.md`; the decision
to **adopt 0.10.8, not downgrade** is already on that ledger. This ADR closes *how*.

## Decision

**On cbm 0.10.x the onboarding / reindex path stops isolating its cache. It indexes the
target repo into the ambient, daemon-coordinated store as its own named project, and
removes that project when the job finishes (best-effort, win or fail). One code path,
local and hosted. The `home_override` parameter and the `--home-override` flag are
removed.**

Reasoning, decision by decision:

1. **Isolation is no longer needed.** Worry (b) is moot: the 0.10.x account daemon *is*
   the write-coordination point — every command, including `index_repository`, is
   daemon-mediated, which is precisely why isolated caches are refused. There is no longer
   a second raw writer to corrupt anything. Worry (a) shrinks to cosmetic: each repo is
   its own project in the graph (`list_projects` / `--name` / `--target-projects`), so a
   customer repo indexed on a dev machine is a namespaced extra project row, not
   contamination of the dev's project — and the job deletes it on completion. Accepting a
   transient extra project beats maintaining a mechanism the tool now actively rejects.

2. **Same answer hosted and local — one code path.** The hosted onboarding worker runs in
   an ephemeral per-run container ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md))
   with no cbm daemon and no shared store; its cache is isolated *by construction*, thrown
   away with the container. So "index into the ambient store" is already isolated there
   for free. A split — `CBM_CACHE_DIR` isolation retained hosted-only, dropped locally —
   would add a conditional branch whose hosted arm is exercised only in production, for no
   benefit over the container's own ephemerality. Rejected.

3. **`server_running()` and ADR 0010's two-writer clause are narrowed, not repealed.**
   ADR 0010 gets an append-only amendment. On 0.10.x the daemon coordinates writes, so
   `cli index_repository` against a *distinct* project (the target repo) is safe alongside
   a live session — the onboarding path no longer needs the server-liveness skip.
   `guardrails.md` N2 ("never re-index the graph from the CLI") still stands **as an
   operational rule for this repo's own project**: re-indexing the project a live MCP
   session is serving is still needless churn and still goes through the MCP
   `index_repository` tool. The follow-up simplifies or removes the `server_running` guard
   on the onboarding path only.

4. **The 3 integration tests are reworked, not skipped.** They should exercise the real
   0.10.x path — index the fixture repo into the ambient daemon store as its own project,
   generate the map, assert on it, then `delete_project` the fixture — rather than being
   `skip`-gated on server presence, which would hide the path production actually runs.
   Test changes are K7 — the follow-up `/tech-change` session raises them explicitly.

5. **The umask/permissions check resolves itself.** cbm 0.10.8's
   `private_dir_group_writable_ancestor` check flagged the 0775 directory `run_tool`
   creates for the override HOME (`Path(home_override, ".cache", "codebase-memory-mcp")`,
   line ~143) under the user's `umask 002`. Removing `home_override` removes that mkdir.
   Any directory the onboarding job still creates (the ephemeral clone dir, the map output
   dir) is created mode **0700** in the follow-up.

## Consequences

- **D2's isolation mechanism is retired.** phase-d/06's D2 row is annotated with a dated
  pointer here (the 0003/0008 amendment pattern — the row is not rewritten). D1's
  guarantee is untouched: still no durable server-side copy of customer code; the
  ephemeral clone and any per-job project are deleted after the run.
- **`home_override` / `--home-override` leave the codebase** in the follow-up — a public
  surface change; `map/04-data-contracts.md` §6's `--home-override` paragraph is annotated
  now and removed then.
- **ADR 0010 is narrowed** by a dated amendment: its single-writer rule and the
  generator's server-liveness skip no longer bind the onboarding path on cbm 0.10.x.
- **A dev machine running the onboarding integration tests briefly holds an extra project**
  in its shared graph, removed on test teardown. Accepted.
- **Deferred:** nothing here changes how *this* repo's own graph is indexed or the N2 rule
  governing it. The `CBM_CACHE_DIR` / `CBM_RUNTIME_DIR` knobs are noted as existing but are
  not adopted — the ambient store is the target.
- **Follow-up:** one `/tech-change` (Mode-B-shaped) session — remove `home_override`
  plumbing from `run_tool` / `generate_map_file` / `_generate_map` / `cli/onboard.py`,
  simplify `server_running` on the onboarding path, add `delete_project` cleanup, create
  job dirs 0700, rework the 3 tests (K7). Expected suite: **653 passed**.
