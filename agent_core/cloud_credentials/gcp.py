"""GCP: the role/API tables, the workload-identity template, the adapter and the validator.

Split out of the former single-file `agent_core/cloud_credentials.py` (ADR 0078 §3).
`gcp_service_disabled_remediation` lives here rather than in `classify.py` because it reads
`GCP_SCOPE_APIS` / `GCP_PROJECT_PLACEHOLDER`; keeping it beside them keeps `classify` a leaf.
Read-only by construction — see `tests/agent_core/test_cloud_query_readonly.py`.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from agent_core import connector_failures as _failures
from agent_core.cloud_credentials.classify import classify_cloud_failure
from agent_core.connector_failures import FailureClass as _FC
from agent_core.cloud_credentials.types import (
    CloudCredential,
    CloudCredentialError,
    _AdapterContext,
    _as_list,
    _grant_id,
    _int_or_none,
    _issuer_host,
    grant_name_suffix,
)

logger = logging.getLogger(__name__)

# --- GCP (unit R12 / `tasks/03`, ADR 0078 §3) -------------------------------------------

#: The **closed** GCP role list, one entry per feature scope, derived from the actual call
#: sites in the built code (ADR 0078 §5). `roles/viewer` is **rejected** for exactly the
#: reason `ReadOnlyAccess` is on AWS: it grants data-plane reads across every service in the
#: project, which is not what any adapter calls (Review Note 6). There is deliberately **no**
#: `pipeline_read` entry — GCP has no pipeline scope, and that asymmetry is the decision, not
#: an omission to be tidied up (ADR 0078 §5, Review Note 7).
GCP_SCOPE_ROLES: Dict[str, tuple] = {
    # agent_core/integrations/gcp_resource_query.py -> asset_v1 list_assets
    "infra_read": ("roles/cloudasset.viewer",),
    # agent_core/integrations/observability/gcp_errors.py -> errorreporting_v1beta1
    # list_events, plus the Cloud Logging reads A6 scopes to one incident.
    "observability_read": ("roles/errorreporting.viewer", "roles/logging.viewer"),
}

#: The services each scope's reads need switched on. A disabled API is the most common
#: first-run failure on GCP — it surfaces as a `403 SERVICE_DISABLED` that reads like a
#: permission problem — so the generated template enables them explicitly.
GCP_SCOPE_APIS: Dict[str, tuple] = {
    "infra_read": ("cloudasset.googleapis.com",),
    "observability_read": ("clouderrorreporting.googleapis.com", "logging.googleapis.com"),
}

#: Enabled for **every** GCP grant regardless of scope, because it is part of the exchange
#: itself rather than of any feature: the federated principal impersonates the read-only
#: service account through IAM Credentials `generateAccessToken`. Found the hard way on the
#: first live run (2026-09-03) — the STS exchange returned `200` and impersonation then
#: failed `403 … has not been used in project … before or it is disabled`. A scope-derived
#: API list cannot catch this, because no scope implies it.
GCP_ALWAYS_REQUIRED_APIS = ("iamcredentials.googleapis.com",)

#: Roles a grant must never be built on. Presence is a **warning that still activates**
#: (VD5(d)) — the customer's own IAM is the authority on what they choose to grant.
GCP_OVERBROAD_ROLES = ("roles/viewer", "roles/editor", "roles/owner")

#: An impersonated access token lives at most an hour (ADR 0078 §2).
GCP_TOKEN_LIFETIME_SECONDS = 3600

GCP_STS_TOKEN_URL = "https://sts.googleapis.com/v1/token"
GCP_SUBJECT_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:jwt"
GCP_IAM_RESOURCE_PREFIX = "//iam.googleapis.com/"

#: The OAuth scope the impersonated token carries. `cloud-platform` is the only scope the
#: Cloud Asset and Error Reporting APIs accept, so it is not a choice — and it is not the
#: privilege boundary either: **the service account's IAM roles are**, and those are exactly
#: `GCP_SCOPE_ROLES`. An OAuth scope can only ever narrow what an identity already holds.
GCP_OAUTH_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


def gcp_role_bindings(feature_scopes) -> List[str]:
    """The exact IAM roles for a set of granted scopes — sorted, de-duplicated, and nothing
    else. An unknown scope is ignored rather than widened into a broader role."""
    roles: List[str] = []
    for scope in feature_scopes or []:
        for role in GCP_SCOPE_ROLES.get(str(scope).strip().lower(), ()):
            if role not in roles:
                roles.append(role)
    return sorted(roles)


def gcp_required_apis(feature_scopes) -> List[str]:
    """Every service this grant needs enabled — sorted and de-duplicated.

    That is the scope-derived reads **plus** `GCP_ALWAYS_REQUIRED_APIS`, which no scope
    implies but every grant needs to complete its exchange."""
    apis: List[str] = list(GCP_ALWAYS_REQUIRED_APIS)
    for scope in feature_scopes or []:
        for api in GCP_SCOPE_APIS.get(str(scope).strip().lower(), ()):
            if api not in apis:
                apis.append(api)
    return sorted(apis)


def _gcp_sts_audience(provider_resource_name: str) -> str:
    """The STS audience for a Workload Identity Pool provider.

    `gcloud` prints the provider as a bare resource name
    (`projects/N/locations/global/workloadIdentityPools/P/providers/V`) but STS wants it
    prefixed with `//iam.googleapis.com/`. Admins paste back whichever they were shown, so
    both are accepted and normalized here rather than rejected with a format lecture."""
    name = (provider_resource_name or "").strip()
    if name.startswith(GCP_IAM_RESOURCE_PREFIX):
        return name
    return GCP_IAM_RESOURCE_PREFIX + name.lstrip("/")


def _gcp_impersonation_url(service_account_email: str) -> str:
    """The IAM Credentials endpoint that turns our federated principal into a short-lived
    token for the customer's read-only service account. `projects/-` is the documented
    wildcard: the service account's own email identifies its project."""
    return (
        "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
        f"{service_account_email}:generateAccessToken"
    )


