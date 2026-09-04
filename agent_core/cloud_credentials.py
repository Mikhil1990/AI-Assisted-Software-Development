"""Federated cloud credentials — unit R12 / spec phase-b/30 `tasks/02`–`tasks/03`
([ADR 0079](../docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)).

A customer grants read access by creating a trust relationship in their **own** account
against an identity anchor we operate; we present a short-lived assertion at their cloud's
STS and receive a short-lived credential. We hold nothing
([ADR 0078](../docs/decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)).

Built to the frozen-dispatch shape `agent_core/git_credentials.py` proved and
[ADR 0068](../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
froze: a module-level `cloud → adapter` mapping, one thin function per cloud, and no cloud
branching anywhere else. Adding a cloud is one dict entry plus one function.

Three properties this module exists to protect:

- **`None` is a supported outcome, never an error** (spec Review Note 4). It means "no
  federated grant covers this org, cloud and feature — use the existing path", which is the
  `execution_mode=local` and self-hosted case and every deployment that exists today. An
  adapter that raised here would silently break every current user.
- **`SecretResolver` is untouched** (VD3). It stays the path for everything outside customer
  cloud IAM, and it is what resolves *our own* issuer signing key underneath this module.
- **Importing this module pulls in no cloud SDK.** Every SDK import is lazy, inside an
  adapter function, exactly as the A6 observability adapters do.

The grant is a **per-org axis independent of `repo_connections.execution_mode`**
(ADR 0078 §7, Review Note 10). An org may run its code locally and still hold a hosted
cloud grant; nothing here reads `execution_mode`.

Read-only by construction: the only mutation-shaped APIs named anywhere in this file are
`AssumeRoleWithWebIdentity` and GCP's `generateAccessToken`, both of which mint a token and
read nothing (VD8). The `gcloud`/Terraform text the template renderers emit is **text a
customer runs in their own console**, never a call this process makes (ADR 0057, ADR 0078
§7, Review Note 9). The file is in the grep list of
`tests/agent_core/test_cloud_query_readonly.py`.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "CloudCredential",
    "CloudCredentialError",
    "FEATURE_SCOPES",
    "AWS_SCOPE_ACTIONS",
    "aws_policy_actions",
    "AWS_ROLE_NAME_BASE",
    "AWS_STACK_NAME_BASE",
    "aws_grant_name_suffix",
    "aws_grant_role_name",
    "aws_grant_stack_name",
    "render_aws_cloudformation_template",
    "GCP_SCOPE_ROLES",
    "GCP_SCOPE_APIS",
    "GCP_OVERBROAD_ROLES",
    "gcp_role_bindings",
    "gcp_required_apis",
    "gcp_project_hint",
    "render_gcp_grant_template",
    "resolve_cloud_credential",
    "parse_aws_regions",
    "validate_aws_grant",
    "validate_gcp_grant",
    "AZURE_SCOPE_ROLES",
    "AZURE_WRITE_CAPABLE_ROLES",
    "AZURE_TOKEN_EXCHANGE_AUDIENCE",
    "azure_role_assignments",
    "azure_grant_scope",
    "render_azure_grant_template",
    "validate_azure_grant",
    "classify_cloud_failure",
    "gcp_service_disabled_remediation",
    "missing_cloud_credential_message",
]

#: The feature scopes a grant may carry (ADR 0078 §5). `pipeline_read` is AWS-only and that
#: asymmetry is deliberate — Azure Pipelines is an ADO PAT and GitHub Actions a GitHub App
#: token, so neither is on a cloud IAM plane (Review Note 7).
FEATURE_SCOPES = ("infra_read", "observability_read", "pipeline_read")

#: The **closed** AWS action list, one entry per feature scope, derived from the actual call
#: sites in the built code (ADR 0078 §5). `ReadOnlyAccess` and `ViewOnlyAccess` are
#: **rejected**, not merely discouraged: they grant data-plane reads across every service in
#: the account, which is not what any adapter calls and is exactly what a security review
#: objects to. If a generated template ever carries one "to get the read working", this unit
#: has failed its purpose even with every test green (Review Note 6).
AWS_SCOPE_ACTIONS: Dict[str, tuple] = {
    # agent_core/integrations/aws_resource_query.py -> resourcegroupstaggingapi get_resources
    "infra_read": ("tag:GetResources",),
    # agent_core/integrations/observability/cloudwatch.py -> logs filter_log_events
    "observability_read": ("logs:FilterLogEvents", "logs:DescribeLogGroups"),
    # agent_core/integrations/pipeline_query_aws.py -> the two CodePipeline list calls
    "pipeline_read": ("codepipeline:ListPipelines", "codepipeline:ListPipelineExecutions"),
}

#: Managed policies a grant must never be built on. Presence is a **warning that still
#: activates** the grant (VD5(d)) — the customer's own IAM is the authority on what they
#: choose to grant — never a silent pass and never a hard block.
AWS_OVERBROAD_POLICIES = ("ReadOnlyAccess", "ViewOnlyAccess")

#: An assumed-role credential lives at most an hour (ADR 0078 §2). We ask for the maximum a
#: default role allows and use whatever STS actually returns.
AWS_SESSION_DURATION_SECONDS = 3600

#: The **closed** Azure role list, one entry per feature scope (ADR 0078 §5). Azure's
#: built-in `Reader` is `*/read` at whatever scope it is assigned, so least privilege on
#: this cloud is expressed in the **scope**, not the role name — which is why the template
#: never emits a subscription scope when a resource group is what the reads need, and why
#: the validator checks the scope string rather than only the role (Review Note 6, VD5(d)).
#: There is no `pipeline_read` row: Azure Pipelines is ADO + a PAT and is not on this plane
#: (ADR 0078 §5, Review Note 7).
AZURE_SCOPE_ROLES: Dict[str, tuple] = {
    # agent_core/integrations/azure_resource_query.py -> resources.list_by_resource_group
    "infra_read": ("Reader",),
    # agent_core/integrations/observability/azure_monitor.py -> query_workspace
    "observability_read": ("Log Analytics Reader",),
}

#: Roles that can change the customer's cloud. Their presence is reported **prominently**,
#: not merely warned about: the whole read-and-propose boundary (ADR 0057, ADR 0078 §7)
#: rests on our principal being unable to apply anything, so a grant that quietly carries
#: `Contributor` has voided the guarantee the product makes. The grant still activates —
#: the customer's own IAM is the authority (VD5(d)) — but the admin is told plainly.
AZURE_WRITE_CAPABLE_ROLES = ("Contributor", "Owner", "User Access Administrator")

#: `Reader` at subscription scope is over-broad rather than write-capable: it reads every
#: resource group in the subscription when the platform calls one. A warning that still
#: activates, exactly like AWS's `ReadOnlyAccess` (VD5(d)).
AZURE_OVERBROAD_SCOPE_HINT = "/resourceGroups/"

#: Fixed by Entra and not ours to choose (ADR 0080 §2): a managed-identity federated
#: credential accepts exactly one of three audiences, and this is the global-cloud value.
#: Wildcards are rejected in every FIC field, which is why an azure grant carries no
#: per-org claim and stores NULL for `audience` (VD6a).
AZURE_TOKEN_EXCHANGE_AUDIENCE = "api://AzureADTokenExchange"
AZURE_TOKEN_EXCHANGE_SCOPE = AZURE_TOKEN_EXCHANGE_AUDIENCE + "/.default"

#: The two resources a granted scope reads against.
AZURE_ARM_SCOPE = "https://management.azure.com/.default"
AZURE_ARM_BASE = "https://management.azure.com"
AZURE_LOGS_SCOPE = "https://api.loganalytics.io/.default"

#: Both are **references, not secrets** (ADR 0080 §*Consequences*): a client id identifies
#: an app, it does not authenticate as one. They are env bindings rather than grant columns
#: because they are ours and org-independent — one managed identity and one multi-tenant
#: app registration serve every customer, so the 20-FIC cap is never approached.
AZURE_GRANT_UAMI_CLIENT_ID_ENV = "AGENT_AZURE_GRANT_UAMI_CLIENT_ID"
AZURE_GRANT_APP_CLIENT_ID_ENV = "AGENT_AZURE_GRANT_APP_CLIENT_ID"

#: An Entra app-only token lives an hour.
AZURE_TOKEN_LIFETIME_SECONDS = 3600


class CloudCredentialError(RuntimeError):
    """A grant is configured but cannot be exercised — half-configured, or the exchange was
    refused. Raised with a message naming what to fix, so a broken grant fails legibly here
    rather than as an opaque SDK error three frames later.

    **Not** raised when no grant exists: that is `None`, the supported fallback."""


@dataclass(frozen=True)
class CloudCredential:
    """One short-lived, federated credential for one cloud.

    `credential` is the per-cloud object the adapter's client wants — for AWS a mapping of
    the key/secret/session-token triple `boto3.client(...)` accepts. It lives in memory for
    the duration of one run and is never persisted (ADR 0079 §3).

    `regions` is the grant's configured region list (unit R16, ADR 0087) — populated only
    by `_aws_adapter`, parsed from the grant's `aws_regions`. Empty and unused for GCP and
    Azure: neither cloud's read API is region-partitioned the way AWS's is (ADR 0087
    §*Consequences*), so neither adapter ever sets it."""

    cloud: str
    grant_id: str
    credential: Any
    expires_at: datetime
    regions: tuple = ()

    @property
    def seconds_remaining(self) -> float:
        return (self.expires_at - datetime.now(timezone.utc)).total_seconds()


@dataclass(frozen=True)
class _AdapterContext:
    cloud: str
    org_id: str
    feature: str
    grant: dict
    tenant_env: object  # agent_core.models.tenant.TenantEnvironment | None


def _grant_id(org_id: str, cloud: str) -> str:
    """`org_cloud_grants` is keyed `(org_id, cloud)`; this is that key as one string, for
    the `CloudCredential` and for logs."""
    return f"{org_id}:{cloud}"


def aws_policy_actions(feature_scopes) -> List[str]:
    """The exact IAM actions for a set of granted scopes — sorted, de-duplicated, and
    nothing else. An unknown scope is ignored rather than widened into a broader action."""
    actions: List[str] = []
    for scope in feature_scopes or []:
        for action in AWS_SCOPE_ACTIONS.get(str(scope).strip().lower(), ()):
            if action not in actions:
                actions.append(action)
    return sorted(actions)


# --- Template generation (VD2) ---------------------------------------------------------


def _issuer_host(issuer_url: str) -> str:
    """`https://app.vyomgrid.com` -> `app.vyomgrid.com`. IAM's OIDC condition keys are
    prefixed with the provider's host, without a scheme and without a trailing slash."""
    return (issuer_url or "").split("://", 1)[-1].strip().rstrip("/")


