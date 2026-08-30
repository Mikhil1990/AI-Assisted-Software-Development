# R7 · tasks/02 — the `expected_check` verification loop + the instrumented-terminal docs

## ⚠️ Before you start

- `tasks/01` merged: `ChangeProposal`, `agent-cli infra-propose`, the SRE/Ops gate.
- Read ADR 0061 §2 (the instrumented terminal is the coding tool's terminal; the platform only
  runs read-only checks). Read R6's `cloud_query` read adapters — `expected_check` calls route
  through these, never a raw CLI.
- Record `uv run pytest` baseline.

## Steps

1. **`agent_core/cloud_ops/verify.py::run_expected_checks(proposal, tenant_env) -> CheckResult`** —
   for each `expected_check` entry, perform the read via the R6 adapter (or a bounded read-only SDK
   `get`/`describe`), compare against `expect`, return per-check `pass|fail|unverified` + the
   observed value. Never concludes `pass` from "no error" — a check with no comparable observation
   is `unverified`.
2. **`agent-cli infra-verify --proposal <id>`** — pulls the proposal from the hosted API, runs
   `run_expected_checks`, posts the `CheckResult` back onto the gate (a comment/field on the
   approval). This is the step a human (or the coding tool) runs *after* applying the commands.
3. **`agent-cli infra-propose` output** — end with an explicit instruction block: "Run these in
   your terminal, then `agent-cli infra-verify --proposal <id>`." No auto-run.
4. **Docs** — `cloud_deployment/README.md` (or a new `docs/architecture/blocks/infrastructure.md`
   section): "How a cloud change is applied" — the propose → human-runs-in-terminal →
   `infra-verify` → gate loop, and the explicit statement that the platform never issues the
   mutating call (ADR 0057 / ADR 0061 §2). Cross-link ADR 0061.
5. **Extend the R6 read-only grep test** (`tests/agent_core/test_cloud_query_readonly.py`) to also
   scan `agent_core/cloud_ops/` for the mutation-verb regex — `verify.py` included.
6. **map/** — `map/05` §1 (`infra-verify`), `map/03` (the verify step on the propose flow).
7. Append the phase-b implementation-log + `docs/status/deployment.md` entries.

## Evaluation Criteria

1. `agent-cli infra-verify --proposal <id>` (hosted API + cloud read both stubbed) with a proposal
   whose `expected_check` matches the stubbed live state → posts `pass` for that check to the gate.
2. Same with a stubbed state that does **not** match → `fail`; with a check that has no comparable
   observation → `unverified` (never silently `pass`).
3. `grep -rnE "subprocess|Popen|os\.system|\baz \b|\bgcloud \b|\baws \b|boto3.*(create|update|delete)"
   agent_core/cloud_ops/` → no match; `verify.py` reads only through R6 adapters / read-only `get`.
4. `tests/agent_core/test_cloud_query_readonly.py` now also fails if a mutation verb is added
   anywhere under `agent_core/cloud_ops/` (verify by temporarily adding one, then revert).
5. `cloud_deployment/README.md` documents the propose → apply-by-human → `infra-verify` → gate loop
   and states the platform never issues a mutating cloud call.
6. `uv run pytest` → baseline + new tests, no regression · `claude plugin validate --strict` exit 0.

## Not verified (state plainly)

- The full loop against a real cloud — needs a customer read-only credential (still none). The loop
  is exercised end-to-end only against stubs.