def gcp_project_hint(grant: dict) -> str:
    """The project the grant's reads run against.

    Preferred source is the service account's own email
    (`name@<project-id>.iam.gserviceaccount.com`), which carries the human-readable project
    id; the provider resource name's `projects/<number>` segment is the fallback, and GCP
    accepts a project **number** wherever it accepts an id. Nothing new is stored: both are
    already on the grant record."""
    email = (grant.get("gcp_service_account_email") or "").strip()
    if "@" in email:
        domain = email.rsplit("@", 1)[-1]
        if domain.endswith(".iam.gserviceaccount.com"):
            candidate = domain[: -len(".iam.gserviceaccount.com")]
            if candidate:
                return candidate
    parts = (grant.get("gcp_workload_identity_provider") or "").strip().split("/")
    if "projects" in parts:
        index = parts.index("projects")
        if index + 1 < len(parts):
            return parts[index + 1]
    return ""


def _gcp_adapter(ctx: _AdapterContext) -> Optional[CloudCredential]:
    """Workload Identity Federation (ADR 0078 §3): our assertion is exchanged at GCP STS
    against the customer's pool provider, and the resulting federated principal impersonates
    the read-only service account the template built. No key file exists at either end.

    The whole exchange is `google.auth`'s `identity_pool.Credentials`, driven from an
    in-memory subject token rather than the file or URL sources it defaults to — the
    assertion is minted per call and never touches disk."""
    grant = ctx.grant
    provider = (grant.get("gcp_workload_identity_provider") or "").strip()
    service_account = (grant.get("gcp_service_account_email") or "").strip()
    audience = (grant.get("audience") or "").strip()
    if not provider or not service_account or not audience:
        if not provider:
            missing = "no Workload Identity provider resource name has been pasted back"
        elif not service_account:
            missing = "no service-account email has been pasted back"
        else:
            missing = "it carries no audience"
        raise CloudCredentialError(
            "This org has an active GCP cloud grant but it is half-configured — "
            f"{missing}. Finish connecting it in Settings -> Connect cloud, or delete the "
            "grant to fall back to Application Default Credentials."
        )

    from agent_core import cloud_issuer

    assertion = cloud_issuer.mint_grant_assertion(
        ctx.org_id, audience, tenant_env=ctx.tenant_env
    )

    try:
        from google.auth import identity_pool
        from google.auth.transport import requests as google_requests
    except ImportError as exc:
        raise ImportError(
            "google-auth isn't installed — run `uv sync --extra gcp-mgmt`"
        ) from exc

    class _AssertionSupplier(identity_pool.SubjectTokenSupplier):
        """Hands STS the assertion we already hold. Defined here rather than at module
        level so importing this module still pulls in no Google SDK."""

        def get_subject_token(self, context, request):  # noqa: D102 - SDK protocol
            return assertion

    credentials = identity_pool.Credentials(
        audience=_gcp_sts_audience(provider),
        subject_token_type=GCP_SUBJECT_TOKEN_TYPE,
        token_url=GCP_STS_TOKEN_URL,
        service_account_impersonation_url=_gcp_impersonation_url(service_account),
        subject_token_supplier=_AssertionSupplier(),
        scopes=[GCP_OAUTH_SCOPE],
    )
    try:
        credentials.refresh(google_requests.Request())
    except Exception as exc:  # noqa: BLE001 — every SDK error shape becomes one legible failure
        raise CloudCredentialError(
            f"The GCP cloud grant for this org could not be exercised: {exc}. Check that "
            f"the Workload Identity provider {provider} still exists, that its attribute "
            "condition matches this grant's audience and subject, that the service account "
            f"{service_account} still exists, and that our principal still holds "
            "roles/iam.workloadIdentityUser on it."
        ) from exc

    expiry = getattr(credentials, "expiry", None)
    if not isinstance(expiry, datetime):
        expiry = datetime.now(timezone.utc) + timedelta(seconds=GCP_TOKEN_LIFETIME_SECONDS)
    if expiry.tzinfo is None:
        # `google.auth` reports expiry as a naive UTC datetime.
        expiry = expiry.replace(tzinfo=timezone.utc)
    return CloudCredential(
        cloud="gcp",
        grant_id=_grant_id(ctx.org_id, "gcp"),
        # The `google.auth` credentials object itself: every GCP client takes
        # `credentials=`, so unlike AWS there is no key triple to unpack.
        credential=credentials,
        expires_at=expiry,
    )