# --- The customer-facing AWS artifact names (ADR 0084 §1) -----------------------------

#: The base of the rendered role name and CloudFormation stack name. Per grant, both are
#: suffixed with the first 8 characters of the grant's opaque `external_id`, so two orgs
#: connecting the same AWS account do not collide on `AlreadyExists`, and the name in the
#: customer's IAM console tells the same story as the `external_id`-qualified STS session
#: their CloudTrail records. These strings are part of the security story — the role was
#: very nearly shipped as `VyomGridReadOnlyAccessRole`, the exact string a security
#: reviewer greps for, describing a permission set we deliberately never request — so any
#: change here is an ADR (ADR 0084).
AWS_ROLE_NAME_BASE = "VyomGridFederatedReadRole"
AWS_STACK_NAME_BASE = "vyomgrid-federated-read"


def aws_grant_name_suffix(external_id: str) -> str:
    """The first 8 characters of the grant's opaque `external_id` (ADR 0084 §1), derived
    and never customer-chosen. `external_id` is CSPRNG hex
    (`cloud_issuer.mint_opaque_identifier`), so an 8-character slice is safe verbatim in an
    IAM `RoleName` (`[\\w+=,.@-]{1,64}`) and a CloudFormation stack name
    (`[a-zA-Z][-a-zA-Z0-9]{0,127}`) alike. An empty `external_id` yields no suffix — the
    pre-ADR-0084 name — which is only reachable for a grant minted before `external_id`
    existed; those are never re-rendered (spec Review Note 7)."""
    return "".join(c for c in (external_id or "") if c.isalnum())[:8]


def aws_grant_role_name(external_id: str) -> str:
    """The IAM role name the rendered template creates. Suffixed per grant and **never used
    as a lookup key** — `validate_aws_grant` reads the ARN the customer pasted back,
    whatever it is called, so an existing deployed grant with the pre-suffix name keeps
    validating untouched (ADR 0084 §1, VD9, spec Review Note 7)."""
    suffix = aws_grant_name_suffix(external_id)
    return f"{AWS_ROLE_NAME_BASE}-{suffix}" if suffix else AWS_ROLE_NAME_BASE


def aws_grant_stack_name(external_id: str) -> str:
    """The CloudFormation stack name offered in the quick-create link, suffixed the same
    way and for the same collision reason (ADR 0084 §1)."""
    suffix = aws_grant_name_suffix(external_id)
    return f"{AWS_STACK_NAME_BASE}-{suffix}" if suffix else AWS_STACK_NAME_BASE


def render_aws_cloudformation_template(
    *,
    issuer_url: str,
    audience: str,
    subject: str,
    feature_scopes,
    external_id: str = "",
) -> dict:
    """The CloudFormation template a customer runs in their **own** AWS account.

    It builds two things and nothing else: an IAM OIDC identity provider trusting our
    issuer with this grant's audience as its one client id, and an IAM role whose trust
    policy admits **only** that provider under `StringEquals` conditions on **both** `aud`
    and `sub`. `StringLike` and wildcards are never emitted on either — a wildcard on
    `aud` would let any org's token assume this role, which is the confused-deputy problem
    the opaque audience exists to close (VD6).

    The inline policy carries exactly `aws_policy_actions(feature_scopes)`. No managed
    policy is attached, so `ReadOnlyAccess` cannot arrive by the back door.

    The role name is `aws_grant_role_name(external_id)` — suffixed per grant (ADR 0084 §1)
    so two orgs connecting one AWS account do not collide. It is derived here and read back
    nowhere: validation parses whatever ARN the customer returns.
    """
    role_name = aws_grant_role_name(external_id)
    actions = aws_policy_actions(feature_scopes)
    if not actions:
        raise CloudCredentialError(
            "Cannot render an AWS template for a grant with no feature scopes — a role "
            "with no permitted action is not useful, and a role with a broad managed "
            "policy is rejected (ADR 0078 §5)."
        )
    host = _issuer_host(issuer_url)
    if not host:
        raise CloudCredentialError(
            "Cannot render an AWS template without the issuer URL — it is baked into the "
            "trust the customer will hold. Set AGENT_CLOUD_ISSUER_URL."
        )
    if not audience:
        raise CloudCredentialError(
            "Cannot render an AWS template for a grant with no audience — the audience is "
            "the per-grant isolation control (VD6)."
        )
    scope_list = ", ".join(sorted({str(s).strip().lower() for s in feature_scopes if s}))
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "Grants VyomGrid short-lived, read-only access to this AWS account by "
            f"federation. Scopes granted: {scope_list}. No access key is minted and no "
            "credential leaves this account: VyomGrid presents a signed assertion from "
            f"https://{host} and receives temporary credentials valid for at most one "
            "hour. Revoke at any time, alone and immediately, by deleting these two "
            "resources."
        ),
        "Resources": {
            "VyomGridOidcProvider": {
                "Type": "AWS::IAM::OIDCProvider",
                "Properties": {
                    "Url": f"https://{host}",
                    # Exactly this grant's opaque audience. Never a wildcard, never a
                    # second entry — one grant, one client id.
                    "ClientIdList": [audience],
                },
            },
            "VyomGridReadRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": role_name,
                    "Description": (
                        "Read-only, federated, least-privilege access for VyomGrid. "
                        "Carries only the actions for the scopes the admin granted."
                    ),
                    "MaxSessionDuration": AWS_SESSION_DURATION_SECONDS,
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {
                                    "Federated": {"Ref": "VyomGridOidcProvider"}
                                },
                                "Action": "sts:AssumeRoleWithWebIdentity",
                                # BOTH claims, both StringEquals. `aud` alone would admit
                                # any org whose token carried this audience; `sub` alone
                                # would admit a token minted for a different audience.
                                "Condition": {
                                    "StringEquals": {
                                        f"{host}:aud": audience,
                                        f"{host}:sub": subject,
                                    }
                                },
                            }
                        ],
                    },
                    # Inline only. Attaching a managed policy here is how ReadOnlyAccess
                    # gets in; there is deliberately no ManagedPolicyArns key.
                    "Policies": [
                        {
                            "PolicyName": "VyomGridLeastPrivilegeRead",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Sid": "VyomGridScopedRead",
                                        "Effect": "Allow",
                                        "Action": actions,
                                        "Resource": "*",
                                    }
                                ],
                            },
                        }
                    ],
                },
            },
        },
        "Outputs": {
            "RoleArn": {
                "Description": (
                    "Paste this Role ARN back into VyomGrid Settings to finish connecting."
                ),
                "Value": {"Fn::GetAtt": ["VyomGridReadRole", "Arn"]},
            }
        },
    }


