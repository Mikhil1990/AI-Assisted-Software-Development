# R6 · tasks/02 — Infrastructure agent + `--cloud` / `--question` + Activity digest

## ⚠️ Before you start

- `tasks/01` is merged: `cloud_query.query_live_resources` dispatches to all three clouds,
  read-only, grep-tested.
- Read `agent_core/agents/infra_audit.py::InfraDigestAgent` and `agent_core/cli.py::cmd_infra_audit`
  (~L915–1050) + its parser (~L2887). Read `agent_core/agents/registry.py` (how it discovers a new
  agent module, its skill path, its arch block, and `_HITL_ROWS`).
- **A live cloud run needs a customer-granted read-only credential and there is no such customer
  (phase-4/02 VD3).** Every criterion below runs against a **stubbed adapter** (monkeypatch
  `cloud_query.query_live_resources`). Do **not** run against a real subscription — that is a
  separate creds session, noted in the spec Status line.
- Record `uv run pytest` baseline (expect 161, +1 from `tasks/01`).
- K7: ask before adding tests beyond the one narration/grounding test named below.

## Steps

1. **`agent_core/agents/infrastructure.py::InfrastructureAgent(BaseAgent)`** — the superset agent.
   `execute(context)` narrates the structured read on `context`: a live inventory
   (`list[LiveResource]`), the drift lists (if a `--live` Bicep diff ran), and, if
   `context` carries `infra_question`, an answer to it. Prompt vocabulary stays cloud-agnostic
   (carry `InfraDigestAgent`'s rules: no invented resources, concise bullets). Keep
   `InfraDigestAgent` working — either subclass it or have `InfrastructureAgent` compose it for the
   pure-drift-digest path (phase-4/02's scheduled digest must not regress).
2. **`agent_core/infra_audit.py`** — add `run_live_inventory(tenant_env) -> InventoryReport`
   (calls `cloud_query.query_live_resources`, wraps in a frozen dataclass + fingerprint, same shape
   as `InfraAuditReport`). `run_live_drift_check` switches its Azure-only `query_live_resources`
   import to `cloud_query` (behaviour identical for Azure).
3. **`agent_core/cli.py::cmd_infra_audit`** — add `--cloud {azure,gcp,aws}` (default from
   `tenant_env.cloud_provider`), `--question <text>`. Flow: resolve tenant → `run_live_inventory`
   (+ `run_live_drift_check` when `--live` and Bicep present) → put inventory / drift / question on
   the `ContextBus` → `InfrastructureAgent(load_config(..., agent="infrastructure")).execute` →
   `create_audit_report(kind="infra")` with the narration + structured payload. `--dry-run` prints,
   no persistence (existing flag).
4. **`agent_core/cli_config.py`** — ensure `agent="infrastructure"` resolves a config (fall back to
   the `infra_audit` agent config if no distinct block — no new required config).
5. **Registry discovery files** — `claude_plugin/skills/infrastructure/SKILL.md` (a real skill stub:
   what it does, `agent-cli infra-audit --cloud … --question …`, the read-only-only boundary,
   report-run step) and `docs/architecture/blocks/infrastructure.md` (arc42 block, links §07). Add
   `"infrastructure": []` or the right rows to `registry.py::_HITL_ROWS` (judgement — R6 is
   read-only, likely `[]`; R7 adds the gate rows).
6. **`map/` reconciliation** — `map/02-module-graph.md`: new `agent_core/agents/infrastructure.py`,
   `integrations/cloud_query.py`, `aws_resource_query.py`, `gcp_resource_query.py` rows + edges.
   `map/01-feature-map.md`: an Infrastructure-agent feature row. `map/05-surface-map.md` §1: the
   `infra-audit --cloud`/`--question` flags. `map/03-runtime-flows.md`: add the R6 flow block
   (mark it built).
7. **`cloud_deployment/README.md`** — the VD3 read-only-role table (Azure Reader / AWS
   `ReadOnlyAccess` / GCP `roles/viewer`) + the `AGENT_AWS_*` / `AGENT_GCP_*` env names.
8. Append the phase-b implementation-log entry; append a `docs/status/deployment.md` dated entry.

## Evaluation Criteria

1. `agent-cli infra-audit --cloud aws --question "what compute is running" --dry-run` with
   `cloud_query.query_live_resources` monkeypatched to a 3-resource fixture → exit 0; stdout is a
   narration that names **only** the 3 fixture resources and answers the question; no
   `audit_reports` row written (`--dry-run`).
2. Same without `--dry-run` → one `audit_reports` row `kind="infra"` created; its payload carries
   the structured inventory + the narration.
3. `agent-cli infra-audit --live` (Azure, Bicep fixture with known drift, stubbed live set) →
   behaves exactly as phase-4/02 did (drift digest unchanged) — a regression check on
   `InfraDigestAgent`'s path.
4. `agent-cli infra-audit --cloud openstack` → argparse exit 2, `invalid choice: 'openstack'`.
5. `uv run python -c "from agent_core.agents.registry import get_agent_registry;
   print([e['name'] for e in get_agent_registry()])"` → includes `infrastructure`, with a non-null
   `skill_path` and `blocks_path` (files from step 5 exist).
6. `uv run pytest` → **≥ 162 passed** (161 baseline + the `tasks/01` file; +1 here for the
   narration-grounding test — a fixture resource list, assert the narration mentions no other
   resource name). No unrelated test regressed.
7. `grep -rn "propose\|--propose\|create_\|start-pipeline\|az .*create" agent_core/agents/infrastructure.py`
   → no match (R6 is read-only; proposals are R7).
8. `claude plugin validate --strict` → exit 0 (the new skill stub is valid).

## Not verified (state plainly in the log)

- A live query against a real Azure / GCP / AWS subscription — no customer credential (phase-4/02
  VD3). The adapters are structurally checked (import cleanly, one `list` call) but not run against
  a real account.
- The GCP Cloud Asset Inventory API's project-enablement requirement, if any — documented in the
  VD3 table, not exercised.