# --- The GCP template (VD2, ADR 0078 §3) ------------------------------------------------


#: Per-grant, suffixed with `grant_name_suffix(external_id)` (ADR 0090 §2) — a second org
#: connecting the same GCP project, or a delete->recreate of the same grant, must not
#: collide with a fixed name a prior `gcloud ... create` already claimed. The bare strings
#: below are only ever used unsuffixed for a grant minted before per-grant naming existed
#: (never re-rendered — VD4). `GCP_DEFAULT_SERVICE_ACCOUNT_ID` is shortened from the
#: pre-ADR-0090 `"vyomgrid-federated-read"` (23 chars) — plus a `"-" + 8-char` suffix that
#: would be 32 chars, over the service-account `account_id` limit of 30 (spec Review Note 3)
#: — to a base that leaves room: 17 + 9 = 26.
GCP_DEFAULT_POOL_ID = "vyomgrid"
GCP_DEFAULT_PROVIDER_ID = "vyomgrid-oidc"
GCP_DEFAULT_SERVICE_ACCOUNT_ID = "vyomgrid-fed-read"
GCP_PROJECT_PLACEHOLDER = "your-gcp-project-id"


def _gcp_attribute_condition(audience: str, subject: str) -> str:
    """The provider's attribute condition. **Both** claims, both equality — never a prefix
    match and never a wildcard. `aud` alone would admit any org whose token carried this
    audience; `sub` alone would admit a token minted for a different audience (VD6)."""
    return f"assertion.aud == '{audience}' && assertion.sub == '{subject}'"


