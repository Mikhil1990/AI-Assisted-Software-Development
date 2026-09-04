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


def _list_tagged_resources(client, region: Optional[str]) -> List[LiveResource]:
    """Paginate `resourcegroupstaggingapi.get_resources` on one already-built client,
    tagging every returned `LiveResource` with `region` (`None` for the non-federated,
    single-client caller — same as omitting the field)."""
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
            resources.append(LiveResource(symbolic_name=name, resource_type=rtype, region=region))
        pagination_token = page.get("PaginationToken", "")
        if not pagination_token:
            break
    return resources


def query_live_resources_aws(
    tenant_env: TenantEnvironment, resolver: Optional[SecretResolver] = None
) -> List[LiveResource]:
    """Read-only listing of every tagged/tracked resource in the tenant's AWS account.
    Credentials come only from `SecretResolver` + `TenantEnvironment.aws` — no new
    `TenantEnvironment` fields. On a federated grant (unit R12), the read fans out
    sequentially across every region the grant configures (unit R16, ADR 0087 §4); the
    non-federated `SecretResolver` path stays single-region, exactly as before."""
    if tenant_env.aws is None:
        raise ValueError("tenant_env.aws is not set — an AWS live query needs it")

    resolver = resolver or default_resolver()
    # Federated first (R12). `None` -> the SecretResolver path below, unchanged.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    federated = resolve_cloud_credential("aws", tenant_env.tenant_id, "infra_read")

    if federated is not None:
        # Region axis (unit R16, ADR 0087 §2/§4): `AGENT_AWS_REGION` is not consulted on
        # this path at all — a federated grant's region list is customer-declared, never
        # an operator env var. `tasks/01` already blocks an unconfigured grant before a
        # federated credential resolves for it, so an empty list here would be a bug
        # upstream, not a silent-default situation — raise the same clear error
        # `validate_aws_grant` uses rather than guessing one.
        regions = [r for r in (federated.regions or ()) if r]
        if not regions:
            raise ValueError(
                "No AWS region is configured for this grant. Configure at least one region "
                "in Settings -> Connect cloud before it can validate or be read from."
            )
        keys = dict(federated.credential)
        try:
            import boto3
        except ImportError as exc:
            raise ImportError(
                "boto3 isn't installed — run `uv sync --extra aws-mgmt`"
            ) from exc

        resources: List[LiveResource] = []
        any_region_succeeded = False
        errors: List[str] = []
        for region in regions:
            try:
                client = boto3.client("resourcegroupstaggingapi", region_name=region, **keys)
                resources.extend(_list_tagged_resources(client, region))
                any_region_succeeded = True
            except Exception as exc:  # one region's failure must not blank the others
                logger.warning("AWS resource read failed in region %s: %s", region, exc)
                errors.append(f"{region}: {exc}")
        if not any_region_succeeded and errors:
            raise ValueError(
                f"AWS resource read failed in every configured region: {'; '.join(errors)}"
            )
        return sorted(resources, key=lambda lr: (lr.resource_type, lr.symbolic_name))

    # Non-federated / SecretResolver path — unchanged: single region, no fan-out.
    region = (
        resolver.resolve("aws-region", env_var="AGENT_AWS_REGION", tenant_env=tenant_env)
        or tenant_env.aws.region
    )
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
    return sorted(
        _list_tagged_resources(client, region=None), key=lambda lr: (lr.resource_type, lr.symbolic_name)
    )