# --- per-cloud adapters ----------------------------------------------------------------
# Each takes an `_AdapterContext` and returns `CloudCredential | None`. `None` = no usable
# federated grant for this org/cloud/feature -> fall back to the existing SecretResolver
# path (Review Note 4). `gcp` lands in tasks/03 and `azure` in tasks/04.


def parse_aws_regions(raw: Optional[str]) -> tuple:
    """The grant's comma-separated `aws_regions` column, as a tuple — matching
    `feature_scopes`'s existing storage convention on this table. Empty when the grant has
    no region configured, which is the blocked state VD2 (ADR 0087 §2) exists to name: it
    is never widened here into `AGENT_AWS_REGION` or `"us-east-1"`."""
    return tuple(r.strip() for r in (raw or "").split(",") if r.strip())


def _aws_session_name(external_id: str) -> str:
    """The STS session name, qualified by the grant's own opaque external id so the
    customer's CloudTrail shows which grant a call ran under. `RoleSessionName` allows
    `[\\w+=,.@-]` and at most 64 characters."""
    qualifier = "".join(c for c in (external_id or "") if c.isalnum())[:24]
    return f"vyomgrid-{qualifier}" if qualifier else "vyomgrid"


def _aws_adapter(ctx: _AdapterContext) -> Optional[CloudCredential]:
    """`sts:AssumeRoleWithWebIdentity` against the role the customer's CloudFormation
    template built (ADR 0078 §2). The classic cross-account role + external ID is
    **rejected**, not deferred — it is never attempted as a fallback."""
    grant = ctx.grant
    role_arn = (grant.get("aws_role_arn") or "").strip()
    audience = (grant.get("audience") or "").strip()
    if not role_arn or not audience:
        raise CloudCredentialError(
            "This org has an active AWS cloud grant but it is half-configured — "
            f"{'no role ARN has been pasted back' if not role_arn else 'it carries no audience'}. "
            "Finish connecting it in Settings -> Connect cloud, or delete the grant to fall "
            "back to the secret store."
        )

    from agent_core import cloud_issuer

    assertion = cloud_issuer.mint_grant_assertion(
        ctx.org_id, audience, tenant_env=ctx.tenant_env
    )

    try:
        import boto3
    except ImportError as exc:
        raise ImportError("boto3 isn't installed — run `uv sync --extra aws-mgmt`") from exc

    # Unauthenticated by design: presenting the assertion IS the authentication, which is
    # the whole point of the unit. No key, no secret, nothing of the customer's.
    sts = boto3.client("sts", aws_access_key_id=None, aws_secret_access_key=None)
    try:
        response = sts.assume_role_with_web_identity(
            RoleArn=role_arn,
            RoleSessionName=_aws_session_name(grant.get("external_id") or ""),
            WebIdentityToken=assertion,
            DurationSeconds=AWS_SESSION_DURATION_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 — every boto error shape becomes one legible failure
        raise CloudCredentialError(
            f"The AWS cloud grant for this org could not be exercised: {exc}. Check that "
            f"the IAM role {role_arn} still exists, that its trust policy names this "
            "platform's OIDC provider, and that its conditions match this grant's "
            "audience and subject."
        ) from exc

    creds = response.get("Credentials") or {}
    expiry = creds.get("Expiration")
    if not isinstance(expiry, datetime):
        expiry = datetime.now(timezone.utc) + timedelta(seconds=AWS_SESSION_DURATION_SECONDS)
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return CloudCredential(
        cloud="aws",
        grant_id=_grant_id(ctx.org_id, "aws"),
        credential={
            "aws_access_key_id": creds.get("AccessKeyId"),
            "aws_secret_access_key": creds.get("SecretAccessKey"),
            "aws_session_token": creds.get("SessionToken"),
        },
        expires_at=expiry,
        regions=parse_aws_regions(grant.get("aws_regions")),
    )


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


def azure_grant_scope(grant: dict) -> str:
    """The ARM scope this grant's `infra_read` runs against, or `""` if the admin has not
    pasted the subscription and resource group back yet.

    Always a **resource group** scope. There is deliberately no subscription-scope branch
    here: if one existed, a half-configured grant would silently widen to the whole
    subscription, which is the exact outcome Review Note 6 exists to prevent."""
    subscription = (grant.get("azure_subscription_id") or "").strip()
    resource_group = (grant.get("azure_resource_group") or "").strip()
    if not subscription or not resource_group:
        return ""
    return f"/subscriptions/{subscription}/resourceGroups/{resource_group}"


def azure_role_assignments(feature_scopes) -> List[str]:
    """The role names the granted scopes need, de-duplicated and ordered. Never `Owner`,
    never `Contributor`, and never `Reader` at subscription scope — see `AZURE_SCOPE_ROLES`."""
    out: List[str] = []
    for scope in _as_list(feature_scopes):
        for role in AZURE_SCOPE_ROLES.get(scope, ()):
            if role not in out:
                out.append(role)
    return out


def _azure_managed_identity_assertion(uami_client_id: str):
    """A callable returning a fresh managed-identity token for the token-exchange audience.

    Called once eagerly by the adapter — so the off-Azure-compute case surfaces as `None`
    at resolve time rather than as an opaque failure three frames later inside an SDK — and
    then again by `ClientAssertionCredential` whenever it needs to refresh."""
    from azure.identity import ManagedIdentityCredential

    identity = ManagedIdentityCredential(client_id=uami_client_id)

    def _assertion() -> str:
        return identity.get_token(AZURE_TOKEN_EXCHANGE_SCOPE).token

    return _assertion


def _azure_adapter(ctx: _AdapterContext) -> Optional[CloudCredential]:
    """A multi-tenant Entra app authenticating with a **managed-identity assertion**, for an
    app-only token in the customer's tenant (ADR 0080 §2). Our own OIDC issuer has no part
    in this exchange — it serves AWS and GCP only, and was rejected here as unattested
    rather than as broken (ADR 0080 §5).

    Three `None` cases, all supported and none an error (Review Note 4, ADR 0080 §4):
    this deployment carries no Azure grant bindings, or no managed identity is reachable
    (a laptop, CI, or any non-Azure host), or the identity is configured but refuses a
    token. Every one of them logs a reason and falls through to the existing
    `ClientSecretCredential` path — an org may hold an `active` azure grant on a `local`
    runtime and that combination must keep working.
    """
    import os

    grant = ctx.grant
    customer_tenant = (grant.get("azure_tenant_id") or "").strip()
    if not customer_tenant:
        raise CloudCredentialError(
            "This org has an active Azure cloud grant but it is half-configured — no "
            "directory (tenant) ID has been pasted back. Finish connecting it in "
            "Settings -> Connect cloud, or delete the grant to fall back to the secret store."
        )

    uami_client_id = (os.environ.get(AZURE_GRANT_UAMI_CLIENT_ID_ENV) or "").strip()
    app_client_id = (os.environ.get(AZURE_GRANT_APP_CLIENT_ID_ENV) or "").strip()
    if not uami_client_id or not app_client_id:
        logger.info(
            "Org %s has an active azure cloud grant, but this deployment has no Azure "
            "federated bindings (%s / %s are unset) — falling back to the existing "
            "credential path. This is expected off Azure compute (ADR 0080 §4).",
            ctx.org_id, AZURE_GRANT_UAMI_CLIENT_ID_ENV, AZURE_GRANT_APP_CLIENT_ID_ENV,
        )
        return None

    try:
        from azure.identity import ClientAssertionCredential
    except ImportError as exc:
        raise ImportError(
            "azure-identity isn't installed — run `uv sync --extra azure-mgmt`"
        ) from exc

    # Eager, so "no managed identity here" is a clean `None` rather than a late SDK error.
    try:
        assertion = _azure_managed_identity_assertion(uami_client_id)
        assertion()
    except Exception as exc:  # noqa: BLE001 — every SDK error shape means the same thing
        logger.info(
            "Org %s has an active azure cloud grant, but no managed-identity token could "
            "be obtained here (%s) — falling back to the existing credential path. A "
            "managed-identity token is unobtainable off Azure compute (ADR 0080 §4).",
            ctx.org_id, exc,
        )
        return None

    credential = ClientAssertionCredential(customer_tenant, app_client_id, assertion)
    try:
        token = credential.get_token(AZURE_ARM_SCOPE)
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever Entra raised
        raise CloudCredentialError(
            f"The Azure cloud grant for this org could not be exercised: {exc}. Check that "
            f"a Global Admin in tenant {customer_tenant} has consented to this platform's "
            "application (the enterprise application must exist in their tenant), and that "
            "the consent has not been revoked."
        ) from exc

    expiry = datetime.fromtimestamp(getattr(token, "expires_on", 0) or 0, tz=timezone.utc)
    if expiry <= datetime.now(timezone.utc):
        expiry = datetime.now(timezone.utc) + timedelta(seconds=AZURE_TOKEN_LIFETIME_SECONDS)
    return CloudCredential(
        cloud="azure",
        grant_id=_grant_id(ctx.org_id, "azure"),
        # The `TokenCredential` itself: both Azure call sites already accept one, so
        # neither changes shape (ADR 0080 §2).
        credential=credential,
        expires_at=expiry,
    )


_ADAPTERS = {
    "aws": _aws_adapter,
    "gcp": _gcp_adapter,
    "azure": _azure_adapter,
}


def _grant_store_exists(monitoring_db) -> bool:
    """Whether there is a hosted store to hold a grant at all, decided **without** opening
    a connection.

    `db.get_connection()` brings the schema to head on first use, so calling it
    speculatively from an adapter would materialize a monitoring database inside any local
    runtime that has never had one — a side effect for a lookup that was always going to
    answer "no grants here". On the SQLite backend (the default) absence of the file is
    that answer. Any other backend is a hosted deployment, where the store does exist.
    """
    resolve = getattr(monitoring_db, "resolve_db_path", None)
    if resolve is None:  # postgres backend — hosted, the store is there
        return True
    try:
        return resolve().exists()
    except Exception:  # noqa: BLE001 — an unreadable path is "no grant", not a hard failure
        return False


def resolve_cloud_credential(
    cloud: str, org_id: str, feature: str, conn=None
) -> Optional[CloudCredential]:
    """A short-lived federated credential for `(org, cloud)`, or `None`.

    **`None` is a supported outcome and never an error** (Review Note 4). It is returned
    when the org has no grant for this cloud, when the grant is not `active`, when the
    grant does not carry the requested `feature` scope, or when the cloud has no adapter
    yet. Every caller falls back to its existing `SecretResolver` path on `None`, which is
    how `execution_mode=local` and every self-hosted deployment keep working unchanged.

    `conn` is the monitoring-DB connection used to read the grant record. `None` opens one
    on the default path and closes it — the same lazy `agent_monitoring.db` import
    `git_credentials.py` makes, sanctioned by ADR 0070 §2.

    Raises `CloudCredentialError` only when a grant *is* active and cannot be exercised.
    """
    cloud = (cloud or "").strip().lower()
    feature = (feature or "").strip().lower()
    adapter = _ADAPTERS.get(cloud)
    if adapter is None or not org_id:
        return None

    from agent_monitoring import db as monitoring_db

    owned_conn = None
    if conn is None:
        if not _grant_store_exists(monitoring_db):
            return None
        owned_conn = conn = monitoring_db.get_connection()
    try:
        grant = monitoring_db.get_org_cloud_grant(conn, org_id, cloud)
        if not grant:
            return None
        if grant.get("status") != "active":
            logger.debug(
                "Org %s has a %s cloud grant in state '%s', not 'active' — falling back "
                "to the existing credential path.",
                org_id, cloud, grant.get("status"),
            )
            return None
        granted = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
        if feature and feature not in granted:
            logger.info(
                "Org %s's %s cloud grant does not carry the '%s' scope (it has %s) — "
                "falling back to the existing credential path. Re-connect the cloud with "
                "that scope ticked to use the grant for it.",
                org_id, cloud, feature, granted or "none",
            )
            return None
        runtime_config = monitoring_db.get_org_runtime_config(conn, org_id) or {}
    finally:
        if owned_conn is not None:
            owned_conn.close()

    # Same builder git_credentials.py uses, imported rather than re-implemented (N10): it
    # carries only the org's secret-store binding reference, so `SecretResolver` can reach
    # the managed store for OUR issuer signing key. No customer credential is involved.
    from agent_core.git_credentials import _tenant_env_from_runtime_config

    return adapter(
        _AdapterContext(
            cloud=cloud,
            org_id=org_id,
            feature=feature,
            grant=grant,
            tenant_env=_tenant_env_from_runtime_config(runtime_config),
        )
    )


# --- Failure classification input (unit R13, spec phase-b/31 tasks/02, ADR 0081 §3) ----
#
# The deterministic classifier lives in `agent_core/connector_failures.py` and names no
# cloud. This section is only the per-cloud *input* to it: the code tables it dispatches
# on, and three adapters that turn whatever exception shape an SDK raised into the generic
# `FailureObservation`. No classification branching lives in `validate_*_grant` — each
# validator calls `classify_<cloud>_failure(operation, exc)` at its existing failure sites
# and records the class alongside the provider's unedited text (Step 3, Step 4).

from agent_core import connector_failures as _failures
from agent_core.connector_failures import FailureClass as _FC
from agent_core.connector_failures import FailureObservation as _Obs

#: AWS — botocore `ClientError.response["Error"]["Code"]`, or an STS/IAM error code. Matched
#: case-insensitively and exactly before any message text.
_AWS_FAILURE_CODES: Dict[str, "_FC"] = {
    "accessdenied": _FC.PERMISSION_DENIED,
    "accessdeniedexception": _FC.PERMISSION_DENIED,
    "idprejectedclaim": _FC.PERMISSION_DENIED,
    "unauthorizedoperation": _FC.PERMISSION_DENIED,
    # The web-identity token could not be validated — most often the IAM OIDC provider is
    # not visible to STS yet (ADR 0081 §3 `not_propagated`; ~45–90s per Review Note 9).
    "invalididentitytoken": _FC.NOT_PROPAGATED,
    "idpcommunicationerror": _FC.NOT_PROPAGATED,
    "nosuchentity": _FC.PRINCIPAL_NOT_FOUND,
    "alreadyexistsexception": _FC.RESOURCE_CONFLICT,
    "entityalreadyexists": _FC.RESOURCE_CONFLICT,
    "validationerror": _FC.INPUT_INVALID,
    "invalidparametervalue": _FC.INPUT_INVALID,
    "malformedpolicydocument": _FC.INPUT_INVALID,
}
_AWS_FAILURE_TEXT = [
    # observed 2026-09-03 (AWS field record F5 / §3.4): STS during the propagation window
    # returns AccessDenied "Not authorized to perform sts:AssumeRoleWithWebIdentity" — but
    # so does a genuinely broken trust policy, so text alone is read as permission_denied
    # (the safe reading) and the panel's "try again" copy covers the propagation case.
    (r"is not authorized to perform", _FC.PERMISSION_DENIED),
    # observed: this module's own VD5(d) warning prose, so an over-grant surfaced as a
    # warning string still classifies as over_privileged (Step 5, Review Note 2).
    (r"grants data-plane reads across every service", _FC.OVER_PRIVILEGED),
    (r"already exists", _FC.RESOURCE_CONFLICT),
]

#: GCP — the `reason` field of a Google API error (`google.api_core` `ErrorInfo`, or the
#: `error.status` / `error.details[].reason` of a REST body). This is the pair the whole
#: task turns on: `SERVICE_DISABLED` and `PERMISSION_DENIED` are the **same** HTTP 403 and
#: must classify differently (ADR 0081 §5, GCP field report §4.2 / §6.5).
_GCP_FAILURE_CODES: Dict[str, "_FC"] = {
    "service_disabled": _FC.SERVICE_DISABLED,
    "permission_denied": _FC.PERMISSION_DENIED,
    "iam_permission_denied": _FC.PERMISSION_DENIED,
    "forbidden": _FC.PERMISSION_DENIED,
    "not_found": _FC.PRINCIPAL_NOT_FOUND,
    "already_exists": _FC.RESOURCE_CONFLICT,
    "alreadyexists": _FC.RESOURCE_CONFLICT,
    "failed_precondition": _FC.NOT_PROPAGATED,
    "invalid_argument": _FC.INPUT_INVALID,
}
_GCP_FAILURE_TEXT = [
    # observed 2026-09-03 (GCP field report §2.5 exchange failure, and §2.6 control [5]):
    # "IAM Service Account Credentials API has not been used in project 542514671937
    #  before or it is disabled." — a SERVICE_DISABLED with no structured reason on the
    # google.auth RefreshError path.
    (r"has not been used in project .* before or it is disabled", _FC.SERVICE_DISABLED),
    (r"\bit is disabled\b", _FC.SERVICE_DISABLED),
    # observed (GCP field report §2.6 control [4]): "Permission denied for all log views"
    # / status "PERMISSION_DENIED".
    (r"permission denied", _FC.PERMISSION_DENIED),
    (r"the service account .* does not exist", _FC.PRINCIPAL_NOT_FOUND),
]

#: Azure — an ARM error `code`, or an Entra `AADSTS` code from the token exchange.
_AZURE_FAILURE_CODES: Dict[str, "_FC"] = {
    "authorizationfailed": _FC.PERMISSION_DENIED,
    "invalidauthenticationtoken": _FC.NOT_PROPAGATED,
    "invalidauthenticationtokentenant": _FC.NOT_PROPAGATED,
    "subscriptionnotfound": _FC.INPUT_INVALID,
    "resourcegroupnotfound": _FC.INPUT_INVALID,
    "roleassignmentexists": _FC.RESOURCE_CONFLICT,
    "roledefinitiondoesnotexist": _FC.INPUT_INVALID,
    "principalnotfound": _FC.PRINCIPAL_NOT_FOUND,
}
_AZURE_FAILURE_TEXT = [
    # observed (Azure field report §2.2): AADSTS1003031 on /adminconsent for a
    # permission-free app — the app has no service principal in the tenant yet.
    (r"aadsts700016", _FC.PRINCIPAL_NOT_FOUND),
    (r"aadsts50020|aadsts90002", _FC.PRINCIPAL_NOT_FOUND),
    # observed (Azure field report §2.7): a fresh role assignment takes ~45–90s to be
    # honoured — until then ARM answers as if the principal has no access.
    (r"does not have authorization to perform action", _FC.PERMISSION_DENIED),
    (r"consent", _FC.PERMISSION_DENIED),
]

_failures.register_provider_failures("aws", codes=_AWS_FAILURE_CODES, text_patterns=_AWS_FAILURE_TEXT)
_failures.register_provider_failures("gcp", codes=_GCP_FAILURE_CODES, text_patterns=_GCP_FAILURE_TEXT)
_failures.register_provider_failures(
    "azure", codes=_AZURE_FAILURE_CODES, text_patterns=_AZURE_FAILURE_TEXT
)


def _unwrap(exc: BaseException) -> BaseException:
    """The deepest `__cause__` — the adapters raise `CloudCredentialError(...) from exc`,
    so the SDK's own exception (and its structured fields) is one or two frames down."""
    original = exc
    seen = {id(exc)}
    while getattr(original, "__cause__", None) is not None and id(original.__cause__) not in seen:
        original = original.__cause__
        seen.add(id(original))
    return original


def _json_body(obj) -> dict:
    """The JSON error body hanging off a `requests.Response`, an `HTTPResponseError`, or a
    `urllib` `HTTPError` — `{}` when there is none to be had."""
    import json as _json

    response = getattr(obj, "response", None)
    for candidate in (response, obj):
        if candidate is None:
            continue
        getter = getattr(candidate, "json", None)
        if callable(getter):
            try:
                parsed = getter()
                if isinstance(parsed, dict):
                    return parsed
            except Exception:  # noqa: BLE001 — a non-JSON body is just "no structure"
                pass
        reader = getattr(candidate, "read", None)
        if callable(reader):
            try:
                return _json.loads(reader().decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                pass
    return {}


def _observe_aws_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    response = getattr(original, "response", None) or {}
    error = response.get("Error", {}) if isinstance(response, dict) else {}
    meta = response.get("ResponseMetadata", {}) if isinstance(response, dict) else {}
    return _Obs(
        provider="aws",
        operation=operation,
        provider_code=str(error.get("Code") or getattr(original, "code", "") or ""),
        http_status=_int_or_none(meta.get("HTTPStatusCode")),
        message=str(error.get("Message") or getattr(original, "message", "") or exc),
    )


def _observe_gcp_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    code = str(getattr(original, "reason", "") or "")
    metadata: Dict[str, str] = {}
    # google.api_core errors expose ErrorInfo entries via `.details` / `.errors`.
    for detail in list(getattr(original, "details", []) or []) + list(getattr(original, "errors", []) or []):
        reason = getattr(detail, "reason", None)
        if not reason and isinstance(detail, dict):
            reason = detail.get("reason")
            metadata.update({k: str(v) for k, v in (detail.get("metadata") or {}).items()})
        if reason:
            code = str(reason)
    body_error = _json_body(original).get("error", {})
    if not code:
        code = str(body_error.get("status") or "")
        for detail in body_error.get("details", []) or []:
            if isinstance(detail, dict) and detail.get("reason"):
                code = str(detail["reason"])
                metadata.update({k: str(v) for k, v in (detail.get("metadata") or {}).items()})
    http_status = _int_or_none(
        getattr(getattr(original, "response", None), "status_code", None)
        or getattr(original, "code", None)
        or body_error.get("code")
    )
    return _Obs(
        provider="gcp",
        operation=operation,
        provider_code=code,
        http_status=http_status,
        message=str(getattr(original, "message", "") or body_error.get("message") or original or exc),
        metadata=metadata,
    )


def _observe_azure_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    code = ""
    error_obj = getattr(original, "error", None)
    if error_obj is not None:
        code = str(getattr(error_obj, "code", "") or "")
    body_error = _json_body(original).get("error", {})
    if not code:
        code = str(body_error.get("code") or "")
    http_status = _int_or_none(
        getattr(original, "status_code", None)
        or getattr(original, "code", None) if isinstance(getattr(original, "code", None), int) else None
    )
    message = str(
        getattr(original, "message", "") or body_error.get("message") or original or exc
    )
    return _Obs(provider="azure", operation=operation, provider_code=code, http_status=http_status, message=message)


_FAILURE_OBSERVERS = {
    "aws": _observe_aws_failure,
    "gcp": _observe_gcp_failure,
    "azure": _observe_azure_failure,
}


def classify_cloud_failure(cloud: str, operation: str, exc: BaseException) -> str:
    """The class (a `FailureClass` string value) for one failed exchange or read.

    `validate_*_grant` calls this at each failure site; the per-cloud branch here is
    *observation building*, not classification — the single classifier in
    `connector_failures` does the mapping, from the per-cloud tables registered above.
    A missing optional SDK never reaches here: the validators re-raise `ImportError`
    structurally so it becomes `check_failed`, not a connector class (ADR 0081 §2)."""
    observer = _FAILURE_OBSERVERS.get(cloud)
    if observer is None:
        return _FC.UNCLASSIFIED.value
    return _failures.classify(observer(operation, exc)).value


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


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# --- The connect-time validator (VD5) ---------------------------------------------------
#
# Connect-time and first-use-per-run ONLY. There is deliberately no scheduled sweep, no
# drift cron and no "re-check daily" convenience: a periodic pass across every connected
# org is exactly the poller ADR 0068 forbids, and it burns STS quota to learn nothing on
# almost every pass (VD4, Review Note 8).


def _default_aws_client_factory(service: str, credential: CloudCredential, region: str):
    import boto3

    return boto3.client(service, region_name=region, **dict(credential.credential))


#: `scope -> (label, probe)`. Each probe issues ONE representative read using exactly the
#: actions that scope grants, and returns a short human-readable note.
def _probe_infra_read(clients, region):
    page = clients("resourcegroupstaggingapi").get_resources(ResourcesPerPage=1)
    return f"tag:GetResources returned {len(page.get('ResourceTagMappingList', []))} resource(s)"


def _probe_observability_read(clients, region):
    logs = clients("logs")
    groups = (logs.describe_log_groups(limit=1) or {}).get("logGroups", [])
    if not groups:
        return "logs:DescribeLogGroups succeeded; the account has no log group to sample"
    name = groups[0].get("logGroupName")
    events = (logs.filter_log_events(logGroupName=name, limit=1) or {}).get("events", [])
    return f"logs:FilterLogEvents on '{name}' returned {len(events)} event(s)"


def _probe_pipeline_read(clients, region):
    page = clients("codepipeline").list_pipelines(maxResults=1)
    return f"codepipeline:ListPipelines returned {len(page.get('pipelines', []))} pipeline(s)"


_AWS_PROBES = {
    "infra_read": _probe_infra_read,
    "observability_read": _probe_observability_read,
    "pipeline_read": _probe_pipeline_read,
}


def validate_aws_grant(
    grant: dict,
    org_id: str,
    *,
    regions: List[str],
    tenant_env=None,
    exchange=None,
    client_factory=None,
) -> dict:
    """Run VD5's four assertions against a real AWS grant and report what was found.

    (a) the exchange succeeds and the credential expires within an hour; (b) one
    representative read per granted scope succeeds **in every configured region, probed
    independently** (unit R16, ADR 0087 §3) — a region's read failing does not abort
    another region's probe or another scope's, and one `read:<scope>` check is appended per
    `(scope, region)` pair, each carrying its `region`; (c) the role's trust policy is bound
    to **this grant's** audience and subject with `StringEquals`, not a wildcard; (d) the
    role carries no broad managed read-all policy. (c) and (d) are properties of the role,
    not of a region, and stay single checks no matter how many regions are configured
    (Review Note 3) — IAM is a global service, so the first configured region reaches it.

    **An empty/unconfigured `regions` blocks outright** (ADR 0087 §2, VD2): no exchange is
    attempted, and no other region is ever substituted in its place — not
    `AGENT_AWS_REGION`, not `"us-east-1"`. That silent default is exactly what this unit
    exists to remove.

    (a) is hard: it fails and the grant is `invalid` immediately. For (b), the grant reaches
    `active` once **every** granted scope has succeeded in **at least one** configured
    region (VD4) — computed only after every `(scope, region)` pair has been probed, never
    fail-fast mid-loop: a scope with zero passing regions is a hard failure (mirrors today's
    behavior for a single-region grant with no working region), while a scope with a mix of
    passing and failing regions still activates, the failing region recorded as `ok: false`
    evidence — the same spirit as VD5(d)'s existing over-privilege-still-activates
    precedent.

    (c) and (d) need `iam:GetRole` / `iam:ListAttachedRolePolicies`, which are **not** in
    the closed action list a grant gets (ADR 0078 §5) — so when IAM read is denied they
    report `checked: false` with the reason rather than inventing a verdict, and the closed
    list is not widened to make them pass. Over-privilege, when it *is* observable, is a
    **warning that still activates** the grant (VD5(d)): the customer's own IAM is the
    authority on what they choose to grant.
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    result: dict = {
        "cloud": "aws",
        "status": "invalid",
        "checks": [],
        "warnings": [],
        "last_error": None,
        # The one top-level connector failure class (ADR 0081 §3). `None` on a clean
        # `active` outcome; a class string otherwise. Filled by `_finalize`.
        "failure_class": None,
    }

    def _check(
        name: str,
        ok,
        detail: str,
        checked: bool = True,
        *,
        failure_class=None,
        remediation=None,
        region: Optional[str] = None,
    ):
        entry = {"check": name, "ok": ok, "checked": checked, "detail": detail}
        if region is not None:
            entry["region"] = region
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

    regions = [r for r in (regions or []) if r]
    if not regions:
        result["last_error"] = "region_configured: no AWS region is configured for this grant"
        _check(
            "region_configured",
            False,
            "No AWS region is configured for this grant. Configure at least one region in "
            "Settings -> Connect cloud before it can validate or be read from.",
        )
        return _finalize()

    # (a) the exchange
    exchange = exchange or (
        lambda: _aws_adapter(
            _AdapterContext(
                cloud="aws", org_id=org_id, feature="", grant=grant, tenant_env=tenant_env
            )
        )
    )
    try:
        credential = exchange()
    except ImportError:
        # A missing optional SDK is raised inside OUR process, before any exchange with
        # the customer's cloud was attempted — the platform could not run the check, not
        # the customer's configuration failing it. Let it propagate to `check_failed`
        # (ADR 0081 §2, spec Review Note 4): the discriminator is structural (where the
        # exception originates), never a string match on its message.
        raise
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever the SDK raised
        result["last_error"] = f"exchange: {exc}"
        _check("exchange", False, str(exc), failure_class=classify_cloud_failure("aws", "exchange", exc))
        return _finalize()
    if credential is None:
        result["last_error"] = "exchange: no credential was returned for this grant"
        _check("exchange", False, "no credential was returned", failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > AWS_SESSION_DURATION_SECONDS + 60:
        result["last_error"] = (
            f"exchange: the assumed-role credential expires in {int(remaining)}s, which is "
            "outside the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    _check("exchange", True, f"assumed the role; credential expires in {int(remaining)}s")

    factory = client_factory or _default_aws_client_factory

    def _clients(service: str, region: str):
        return factory(service, credential, region)

    # (b) one representative read per granted scope, probed in every configured region
    # independently. A region's failure never aborts another region's probe or another
    # scope's — every (scope, region) pair gets its own check, and activation (VD4) is
    # decided only after the full loop below.
    scope_has_passing_region: Dict[str, bool] = {}
    # The last per-region failure text for a scope, kept so a scope that fails in every
    # configured region can still report the provider's own words in `last_error` — the
    # same substring a single-region grant's `last_error` has always carried.
    scope_last_error: Dict[str, str] = {}
    for scope in scopes:
        probe = _AWS_PROBES.get(scope)
        if probe is None:
            continue
        scope_has_passing_region[scope] = False
        for probe_region in regions:
            def _region_clients(service: str, _region: str = probe_region):
                return _clients(service, _region)

            try:
                detail = probe(_region_clients, probe_region)
            except ImportError:
                raise
            except Exception as exc:  # noqa: BLE001
                scope_last_error[scope] = str(exc)
                _check(
                    f"read:{scope}",
                    False,
                    str(exc),
                    region=probe_region,
                    failure_class=classify_cloud_failure("aws", f"read:{scope}", exc),
                )
                continue
            _check(f"read:{scope}", True, detail, region=probe_region)
            scope_has_passing_region[scope] = True

    role_arn = (grant.get("aws_role_arn") or "").strip()
    # Parsed straight out of the ARN the customer pasted back — NEVER reconstructed from
    # `AWS_ROLE_NAME_BASE` or the grant's `external_id`. A grant deployed before ADR 0084's
    # per-grant suffix carries the bare `VyomGridFederatedReadRole`, and it must keep
    # validating exactly as it did (ADR 0084 §1 *Consequences*, VD9, spec Review Note 7).
    role_name = role_arn.rsplit("/", 1)[-1] if role_arn else ""

    # (c) the trust policy is bound to THIS grant, not a wildcard. IAM is a global service,
    # so any one configured region reaches the same endpoint — the first is used, and this
    # stays a single check regardless of region count (Review Note 3).
    audience = (grant.get("audience") or "").strip()
    try:
        role = (_clients("iam", regions[0]).get_role(RoleName=role_name) or {}).get("Role") or {}
        document = role.get("AssumeRolePolicyDocument") or {}
        conditions = [
            st.get("Condition") or {} for st in (document.get("Statement") or [])
        ]
        equals = {}
        loose = False
        for condition in conditions:
            for operator, mapping in condition.items():
                if operator == "StringEquals":
                    equals.update(mapping or {})
                else:
                    loose = True
        aud_values = [v for k, v in equals.items() if k.endswith(":aud")]
        sub_values = [v for k, v in equals.items() if k.endswith(":sub")]
        bound = (
            not loose
            and audience in [v for value in aud_values for v in _as_list(value)]
            and bool(sub_values)
        )
        _check(
            "trust_policy_bound_to_this_grant",
            bound,
            "StringEquals on both aud and sub, matching this grant"
            if bound
            else (
                "the role's trust policy does not pin BOTH this grant's audience and its "
                "subject with StringEquals — anyone else trusting this issuer could assume "
                "the role. Re-run the generated template."
            ),
        )
        if not bound:
            result["warnings"].append(
                "The IAM role's trust policy is not pinned to this grant's audience and "
                "subject with StringEquals. Re-run the generated CloudFormation template."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "trust_policy_bound_to_this_grant",
            None,
            f"not verifiable from here: {exc}. A grant carries no IAM read permission by "
            "design (ADR 0078 §5), so this is expected unless the role was given one.",
            checked=False,
        )

    # (d) no broad managed read-all policy (VD5(d): a warning that STILL activates)
    try:
        attached = (
            _clients("iam", regions[0]).list_attached_role_policies(RoleName=role_name) or {}
        ).get("AttachedPolicies") or []
        names = [str(p.get("PolicyName") or "") for p in attached]
        overbroad = [n for n in names if n in AWS_OVERBROAD_POLICIES]
        _check(
            "least_privilege",
            not overbroad,
            f"attached managed policies: {names or 'none'}",
        )
        if overbroad:
            result["_over_privileged"] = True
            result["warnings"].append(
                f"The IAM role carries {', '.join(overbroad)}, which grants data-plane "
                "reads across every service in the account — far more than this platform "
                "calls. The grant is active, but the generated template's inline "
                "least-privilege policy is what it was designed to run on (ADR 0078 §5)."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "least_privilege",
            None,
            f"not verifiable from here: {exc}. A grant carries no IAM read permission by "
            "design (ADR 0078 §5).",
            checked=False,
        )

    # Activation (VD4): every granted scope needed at least one passing region, decided
    # only now that the full (scope, region) loop above has run.
    failed_scopes = [s for s, ok in scope_has_passing_region.items() if not ok]
    if failed_scopes:
        first = failed_scopes[0]
        result["last_error"] = (
            f"read:{first}: {scope_last_error.get(first, 'failed in every configured region')}"
        )
        return _finalize()

    result["status"] = "active"
    return _finalize()


def _as_list(value) -> list:
    return list(value) if isinstance(value, (list, tuple)) else [value]


def missing_cloud_credential_message(cloud: str, detail: str) -> str:
    """The failure text when **neither** path resolved.

    The fallback chain is two-deep now (federated grant -> secret store -> env -> nothing),
    so the message must name **both** remediations. Reusing the old single-remediation text
    sends an admin to the wrong screen — they connect a cloud grant when the deployment
    actually wants a secret store, or hunt for env vars when the org was meant to federate
    (ADR 0079 *Consequences*, Review Note 5).
    """
    return (
        f"No {cloud.upper()} read credentials could be resolved. Either (1) connect a "
        f"{cloud} cloud grant in Settings -> Connect cloud — federated, credential-free, "
        "read-only, and revocable by you alone — or (2) configure the secret store: "
        f"{detail}"
    )


# --- The GCP template (VD2, ADR 0078 §3) ------------------------------------------------


GCP_DEFAULT_POOL_ID = "vyomgrid"
GCP_DEFAULT_PROVIDER_ID = "vyomgrid-oidc"
GCP_DEFAULT_SERVICE_ACCOUNT_ID = "vyomgrid-federated-read"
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
    pool_id: str = GCP_DEFAULT_POOL_ID,
    provider_id: str = GCP_DEFAULT_PROVIDER_ID,
    service_account_id: str = GCP_DEFAULT_SERVICE_ACCOUNT_ID,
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
    """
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


# --- The Azure consent artifact (VD2, ADR 0080) -----------------------------------------


AZURE_SUBSCRIPTION_PLACEHOLDER = "YOUR_SUBSCRIPTION_ID"
AZURE_RESOURCE_GROUP_PLACEHOLDER = "YOUR_RESOURCE_GROUP"
AZURE_WORKSPACE_PLACEHOLDER = "YOUR_LOG_ANALYTICS_WORKSPACE_NAME"


def _azure_admin_consent_url(app_client_id: str, tenant_id: str) -> str:
    """The browser admin-consent URL — **recorded, but not the provisioning path we hand a
    customer**, because for this application it does not work.

    Verified live 2026-09-03 against a real second tenant: this endpoint returns
    **`AADSTS1003031: Misconfigured required resource access in client application
    registration`** and never renders a consent screen. The cause is not a misconfiguration
    we can fix by editing a value — `/adminconsent` exists to consent to *API permissions*,
    and our application deliberately requests **none**. It needs no Microsoft Graph access
    whatsoever: all it needs is a service principal object in the customer's tenant that
    their own Azure RBAC role assignments can then name.

    Making this URL render would mean declaring a Graph permission we never exercise, which
    the customer would see in their own consent prompt as a claim on their directory that we
    do not need — precisely the over-privilege ADR 0078 §5 exists to prevent. So the artifact
    provisions the service principal with `az ad sp create` instead (proven working in that
    same tenant), and this URL is kept only as a documented dead end so a later session does
    not "fix" the artifact back into it.
    """
    authority = (tenant_id or "").strip() or "organizations"
    return (
        f"https://login.microsoftonline.com/{authority}/adminconsent"
        f"?client_id={app_client_id}"
    )


def render_azure_grant_template(
    *,
    app_client_id: str,
    tenant_id: Optional[str] = None,
    feature_scopes=(),
    subscription_id: Optional[str] = None,
    resource_group: Optional[str] = None,
    workspace_name: Optional[str] = None,
) -> dict:
    """The admin-consent URL plus the exact role assignments the customer's admin then
    makes, as both portal steps and `az` command lines (Step 3).

    Unlike AWS and GCP this artifact carries **no minted value**: an Entra managed-identity
    federated credential has no field a per-org claim could live in, so an azure grant's
    `audience` is NULL and nothing here interpolates one (VD6a, ADR 0080 §3). What isolates
    one customer from another is their tenant boundary, their admin's consent, and the role
    assignments below — not a secret we hand them.

    Every emitted `--scope` is a **resource group** (or a workspace inside one), never a
    subscription: `Reader` is `*/read` at whatever scope it lands on, so on Azure the scope
    *is* the least-privilege control (Review Note 6, VD5(d)).
    """
    app_client_id = (app_client_id or "").strip()
    if not app_client_id:
        raise CloudCredentialError(
            "This deployment has no Azure grant application configured "
            f"({AZURE_GRANT_APP_CLIENT_ID_ENV} is unset), so the admin-consent URL a "
            "customer would open cannot be rendered. The Azure leg needs the multi-tenant "
            "app registration and the managed identity described in ADR 0080 §2."
        )
    scopes = [s for s in _as_list(feature_scopes) if s]
    subscription = (subscription_id or "").strip() or AZURE_SUBSCRIPTION_PLACEHOLDER
    group = (resource_group or "").strip() or AZURE_RESOURCE_GROUP_PLACEHOLDER
    workspace = (workspace_name or "").strip() or AZURE_WORKSPACE_PLACEHOLDER

    group_scope = f"/subscriptions/{subscription}/resourceGroups/{group}"
    workspace_scope = (
        f"{group_scope}/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
    )
    scope_for_role = {
        "Reader": group_scope,
        "Log Analytics Reader": workspace_scope,
    }

    consent_url = _azure_admin_consent_url(app_client_id, tenant_id or "")
    roles = azure_role_assignments(scopes)

    assignments = [
        {
            "role": role,
            "scope": scope_for_role[role],
            "why": (
                "lists the resources in that one resource group"
                if role == "Reader"
                else "runs one bounded KQL query against that one workspace"
            ),
        }
        for role in roles
    ]

    commands = [
        "# Run this as a Global Admin of the Microsoft Entra tenant you want to connect —",
        "# Azure Cloud Shell works, and needs nothing installed.",
        "#",
        "# 1. Provision our application in YOUR tenant. This creates the enterprise",
        "#    application; deleting it later revokes our access instantly, and only you",
        "#    can do that. It grants no access to anything by itself.",
        f'az ad sp create --id {app_client_id} 2>/dev/null || '
        f'echo "already provisioned — continuing"',
        f'SP_OBJECT_ID=$(az ad sp show --id {app_client_id} --query id -o tsv)',
        'echo "Service principal in your tenant: $SP_OBJECT_ID"',
        "",
        "# 2. Assign it exactly these read roles, at exactly these scopes:",
    ]
    for assignment in assignments:
        commands.append(
            f'az role assignment create --assignee-object-id "$SP_OBJECT_ID" '
            f'--assignee-principal-type ServicePrincipal '
            f'--role "{assignment["role"]}" --scope "{assignment["scope"]}"'
        )

    instructions = [
        "Open Azure Cloud Shell signed in as a Global Admin of the Microsoft Entra tenant "
        "you want to connect, and run the commands above in order.",
        "Step 1 provisions this platform's application in your tenant as an enterprise "
        "application. That step grants no access to anything — it only creates the identity "
        "your role assignments in step 2 can name. Deleting that enterprise application "
        "revokes our access instantly, and only you can do it.",
        "Step 2 is where access is actually granted, and it is scoped to the one resource "
        "group (and workspace) you name — never to the whole subscription.",
        "In the portal instead of the CLI: Resource group -> Access control (IAM) -> Add "
        "role assignment, picking the role and this application, once per row. The "
        "enterprise application must exist first, which is what step 1 does.",
        "Paste your directory (tenant) ID, subscription ID and resource group back here to "
        "finish connecting. We store them as references; we never hold a credential.",
    ]
    if any(a["role"] == "Log Analytics Reader" for a in assignments):
        instructions.append(
            "For the observability scope, assign Log Analytics Reader on the workspace "
            "itself, not on the subscription, and paste the workspace ID back as well."
        )

    return {
        "consent_url": consent_url,
        "app_client_id": app_client_id,
        "roles": roles,
        "assignments": assignments,
        "commands": commands,
        "instructions": instructions,
    }


# --- The Azure validator (VD5, Step 4) --------------------------------------------------


def _azure_token_object_id(credential) -> str:
    """Our service principal's object id **in the customer's tenant**, read from the `oid`
    claim of a token we just obtained. Decoded without verifying the signature on purpose:
    this is our own freshly-acquired token, used only to address a role-assignment query,
    and nothing is authorized on the strength of the claim."""
    import base64
    import json

    token = credential.get_token(AZURE_ARM_SCOPE).token
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload))
    return str(claims.get("oid") or "")


