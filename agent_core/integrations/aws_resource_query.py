"""AWS live resource query (spec phase-b/21 unit R6) — one of the three read-only
cloud-resource adapters behind `agent_core.integrations.cloud_query.query_live_resources`.

Read-only by construction (ADR 0061 §5): the only call this module makes is
`resourcegroupstaggingapi` `get_resources` — a list. No write/create/update/delete method
is referenced anywhere in this file (grep-enforced by
`tests/agent_core/test_cloud_query_readonly.py`).

Credentials resolve **federated-first** (unit R12, [ADR 0079](../../docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)):
`resolve_cloud_credential("aws", …)` returns a short-lived `AssumeRoleWithWebIdentity`
credential when the org has an active AWS grant, and **`None`** when it has not — in which
case the pre-existing `SecretResolver` path runs completely unchanged. That `None` is the
`execution_mode=local` and self-hosted path and is a supported outcome, never an error
(spec phase-b/30 Review Note 4).

On the `SecretResolver` path the customer's AWS credential must be pre-scoped to a
read-only role — see `cloud_deployment/README.md`. This adapter never falls back to a
broader credential. On the federated path least privilege is the template's job: the
generated role carries only the actions for the granted scopes, and `ReadOnlyAccess` is
rejected outright (ADR 0078 §5).
"""

import logging
from typing import List, Optional, Tuple

from agent_core.integrations.cloud_query import LiveResource
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)


def _parse_arn(arn: str) -> Tuple[str, str]:
    """`arn:aws:<service>:<region>:<account>:<resource-type>/<name>` (or `:<type>:<name>`,
    or bare `<name>`) → `(resource_type, symbolic_name)`. `resource_type` is
    `<service>:<type>` so it is stable across regions/accounts, matching how a declared
    resource is keyed."""
    parts = arn.split(":", 5)
    if len(parts) < 6:
        return ("aws:unknown", arn)
    service = parts[2] or "unknown"
    remainder = parts[5]
    for delim in ("/", ":"):
        if delim in remainder:
            rtype, _, name = remainder.partition(delim)
            return (f"{service}:{rtype}", name or rtype)
    return (service, remainder)


def query_live_resources_aws(
    tenant_env: TenantEnvironment, resolver: Optional[SecretResolver] = None
) -> List[LiveResource]:
    """Read-only listing of every tagged/tracked resource in the tenant's AWS account.
    Credentials come only from `SecretResolver` + `TenantEnvironment.aws` — no new
    `TenantEnvironment` fields."""
    if tenant_env.aws is None:
        raise ValueError("tenant_env.aws is not set — an AWS live query needs it")

    resolver = resolver or default_resolver()
    region = (
        resolver.resolve("aws-region", env_var="AGENT_AWS_REGION", tenant_env=tenant_env)
        or tenant_env.aws.region
    )
    # Federated first (R12). `None` -> the SecretResolver path below, unchanged.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    federated = resolve_cloud_credential("aws", tenant_env.tenant_id, "infra_read")
    if federated is not None:
        keys = dict(federated.credential)
    else:
        keys = {
            "aws_access_key_id": resolver.resolve(
                "aws-access-key-id", env_var="AGENT_AWS_ACCESS_KEY_ID", tenant_env=tenant_env
            ),
            "aws_secret_access_key": resolver.resolve(
                "aws-secret-access-key",
                env_var="AGENT_AWS_SECRET_ACCESS_KEY",
                tenant_env=tenant_env,
            ),
            "aws_session_token": resolver.resolve(
                "aws-session-token", env_var="AGENT_AWS_SESSION_TOKEN", tenant_env=tenant_env
            ),
        }
    if not region or not keys.get("aws_access_key_id") or not keys.get("aws_secret_access_key"):
        raise ValueError(
            missing_cloud_credential_message(
                "aws",
                "set AGENT_AWS_REGION/AGENT_AWS_ACCESS_KEY_ID/AGENT_AWS_SECRET_ACCESS_KEY, "
                "or a secret store named by tenant_env.aws.secrets_manager_arn "
                "(aws-region/aws-access-key-id/aws-secret-access-key). The credential must "
                "carry a read-only role."
            )
        )

    try:
        import boto3
    except ImportError as exc:
        raise ImportError(
            "boto3 isn't installed — run `uv sync --extra aws-mgmt`"
        ) from exc

    client = boto3.client("resourcegroupstaggingapi", region_name=region, **keys)

    # Read-only: get_resources is the tagging API's list call; no write method is referenced.
    resources: List[LiveResource] = []
    pagination_token = ""
    while True:
        kwargs = {"PaginationToken": pagination_token} if pagination_token else {}
        page = client.get_resources(**kwargs)
        for mapping in page.get("ResourceTagMappingList", []):
            arn = mapping.get("ResourceARN", "")
            if not arn:
                continue
            rtype, name = _parse_arn(arn)
            resources.append(LiveResource(symbolic_name=name, resource_type=rtype))
        pagination_token = page.get("PaginationToken", "")
        if not pagination_token:
            break

    return sorted(resources, key=lambda lr: (lr.resource_type, lr.symbolic_name))
