# Task 01 — Delete `deploy`, relocate the codebase-map projector, relabel the sandbox

**Spec:** [phase-b/18 — Onboarding is Job A Only](../spec-plan.md) · **Unit R4** · **Mode B** · **Stream:** `deployment`
**Depends on:** nothing new (R2 / phase-b/16 `tasks/01`+`02` shipped; `v0.6.0` released). **Blocks:** task 02, task 03.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Start here**, all **8 § Review Notes**, and **§ Verified
   Decisions VD1, VD5, VD6**. Read
   [ADR 0056](../../../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)
   in full (it is short) — the four-shapes table is binding. Read the last two entries of
   [direction-wedge.md](../../../../../status/direction-wedge.md) and of
   [deployment.md](../../../../../status/deployment.md).
2. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`.
   R2 close-out recorded **152 passed** (2026-08-30). No test imports `DeploymentAgent`
   (checked at synthesis) — if yours does, surface it, do not absorb it.
3. **This is a closed-decision task.** `agent-cli deploy` is **deleted**, not kept
   (VD1). The projector script is **relocated**, not copied, and `scripts/` is **not**
   packaged (VD5). `agent-cli review`, the `github_action/` composite, and the
   `cloud_deployment` adapters are **not touched** (VD6, Review Note 1).
4. **Read these symbols first** (graph → snippet; do not whole-file `cli.py`):
   `agent_core/cli.py::cmd_deploy`, `::cmd_review` (the fallback-hint block ~L117–123),
   `::cmd_doctor` (hint strings ~L2463, ~L2486), `::main` (epilog ~L2506, the `deploy`
   subparser ~L2527–2532, line 23 import);
   `agent_core/agents/deployment.py` (whole file — 39 lines);
   `agent_core/agents/onboarding.py::RepoOnboarder._generate_map` (~L124–143);
   `scripts/codebase_memory_to_codebase_map.py::build_map`, `::resolve_binary`,
   `::find_project`, `::main`;
   `scripts/bootstrap_repo.py::generate_codebase_map` (~L147–183 — the other caller).
5. **Scope:** `agent_core/` + `scripts/` + `docs/roadmap/phase-0-dev-sandbox.md` only. No
   SKILL.md, no other docs (task 02), no `map/` edits (task 02), no `agent_monitoring/`,
   no `pyproject.toml` `packages` change, no version bump (task 03).
6. **K7:** no new tests unless the deletion breaks an existing one and moving it is the
   fix — ask first.

---

## Steps

### 1. Grep the blast radius

```
grep -rn "DeploymentAgent\|cmd_deploy\|agents.deployment\|agents\.deployment\|import deployment" agent_core/ tests/
grep -rn "codebase_memory_to_codebase_map" agent_core/ scripts/ tests/
```

Record every hit in the hand-off. Expected: `cli.py` (import + `cmd_deploy` + subparser),
`agents/deployment.py` itself, `agents/onboarding.py` (docstring mention + the
`_generate_map` shell-out), `scripts/bootstrap_repo.py` (one shell-out). No test hits.

### 2. Relocate the codebase-map projector into `agent_core/`

Create **`agent_core/context/codebase_map_project.py`** by moving the body of
`scripts/codebase_memory_to_codebase_map.py` into it **unchanged** — `is_mappable`,
`GeneratorError`, `resolve_binary`, `run_tool`, `server_running`, `find_project`, `rows`,
`build_map`, and the constants. Add one public entry point the callers use in-process:

```python
def generate_map_file(
    repo_path: Path,
    output_path: Path,
    root: str = "src",
    *,
    binary: Optional[str] = None,
    home_override: Optional[str] = None,
) -> Path:
    """Resolve the codebase-memory-mcp binary, find the project for `repo_path`, build the
    map for `root`, write JSON to `output_path`, return it. Raises GeneratorError on any
    failure. This is what RepoOnboarder and bootstrap_repo.py call — no subprocess back
    into a scripts/ path."""
```

Fix the relative-path reference in the module docstring (`../docs/decisions/...` →
`docs/decisions/...`).

**`scripts/codebase_memory_to_codebase_map.py` becomes a thin shim** — keep only `main()`
(the argparse CLI), re-import everything it needs from the new module:

```python
#!/usr/bin/env python3
"""CLI shim — the projector logic now lives in agent_core/context/codebase_map_project.py
(relocated per ADR 0056 §5 so agent-cli onboard-repo runs from a no-checkout install).
Kept for human / CI use: `python scripts/codebase_memory_to_codebase_map.py <repo> -o <out>`."""
import sys
from agent_core.context.codebase_map_project import main

if __name__ == "__main__":
    sys.exit(main())
