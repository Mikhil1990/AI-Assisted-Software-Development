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
  federated grant covers this org, cloud and feature — use the existing path", which is a
  self-hosted deployment running a Track C command from a developer's own machine with
  ambient credentials. An adapter that raised here would silently break every current user.
- **`SecretResolver` is untouched** (VD3). It stays the path for everything outside customer
  cloud IAM, and it is what resolves *our own* issuer signing key underneath this module.
- **Importing this module pulls in no cloud SDK.** Every SDK import is lazy, inside an
  adapter function, exactly as the A6 observability adapters do.

The grant is a **per-org axis independent of where a repository is read from**
(ADR 0078 §7, Review Note 10). An org may run Track C commands from its own machine and
still hold a hosted cloud grant.

Read-only by construction: the only mutation-shaped APIs named anywhere in this package are
`AssumeRoleWithWebIdentity` and GCP's `generateAccessToken`, both of which mint a token and
read nothing (VD8). The `gcloud`/Terraform text the template renderers emit is **text a
customer runs in their own console**, never a call this process makes (ADR 0057, ADR 0078
§7, Review Note 9). Every module in this package is in the grep list of
`tests/agent_core/test_cloud_query_readonly.py`.
"""


# This module was a single 2,416-line file until it was split into a package. The split is
# layout only: the public import path `agent_core.cloud_credentials` is unchanged, and this
# `__init__` re-exports every name that was importable before — including the two private
# ones (`_ADAPTERS`, `_AZURE_PROBES`) that tests reach for by name.

from agent_core.cloud_credentials.aws import (
    AWS_OVERBROAD_POLICIES,
    AWS_ROLE_NAME_BASE,
    AWS_SCOPE_ACTIONS,
    AWS_SESSION_DURATION_SECONDS,
    AWS_STACK_NAME_BASE,
    _AWS_PROBES,
    _aws_adapter,
    _aws_session_name,
    _default_aws_client_factory,
    aws_add_client_id_command,
    aws_grant_name_suffix,
    aws_grant_role_name,
    aws_grant_stack_name,
    aws_list_providers_command,
    aws_policy_actions,
    parse_aws_regions,
    render_aws_combined_template,
    render_aws_issuer_trust_template,
    render_aws_role_template,
    validate_aws_grant,
)
from agent_core.cloud_credentials.azure import (
    AZURE_ARM_BASE,
    AZURE_ARM_SCOPE,
    AZURE_GRANT_APP_CLIENT_ID_ENV,
    AZURE_GRANT_UAMI_CLIENT_ID_ENV,
    AZURE_LOGS_SCOPE,
    AZURE_OVERBROAD_SCOPE_HINT,
    AZURE_RESOURCE_GROUP_PLACEHOLDER,
    AZURE_SCOPE_ROLES,
    AZURE_SUBSCRIPTION_PLACEHOLDER,
    AZURE_TOKEN_EXCHANGE_AUDIENCE,
    AZURE_TOKEN_EXCHANGE_SCOPE,
    AZURE_TOKEN_LIFETIME_SECONDS,
    AZURE_WORKSPACE_PLACEHOLDER,
    AZURE_WRITE_CAPABLE_ROLES,
    _AZURE_PROBES,
    _azure_adapter,
    _azure_admin_consent_url,
    _azure_default_role_assignment_reader,
    _azure_token_object_id,
    azure_grant_scope,
    azure_role_assignments,
    azure_role_removal_commands,
    render_azure_grant_template,
    validate_azure_grant,
)
from agent_core.cloud_credentials.classify import classify_cloud_failure
from agent_core.cloud_credentials.gcp import (
    GCP_ALWAYS_REQUIRED_APIS,
    GCP_DEFAULT_POOL_ID,
    GCP_DEFAULT_PROVIDER_ID,
    GCP_DEFAULT_SERVICE_ACCOUNT_ID,
    GCP_IAM_RESOURCE_PREFIX,
    GCP_OAUTH_SCOPE,
    GCP_OVERBROAD_ROLES,
    GCP_PROJECT_PLACEHOLDER,
    GCP_SCOPE_APIS,
    GCP_SCOPE_ROLES,
    GCP_STS_TOKEN_URL,
    GCP_SUBJECT_TOKEN_TYPE,
    GCP_TOKEN_LIFETIME_SECONDS,
    _GCP_PROBES,
    _gcp_adapter,
    _gcp_default_iam_policy_reader,
    _gcp_default_provider_reader,
    gcp_project_hint,
    gcp_required_apis,
    gcp_role_bindings,
    gcp_service_disabled_remediation,
    render_gcp_grant_template,
    validate_gcp_grant,
)
from agent_core.cloud_credentials.resolve import (
    _ADAPTERS,
    _grant_store_exists,
    resolve_cloud_credential,
)
from agent_core.cloud_credentials.types import (
    FEATURE_SCOPES,
    CloudCredential,
    CloudCredentialError,
    _AdapterContext,
    grant_name_suffix,
    missing_cloud_credential_message,
)

__all__ = [
    "CloudCredential",
    "CloudCredentialError",
    "FEATURE_SCOPES",
    "grant_name_suffix",
    "AWS_SCOPE_ACTIONS",
    "aws_policy_actions",
    "AWS_ROLE_NAME_BASE",
    "AWS_STACK_NAME_BASE",
    "aws_grant_name_suffix",
    "aws_grant_role_name",
    "aws_grant_stack_name",
    "render_aws_combined_template",
    "render_aws_issuer_trust_template",
    "render_aws_role_template",
    "aws_add_client_id_command",
    "aws_list_providers_command",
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
    "azure_role_removal_commands",
    "azure_grant_scope",
    "render_azure_grant_template",
    "validate_azure_grant",
    "classify_cloud_failure",
    "gcp_service_disabled_remediation",
    "missing_cloud_credential_message",
]
