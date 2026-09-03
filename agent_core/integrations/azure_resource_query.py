"""Azure live resource query (Phase 4 spec 02, task 02) — the only module in this repo
allowed to import an Azure resource-management SDK. Per Verified Decision 4, Azure only:
Bicep (Task 01) declares Azure resources, so this is the only cloud a diff makes sense
against without reopening the IaC-format decision.

Read-only by construction: the one call this module makes is a list, never a write, so a
write is impossible rather than merely absent (same design line Task 01 drew for its own
credential boundary).
"""

import logging
from typing import List, Optional

from agent_core.integrations.cloud_query import LiveResource
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)

# `LiveResource` moved to `agent_core.integrations.cloud_query` (spec phase-b/21 unit R6) so
# every per-cloud adapter and `infra_audit` share one type. Re-exported here for the callers
# (`agent_core.infra_audit`) that import it from this module.
__all__ = ["LiveResource", "query_live_resources"]


def query_live_resources(
    tenant_env: TenantEnvironment, resolver: Optional[SecretResolver] = None
) -> List[LiveResource]:
    """Read-only listing of every resource in tenant_env.azure's subscription/resource
    group. Credentials come only from SecretResolver + TenantEnvironment.azure — no new
    TenantEnvironment fields, per the task's Before-you-start note."""
    if tenant_env.azure is None or not tenant_env.azure.subscription_id or not tenant_env.azure.resource_group:
        raise ValueError(
            "tenant_env.azure.subscription_id and tenant_env.azure.resource_group are required for a live query"
        )

    resolver = resolver or default_resolver()

    try:
        from azure.mgmt.resource import ResourceManagementClient
    except ImportError as exc:
        raise ImportError(
            "azure-mgmt-resource isn't installed — run `uv sync --extra azure-mgmt`"
        ) from exc

    # Federated first (R12). `None` -> the SecretResolver path below, completely unchanged.
    # On Azure `None` has one cause the other clouds do not: no managed identity is
    # reachable off Azure compute (ADR 0080 §4), so an org may hold an `active` azure grant
    # and still land here. That is supported, not an error.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    federated = resolve_cloud_credential("azure", tenant_env.tenant_id, "infra_read")
    if federated is not None:
        # A `ClientAssertionCredential`, which is an `azure.core.credentials.TokenCredential`
        # exactly as `ClientSecretCredential` is — so this call site swaps what it is handed
        # rather than changing shape.
        credential = federated.credential
    else:
        azure_tenant_id = resolver.resolve(
            "azure-tenant-id", env_var="AGENT_AZURE_TENANT_ID", tenant_env=tenant_env
        )
        client_id = resolver.resolve(
            "azure-client-id", env_var="AGENT_AZURE_CLIENT_ID", tenant_env=tenant_env
        )
        client_secret = resolver.resolve(
            "azure-client-secret", env_var="AGENT_AZURE_CLIENT_SECRET", tenant_env=tenant_env
        )
        if not (azure_tenant_id and client_id and client_secret):
            raise ValueError(
                missing_cloud_credential_message(
                    "azure",
                    "set AGENT_AZURE_TENANT_ID/AGENT_AZURE_CLIENT_ID/"
                    "AGENT_AZURE_CLIENT_SECRET, or a secret store named by "
                    "tenant_env.azure.key_vault_uri (azure-tenant-id/azure-client-id/"
                    "azure-client-secret)"
                )
            )

        try:
            from azure.identity import ClientSecretCredential
        except ImportError as exc:
            raise ImportError(
                "azure-identity isn't installed — run `uv sync --extra azure-mgmt`"
            ) from exc

        credential = ClientSecretCredential(azure_tenant_id, client_id, client_secret)

    client = ResourceManagementClient(credential, tenant_env.azure.subscription_id)

    # Read-only: .list_by_resource_group is the resource-management SDK's list call, no
    # write/delete/update method is ever referenced in this module.
    live = client.resources.list_by_resource_group(tenant_env.azure.resource_group)
    return sorted(
        (LiveResource(symbolic_name=r.name, resource_type=r.type) for r in live),
        key=lambda lr: (lr.resource_type, lr.symbolic_name),
    )
