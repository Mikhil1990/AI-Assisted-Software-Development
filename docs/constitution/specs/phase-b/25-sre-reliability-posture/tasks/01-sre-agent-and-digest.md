# R10 · tasks/01 — `SREAgent` + `sre_digest.collect_signals` + `agent-cli sre-digest`

## ⚠️ Before you start

- Units **R6** (`phase-b/21`) and **R8** (`phase-b/23`) merged — `run_live_inventory` /
  `run_live_drift_check`, `pipeline_query.recent_runs`.
- Read: `agent_core/agents/infra_audit.py` (the digest-agent pattern); `agent_core/agents/
  incident_learning.py` (how incidents are fetched); `phase-4/01`'s audit output shape
  (`audit_reports` `kind` for the architecture audit); `agent_core/agents/registry.py`.
- Record `uv run pytest` baseline. K7: acceptance tests only, no net-new coverage without asking.

## Steps

1. **`agent_core/sre_digest.py::collect_signals(repo_root, tenant_env=None, ci_system=None) ->
   SignalBundle`** — deterministic, no LLM. Gathers: cloud inventory + drift (R6, skip if no
   `tenant_env`), recent pipeline runs (R8, skip if no `ci_system`), the latest `phase-4/01`
   architecture-audit `audit_reports` row, recent incidents (`incident_learning`, skip if none).
   Each sub-signal is tagged `present` / `absent` (VD3).
2. **`agent_core/agents/sre.py::SREAgent(BaseAgent)`** — `execute(context)` where `context` carries
   the `SignalBundle`. System prompt: you are a problem-finder; produce a posture digest with the
   exact headings `## Reliability Posture`, `## Risks`, `## Check Before Release`; every Risk names
   its signal source and a severity (`low|medium|high`); **never** propose a remediation command or
   a change — where a fix is warranted, say which agent (Infrastructure / DevOps) could propose one.
   Do not invent a signal not in the bundle.
3. **`agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}] [--repo-path .]
   [--dry-run]`** — resolve inputs → `collect_signals` → `SREAgent.execute` →
   `create_audit_report(kind="reliability")` (skip on `--dry-run`). No gate, no proposal.
4. **Registry files** — `claude_plugin/skills/sre/SKILL.md` (states the read-only, propose-nothing
   boundary + the report-run step), `docs/architecture/blocks/sre.md` (arc42 block, links §11
   Risks). `_HITL_ROWS["sre"] = []` (it opens no gate).
5. **map/** — `map/02` (`agent_core/sre_digest.py`, `agents/sre.py`), `map/01` (SRE feature row),
   `map/05` §1 (`sre-digest`), `map/03` (the SRE digest flow).
6. Append the phase-b implementation-log + `docs/status/deployment.md` entries.

## Evaluation Criteria

1. `agent-cli sre-digest --cloud aws --system github --dry-run` with `collect_signals`
   sub-readers monkeypatched to a bundle carrying: 1 drifted resource, 1 failed pipeline run, 1
   architecture-audit finding → exit 0; the digest's `## Risks` names all three, each with a source
   and a severity; no `audit_reports` row (`--dry-run`).
2. Without `--dry-run` → one `audit_reports` row `kind="reliability"`; **no** approval / gate row
   created (assert the approvals table is untouched).
3. `agent-cli sre-digest --repo-path <fixture>` with **no** `--cloud` and **no** `--system` → exit
   0; the digest says the cloud and pipeline views are absent; it does not crash (VD3).
4. `grep -rnE "ChangeProposal|commands\s*=|iac_patch|post_cloud_proposal|create_approval|\baz \b|\bgcloud \b|\baws \b|start-pipeline"
   agent_core/agents/sre.py agent_core/sre_digest.py` → **no match**.
5. `get_agent_registry()` includes `sre` with a non-null `skill_path` + `blocks_path` and an empty
   HITL row list.
6. `collect_signals` makes only read calls — it reuses R6/R8 read adapters (covered by
   `test_cloud_query_readonly.py`); a new assertion checks `sre_digest.py` triggers the same grep.
7. `uv run pytest` → baseline + acceptance tests, no regression · `claude plugin validate --strict`
   exit 0.

## Where tasks/02 picks up

The D4 §11 seam documentation, the catalog reconciliation (R10 built), and a final consolidated
grep proving the whole Track C surface (`agent_core/cloud_ops/`, `integrations/*_resource_query.py`,
`pipeline_query*.py`, `agents/{infrastructure,devops,sre}.py`) issues no mutating cloud call.
