# R12 · tasks/01 — The OIDC issuer and the grant record

## ⚠️ Before you start

- Read the spec plan's **Verified Decisions** (VD1–VD8) and **Review Notes** in full.
  Review Notes **2** and **3** are about this task specifically and are the two ways it fails in
  production while passing every test.
- Read [ADR 0078](../../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §1 and §5 in full. §1 is what you are building; §5 is the scope vocabulary the grant row stores.
- Read `agent_monitoring/migrations/versions/0026_org_runtime_config.py` before writing migration
  `0031` — it is the shape and the docstring convention to follow, and its "every binding field is
  a reference, never a resolved secret" rule binds this table too (VD1).
- Read how `agent_monitoring/api.py` gates an admin-only config mutation
  ([ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md))
  and reuse it. Do not invent a second gating helper.
- **This task touches no cloud SDK and no adapter.** If you find yourself editing anything under
  `agent_core/integrations/`, stop — that is `tasks/02`–`04`.
- Migration head is `0030_audit_reports_repo_connection`. Confirm with
  `uv run alembic heads` before writing `0031`; if another session has landed a migration since,
  rebase onto the real head rather than assuming.
- Record the `uv run pytest` baseline before the first edit. Expected: **377 passed**.
- K7: you may add the tests named in Evaluation Criteria — they are acceptance criteria, not net-new
  coverage. No other tests without asking.

## Steps

1. **Signing keys.** Add issuer key material handling: an RSA (or EC) signing key loaded through
   `agent_core/secrets.py::SecretResolver` under a new named secret (env var + secret-store
   fallback, exactly as every other credential in the tree resolves), with a **key id (`kid`)** and
   support for **more than one key being published at once**. The issuer must be able to publish key
   *N+1* while still signing with key *N* — Review Note 3. Never generate a key on the fly at
   request time.
2. **Discovery + JWKS routes.** Add `GET /.well-known/openid-configuration` and
   `GET /.well-known/jwks.json` to `agent_monitoring/api.py`. Both are **unauthenticated, public,
   and cacheable** — Review Note 2. They must not be behind the session cookie, the PAT check, or
   any org scoping. The discovery document advertises `issuer`, `jwks_uri`, and the signing
   algorithm, and nothing that is not true.
3. **Token minting.** Add an internal helper that mints a short-lived JWT for one grant:
   `iss` = the configured issuer URL, `sub` = `org:<org_id>`, `aud` = that grant's stored opaque
   audience, a lifetime of minutes not hours, and `iat`/`exp`/`jti`. **Not a route** — nothing
   outside the platform ever asks us for one of these tokens; it is minted at use time by
   `tasks/02`'s resolver and handed straight to a cloud STS.
   **AWS and GCP only.** The Azure leg does not use this issuer at all — it federates through a
   managed identity in our own tenant ([ADR 0080](../../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)),
   so no token is ever minted here for an azure grant.
4. **Migration `0031`** — `org_cloud_grants`, both backends, per VD1:
   `org_id` · `cloud` (`azure|aws|gcp`, checked) · `audience` (opaque, unique, **nullable — `NULL`
   for azure grants**, see VD6a) · `external_id` (opaque, nullable on the same rule) ·
   `feature_scopes` (the granted scope list) · the per-cloud binding **references**
   (`aws_role_arn`, `gcp_workload_identity_provider`, `gcp_service_account_email`,
   `azure_tenant_id`, `azure_consent_status`) · `status`
   (`pending|active|invalid|revoked`, checked) · `last_validated_at` · `last_error` ·
   `created_at`/`updated_at`/`updated_by`. Primary key `(org_id, cloud)`. **No column may hold a
   credential**, and the migration docstring must say so, as `0026`'s does.
5. **Store functions**, mirrored in `db_sqlite.py` and `db_postgres.py`:
   `get_org_cloud_grant(conn, org_id, cloud)`, `list_org_cloud_grants(conn, org_id)`,
   `upsert_org_cloud_grant(...)`, `delete_org_cloud_grant(conn, org_id, cloud)`, and
   `set_org_cloud_grant_validation(conn, org_id, cloud, status, last_error)`. Keep validation state
   on its own setter — `tasks/02`–`04` write it from the validator and must not have to replace the
   whole row to do it.
6. **Opaque identifier minting** (VD6): a helper that generates the `audience` and `external_id`
   from a CSPRNG at grant creation. Never derived from `org_id`, an org slug, a timestamp, or
   anything else guessable. Minted once; there is no rotate-in-place path.
   **Not for azure** (VD6a): an Entra managed-identity federated credential takes the fixed audience
   `api://AzureADTokenExchange` and can carry no per-org claim at all, so an azure grant stores
   `NULL` for both columns rather than a minted-but-inert value that a later reader would mistake
   for a control. Azure isolation is the customer tenant boundary, their admin consent and their
   role assignments — see [ADR 0080](../../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
   §3. The migration docstring must state this, so the nullability is not read as laxness.
7. **Routes**, all **admin-only**, all under the existing org scoping:
   `GET /api/orgs/{org_id}/cloud-grants` (list; never returns key material — there is none),
   `POST /api/orgs/{org_id}/cloud-grants` (create: takes `cloud` + `feature_scopes`, mints the
   opaque ids, stores `pending`),
   `PATCH /api/orgs/{org_id}/cloud-grants/{cloud}` (the admin pastes back the role ARN / WIF
   provider + SA email, or marks Azure consent given),
   `DELETE /api/orgs/{org_id}/cloud-grants/{cloud}` (VD7 — the response body must carry the
   plain-language statement of what the admin must still delete in **their own** console, because
   deleting our row revokes nothing).
   Validate `feature_scopes` against the ADR 0078 §5 table for that cloud — **reject `pipeline_read`
   on Azure and GCP** rather than silently ignoring it.
8. **Cascade on disconnect** (VD7): wire grant deletion into the org/cloud disconnect path, the same
   way D7's `doc_mirror_files` cascade does.

## Evaluation Criteria

- [ ] `uv run alembic upgrade head` then `downgrade -1` then `upgrade head` runs clean on **both**
      backends; `uv run alembic heads` shows exactly one head afterwards.
- [ ] `GET /.well-known/jwks.json` and `GET /.well-known/openid-configuration` both return `200`
      **with no session cookie and no `Authorization` header** — verify with a client that sends
      neither. A `401`/`403`/redirect on either is a failure of this task, not a config issue.
- [ ] The JWKS response contains **two** keys when two are configured, and a token signed by either
      `kid` verifies against it (Review Note 3 — the overlap property, tested directly).
- [ ] A minted token, decoded, has `sub == "org:<org_id>"`, `aud ==` the grant's stored audience,
      and `exp - iat <= 900` seconds.
- [ ] Two **aws or gcp** grants created back to back have different `audience` and different
      `external_id` values, and neither string contains the `org_id` (assert
      `org_id not in audience`).
- [ ] An **azure** grant is created with `audience IS NULL` and `external_id IS NULL` (VD6a), and
      creating one does not call the minting helper.
- [ ] `POST …/cloud-grants` as a **non-admin** org member returns `403`; as an admin returns `201`
      with `status == "pending"`.
- [ ] `POST …/cloud-grants` with `cloud="gcp"` and `feature_scopes` including `pipeline_read`
      returns `400` naming the AWS-only constraint.
- [ ] `GET …/cloud-grants` on an org with no grants returns `200` and an empty list (not `404`).
- [ ] `DELETE …/cloud-grants/{cloud}` removes the row **and** the response body names the customer-side
      revocation step (assert on the message text, not just the status code).
- [ ] Disconnecting the org's cloud connection leaves no `org_cloud_grants` row for it.
- [ ] `uv run pytest` — report the count before and after. No pre-existing test regresses.

## Out of scope for this task

The `cloud_credentials.py` dispatch, any cloud SDK, any template generation, any validator, and any
UI. `tasks/02` opens the dispatch; `tasks/05` builds the panel.