def render_gcp_grant_template(
    *,
    issuer_url: str,
    audience: str,
    subject: str,
    feature_scopes,
    project_id: Optional[str] = None,
    external_id: str = "",
    pool_id: Optional[str] = None,
    provider_id: Optional[str] = None,
    service_account_id: Optional[str] = None,
) -> dict:
    """The `gcloud` sequence and the equivalent Terraform a customer runs in their **own**
    GCP project.

    Four things and nothing else: a Workload Identity Pool; an OIDC provider on it trusting
    our issuer, with this grant's audience as its one allowed audience and an attribute
    condition pinning **both** `aud` and `sub`; a service account carrying exactly
    `gcp_role_bindings(feature_scopes)`; and one `roles/iam.workloadIdentityUser` binding
    admitting the single `principal://…/subject/<this grant's subject>`.

    Two things it deliberately never emits: `roles/viewer` (rejected for the same reason
    `ReadOnlyAccess` is — ADR 0078 §5, Review Note 6), and a `principalSet://…/*` binding,
    which would let **every** identity in the pool impersonate the service account.

    The `gcloud services enable` lines are not padding: a disabled API is the most common
    first-run failure on GCP and it surfaces as a 403 that reads like a permission problem.

    `pool_id`/`provider_id`/`service_account_id` default to the `GCP_DEFAULT_*` bases
    suffixed with `grant_name_suffix(external_id)` (ADR 0090 §2), mirroring
    `render_aws_combined_template`'s `external_id` parameter exactly — a second org
    connecting the same GCP project, or a delete->recreate of this grant, never collides on
    a fixed name. An explicit `pool_id`/`provider_id`/`service_account_id` still overrides
    the default outright, as before. An empty `external_id` reproduces the exact pre-ADR-0090
    unsuffixed defaults — reachable only for a grant that predates per-grant naming, never
    re-rendered (VD4).
    """
    suffix = grant_name_suffix(external_id)
    if pool_id is None:
        pool_id = f"{GCP_DEFAULT_POOL_ID}-{suffix}" if suffix else GCP_DEFAULT_POOL_ID
    if provider_id is None:
        provider_id = (
            f"{GCP_DEFAULT_PROVIDER_ID}-{suffix}" if suffix else GCP_DEFAULT_PROVIDER_ID
        )
    if service_account_id is None:
        service_account_id = (
            f"{GCP_DEFAULT_SERVICE_ACCOUNT_ID}-{suffix}"
            if suffix
            else GCP_DEFAULT_SERVICE_ACCOUNT_ID
        )
    roles = gcp_role_bindings(feature_scopes)
    if not roles:
        raise CloudCredentialError(
            "Cannot render a GCP template for a grant with no feature scopes — a service "
            "account with no role is not useful, and a service account with roles/viewer "
            "is rejected (ADR 0078 §5)."
        )
    issuer = (issuer_url or "").strip().rstrip("/")
    if not issuer:
        raise CloudCredentialError(
            "Cannot render a GCP template without the issuer URL — it is baked into the "
            "trust the customer will hold. Set AGENT_CLOUD_ISSUER_URL."
        )
    if not audience:
        raise CloudCredentialError(
            "Cannot render a GCP template for a grant with no audience — the audience is "
            "the per-grant isolation control (VD6)."
        )
    if not subject:
        raise CloudCredentialError(
            "Cannot render a GCP template without this grant's subject — the attribute "
            "condition and the workloadIdentityUser binding both pin it (VD6)."
        )

    apis = gcp_required_apis(feature_scopes)
    project = (project_id or "").strip() or GCP_PROJECT_PLACEHOLDER
    condition = _gcp_attribute_condition(audience, subject)
    scope_list = ", ".join(sorted({str(s).strip().lower() for s in feature_scopes if s}))

    gcloud = [
        "# VyomGrid federated read access — run in the GCP project you want to connect.",
        f"# Scopes granted: {scope_list}. No key is minted and nothing leaves this project:",
        f"# VyomGrid presents a signed assertion from {issuer} and receives a token valid",
        "# for at most one hour. Revoke at any time by deleting the pool and the account.",
        "",
        f'PROJECT_ID="{project}"',
        f'POOL_ID="{pool_id}"',
        f'PROVIDER_ID="{provider_id}"',
        f'SA_ID="{service_account_id}"',
        'SA_EMAIL="${SA_ID}@${PROJECT_ID}.iam.gserviceaccount.com"',
        "",
        "# 1. Enable the APIs this grant needs. iamcredentials is required by every",
        "#    grant — it is how the federated principal impersonates the service",
        "#    account — and the rest are the ones the granted scopes read from.",
    ]
    for api in apis:
        gcloud.append(f'gcloud services enable {api} --project="$PROJECT_ID"')
    gcloud += [
        "",
        "# 2. A Workload Identity Pool and an OIDC provider trusting VyomGrid's issuer.",
        "#    --allowed-audiences and --attribute-condition together pin this ONE grant.",
        'gcloud iam workload-identity-pools create "$POOL_ID" \\',
        '  --project="$PROJECT_ID" --location="global" \\',
        '  --display-name="VyomGrid"',
        "",
        'gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \\',
        '  --project="$PROJECT_ID" --location="global" \\',
        '  --workload-identity-pool="$POOL_ID" \\',
        '  --display-name="VyomGrid" \\',
        f'  --issuer-uri="{issuer}" \\',
        f'  --allowed-audiences="{audience}" \\',
        '  --attribute-mapping="google.subject=assertion.sub" \\',
        f"  --attribute-condition=\"{condition}\"",
        "",
        "# 3. A read-only service account carrying ONLY the roles for the granted scopes.",
        'gcloud iam service-accounts create "$SA_ID" \\',
        '  --project="$PROJECT_ID" \\',
        '  --display-name="VyomGrid federated read"',
        "",
    ]
    for role in roles:
        gcloud += [
            'gcloud projects add-iam-policy-binding "$PROJECT_ID" \\',
            '  --member="serviceAccount:$SA_EMAIL" \\',
            f'  --role="{role}"',
        ]
    gcloud += [
        "",
        "# 4. Let ONLY this grant's principal impersonate that account. The member below",
        "#    names one single subject — never a wildcard binding over the whole identity",
        "#    pool, which would admit every identity in it.",
        'PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" '
        "--format='value(projectNumber)')\"",
        'gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" \\',
        '  --project="$PROJECT_ID" \\',
        '  --role="roles/iam.workloadIdentityUser" \\',
        '  --member="principal://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/'
        f'global/workloadIdentityPools/$POOL_ID/subject/{subject}"',
        "",
        "# 5. Paste these two values back into VyomGrid Settings to finish connecting.",
        'echo "Workload Identity provider: projects/$PROJECT_NUMBER/locations/global/'
        'workloadIdentityPools/$POOL_ID/providers/$PROVIDER_ID"',
        'echo "Service account:            $SA_EMAIL"',
    ]

    role_blocks = "\n\n".join(
        'resource "google_project_iam_member" "vyomgrid_%s" {\n'
        "  project = var.project_id\n"
        '  role    = "%s"\n'
        '  member  = "serviceAccount:${google_service_account.vyomgrid.email}"\n'
        "}" % (role.split("/")[-1].replace(".", "_"), role)
        for role in roles
    )
    api_blocks = "\n\n".join(
        'resource "google_project_service" "vyomgrid_%s" {\n'
        "  project            = var.project_id\n"
        '  service            = "%s"\n'
        "  disable_on_destroy = false\n"
        "}" % (api.split(".")[0], api)
        for api in apis
    )
    terraform = f'''# VyomGrid federated read access — scopes granted: {scope_list}.
# Equivalent to the gcloud sequence. Nothing here mints or stores a key.

variable "project_id" {{
  type    = string
  default = "{project}"
}}

{api_blocks}

resource "google_iam_workload_identity_pool" "vyomgrid" {{
  project                   = var.project_id
  workload_identity_pool_id = "{pool_id}"
  display_name              = "VyomGrid"
}}

resource "google_iam_workload_identity_pool_provider" "vyomgrid" {{
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.vyomgrid.workload_identity_pool_id
  workload_identity_pool_provider_id = "{provider_id}"
  display_name                       = "VyomGrid"

  # Both claims, both equality — this ONE grant, never a wildcard.
  attribute_condition = "{condition}"
  attribute_mapping = {{
    "google.subject" = "assertion.sub"
  }}

  oidc {{
    issuer_uri        = "{issuer}"
    allowed_audiences = ["{audience}"]
  }}
}}

resource "google_service_account" "vyomgrid" {{
  project      = var.project_id
  account_id   = "{service_account_id}"
  display_name = "VyomGrid federated read"
}}

{role_blocks}

# One single subject. A wildcard binding over the pool would admit every identity in it.
resource "google_service_account_iam_member" "vyomgrid_impersonation" {{
  service_account_id = google_service_account.vyomgrid.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principal://iam.googleapis.com/${{google_iam_workload_identity_pool.vyomgrid.name}}/subject/{subject}"
}}

output "workload_identity_provider" {{
  value = google_iam_workload_identity_pool_provider.vyomgrid.name
}}

output "service_account_email" {{
  value = google_service_account.vyomgrid.email
}}
'''
    return {
        "roles": roles,
        "apis": apis,
        "attribute_condition": condition,
        "gcloud": gcloud,
        "terraform": terraform,
    }