def _azure_arm_get(credential, path: str, api_version: str) -> dict:
    """One authenticated ARM **GET**. stdlib `urllib` rather than an SDK so the check runs
    on whatever the image contains, and a GET so read-only holds by construction."""
    import json
    import urllib.request

    token = credential.get_token(AZURE_ARM_SCOPE).token
    separator = "&" if "?" in path else "?"
    url = f"{AZURE_ARM_BASE}{path}{separator}api-version={api_version}"
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}"}, method="GET"
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _azure_probe_infra_read(credential, grant: dict) -> str:
    """One representative `infra_read`: list the resources in the granted resource group.
    Exactly the call `agent_core/integrations/azure_resource_query.py` makes."""
    scope = azure_grant_scope(grant)
    if not scope:
        raise CloudCredentialError(
            "the grant names no subscription and resource group — paste both back to "
            "finish connecting"
        )
    # `.credential` is the inner `TokenCredential`; a probe is handed the `CloudCredential`
    # wrapper, exactly as the observability probe and every GCP probe are. Passing the
    # wrapper here shipped once and failed live with
    # "'CloudCredential' object has no attribute 'get_token'" — the unit tests stubbed
    # `probe=` wholesale, so the default probes were never exercised until production.
    document = _azure_arm_get(credential.credential, f"{scope}/resources", "2021-04-01")
    return f"listed {len(document.get('value') or [])} resource(s) in {scope}"


