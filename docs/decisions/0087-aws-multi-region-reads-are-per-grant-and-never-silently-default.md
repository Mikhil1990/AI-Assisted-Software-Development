# 0087. AWS multi-region reads are per-grant, never silently defaulted, and validate independently per region

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-09-04
**Unit:** R16 — AWS multi-region reads · spec
[phase-b/34](../constitution/specs/phase-b/34-aws-multi-region-reads/spec-plan.md) ·
stream `deployment`
**Narrows:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 (scope is a grant with feature checkboxes — this adds a region axis to the AWS leg only) and
[VD11](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md#verified-decisions)
(phase-b/32), which stated the single-region limitation as copy rather than building the fix.
**Does not change:** [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)'s
read-and-propose boundary, [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
no-poller rule, or [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)'s
credential seam.

## Context

Every AWS grant today validates and reads against one region, resolved as
`os.environ["AGENT_AWS_REGION"]` → `(org_runtime_config or {}).get("aws_region")` (a key that has
never existed) → the hard-coded literal `"us-east-1"` — in `agent_monitoring/api.py` (three call
sites: the remediation reference fields, the CloudFormation quick-create URL, and the validate
route) and independently re-implemented in `agent_core/integrations/aws_resource_query.py`,
`pipeline_query_aws.py`, and `observability/cloudwatch.py`. A customer running outside
`us-east-1`, or spread across regions, gets a grant that validates cleanly and then reads back
empty or wrong — with no signal that anything is misconfigured. [Field record
F7](../help/aws-cloud-connect-field-record.md) is the first-hand account of exactly this gap.

[VD11](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md#verified-decisions)
(phase-b/32, 2026-09-04) considered and rejected the obvious fix — a single `aws_region` field on
the connect form — for a specific reason: it closes the single-region-elsewhere case while
*silently reintroducing the identical gap* for the multi-region enterprises the unit exists to
serve, now behind a field that looks configured. VD11's own words: "a silent continental default
in a security-adjacent flow is not acceptable." R16 is the fix VD11 deferred, and this ADR exists
because the same reasoning, applied honestly, forecloses two easy answers a naive multi-region
implementation would reach for: falling back to `AGENT_AWS_REGION`/`us-east-1` when a grant's
region list is empty, and failing the whole validate call the moment one region of several
misbehaves.

## Decision

**A region list lives on the AWS grant, is never silently defaulted, and each region validates
independently.**

### 1. Storage — a new column on `org_cloud_grants`, not `org_runtime_config`

`aws_regions` (Text, nullable, comma-separated — e.g. `"us-east-1,eu-west-1"`), added by
migration, AWS-only (NULL/unused for `azure`/`gcp` rows). This is the same shape and the same
reasoning migration `0031` already used for `feature_scopes`: `org_runtime_config` is a
documented full-replace upsert, so a partial write from the connect panel would silently clobber
other grant fields; a grant has a lifecycle a static routing row has no concept of; and a column on
`org_runtime_config` would make region a deployment-wide property when it is a **per-grant,
customer-declared** one — exactly like every other reference field `CloudGrantUpdateRequest`
already carries (`aws_role_arn` sits right beside where `aws_regions` goes).

### 2. An empty region list blocks, it does not fall back

**A federated AWS grant with no region configured cannot validate and cannot be read from.** Not
`us-east-1`, not `AGENT_AWS_REGION`, not any other silent substitute — the exact failure mode this
ADR exists to close off in VD11's own terms. `validate_aws_grant` refuses with a clear message
naming the fix (configure at least one region) rather than guessing one; every read call site
(`aws_resource_query.py`, `pipeline_query_aws.py`, `cloudwatch.py`) does the same on the federated
path.

**`AGENT_AWS_REGION` keeps its existing job, narrowed to the path it always actually served.** It
remains exactly what it already is for `execution_mode=local` and every self-hosted deployment
without a cloud grant: the operator's own single-region default for the `SecretResolver`
static-key path (`aws-access-key-id`/`aws-secret-access-key` resolved from an env var or a secret
store the operator controls). It stops being consulted anywhere in the **federated grant** path —
it was never a customer-facing knob, and letting an operator's own deployment default silently
stand in for a *specific customer's* region choice is precisely the conflation VD11 rejected for
`org_runtime_config`.

### 3. Each `(scope, region)` pair validates and activates independently

`validate_aws_grant` moves from "any read failure fails the whole call" to probing every granted
scope in every configured region and reporting one check per `(scope, region)` pair (additive to
the existing `validation_checks` JSON list — migration `0033`'s shape, no new column). **The grant
activates once every requested scope has succeeded in at least one region**; a region that fails
surfaces as `ok: false` evidence on its own check rows rather than blocking the customer's other,
correctly-configured regions from ever reaching `active`.

This mirrors a precedent [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md#5-scope-is-a-grant-with-feature-checkboxes-never-a-broad-managed-read-all)
already set at §5 VD5(d): an over-privileged role is a warning that still activates, because the
customer's own IAM is the authority on what they chose to grant. A regional outage or a
half-finished multi-region rollout on the customer's side is the same shape of "real, observable,
not ours to gate on" — the alternative (one bad region holds every correctly-configured region
hostage) punishes exactly the multi-region enterprise this unit was opened to serve.

### 4. Reads tag every row with its region and never let one region's failure blank the whole call

Track C's AWS adapters and the CloudWatch observability adapter fan out **sequentially** across
the grant's region list (no concurrency — typical region counts are customer-chosen and small, and
none of these call sites carry any threading today). Every returned row/event carries its source
region. One region raising does not abort the read for the others; it is recorded and the call
returns what it could, the same resilience posture §3 establishes for validation.

## Rejected alternatives

- **Fall back to `AGENT_AWS_REGION` → `us-east-1` when a grant's region list is empty.** This is
  today's behavior, widened to a new column instead of fixed. Rejected: it is the identical silent
  default VD11 already rejected once, one layer down — an empty list would look exactly as
  "configured" as a filled-in single-value field did, and fail the same way.
- **AGENT_AWS_REGION seeds a visible pre-fill in the connect form.** Considered as a softer middle
  ground (show the operator default, let the customer confirm or change it). Rejected for the
  federated path specifically because it re-introduces an operator-controlled value into a
  customer-owned configuration surface — the two audiences (whoever runs this deployment,
  whoever owns the AWS account being read) should never be conflated in one field's default. It
  remains available as *product copy* if a later UX pass wants a suggestion, but it does not
  resolve credential/region blocking.
- **All-or-nothing validation, widened to multi-region.** Keeps `validate_aws_grant`'s existing
  fail-fast shape exactly as it is today, just looping over regions before the first failure wins.
  Rejected: a customer with five correctly configured regions and one drifted one can never reach
  `active`, which is a worse outcome than today's single-region validate for exactly the
  multi-region enterprise this unit serves.
- **Bounded-concurrent region fan-out on reads.** Considered for latency. Rejected for v1 as
  unnecessary complexity: none of the three read call sites have any concurrency today, customer
  region counts are self-selected and expected to be small, and a security-adjacent credential
  path is not where a first threading pattern belongs. Revisit if a real customer's region count
  makes sequential fan-out a measured problem.

## Consequences

- **One new column, no new table.** `aws_regions` on `org_cloud_grants`, additive to
  `CloudGrantUpdateRequest` beside `aws_role_arn`.
- **`validate_aws_grant`'s signature and control flow change**: `region: str` becomes a list, and
  the fail-fast-on-first-failure shape becomes probe-everything-and-aggregate. Existing single-
  region callers/tests need updating to the new shape (K7 — ask before adding *new* tests; updating
  existing ones to match a changed signature is not new coverage).
- **A pre-R16 AWS grant is not automatically usable** — it has no `aws_regions` value and will read
  as unconfigured until an admin sets one. This is a deliberate consequence of §2, not an oversight:
  a grant that read `us-east-1` under the old silent default may have been reading the wrong thing
  all along, and this ADR does not want to preserve that by construction.
- **`CloudCredential` gains a `regions` field**, populated only by the AWS adapter from the grant's
  `aws_regions`; empty/unused for Azure and GCP, which stay out of scope (§5, next section).
- **Three read call sites (`aws_resource_query.py`, `pipeline_query_aws.py`, `cloudwatch.py`) gain
  an internal fan-out loop** on the federated path only; the `SecretResolver`/local path is
  untouched and stays single-region, matching `AGENT_AWS_REGION`'s narrowed §2 role.
- **GCP and Azure are unaffected**, confirmed by reading both adapters: GCP's Cloud Asset Inventory
  `list_assets` is project-scoped and already spans every region in that project; Azure's resource
  listing is subscription/resource-group-scoped with the same property. Neither adapter takes a
  region parameter today. AWS alone has region-partitioned regional API endpoints (the tagging API,
  CloudWatch Logs, CodePipeline), which is the entire reason this ADR is AWS-only.

## Explicitly deferred — not rejected

- **Bounded-concurrent read fan-out**, if a real customer's region count makes sequential latency a
  measured problem.
- **A visible operator-default pre-fill in the connect form's region picker** — copy/UX only, does
  not change the blocking behavior in §2.
- **GCP/Azure region-scoped reads**, if either ever grows a genuinely region-partitioned read (none
  exists today).