# --- The GCP connect-time validator (VD5) -----------------------------------------------


def _gcp_probe_infra_read(credential, project):
    from google.cloud import asset_v1

    client = asset_v1.AssetServiceClient(credentials=credential.credential)
    page = client.list_assets(
        request={
            "parent": f"projects/{project}",
            "content_type": asset_v1.ContentType.RESOURCE,
            "page_size": 1,
        }
    )
    sampled = next(iter(page), None)
    return (
        f"cloudasset list_assets on projects/{project} succeeded "
        f"({'1 asset sampled' if sampled is not None else 'no assets in the project'})"
    )


def _gcp_probe_observability_read(credential, project):
    from google.cloud import errorreporting_v1beta1, logging_v2

    stats = errorreporting_v1beta1.ErrorStatsServiceClient(
        credentials=credential.credential
    )
    groups = stats.list_group_stats(
        request={
            "project_name": f"projects/{project}",
            "time_range": {"period": "PERIOD_1_DAY"},
            "page_size": 1,
        }
    )
    sampled = next(iter(groups), None)
    logs = logging_v2.Client(project=project, credentials=credential.credential)
    entries = next(iter(logs.list_entries(max_results=1)), None)
    return (
        "errorreporting list_group_stats succeeded "
        f"({'1 error group sampled' if sampled is not None else 'no error groups'}); "
        "logging list_entries succeeded "
        f"({'1 entry sampled' if entries is not None else 'no entries in the window'})"
    )