def _azure_probe_observability_read(credential, grant: dict) -> str:
    """One representative `observability_read`: a bounded KQL query against the granted
    workspace, mirroring `observability/azure_monitor.py::query_azure_monitor`."""
    workspace = (grant.get("azure_log_analytics_workspace_id") or "").strip()
    if not workspace:
        raise CloudCredentialError(
            "the grant names no Log Analytics workspace — paste the workspace ID back to "
            "finish connecting"
        )
    try:
        from azure.monitor.query import LogsQueryClient
    except ImportError as exc:
        raise ImportError(
            "azure-monitor-query isn't installed — run `uv sync --extra azure-observability`"
        ) from exc

    client = LogsQueryClient(credential.credential)
    client.query_workspace(workspace_id=workspace, query="AppExceptions | limit 1", timespan=None)
    return f"ran one bounded KQL query against workspace {workspace}"


_AZURE_PROBES = {
    "infra_read": _azure_probe_infra_read,
    "observability_read": _azure_probe_observability_read,
}


def _azure_default_role_assignment_reader(credential, grant: dict, object_id: str) -> List[dict]:
    """Every role assignment our principal holds at or above the granted resource group,
    with role names resolved. `Reader` is `*/read` at its scope, which includes
    `Microsoft.Authorization/roleAssignments/read`, so a correctly-scoped grant can read
    this about itself — and one that cannot simply reports `checked: false`."""
    scope = azure_grant_scope(grant)
    if not scope or not object_id:
        raise CloudCredentialError("no scope or principal id to query role assignments for")
    document = _azure_arm_get(
        credential,
        f"{scope}/providers/Microsoft.Authorization/roleAssignments"
        f"?$filter=assignedTo('{object_id}')",
        "2022-04-01",
    )
    out: List[dict] = []
    for entry in document.get("value") or []:
        properties = entry.get("properties") or {}
        definition_id = str(properties.get("roleDefinitionId") or "")
        role_name = ""
        if definition_id:
            try:
                definition = _azure_arm_get(credential, definition_id, "2022-04-01")
                role_name = str(((definition.get("properties") or {}).get("roleName")) or "")
            except Exception:  # noqa: BLE001 — an unresolvable name is not a verdict
                role_name = ""
        out.append({"role": role_name, "scope": str(properties.get("scope") or "")})
    return out


