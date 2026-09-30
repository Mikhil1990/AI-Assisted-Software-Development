# Spec Plan: AWS multi-region reads

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R16 — AWS multi-region reads —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/30](../30-customer-granted-cloud-access/spec-plan.md) / unit R12 (the
grant record and `validate_aws_grant` this extends) · [phase-b/31](../31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) /
unit R13 (`validation_checks`' JSON shape, reused per-region rather than replaced) ·
[phase-b/32](../32-guided-connect-experience/spec-plan.md) / unit R14 — **the limitation this
unit removes.** VD11 there states the boundary as copy on the AWS card; this unit is the fix VD11
named and deferred. · [phase-b/21](../21-infra-live-query-all-clouds/spec-plan.md) / unit R6
(`aws_resource_query.py`) · [phase-b/23](../23-pipeline-read-and-rerun/spec-plan.md) / unit R8
(`pipeline_query_aws.py`) · [phase-3/06](../../phase-3/06-observability-connector-family/spec-plan.md) /
unit A6 (`observability/cloudwatch.py`)
**Enables:** correct AWS inventory/drift/pipeline/incident reads for any customer running outside
`us-east-1` or across multiple regions — the gap [field record F7](../../../../archive/help/aws-cloud-connect-field-record.md)
first surfaced. Removes `AWS_REGION_LIMITATION_COPY` from the connect panel.
**Governing ADRs:**
[ADR 0087](../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
(**read in full before this spec**) ·
[ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 (scope-as-grant, narrowed by 0087 with a region axis) ·
[ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the `CloudCredential` seam this widens) ·
[ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(read-and-propose, unchanged — this unit adds reads, never a write) ·
[ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(no poller — validation stays connect/first-use only, and region fan-out must not become a sweep) ·
[ADR 0081](../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
(the evidence shape `validation_checks` extends)
**Status:** `built` · 2026-09-04 · unit R16 — UNIT R16 COMPLETE · stream `deployment` · tests 512 · [ADR 0087](../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md),
VD1–VD5. Mode A closed 2026-09-04. **`tasks/03` implemented** (2026-09-04) — `ConnectCloud.tsx`'s
AWS card gains a closed-list region multi-select (`AWS_REGION_CHOICES`, 14 common regions, same
convention as `CLOUD_SCOPES`) that PATCHes `{ aws_regions }` (delegate-reachable); `grantStep`'s AWS
arm now requires `aws_role_arn` **and** ≥1 region before advancing to `verify`, so the Verify button
cannot render on a region-less grant (VD2), with an inline "no region configured" message; `AWS_REGION_LIMITATION_COPY`
and its two render sites removed; `ValidationReport` groups the check list by each check's `region`
key (`CloudGrantCheck.region`, new optional field on `types.ts`), flat list unchanged for GCP/Azure
and pre-R16 grants; `docs/help/onboarding.md`'s AWS section regenerated to describe the region list
(no deployment-wide default). GCP/Azure cards byte-for-byte unchanged (conditional-set diff). `npx
tsc -b && npm run build` exit 0; pytest 512 → 512, no new tests (K7); no frontend test runner —
"verified" = source-level assertion + a real API PATCH/GET/validate round-trip via a throwaway test
(deleted). `map/01`, `map/03`, `map/04`, `map/05` reconciled. **`tasks/01` implemented** (2026-09-04) — migration
`0038` (`aws_regions` on `org_cloud_grants`), `CloudGrantUpdateRequest.aws_regions` +
read-merge-write PATCH, `CloudCredential.regions` (`_aws_adapter` via `parse_aws_regions`),
`validate_aws_grant` rewritten to `regions: List[str]` probing every `(scope, region)` pair
independently and activating once each scope has passed in at least one region (VD3/VD4),
an empty/unconfigured list blocking rather than falling back to
`AGENT_AWS_REGION`/`us-east-1` (VD2), and `api.py`'s three region-resolution call sites
repointed to the grant's own `aws_regions`; `map/04-data-contracts.md` reconciled; pytest
512 → 512 (one existing test — the `CloudGrant` TS-type parity check — updated for the new
`aws_regions` field, no new tests, K7). **`tasks/02` implemented** (this session) —
`aws_resource_query.py::query_live_resources_aws` and `pipeline_query_aws.py`
(`list_codepipelines`/`pipeline_executions`, via a new `_federated_clients` helper) fan out
sequentially across `CloudCredential.regions` on the federated branch only, tagging every
`LiveResource`/`Pipeline`/`PipelineRun` with a new `region: Optional[str]` field and
continuing past a single region's failure (raising only if every region failed, mirroring
`validate_aws_grant`'s VD3/VD4 aggregation); `cloudwatch.py::query_cloudwatch` does not fan
out (ADR 0068's one-call-per-alert bound) and instead uses `federated.regions[0]`, with a
code comment naming `AlarmArn` as the field a future alert payload would carry a real
region on (none exists today — A2/phase-3/03 is unbuilt, confirmed by reading the frozen
`query_observability` dispatch's actual parameters). The non-federated `SecretResolver`
branch in all three files is untouched (confirmed by diff — see the implementation log).
`cloud_query.py`'s and `observability/base.py`'s frozen dispatch signatures gained no
parameter (grep-verified). `map/04-data-contracts.md` and `map/01-feature-map.md`
reconciled; pytest 512 → 512, no new tests (K7). **All three tasks built — R16 closes.**

---

## Start here

**What this unit is.** Every AWS grant today reads exactly one region, resolved from an operator
env var with a hard-coded `us-east-1` floor. R14 (phase-b/32 VD11) considered and rejected adding a
single-value region field to the connect form, because it would look like a fix while silently
reintroducing the same single-region gap for the multi-region enterprises it exists to serve. This
unit is that deferred fix: a region **list** on the grant, a validator that probes every
`(scope, region)` pair independently, and read call sites that fan out across the list and tag
every result with its region.

**Read before any code, in this order:**

1. [ADR 0087](../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
   in full — it is the whole product shape of this unit.
2. [field record F7](../../../../archive/help/aws-cloud-connect-field-record.md) — the first-hand account
   of the gap, and §5 item 2's original UI recommendation (superseded by VD11, now correctly
   resolved by this unit instead).
3. `agent_core/cloud_credentials.py::validate_aws_grant` and `_default_aws_client_factory` — read
   them before touching them; the fan-out has to preserve every one of VD5(a)-(d)'s existing checks.
4. The three read call sites: `agent_core/integrations/aws_resource_query.py::query_live_resources_aws`,
   `agent_core/integrations/pipeline_query_aws.py::_client`, `agent_core/integrations/observability/cloudwatch.py::query_cloudwatch`.
   All three currently re-implement the identical region-resolution snippet; all three need the
   identical fan-out change.
5. [VD11](../32-guided-connect-experience/spec-plan.md#verified-decisions) (phase-b/32) and this
   spec's own Review Notes.

### Task split — dependency order

| Task | What it closes | Why it is its own session |
|---|---|---|
| [tasks/01](tasks/01-region-list-storage-and-the-validator.md) | `aws_regions` column + migration, `CloudCredential.regions`, `validate_aws_grant` rewritten to probe every `(scope, region)` pair independently, `api.py`'s three region-resolution call sites replaced | The schema and the validator are the load-bearing piece everything else reads from — a fan-out bug here corrupts every downstream read's evidence |
| [tasks/02](tasks/02-the-read-path-fan-out.md) | The three read call sites (Track C's `aws_resource_query.py`/`pipeline_query_aws.py`, A6's `cloudwatch.py`) fan out across `CloudCredential.regions`, tag every row, survive a partial regional failure | Depends on `tasks/01`'s `CloudCredential.regions` field; touches three files across two subsystems (Track C, observability) and needs its own verification pass per adapter |
| [tasks/03](tasks/03-the-connect-panel-region-picker.md) | The AWS card's region multi-select, the removal of `AWS_REGION_LIMITATION_COPY`, `docs/help/onboarding.md` reconciled | Depends on `tasks/01`'s `CloudGrantUpdateRequest.aws_regions` field existing server-side; pure frontend + docs, cleanly separable |

### Out of scope — named so a task does not drift into them

- **GCP and Azure.** Confirmed in ADR 0087 §*Consequences*: neither adapter takes a region
  parameter today, and neither cloud's read API is region-partitioned the way AWS's is. No task
  here touches `gcp_resource_query.py`, `azure_resource_query.py`, `observability/azure_monitor.py`,
  or `observability/gcp_errors.py`.
- **Bounded-concurrent region fan-out.** ADR 0087 rejects it for v1; sequential only.
- **A scheduled re-validation sweep across regions or grants.** [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  forbids a poller; this unit's fan-out happens inside one connect-time validate call or one
  in-run read, never on a timer.
- **Any change to what a grant can read.** Feature scopes, IAM policies, and the CloudFormation
  template's actions are R12/R13 territory; this unit only widens *where* an already-granted scope
  is read.
- **A visible operator-default pre-fill in the region picker.** Named as a deferred UX
  enhancement in ADR 0087; the picker starts empty and blocking is enforced regardless.
- **Migrating a pre-R16 grant's implicit `us-east-1` reads into a real `aws_regions` value.** By
  design (ADR 0087 §*Consequences*) a pre-R16 grant is unconfigured until an admin sets one — no
  backfill script, no inferred default.

---

## Problem

`agent_monitoring/api.py` resolves the AWS region for every purpose — the validate route, the
CloudFormation quick-create URL, the remediation reference fields — through the same three-deep
fallback: `AGENT_AWS_REGION` env var → a nonexistent `org_runtime_config["aws_region"]` key →
the literal `"us-east-1"`. Independently, three read call sites
(`aws_resource_query.py`, `pipeline_query_aws.py`, `cloudwatch.py`) each re-implement an
equivalent single-region resolution. IAM trust is global — the grant validates successfully in any
region — but every read after that point is regional. A customer whose resources sit in
`eu-west-1`, or who runs across several regions, gets a grant that reads as `active` and then
returns an empty or wrong inventory, with nothing in the product telling them why.

R14 (phase-b/32) named this and deliberately did not fix it: VD11 states the limitation as
first-class copy on the AWS card rather than shipping a single-value region field, because that
field would look like a real fix while quietly reintroducing the exact same one-region gap for
the multi-region enterprises this unit exists to serve.

## Planned Scope

| # | Requirement | State |
|---|---|---|
| 1 | `aws_regions` column on `org_cloud_grants` (comma-separated, AWS-only), `CloudGrantUpdateRequest.aws_regions` | ✅ `tasks/01` |
| 2 | `CloudCredential` gains a `regions` field, populated by `_aws_adapter` from the grant | ✅ `tasks/01` |
| 3 | `validate_aws_grant` probes every `(scope, region)` pair independently; one check per pair in `validation_checks` | ✅ `tasks/01` |
| 4 | Grant activates once every requested scope has succeeded in at least one region (ADR 0087 §3) | ✅ `tasks/01` |
| 5 | An empty/unconfigured region list blocks validate and blocks reads — no silent `AGENT_AWS_REGION`/`us-east-1` fallback on the federated path | ✅ `tasks/01` |
| 6 | `api.py`'s three region-resolution call sites (remediation reference fields, quick-create URL, validate route) read the grant's `aws_regions` instead of the old fallback chain | ✅ `tasks/01` |
| 7 | `AGENT_AWS_REGION` keeps working, narrowed to the non-federated `SecretResolver` path only | ✅ `tasks/01` |
| 8 | `aws_resource_query.py`, `pipeline_query_aws.py` fan out sequentially across `CloudCredential.regions` on the federated path; every returned row/run tagged with its region. `cloudwatch.py` uses `federated.regions[0]` instead (ADR 0068 bounds it to one call per alert — no fan-out there by design) | ✅ `tasks/02` |
| 9 | One region's read failure does not abort the read for the other configured regions | ✅ `tasks/02` |
| 10 | AWS card gains a region multi-select; `AWS_REGION_LIMITATION_COPY` removed | ✅ `tasks/03` |
| 11 | Connect flow blocks "finish connecting" / validate until at least one region is chosen, matching #5 | ✅ `tasks/03` |
| 12 | `docs/help/onboarding.md`'s AWS section reconciled; no reference to a deployment-wide region default remains | ✅ `tasks/03` |

## Existing System Fit

| Surface | Today | After |
|---|---|---|
| `org_cloud_grants` | R12/R13/R14 columns, no region concept | `+aws_regions` (Text, nullable, comma-separated) |
| `CloudGrantUpdateRequest` (`api.py`) | `aws_role_arn`, no region field | `+aws_regions: Optional[List[str]]`, same reference-field treatment |
| `CloudCredential` (`cloud_credentials.py`) | `{credential, expiry, grant_id}` | `+regions: Tuple[str, ...]`, empty for non-AWS |
| `validate_aws_grant(grant, org_id, *, region: str, ...)` | one region, fail-fast on first scope-read failure | `regions: List[str]`, probes every `(scope, region)` pair, aggregates |
| `api.py` region resolution (3 call sites) | `AGENT_AWS_REGION` → `org_runtime_config["aws_region"]` (nonexistent) → `"us-east-1"` | reads `grant["aws_regions"]`; empty is a `400`/blocked state, not a fallback |
| `aws_resource_query.py`, `pipeline_query_aws.py`, `cloudwatch.py` | one `resolver.resolve("aws-region", ...)` call each | federated branch fans out over `federated.regions`; `SecretResolver` branch unchanged (single region) |
| `ConnectCloud.tsx` AWS card | `AWS_REGION_LIMITATION_COPY` (static explanatory text, no field) | region multi-select, validated client-side against #5 |
| `docs/help/onboarding.md` | states the single-region limitation | states the region list the customer must configure |

**The seam that does not move:** `agent_core/integrations/cloud_query.py`'s and
`observability/base.py`'s frozen dispatch signatures are untouched (ADR 0079 §3) — the fan-out
lives inside each AWS-only adapter, exactly where the region-resolution logic already lives today.

## Functional Behavior (proposed)

**Connect.** The admin configures one or more AWS regions on the grant (`tasks/03`). Until at
least one is set, the AWS card cannot move past `pending` — validate refuses with a message naming
the fix.

**Validate.** `validate_aws_grant` runs the exchange once, then probes each granted scope in each
configured region. Every `(scope, region)` pair is one entry in `validation_checks`. The grant
reaches `active` once every scope has at least one passing region; a failing region on an
otherwise-working grant is recorded as a failed check, not a blocking error.

**Read.** Track C's inventory/pipeline reads and A6's CloudWatch enrichment fan out sequentially
across the grant's region list, tagging every row with its region. A region that errors mid-fan-out
does not blank the read for the others — the caller gets what succeeded plus a per-region note on
what did not.

**Non-federated / local.** Nothing here changes for `execution_mode=local` or any deployment
without a cloud grant: `AGENT_AWS_REGION` keeps resolving one region for the `SecretResolver` path
exactly as it does today.

## Verified Decisions

**VD1 — storage is a new column on `org_cloud_grants`, not `org_runtime_config` and not derived.**
Same reasoning migration `0031` already used for `feature_scopes` (per-grant lifecycle, full-replace
upsert risk, ADR 0036's one-cloud-per-org trap). Settled in [ADR 0087](../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
§1.

**VD2 — an empty region list blocks, on both validate and read; `AGENT_AWS_REGION` narrows to the
non-federated path only.** No silent fallback to `us-east-1` or to the operator's env var for a
federated grant. Settled in ADR 0087 §2. Closes this unit's namesake gap (F7) by construction
rather than by a better default.

**VD3 — validation is per-`(scope, region)`, additive to the existing `validation_checks` JSON
shape.** No new evidence column; a `region` key is added to each check entry migration `0033`
already stores. Settled in ADR 0087 §3.

**VD4 — a grant activates once every scope has succeeded in at least one region; a failing region
is a warning-shaped check, not a blocker.** Mirrors ADR 0078 §5's existing VD5(d) precedent
(over-privilege is a warning that still activates). Settled in ADR 0087 §3.

**VD5 — read fan-out is sequential, per-region-tagged, and partial-failure-tolerant; GCP and Azure
are unaffected.** No concurrency introduced; neither other cloud's adapter takes a region parameter
today and neither has a region-partitioned read API. Settled in ADR 0087 §4 and §*Consequences*.

## Decisions Required Before Implementation

**All answered, this session.** [ADR 0087](../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
carries the product shape. Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Region-list storage: new `org_cloud_grants` column, `org_runtime_config`, or derived?~~ | **RESOLVED** — new column, `aws_regions` (VD1; ADR 0087 §1) |
| 2 | ~~What does an empty/unconfigured region list mean, and does `AGENT_AWS_REGION` still apply to a federated grant?~~ | **RESOLVED** — blocks; `AGENT_AWS_REGION` narrows to the non-federated `SecretResolver` path only (VD2; ADR 0087 §2, user-confirmed) |
| 3 | ~~Validator granularity: one check per `(scope, region)`, or one check per scope aggregating regions?~~ | **RESOLVED** — one check per `(scope, region)` pair, additive to the existing evidence shape (VD3; ADR 0087 §3) |
| 4 | ~~Does one failing region block the whole grant from activating?~~ | **RESOLVED** — no; activates on any success per scope, mirroring VD5(d) (VD4; ADR 0087 §3, user-confirmed) |
| 5 | ~~Connect-panel UX: multi-select shape, default, and what an empty list means there~~ | **RESOLVED** — multi-select, starts empty, blocks "finish connecting" until non-empty, matching VD2 (`tasks/03`) |
| 6 | ~~Read fan-out: sequential or bounded-concurrent, and the failure model when one region errors?~~ | **RESOLVED** — sequential, per-region-tagged, partial-failure-tolerant (VD5; ADR 0087 §4) |
| 7 | ~~Do GCP and Azure need a parallel change?~~ | **RESOLVED** — no; confirmed in code, neither adapter is region-partitioned (VD5; ADR 0087 §*Consequences*) |

---

## Review Notes

Read these **now**. Each names a regression that passes a naive reading of the criteria.

1. **A pre-R16 AWS grant does not become usable by accident.** `aws_regions` is NULL/empty on every
   grant created before this unit ships. Do not backfill it from the old `AGENT_AWS_REGION`/
   `us-east-1` default — that default may have been silently wrong, and preserving it by inference
   defeats VD2's entire point. The grant simply reads as unconfigured until an admin sets a region.
2. **Do not let the fan-out become a sweep.** Every fan-out in this unit happens inside one
   connect-time validate call or one in-run read — never a background loop over grants or regions.
   [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
   still applies; nothing here schedules anything.
3. **`validate_aws_grant`'s existing checks (a)-(d) do not become per-region.** Only (b), the
   per-scope read probe, is region-partitioned. (a) the exchange, (c) trust-policy binding, and (d)
   least-privilege are properties of the *role*, not of a region, and stay single checks exactly as
   they are today. Multiplying all four checks by region count would be wrong, not just verbose.
4. **A `checked: false` row (IAM read denied by design, VD5(c)/(d) unchanged) is not a per-region
   concept** — do not try to fan it out. It stays exactly as it is: reported once, not per region.
5. **The Azure `azure_region_note` / GCP equivalent must not appear.** This unit is AWS-only by
   name and by ADR 0087's own evidence; a task that adds a region concept to either other cloud's
   card, adapter, or grant row has drifted outside scope — see Out of scope above.
6. **`AGENT_AWS_REGION` is not removed.** It is narrowed, not deleted — it still resolves a region
   for the non-federated `SecretResolver` path, which real self-hosted deployments depend on today.
   Deleting the env var or its resolution in that branch is a regression this unit does not intend.
7. **A single region in the list is not a special case.** A customer who configures exactly one
   region should see identical validate/read behavior to today's pre-R16 single-region grant —
   the fan-out loop over a one-element list, not a separate code path.
