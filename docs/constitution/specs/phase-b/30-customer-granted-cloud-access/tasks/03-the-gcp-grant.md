# R12 · tasks/03 — The GCP grant (Workload Identity Federation)

## ⚠️ Before you start

- `tasks/01` and `tasks/02` must be done. `tasks/02` created `agent_core/cloud_credentials.py` and
  its `_ADAPTERS` dict — **this task adds one entry and one function to it**, it does not restructure
  it. If the dispatch shape looks wrong to you, raise it rather than redesigning; it is
  [ADR 0079](../../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) §1.
- Read the spec plan's **Verified Decisions** and **Review Notes** in full, and
  [ADR 0078](../../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §3 and §5's GCP column. The role list is closed: `roles/cloudasset.viewer` (infra read),
  `roles/errorreporting.viewer` + `roles/logging.viewer` (observability read). **`roles/viewer` is
  rejected** (Review Note 6). There is **no GCP pipeline scope** (ADR 0078 §5) — do not invent one
  to make the three clouds symmetrical (Review Note 7).
- **Read both GCP call sites first — they differ from AWS in a way that matters.**
  `agent_core/integrations/gcp_resource_query.py` constructs `asset_v1.AssetServiceClient()` and
  `agent_core/integrations/observability/gcp_errors.py` constructs
  `errorreporting_v1beta1.ErrorStatsServiceClient()` — **both take no credentials argument at all**
  and rely on ambient Application Default Credentials. Unlike AWS, these call sites must be
  *widened* to accept a credential, not merely handed a different one.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **The GCP adapter** in `cloud_credentials.py`: one `_ADAPTERS["gcp"]` entry and one thin
   function. Read the org's `gcp` grant; return `None` if absent or not `active` (Review Note 4 —
   `None` is the ambient-ADC path that every current GCP user is on). Otherwise mint a token for the
   grant's audience, exchange it at GCP STS against the grant's
   `gcp_workload_identity_provider` resource name, then impersonate
   `gcp_service_account_email`, and wrap the resulting `google.auth` credentials in a
   `CloudCredential` with its expiry. Lazy-import `google.auth` / `google.cloud.iam_credentials`
   inside the function.
2. **Template generation.** Add the GCP branch of `GET
   /api/orgs/{id}/cloud-grants/{cloud}/template`, emitting **both** a `gcloud` command sequence and
   an equivalent Terraform snippet, creating in the customer's project: a Workload Identity Pool; an
   OIDC provider on it trusting our issuer URL with the grant's audience as the allowed audience and
   an attribute mapping from our `sub`; a read-only service account bound to exactly the roles for
   the granted scopes; and an `roles/iam.workloadIdentityUser` binding admitting **only** the
   principal matching this grant's `sub` — never `principalSet://…/*`. Include the `gcloud services
   enable` line for each API the granted scopes need (`cloudasset.googleapis.com`,
   `clouderrorreporting.googleapis.com`, `logging.googleapis.com`), since a missing API is the most
   common first-run failure on GCP.
3. **The validator.** Extend `POST /api/orgs/{id}/cloud-grants/{cloud}/validate` with the GCP
   branch, implementing VD5 (a)–(d): the STS exchange + impersonation succeeds and returns a
   short-lived credential; one representative read per granted scope succeeds (`list_assets` /
   `list_events`); the provider's attribute condition binds **this** grant's audience and subject,
   not a wildcard; and the service account does not hold `roles/viewer`, `roles/editor` or
   `roles/owner` (over-privilege → a warning that still activates, per VD5). Write through
   `set_org_cloud_grant_validation`. **No scheduled re-validation** (VD4).
4. **Widen `gcp_resource_query.py`.** Add an optional credentials parameter threaded into
   `asset_v1.AssetServiceClient(credentials=…)`; when `resolve_cloud_credential("gcp", …)` returns a
   `CloudCredential`, pass it; when it returns `None`, construct the client exactly as today (no
   `credentials` kwarg) so ambient ADC still works untouched.
5. **Widen `observability/gcp_errors.py`** the same way for
   `ErrorStatsServiceClient(credentials=…)`.
6. **Update the failure messages** in both (Review Note 5): name **both** remediations — connect a
   GCP cloud grant in Settings, **or** configure Application Default Credentials /
   `AGENT_GCP_PROJECT_ID` as today. The existing message mentions only ADC and `roles/viewer`; note
   that `roles/viewer` is no longer the recommended grant.
7. **Add the `gcp` extras** needed for the STS exchange to `pyproject.toml` if `google-auth` is not
   already pulled in by the existing `gcp-mgmt` / `gcp-observability` extras. Check before adding —
   it very likely already is.

## Evaluation Criteria

- [ ] `import agent_core.cloud_credentials` still succeeds with no Google SDK installed.
- [ ] `resolve_cloud_credential("gcp", org_with_no_grant, "infra_read", conn)` returns `None`.
- [ ] With no grant configured, both GCP call sites construct their client with **no** `credentials`
      kwarg — assert on the constructor call, since this is what keeps every current ADC user working
      (Review Note 4).
- [ ] With an `active` grant and a stubbed STS, both call sites construct their client **with** the
      resolved credentials object.
- [ ] The generated `gcloud` sequence and the Terraform snippet both: bind exactly the roles for the
      requested scopes (assert set equality); contain **no** `roles/viewer`, `roles/editor` or
      `roles/owner`; and contain no `principalSet://` binding ending in `/*`.
- [ ] A template generated for `feature_scopes=["observability_read"]` contains no
      `cloudasset` role and no `cloudasset.googleapis.com` enablement.
- [ ] `POST …/cloud-grants` with `cloud="gcp"` and `pipeline_read` still returns `400` (the
      `tasks/01` constraint, re-verified here — Review Note 7).
- [ ] `POST …/validate` for GCP: failing read → `status == "invalid"` naming the scope; passing →
      `active`; service account holding `roles/viewer` → `active` **with** an over-privilege warning.
- [ ] Both GCP failure messages name the cloud-grant and the ADC remediation (assert on the text).
- [ ] `uv run pytest` — report the count before and after. No pre-existing GCP test regresses.

## Out of scope for this task

Azure (`tasks/04`), the Settings panel (`tasks/05`), Cloud Logging as a *general* log-search
connector (A6 scoped GCP to Error Reporting + Cloud Logging reads for one incident — this task grants
access to what those adapters already call and nothing more), and any GCP pipeline/Cloud Build scope.
