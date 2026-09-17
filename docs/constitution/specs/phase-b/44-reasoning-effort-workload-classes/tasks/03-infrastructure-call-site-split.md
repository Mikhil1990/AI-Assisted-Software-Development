# tasks/03 — `infrastructure.py`'s propose call resolves through its own config key

**Stream `agent-context`. Depends on tasks/01+02.** One file: `agent_core/cli/infra.py`. No
migration, no SPA, no change to `agent_core/agents/infrastructure.py` itself.

## ⚠️ Before you start

- Read [ADR 0156](../../../../../decisions/0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md)
  §"`infrastructure.py` splits into class C and class C′" — this task is its implementation.
- Read `agent_core/cli/infra.py:110-118` (the narration call site) and `:341-343` (the propose
  call site) in full. **Each already calls `load_config(repo_root, agent="infrastructure")`
  independently** — one at line 110, a separate one at line 341 — so this split needs no change
  to `InfrastructureAgent` itself, no new constructor parameter, and no second client threaded
  through `ContextBus`. It is a one-line change at line 341 only.
- `InfrastructureAgent(build_llm_client(config))` at both call sites constructs a fresh agent
  instance per call already — confirm this stays true before editing (grep
  `InfrastructureAgent(` in `agent_core/` shows exactly these two production call sites plus the
  class definition).

## Steps

1. In `agent_core/cli/infra.py:341`, change
   `config = load_config(repo_root, agent="infrastructure")`
   to
   `config = load_config(repo_root, agent="infrastructure_propose")`.
   Leave line 110 (the narration call) unchanged — it stays on `agent="infrastructure"`.
2. Nothing else in this file changes: `build_llm_client(config)` and
   `InfrastructureAgent(...).propose_change(context)` are unaffected by which agent key resolved
   the config.
3. Confirm tasks/02 added an `infrastructure_propose` entry to `config/local.json`'s
   `llm.agents` block (`model: glm-5p3-flash`, `reasoning_effort: max`) — if it used a different
   key name, reconcile the two rather than adding a second key that resolves to nothing.

## Evaluation Criteria

- `grep -n 'agent="infrastructure' agent_core/cli/infra.py` shows two distinct values:
  `agent="infrastructure"` at the narration call site (~line 110) and
  `agent="infrastructure_propose"` at the propose call site (~line 341).
- `python -c "from agent_core.cli_config import load_config; from pathlib import Path; print(load_config(Path('.'), agent='infrastructure').reasoning_effort, load_config(Path('.'), agent='infrastructure_propose').reasoning_effort)"`
  prints `low max` — the two calls now resolve to different values.
- `uv run pytest tests/ -k infra` (or the full suite, user's call) — no test currently asserts on
  the literal string `"infrastructure"` as the propose call's agent key; if one does, it needs
  updating here, named explicitly rather than silently left red.
- `docs/constitution/product/map/05-surface-map.md` (or wherever the map records `agent_core/cli/`
  entry points' config resolution) is checked for a row naming `infrastructure`'s agent key —
  update it to show the split if such a row exists; if the map doesn't track this level of detail,
  say so rather than adding a new row unasked.