```

Move `main()` into the new module (so the shim can import it). Confirm the shim still works:
`python scripts/codebase_memory_to_codebase_map.py --help`.

### 3. Repoint `RepoOnboarder._generate_map` to call it in-process

In `agent_core/agents/onboarding.py`, replace the `subprocess.run([sys.executable, str(META_REPO_ROOT / "scripts" / ...)])`
block with a direct call to `codebase_map_project.generate_map_file(clone_dir, output_map_path, scan_root, home_override=str(home_override))`.
Keep the `RepoOnboarderError` wrapping (catch `GeneratorError`, re-raise as
`RepoOnboarderError` with the same message). Update the class docstring line that says it
"calls the same map-generation script" → "calls `agent_core.context.codebase_map_project`".
`META_REPO_ROOT` may now be unused in this file — remove it if so.

### 4. Repoint `bootstrap_repo.py`'s call site

In `scripts/bootstrap_repo.py::generate_codebase_map`, replace the `subprocess.run` to the
projector script with a call to `codebase_map_project.generate_map_file(...)` (import at
module top). This is the **only** change to `bootstrap_repo.py`'s logic (Review Note 3).

### 5. Delete `agent-cli deploy`

- `agent_core/cli.py` line 23: delete `from agent_core.agents.deployment import DeploymentAgent`.
- Delete `cmd_deploy` (~L181–189).
- Delete the `deploy` subparser block in `main` (~L2527–2532: `deploy_parser = ...` through
  `deploy_parser.set_defaults(func=cmd_deploy)`).
- In the `main` epilog, delete the `  deploy  — onboard a repo from a GitHub URL` line.
- **Delete `agent_core/agents/deployment.py`.**
- `grep -rn "cmd_deploy\|DeploymentAgent" agent_core/` → no hits.

### 6. Fix the two `agent-cli deploy` hint strings in `cli.py`

- `cmd_review` fallback (~L119–122): `"Run \`agent-cli deploy --repo-url ...\` first, or pass --repo-path."`
  → `"Run \`agent-cli onboard-repo --repo-url ...\` first, or pass --repo-path."`
- `cmd_doctor` (~L2463): `"...required by \`agent-cli deploy\` and the native context commands"`
  → `"...required by \`agent-cli onboard-repo\` and the native context commands"`.
- `cmd_doctor` (~L2486): `"...run \`agent-cli deploy --repo-url <url>\` for this repo first"`
  → `"...run \`agent-cli onboard-repo --repo-url <url>\` for this repo first"`.

### 7. Relabel the dev sandbox

- `scripts/bootstrap_repo.py` module docstring (L2): replace `"""Automated, repeatable
  bootstrap script for Phase 0 setup on any repository."""` with a note that this is an
  **internal dev-sandbox script only** — forks the target, injects a synthetic breaking
  change, writes a CI file; **not an onboarding path, not packaged, not customer-facing**
  (the connected-org path is `agent-cli onboard-repo`). Reference ADR 0056 §2.
- `docs/roadmap/phase-0-dev-sandbox.md`: update the `Deploy Agent: agent-cli deploy` line
  to state the subcommand is removed and the sandbox is now `python scripts/bootstrap_repo.py <repo-url>`,
  invoked directly by a developer.

### 8. Local no-checkout proof

```
python -m build            # or: pip wheel . --no-deps -w /tmp/wheel
cd /tmp && python -m venv v && v/bin/pip install <path-to-wheel>[monitoring]
v/bin/agent-cli --help                       # no 'deploy' listed
v/bin/agent-cli onboard-repo --repo-url https://github.com/<small public repo> --scan-root <root>
```

Needs `codebase-memory-mcp` on PATH. Expected: exits 0, prints the map summary JSON. If
`codebase-memory-mcp` is not available locally, record that this step is deferred to
task 03's container and say so explicitly — do not mark it verified.

### 9. Suite + hand-off

- `uv run pytest` — at or above the recorded baseline. Report the number.
- `docs/status/phase-b-implementation-log.md`: dated entry per § 2.3.1 — steps by number,
  the grep output from step 1, the `agent-cli --help` output, the pytest before/after,
  files touched (incl. the deleted file and the new module), exactly where task 02 starts.
- Do **not** flip any Status line (task 03).
- Do **not** edit `map/` (task 02 does, alongside the doc rewrites).

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` output pasted in the log, before first edit |
| 2 | `deploy` gone | `agent-cli --help` (installed wheel) has no `deploy`; `grep -rn "cmd_deploy\|DeploymentAgent" agent_core/` → nothing; `test ! -e agent_core/agents/deployment.py` |
| 3 | Projector relocated, not copied | `agent_core/context/codebase_map_project.py` defines `build_map` + `generate_map_file` + `main`; `scripts/codebase_memory_to_codebase_map.py` is ≤10 lines importing from it; `grep -c "def build_map" scripts/ agent_core/ -r` → 1 |
| 4 | `scripts/` not packaged | `pyproject.toml` `[tool.setuptools.packages.find]` unchanged (`agent_core*`/`agent_monitoring*`/`agent_human*`) |
| 5 | In-process call | `grep -n "subprocess\|scripts/" agent_core/agents/onboarding.py` → no `scripts/` path, no subprocess for map generation; `RepoOnboarder` imports `codebase_map_project` |
| 6 | `bootstrap_repo.py` logic otherwise untouched | `git diff scripts/bootstrap_repo.py` touches only the docstring + the `generate_codebase_map` call site |
| 7 | Hints repointed | `grep -n "agent-cli deploy" agent_core/cli.py` → nothing |
| 8 | No-checkout `onboard-repo` runs | fresh-venv `agent-cli onboard-repo --repo-url <public repo>` exits 0 with a `codebase-map.json` — **or** explicitly deferred to task 03 with reason stated |
| 9 | Sandbox relabelled | `bootstrap_repo.py` docstring + `phase-0-dev-sandbox.md` say "dev-sandbox only, not an onboarding path, not packaged" |
| 10 | Suite green | `uv run pytest` at or above baseline; any moved/deleted test named in the log |
| 11 | Log entry | implementation-log entry with real command output; task 02 start point named |
