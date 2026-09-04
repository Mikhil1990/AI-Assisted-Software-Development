# R16 · tasks/01 — Region-list storage and the validator

## ⚠️ Before you start

- Read [ADR 0087](../../../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
  in full — this task builds §1, §2 and §3 of it.
- Read `agent_core/cloud_credentials.py::validate_aws_grant`, `_default_aws_client_factory`,
  `_aws_adapter`, `_AWS_PROBES`, and `CloudCredential` before touching any of them. VD5(a)-(d)'s
  four existing assertions must survive unchanged in shape — only (b), the per-scope read, becomes
  region-partitioned (spec Review Note 3).
- Read `agent_monitoring/api.py` at the three region-resolution call sites: `_remediation_reference_fields`
  (~line 998), the AWS template/quick-create route (~line 3215), and `api_validate_cloud_grant`
  (~line 3376). All three currently share the identical `AGENT_AWS_REGION` → `org_runtime_config` →
  `"us-east-1"` fallback and all three change together.
- Read migration `0033_cloud_grant_evidence.py` — `validation_checks` is already a JSON list of
  `{check, ok, checked, detail, ...}` dicts. Add a `region` key to the relevant entries; do **not**
  add a new column for this.
- **VD2 is the one easy-to-get-wrong part of this task**: an empty/unset `aws_regions` must **block**
  validate and reads, never fall back to `AGENT_AWS_REGION` or `"us-east-1"`. `AGENT_AWS_REGION`
  keeps resolving a region only on the non-federated `SecretResolver` branch (the `else:` branches
  in `aws_resource_query.py`/`pipeline_query_aws.py`/`cloudwatch.py`, untouched by this task) —
  never on the federated branch this task changes.
- K7: ask before adding tests. Existing tests in `tests/agent_monitoring/test_cloud_grants.py` and
  wherever `validate_aws_grant`/`_default_aws_client_factory` are exercised will need updating to
  the new `regions: List[str]` signature — that is a signature-compatibility fix, not new coverage,
  and does not need to be asked about; ask before adding anything beyond that.

## Steps

1. **Migration: `aws_regions` on `org_cloud_grants`.** Text, nullable, comma-separated (matching
   `feature_scopes`'s existing convention on the same table). AWS-only in practice; no constraint
   needed since the column is simply unused for `azure`/`gcp` rows. Add the store-layer read/write
   support both backends already give every other grant column (`db_sqlite.py`, `db_postgres.py`).

2. **`CloudGrantUpdateRequest.aws_regions: Optional[List[str]] = None`** in `api.py`, alongside
   `aws_role_arn` — same reference-field treatment (not a credential, per the class's own
   docstring). Wire it through the PATCH route's existing update path.

3. **`CloudCredential` gains `regions: Tuple[str, ...] = ()`.** Populated only by `_aws_adapter`,
   parsed from `grant.get("aws_regions")`; left empty for Azure/GCP credentials (their adapters
   never set it — no cloud-specific branching needed, the dataclass default is empty).

4. **Rewrite `validate_aws_grant`'s region handling.** Signature moves from `region: str` to
   `regions: List[str]`. If `regions` is empty, return a single `exchange`-adjacent check (or a
   dedicated `region_configured` check) reporting `ok: False` with a message naming the fix —
   **do not** default to `"us-east-1"` or read `AGENT_AWS_REGION` anywhere in this function.
   Checks (a) exchange, (c) trust-policy binding, and (d) least-privilege stay exactly as they are
   today — single checks, not region-partitioned (Review Note 3). Only the (b) per-scope probe loop
   changes: for each granted scope, probe it in **every** configured region, appending one
   `read:<scope>` check per `(scope, region)` pair with `"region"` in its detail/entry — do not
   abort the whole function on a single `(scope, region)` failure; record it and continue to the
   next pair.

5. **Activation semantics (VD4).** The grant reaches `status: active` once every requested scope
   has at least one passing region. Compute this after the full probe loop, not fail-fast mid-loop.
   A scope with zero passing regions is a hard failure (mirrors today's behavior for a
   single-region grant with no working region); a scope with at least one passing region and at
   least one failing region is `active` with the failing region's check recorded as `ok: false`
   evidence, same spirit as VD5(d)'s existing over-privilege-still-activates precedent.

6. **`api.py`'s three call sites read `grant["aws_regions"]`, not the old fallback chain.**
   `_remediation_reference_fields`, the quick-create URL builder, and `api_validate_cloud_grant`
   all stop calling `os.environ.get("AGENT_AWS_REGION")` / `db.get_org_runtime_config(...).get("aws_region")`.
   An empty/unset `aws_regions` at the validate route is the blocked case from Step 4, surfaced as
   whatever HTTP shape the route already uses for a pre-condition failure (match the existing
   `HTTPException` pattern in that route, do not invent a new one). The quick-create URL needs
   *a* region to build the AWS console link — use the first configured region (the link opens the
   console in one region; which one is cosmetic, the deployed stack's IAM resources are global).

7. **`AGENT_AWS_REGION` stays wired exactly as it is today on the non-federated `SecretResolver`
   path** — do not touch `aws_resource_query.py`, `pipeline_query_aws.py`, or `cloudwatch.py` in
   this task (that is `tasks/02`); do not remove or repurpose the env var itself.

8. **Update `map/04-data-contracts.md`** for the new `aws_regions` column and the `region`-tagged
   `validation_checks` shape, and every doc section the `docs_sync` hook names for
   `cloud_credentials.py` / `api.py` changes.

## Evaluation Criteria

1. The migration applies cleanly (`uv run alembic upgrade head` or the project's equivalent
   check) and `aws_regions` round-trips: PATCH a grant with a region list, read it back via
   `GET …/cloud-grants/aws`, confirm the exact list survives.
2. `validate_aws_grant` called with `regions=[]` returns `status != "active"` and a check/message
   naming the missing configuration — **no** call to `boto3.client` with `region_name="us-east-1"`
   anywhere in that code path. Grep `cloud_credentials.py` for `us-east-1`; it must not appear
   outside a comment.
3. `validate_aws_grant` called with two regions, one probe raising and one succeeding for the same
   scope, produces two `read:<scope>` entries in `validation_checks` (one `ok: true`, one
   `ok: false`), each carrying its region, and the grant still reaches `status: active` for that
   scope. Show the actual returned dict.
4. `validate_aws_grant` called with two regions where **every** scope fails in **every** region
   does not reach `active`. Show the returned `status` and `last_error`.
5. Checks (a) exchange, (c) trust-policy binding, (d) least-privilege each still appear exactly
   once in `validation_checks` regardless of region count — count them for a 3-region grant and
   confirm exactly one of each, not three.
6. `grep -n "AGENT_AWS_REGION\|aws_region" agent_monitoring/api.py` shows the string only in the
   non-federated/local-path comments and in the `CloudGrantUpdateRequest`/store-layer code that is
   explicitly this unit's new `aws_regions` field — no remaining read of the old fallback chain in
   `_remediation_reference_fields`, the quick-create route, or `api_validate_cloud_grant`.
7. `grep -n "AGENT_AWS_REGION" agent_core/integrations/aws_resource_query.py agent_core/integrations/pipeline_query_aws.py agent_core/integrations/observability/cloudwatch.py`
   shows it **unchanged** from before this task (still present, still only on the `else:`
   SecretResolver branch) — proves Step 7's non-interference.
8. `uv run pytest` — count before and after, no regression; state which existing tests needed
   signature updates for `regions: List[str]` and why (K7 — updates, not additions).

## Out of scope for this task

The three read call sites' fan-out (`tasks/02`), the connect-panel region picker (`tasks/03`), any
change to GCP or Azure.