_GCP_PROBES = {
    "infra_read": _gcp_probe_infra_read,
    "observability_read": _gcp_probe_observability_read,
}


def _gcp_default_provider_reader(credential, provider_resource_name: str) -> dict:
    """`GET https://iam.googleapis.com/v1/<provider>` — a read, and the only way to see what
    the customer's provider actually trusts. A grant carries no IAM read permission by
    design (ADR 0078 §5), so this is expected to be denied in production; when it is, VD5(c)
    reports `checked: false` with the reason rather than inventing a verdict."""
    from google.auth.transport.requests import AuthorizedSession

    name = (provider_resource_name or "").strip()
    if name.startswith(GCP_IAM_RESOURCE_PREFIX):
        name = name[len(GCP_IAM_RESOURCE_PREFIX) :]
    session = AuthorizedSession(credential.credential)
    response = session.get(f"https://iam.googleapis.com/v1/{name}", timeout=30)
    response.raise_for_status()
    return response.json()


def _gcp_default_iam_policy_reader(credential, project: str, service_account_email: str):
    """The roles the service account holds, via Cloud Asset's `searchAllIamPolicies` — a
    `GET`, and one that `roles/cloudasset.viewer` already grants, so VD5(d) is attempted
    with a permission the grant **already has** rather than by widening the closed role
    list. An observability-only grant has no `cloudasset.viewer` and degrades to
    `checked: false`, which is the honest answer (the AWS precedent, tasks/02)."""
    from google.auth.transport.requests import AuthorizedSession

    session = AuthorizedSession(credential.credential)
    response = session.get(
        f"https://cloudasset.googleapis.com/v1/projects/{project}:searchAllIamPolicies",
        params={"query": f"policy:{service_account_email}", "pageSize": 50},
        timeout=30,
    )
    response.raise_for_status()
    roles: List[str] = []
    for result in response.json().get("results") or []:
        for binding in (result.get("policy") or {}).get("bindings") or []:
            members = binding.get("members") or []
            if any(service_account_email in str(m) for m in members):
                role = str(binding.get("role") or "")
                if role and role not in roles:
                    roles.append(role)
    return sorted(roles)


