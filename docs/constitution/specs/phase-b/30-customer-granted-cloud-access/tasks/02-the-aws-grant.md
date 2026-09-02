# R12 · tasks/02 — The credential seam and the AWS grant

## ⚠️ Before you start

- `tasks/01` must be done: the issuer mints tokens and `org_cloud_grants` exists. Confirm by
  fetching `/.well-known/jwks.json` and creating a `pending` AWS grant before writing anything.
- Read the spec plan's **Verified Decisions** and **Review Notes** in full. Notes **1**, **4**, **5**
  and **6** all land in this task.
- Read [ADR 0079](../../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
  in full, then `agent_core/git_credentials.py` **in full** — this module is the same shape, and
  "same shape" means the module-level `_ADAPTERS` dict, thin adapter functions, and `None` meaning
  *fall back to ambient/existing*, not a loose resemblance.
- Read [ADR 0078](../../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §2 and §5's AWS column. The permission list is closed — `tag:GetResources`,
  `logs:FilterLogEvents`, `logs:DescribeLogGroups`, `codepipeline:ListPipelines`,
  `codepipeline:ListPipelineExecutions`, expanded per granted scope. **`ReadOnlyAccess` is
  rejected**; if the template ends up carrying it "to get the read working", this task has failed
  its purpose (Review Note 6).
- Read all three AWS call sites before editing any of them:
  `agent_core/integrations/aws_resource_query.py`, `agent_core/integrations/pipeline_query_aws.py`,
  `agent_core/integrations/observability/cloudwatch.py`. All three already build a `boto3` client
  with explicit keys, so all three change the same way.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **Create `agent_core/cloud_credentials.py`** — the module ADR 0079 decides. It carries
   `CloudCredential` (a frozen dataclass: the per-cloud credential object, `expires_at`, and the
   grant id it came from), the module-level `_ADAPTERS` dict, and
   `resolve_cloud_credential(cloud, org_id, feature, conn) -> CloudCredential | None`. Lazy-import
   `agent_monitoring.db` inside the resolve function, as `git_credentials.py` does. **Importing this
   module must pull in no cloud SDK** — every SDK import is lazy, inside an adapter function.
2. **The AWS adapter.** Read the org's `aws` grant; if absent or not `active`, return `None`
   (Review Note 4 — this is the supported `execution_mode=local` path, not an error). Otherwise mint
   a token via `tasks/01`'s helper for that grant's audience, call
   `sts:AssumeRoleWithWebIdentity` against `aws_role_arn` with the grant's `external_id` as the
   session name qualifier, and wrap the returned key/secret/session-token triple in a
   `CloudCredential` with the STS-reported expiry.
3. **Template generation.** Add the AWS branch of `GET
   /api/orgs/{id}/cloud-grants/{cloud}/template`, rendering a CloudFormation template that creates,
   in the customer's account: an `AWS::IAM::OIDCProvider` for our issuer URL with the grant's
   audience as its client id; and an `AWS::IAM::Role` whose trust policy admits **only** that
   provider with `StringEquals` conditions on both `aud` (the grant's audience) and `sub`
   (`org:<org_id>`) — never a wildcard on either — carrying an inline policy holding exactly the
   actions for the granted feature scopes and nothing else.
4. **The validator.** Add `POST /api/orgs/{id}/cloud-grants/{cloud}/validate`, admin-only,
   implementing VD5 (a)–(d) for AWS: the assume succeeds and returns creds expiring within an hour;
   one representative read per granted scope succeeds (`get_resources` / `filter_log_events` /
   `list_pipelines`); the role's trust policy is bound to this grant's audience and not a wildcard;
   and the attached policy is not `ReadOnlyAccess` / `ViewOnlyAccess` (a **warning that still
   activates**, per VD5 — not a block). Write the outcome through
   `set_org_cloud_grant_validation`. **No scheduled re-validation of any kind** (VD4, Review Note 8).
5. **Rewire the three AWS call sites.** In each, try `resolve_cloud_credential("aws", …)` first; on
   a `CloudCredential`, build the `boto3` client from it; on `None`, take the existing
   `SecretResolver` path completely unchanged. Do not restructure the read call itself.
6. **Update the failure message** in all three (Review Note 5): when neither path resolves, the
   `ValueError` must name **both** remediations — connect an AWS cloud grant in Settings, **or**
   set `AGENT_AWS_ACCESS_KEY_ID`/`AGENT_AWS_SECRET_ACCESS_KEY` / the secret store named by
   `tenant_env.aws.secrets_manager_arn`.
7. **Add `cloud_credentials.py` to the read-only grep test file list** in
   `tests/agent_core/test_cloud_query_readonly.py` (VD8). Extend the **list**, never the pattern.
   `AssumeRoleWithWebIdentity` mints a token and reads nothing; if the pattern flags it, add it as a
   named, commented allowance for that one file rather than weakening the regex for everything.

## Evaluation Criteria

- [ ] `import agent_core.cloud_credentials` succeeds with `boto3` **not** installed.
- [ ] `resolve_cloud_credential("aws", org_with_no_grant, "infra_read", conn)` returns `None` — not
      an exception (Review Note 4).
- [ ] With no grant configured, all three AWS call sites behave **byte-identically to today**:
      `uv run pytest tests/agent_core/` shows no change in the AWS-related tests.
- [ ] Against a stubbed STS, `resolve_cloud_credential("aws", org_with_active_grant, …)` returns a
      `CloudCredential` whose `expires_at` is within one hour, and the JWT it presented has
      `aud ==` the grant's audience.
- [ ] The generated CloudFormation template, parsed as YAML/JSON: contains **no** `ReadOnlyAccess`,
      `ViewOnlyAccess` or `"Action": "*"`; its role trust policy has `StringEquals` on **both** `aud`
      and `sub` with no `StringLike`/wildcard; and its inline policy's action list is **exactly** the
      set for the requested scopes (assert set equality, not membership).
- [ ] A template generated for `feature_scopes=["infra_read"]` does **not** contain any `logs:` or
      `codepipeline:` action.
- [ ] `POST …/validate` against a stub where the read fails leaves `status == "invalid"` with a
      `last_error` naming the failed scope; against a passing stub leaves `status == "active"`.
- [ ] `POST …/validate` against a stub whose role carries `ReadOnlyAccess` returns `status ==
      "active"` **with** an over-privilege warning in the body (VD5 — warn, do not block).
- [ ] The failure message from `aws_resource_query.query_live_resources_aws` with nothing configured
      names both the cloud-grant and the secret-store remediation (assert on the text).
- [ ] `test_cloud_query_readonly.py` covers `cloud_credentials.py` — verify by temporarily inserting
      a mutation-verb method name into it and confirming the test fails, then removing it.
- [ ] `uv run pytest` — report the count before and after.

## Out of scope for this task

GCP and Azure (`tasks/03`, `tasks/04`), the Settings panel (`tasks/05`), and the classic AWS
cross-account role + external ID path — **rejected** in ADR 0078 §2, not deferred to a later step
here. Do not add it as a fallback.
