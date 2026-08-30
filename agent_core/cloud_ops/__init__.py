"""Track C cloud-operations proposal artifacts (specs phase-b/22–24, ADR 0061 §2–§3).

`ChangeProposal` (in `proposal.py`) is the one artifact shape shared by the Infrastructure
agent (R7 config changes) and the DevOps agent (R8 pipeline re-runs, R9 new-pipeline
authoring): a plan + literal `commands[]` a human runs in the coding tool's terminal + a
read-only `expected_check[]` the runtime runs afterward to confirm the change landed.

The runtime **never** executes a `commands[]` entry — [ADR 0057](../../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md).
Nothing in this package shells out to `az`/`gcloud`/`aws` or calls a mutating SDK method;
`tests/agent_core/test_cloud_query_readonly.py` greps the whole package to enforce it.
"""
