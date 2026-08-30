# R7 · tasks/01 — `ChangeProposal` + `agent-cli infra-propose` + the SRE/Ops gate

## ⚠️ Before you start

- Unit **R6** (`phase-b/21`) is merged — `cloud_query.query_live_resources`,
  `InfrastructureAgent`, the read-only grep test.
- Read: R6's agent + CLI path; `agent_core/integrations/github_pr.py` (draft-PR params);
  `agent_monitoring` approvals creation + `approvals.assigned_to` and `_require_assigned_or_substitute`
  (specs `phase-b/14`, `phase-b/15`); `agent_core/hosted_client.py::post_job`;
  `agent_core/infra_audit.py::discover_bicep_files`.
- **Hosted persistence is settled (spec VD6, user 2026-08-30):** the proposal is an `approvals`
  row with `kind="cloud_change"` carrying the proposal JSON in its payload — **no** new table, **no**
  `POST /api/cloud-proposals` route. `post_cloud_proposal` POSTs to the existing approvals-creation
  endpoint with the new `kind`; it renders in the existing Inbox via the existing `assigned_to`.
- Record `uv run pytest` baseline.
- K7: ask before adding tests beyond the proposal-shape + gate-creation + no-mutation tests named
  in Evaluation Criteria (they are acceptance criteria).

## Steps

1. **`agent_core/cloud_ops/__init__.py` + `agent_core/cloud_ops/proposal.py`** — the
   `ChangeProposal` frozen dataclass (VD1 fields exactly), `to_markdown()`, `to_json()`, and a
   `validate()` that rejects a shell-string in `commands` (must be `list[str]` argv) and any
   `commands` entry whose first token is not `az` / `gcloud` / `aws`.
2. **The agent** — add `propose_change(context) -> ChangeProposal` to `InfrastructureAgent` (new
   module only if the method exceeds ~80 lines). System prompt: given the current read + the change
   intent, produce the VD1 structure; commands are literal and minimal; always include a `rollback`
   and at least one read-only `expected_check`. The agent never returns a command that applies
   without a matching `expected_check`.
3. **IaC detection** — `agent_core/cloud_ops/iac.py::find_declaring_template(repo_root,
   resource_hint) -> Path | None`: reuse `discover_bicep_files`; add a `*.tf` name-grep. Returns the
   template file if the resource is declared, else None.
4. **Draft PR** — when a template is found and `--open-pr` is set, render `iac_patch` as an edit to
   that file and open a **draft** PR through `github_pr.py` (`draft=True`). Never push to a branch
   that isn't a fresh proposal branch.
5. **`agent-cli infra-propose`** — new subparser: `--cloud {azure,gcp,aws}` (required), `--change`
   (required, the intent text), `--repo-path` (default `.`), `--open-pr` (flag), `--dry-run`
   (print, no hosted call, no PR). Flow per the spec's Functional Behavior. Deterministic except the
   one `InfrastructureAgent` LLM call.
6. **Hosted persistence** — `agent_core/hosted_client.py::post_cloud_proposal(body, *, api_url,
   pat)` → the existing approvals-creation endpoint with `kind="cloud_change"` (VD6). Server side: store the proposal, open one
   approval `assigned_to` the SRE/Ops slot (resolve via the org's persona assignment; admin
   substitute allowed; **S6 auto-coverage excluded** unless an admin enabled this gate kind).
   Fail-open spool like `report-run` if the hosted API is unreachable.
7. **`_HITL_ROWS`** in `agent_core/agents/registry.py` — add the row(s) linking `infrastructure` to
   the relevant `docs/product/hitl-decision-model.md` line for a cloud-change approval (add that
   line to the HITL doc if absent — judgement).
8. **map/** — `map/02` (new `cloud_ops/` package + `infra_change` path + `post_cloud_proposal`),
   `map/05` §1 (`infra-propose`) + §6 (the gate `kind` / route), `map/04-data-contracts.md` if the
   approvals payload gains a documented shape, `map/03` (the propose flow).

## Evaluation Criteria

1. `agent-cli infra-propose --cloud azure --change "add a Storage account 'applogs'"
   --repo-path <fixture-with-bicep> --dry-run` (agent LLM stubbed to a canned `ChangeProposal`) →
   exit 0; stdout has: a summary, a `risk`, a literal `az storage account create …` argv, a Bicep
   patch hunk against the fixture's template, a `rollback`, an `expected_check`.
2. Same with a fixture that does **not** declare the resource → `iac_patch` is null, no PR, commands
   only.
3. `ChangeProposal.validate()` rejects `commands=["az storage account create ..."]` (one string)
   and `commands=[["rm","-rf","/"]]` (first token not a cloud CLI) — unit-tested.
4. Non-`--dry-run` (hosted API stubbed) → `post_cloud_proposal` called once; the stub records one
   approval created with `assigned_to` = the fixture org's SRE/Ops user and status `pending`;
   proposal JSON stored.
5. `grep -rnE "subprocess|os\.system|Popen|shell=True|boto3.*(create|update|delete)|\baz \b|\bgcloud \b|\baws \b"
   agent_core/cloud_ops/ agent_core/agents/infra_change.py` (and the `InfrastructureAgent` propose
   method) → **no match** (the only exception, `expected_check` execution, routes through R6's read
   adapters — verify it does).
6. Approving the stub gate triggers **no** command execution (assert the runtime has no
   on-approve hook; a test that resolves the approval and checks nothing ran).
7. `--open-pr` path calls `github_pr.py` with `draft=True` on a fresh branch — never `push` to
   `main`/an existing branch (unit-tested with a stubbed git).
8. `uv run pytest` → baseline + the new acceptance tests, no regression · `claude plugin validate
   --strict` exit 0.

## Where tasks/02 picks up

The `expected_check` capture loop (run the read-only checks after a human applies, post the result
to the gate), the README "instrumented terminal" documentation, and extending the R6 read-only grep
test to cover `agent_core/cloud_ops/`.