def validate_azure_grant(
    grant: dict,
    org_id: str,
    *,
    tenant_env=None,
    exchange=None,
    probe=None,
    role_assignment_reader=None,
    object_id_reader=None,
) -> dict:
    """Run VD5's four assertions against a real Azure grant and report what was found.

    (a) the managed-identity assertion is exchanged for an app-only token in the customer's
    tenant, expiring within the hour; (b) one representative read per granted scope
    succeeds; (c) each role assignment is scoped to the granted resource group or a
    workspace inside it, never the subscription; and (d) the principal holds no
    write-capable role.

    (a) and (b) are hard — either fails and the grant is `invalid`, with `last_error` naming
    the scope. (c) and (d) follow the AWS and GCP precedent: when the permission they need
    is not one the granted roles carry, they report `checked: false` **with the reason**
    rather than inventing a verdict, and no role is added to make them pass.

    Over-privilege still activates (VD5(d)), but a **write-capable** role is reported
    prominently rather than as one warning among several: read-and-propose (ADR 0057,
    ADR 0078 §7) depends on our principal being unable to apply anything (Review Note 9).
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    result: dict = {
        "cloud": "azure",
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

    # (a) the exchange
    exchange = exchange or (
        lambda: _azure_adapter(
            _AdapterContext(
                cloud="azure", org_id=org_id, feature="", grant=grant, tenant_env=tenant_env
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
        result["last_error"] = f"exchange: {exc}"
        _check("exchange", False, str(exc), failure_class=classify_cloud_failure("azure", "exchange", exc))
        return _finalize()
    if credential is None:
        # The one `None` that IS a validation failure. `resolve_cloud_credential` returning
        # `None` at run time is supported and silent (ADR 0080 §4); a validate that cannot
        # exchange has proved nothing, and must not leave the grant `active`.
        result["last_error"] = (
            "exchange: no federated credential could be obtained. The hosted API must run "
            "on Azure compute with the user-assigned managed identity attached, and both "
            f"{AZURE_GRANT_UAMI_CLIENT_ID_ENV} and {AZURE_GRANT_APP_CLIENT_ID_ENV} must be "
            "set (ADR 0080 §4)."
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > AZURE_TOKEN_LIFETIME_SECONDS + 300:
        result["last_error"] = (
            f"exchange: the app-only token expires in {int(remaining)}s, which is outside "
            "the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    _check(
        "exchange",
        True,
        f"federated into tenant {grant.get('azure_tenant_id')} via the managed-identity "
        f"assertion; token expires in {int(remaining)}s",
    )

    # (b) one representative read per granted scope
    probe = probe or (lambda scope, cred, g: _AZURE_PROBES[scope](cred, g))
    for scope in scopes:
        if scope not in _AZURE_PROBES:
            continue
        try:
            _check(f"read:{scope}", True, probe(scope, credential, grant))
        except ImportError:
            raise
        except Exception as exc:  # noqa: BLE001
            result["last_error"] = f"read:{scope}: {exc}"
            _check(
                f"read:{scope}", False, str(exc),
                failure_class=classify_cloud_failure("azure", f"read:{scope}", exc),
            )
            return _finalize()

    # (c) + (d) what the principal actually holds, and where
    granted_scope = azure_grant_scope(grant)
    try:
        object_id = (object_id_reader or _azure_token_object_id)(credential.credential)
        assignments = (role_assignment_reader or _azure_default_role_assignment_reader)(
            credential.credential, grant, object_id
        )
    except Exception as exc:  # noqa: BLE001
        reason = (
            f"not verifiable from here: {exc}. Reading role assignments needs "
            "Microsoft.Authorization/roleAssignments/read at the granted scope, which a "
            "workspace-only grant does not carry, and no role is added to make this check "
            "pass (ADR 0078 §5)."
        )
        _check("scoped_to_resource_group", None, reason, checked=False)
        _check("least_privilege", None, reason, checked=False)
        result["status"] = "active"
        return _finalize()

    # (c) scope, which on Azure is the least-privilege control
    too_wide = [
        a for a in assignments if AZURE_OVERBROAD_SCOPE_HINT not in (a.get("scope") or "")
    ]
    _check(
        "scoped_to_resource_group",
        not too_wide,
        f"assignments: {[(a.get('role') or '?', a.get('scope') or '?') for a in assignments] or 'none'}",
    )
    if too_wide:
        result["_over_privileged"] = True
        result["warnings"].append(
            "This platform's principal holds "
            + ", ".join(
                f"{a.get('role') or 'a role'} at {a.get('scope') or 'an unknown scope'}"
                for a in too_wide
            )
            + " — a subscription-scope assignment reads every resource group in the "
            f"subscription when the platform calls only {granted_scope or 'one resource group'}. "
            "The grant is active, but the generated artifact's resource-group scope is what "
            "it was designed to run on (ADR 0078 §5)."
        )

    # (d) write-capable roles — reported prominently, and still activating (VD5(d))
    write_capable = [a for a in assignments if (a.get("role") or "") in AZURE_WRITE_CAPABLE_ROLES]
    _check(
        "least_privilege",
        not write_capable,
        f"roles held: {[a.get('role') or '?' for a in assignments] or 'none'}",
    )
    if write_capable:
        names = ", ".join(sorted({a.get("role") or "?" for a in write_capable}))
        result["write_capable_roles"] = sorted({a.get("role") or "?" for a in write_capable})
        result["warnings"].insert(
            0,
            f"WRITE ACCESS GRANTED — this platform's principal holds {names} in your "
            "tenant. This platform only ever reads and proposes: it never applies a change "
            "to your cloud (ADR 0057). A write-capable role grants far more than it will "
            "ever use, and removing it costs you nothing. The grant is active because your "
            "own IAM is the authority on what you choose to grant, but please reduce this "
            f"to {', '.join(azure_role_assignments(scopes)) or 'Reader'} at "
            f"{granted_scope or 'the resource group'}.",
        )

    result["status"] = "active"
    return _finalize()
