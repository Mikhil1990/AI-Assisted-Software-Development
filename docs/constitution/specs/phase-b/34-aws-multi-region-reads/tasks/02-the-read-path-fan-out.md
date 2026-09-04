# R16 · tasks/02 — The read-path fan-out

## ⚠️ Before you start

- **`tasks/01` must be built** — this task consumes `CloudCredential.regions`, which does not
  exist until then.
- Read [ADR 0087](../../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
  §4 and *Consequences*.
- Read all three call sites in full before changing any of them —
  `agent_core/integrations/aws_resource_query.py::query_live_resources_aws`,
  `agent_core/integrations/pipeline_query_aws.py::_client`,
  `agent_core/integrations/observability/cloudwatch.py::query_cloudwatch`. They currently share one
  region-resolution shape almost verbatim; keep that symmetry in the rewrite so a future reader can
  still tell at a glance they're the same pattern.
- **The non-federated (`SecretResolver`) branch in each of these three functions is out of scope
  and must not change.** Only the `if federated is not None:` branch gains the fan-out. Local /
  self-hosted deployments with no cloud grant must see zero behavior change.
- `agent_core/integrations/cloud_query.py`'s and `observability/base.py`'s frozen dispatch
  functions (`query_live_resources`, `query_observability`) keep their exact signatures — the
  fan-out lives inside the adapter, never at the dispatch (ADR 0079 §3, spec Existing System Fit
  "the seam that does not move"). Do not add a `region` or `regions` parameter to either dispatch
  function.
- `pipeline_query_aws.py::_client` returns a single `boto3` client, not a list of results — check
  how its caller (`PipelineQueryContext`/`query_live_pipelines_aws` or equivalent) uses that client
  before deciding whether the fan-out belongs in `_client` itself or in its caller. Read the whole
  call chain first; do not assume the same shape as the other two adapters without checking.
- K7: ask before adding tests.

## Steps

1. **`aws_resource_query.py::query_live_resources_aws`.** On the federated branch
   (`if federated is not None:`), loop over `federated.regions` (never empty by the time this runs —
   `tasks/01` already blocks an unconfigured grant before a federated credential resolves for it;
   if `federated.regions` is somehow empty here, raise the same clear error `tasks/01`'s validator
   uses, do not silently pick a region). For each region, build a `resourcegroupstaggingapi` client
   scoped to that region and run the existing pagination loop. Tag each `LiveResource` with its
   source region — check `LiveResource`'s current shape (`agent_core/integrations/cloud_query.py`)
   and add a `region` field if it does not already generalize to one; this is one shared type across
   all three clouds' resource queries, so confirm adding a field here does not break Azure/GCP's
   construction of the same type (they can simply pass `region=None` or omit it, whichever the
   dataclass default supports — do not make it required if that breaks the other two clouds'
   call sites). One region raising must not stop the loop over the remaining regions — catch,
   record what's needed for Evaluation Criterion 3, and continue. The non-federated branch is
   unchanged: single region, no loop, no `region` tagging (or tag with `tenant_env.aws.region` for
   consistency if that's a one-line addition — check whether it breaks Evaluation Criterion 4).

2. **`pipeline_query_aws.py`.** Apply the same shape, informed by what Step "Before you start"'s
   call-chain read found: fan out `codepipeline:ListPipelines`/`ListPipelineExecutions` across
   `federated.regions` on the federated branch, tag each pipeline/run with its region, one region's
   failure does not blank the others.

3. **`observability/cloudwatch.py::query_cloudwatch`.** `alert_ref` (the log group name) is named
   by the incoming alert payload, not by the platform — a CloudWatch alarm fires in one specific
   region, so **this one is different from the other two**: read the alert payload's own region
   if it carries one, and use *that* one region rather than fanning out across the whole grant's
   region list (a fan-out here would issue N-1 pointless queries against log groups that don't
   exist in the wrong regions, for an incident-enrichment call that ADR 0068 explicitly bounds to
   one call per alert). If the alert payload has no region of its own, fall back to the first
   region in `federated.regions` and say so in a code comment — do not silently guess. Confirm this
   reasoning against the actual `alert_ref`/caller shape before implementing; if the incoming
   webhook payload already carries an AWS region (check the CloudWatch alarm SNS payload shape used
   upstream), thread it through instead of guessing.

4. **Partial-failure model, all three.** A region-level exception is caught at the point of the
   per-region call, recorded (log + a per-region marker in whatever the function returns), and does
   not propagate out of the whole function unless **every** region failed — in which case raise, so
   the caller still sees a hard failure when there is genuinely nothing to return (matching each
   function's existing contract of raising when there's nothing usable).

5. **Reconcile `map/04-data-contracts.md`** for the region-tagged read shapes and any doc section
   the `docs_sync` hook names.

## Evaluation Criteria

1. `query_live_resources_aws` against a federated grant with two configured regions, mocked so one
   region returns resources and the other raises, returns the first region's resources with a
   region tag and does not raise — show the returned list and each item's `region`.
2. Same setup with **both** regions raising: the function raises, matching today's single-region
   behavior when the one available region fails. Show the exception.
3. `query_live_resources_aws` against a **non-federated** `tenant_env` (no grant) is byte-for-byte
   unchanged from before this task — same single region, same call shape, same return type. Diff
   the function's behavior on this path before/after.
4. `pipeline_query_aws.py`'s equivalent fan-out is demonstrated with the same two-region
   mocked setup as Criterion 1, and its non-federated path is unchanged (mirroring Criterion 3).
5. `query_cloudwatch` is demonstrated using the alert payload's own region when present, and state
   in the log exactly what upstream shape was checked to confirm whether the payload carries a
   region — this criterion is not satisfiable by assertion alone; show the real payload shape
   consulted.
6. `grep -n "region" agent_core/integrations/cloud_query.py agent_core/integrations/observability/base.py`
   shows no new parameter on `query_live_resources`/`query_observability`'s own signatures — the
   fan-out is confirmed to live inside the adapters, not the dispatch.
7. `uv run pytest` — count before and after, no regression.

## Out of scope for this task

Region-list storage and the validator (`tasks/01`, already built), the connect-panel picker
(`tasks/03`), GCP, Azure, bounded-concurrent fan-out (ADR 0087 rejects it for v1).