def validate_gcp_grant(
    grant: dict,
    org_id: str,
    *,
    project: Optional[str] = None,
    tenant_env=None,
    exchange=None,
    probe=None,
    provider_reader=None,
    iam_policy_reader=None,
) -> dict:
    """Run VD5's four assertions against a real GCP grant and report what was found.

    (a) the STS exchange and impersonation succeed and return a credential expiring within
    the hour; (b) one representative read per granted scope succeeds; (c) the provider's
    attribute condition binds **this** grant's audience and subject, not a wildcard; and
    (d) the service account holds none of `roles/viewer` / `roles/editor` / `roles/owner`.

    (a) and (b) are hard: either fails and the grant is `invalid`, with `last_error` naming
    the scope. (c) and (d) follow the AWS precedent — when the permission they need is not
    one the closed role list grants, they report `checked: false` **with the reason** rather
    than inventing a verdict, and the role list is not widened to make them pass.
    Over-privilege, when observable, is a **warning that still activates** (VD5(d)).
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    project = (project or "").strip() or gcp_project_hint(grant)
    service_account = (grant.get("gcp_service_account_email") or "").strip()
    result: dict = {
        "cloud": "gcp",
        "status": "invalid",
        "checks": [],
        "warnings": [],
        "last_error": None,
        "failure_class": None,
    }

    def _check(name: str, ok, detail: str, checked: bool = True, *, failure_class=None, remediation=None):
        entry = {"check": name, "ok": ok, "checked": checked, "detail": detail}
        if failure_class:
            entry["failure_class"] = failure_class
        if remediation:
            entry["remediation"] = remediation
        result["checks"].append(entry)

    def _finalize() -> dict:
        over = bool(result.pop("_over_privileged", False)) or bool(result.get("write_capable_roles"))
        result["failure_class"] = _failures.outcome_failure_class(
            result["checks"], over_privileged=over, active=(result["status"] == "active")
        )
        return result

    def _gcp_fail(operation: str, exc: BaseException) -> dict:
        cls = classify_cloud_failure("gcp", operation, exc)
        remediation = (
            gcp_service_disabled_remediation(operation, str(exc), project, scopes)
            if cls == _FC.SERVICE_DISABLED.value
            else None
        )
        result["last_error"] = f"{operation}: {exc}"
        _check(operation, False, str(exc), failure_class=cls, remediation=remediation)
        return _finalize()

    # (a) the exchange
    exchange = exchange or (
        lambda: _gcp_adapter(
            _AdapterContext(
                cloud="gcp", org_id=org_id, feature="", grant=grant, tenant_env=tenant_env
            )
        )
    )
    try:
        credential = exchange()
    except ImportError:
        # See validate_aws_grant's twin: a missing optional SDK is our failure, raised
        # before any exchange with the customer's cloud, and must propagate to
        # `check_failed` rather than be swallowed into `invalid` (ADR 0081 §2).
        raise
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever the SDK raised
        return _gcp_fail("exchange", exc)
    if credential is None:
        result["last_error"] = "exchange: no credential was returned for this grant"
        _check("exchange", False, "no credential was returned", failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > GCP_TOKEN_LIFETIME_SECONDS + 60:
        result["last_error"] = (
            f"exchange: the impersonated credential expires in {int(remaining)}s, which is "
            "outside the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    _check(
        "exchange",
        True,
        f"federated and impersonated {service_account or 'the service account'}; "
        f"credential expires in {int(remaining)}s",
    )

    if not project:
        result["last_error"] = (
            "read: the grant names no project — neither the service-account email nor the "
            "Workload Identity provider resource name carries one. Re-paste both values."
        )
        _check("read", False, result["last_error"], failure_class=_FC.INPUT_INVALID.value)
        return _finalize()

    # (b) one representative read per granted scope
    probe = probe or (lambda scope, cred, proj: _GCP_PROBES[scope](cred, proj))
    for scope in scopes:
        if scope not in _GCP_PROBES:
            continue
        try:
            _check(f"read:{scope}", True, probe(scope, credential, project))
        except ImportError:
            raise
        except Exception as exc:  # noqa: BLE001
            return _gcp_fail(f"read:{scope}", exc)

    # (c) the provider trusts THIS grant, not a wildcard
    audience = (grant.get("audience") or "").strip()
    expected_condition_terms = (audience, "assertion.sub")
    try:
        document = (provider_reader or _gcp_default_provider_reader)(
            credential, grant.get("gcp_workload_identity_provider") or ""
        )
        condition = str(document.get("attributeCondition") or "")
        allowed = [str(a) for a in ((document.get("oidc") or {}).get("allowedAudiences") or [])]
        bound = (
            all(term in condition for term in expected_condition_terms)
            and "*" not in condition
            and allowed == [audience]
        )
        _check(
            "provider_bound_to_this_grant",
            bound,
            f"allowedAudiences={allowed or 'none'}; attributeCondition={condition or 'none'}"
            if bound
            else (
                "the provider does not pin BOTH this grant's audience and its subject — "
                "any other org trusting this issuer could federate into it. Re-run the "
                "generated gcloud sequence."
            ),
        )
        if not bound:
            result["warnings"].append(
                "The Workload Identity provider's allowed audience and attribute condition "
                "are not pinned to this grant. Re-run the generated gcloud sequence."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "provider_bound_to_this_grant",
            None,
            f"not verifiable from here: {exc}. A grant carries no IAM read permission by "
            "design (ADR 0078 §5), so this is expected unless the service account was "
            "given one.",
            checked=False,
        )

    # (d) no broad read-all role (VD5(d): a warning that STILL activates)
    try:
        roles = (iam_policy_reader or _gcp_default_iam_policy_reader)(
            credential, project, service_account
        )
        overbroad = [r for r in roles if r in GCP_OVERBROAD_ROLES]
        _check("least_privilege", not overbroad, f"roles held: {list(roles) or 'none'}")
        if overbroad:
            result["_over_privileged"] = True
            result["warnings"].append(
                f"The service account carries {', '.join(overbroad)}, which grants "
                "data-plane reads across every service in the project — far more than this "
                "platform calls. The grant is active, but the generated template's "
                f"least-privilege roles ({', '.join(gcp_role_bindings(scopes)) or 'none'}) "
                "are what it was designed to run on (ADR 0078 §5)."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "least_privilege",
            None,
            f"not verifiable from here: {exc}. Reading the project's IAM policy needs "
            "cloudasset.viewer, which an observability-only grant does not carry, and no "
            "role is added to make this check pass (ADR 0078 §5).",
            checked=False,
        )

    result["status"] = "active"
    return _finalize()


def gcp_service_disabled_remediation(
    operation: str, message: str, project: str, feature_scopes=()
) -> str:
    """The exact `gcloud services enable …` line for a `service_disabled` GCP failure.

    For an `exchange` failure the API is always `iamcredentials.googleapis.com` — it
    belongs to the federation *mechanism*, not to any feature scope, so no scope-derived
    list would ever imply it (GCP field report §4.1, `tasks/02` Step 4). For a read
    failure the disabled service is named in the provider's own text; failing that, it is
    the API the failing scope reads from.
    """
    import re as _re

    if operation == "exchange":
        apis = list(GCP_ALWAYS_REQUIRED_APIS)
    else:
        named = _re.findall(r"([a-z0-9][a-z0-9.-]*\.googleapis\.com)", message or "")
        if named:
            apis = sorted(set(named))
        else:
            scope = operation.split(":", 1)[-1]
            apis = list(GCP_SCOPE_APIS.get(scope, ())) or list(GCP_ALWAYS_REQUIRED_APIS)
    proj = (project or "").strip() or GCP_PROJECT_PLACEHOLDER
    return " && ".join(f'gcloud services enable {api} --project="{proj}"' for api in apis)
