"""GCP live resource query (spec phase-b/21 unit R6) — one of the three read-only
cloud-resource adapters behind `agent_core.integrations.cloud_query.query_live_resources`.

Read-only by construction (ADR 0061 §5): the only call this module makes is Cloud Asset
Inventory `list_assets` — a list. No write/create/update/delete method is referenced
anywhere in this file (grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`).

Credentials resolve **federated-first** (unit R12, [ADR 0079](../../docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)):
`resolve_cloud_credential("gcp", …)` returns a short-lived Workload-Identity-Federation
credential when the org has an active GCP grant, and **`None`** when it has not.

`None` matters more here than on AWS. This client took **no credentials argument at all**
until R12, so `None` must reconstruct it exactly as before — ambient Application Default
Credentials — or every existing GCP deployment breaks at once (spec phase-b/30 Review
Note 4). The client is therefore *widened*, not merely handed a different credential: the
`credentials` kwarg is present only when a grant resolved.

On the ambient-ADC path the credential must be pre-scoped to `roles/cloudasset.viewer` —
see `cloud_deployment/README.md`. On the federated path least privilege is the template's
job: the generated service account carries only the roles for the granted scopes, and
`roles/viewer` is **rejected** outright (ADR 0078 §5). Either way the project needs the
Cloud Asset API (`cloudasset.googleapis.com`) enabled.
"""

import logging
from typing import List, Optional

from agent_core.integrations.cloud_query import LiveResource
from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver, default_resolver

logger = logging.getLogger(__name__)


def _short_name(asset_name: str) -> str:
    """The trailing segment of a full asset resource name
    (`//compute.googleapis.com/projects/p/zones/z/instances/my-vm` → `my-vm`)."""
    return asset_name.rstrip("/").rsplit("/", 1)[-1] if asset_name else asset_name


def query_live_resources_gcp(
    tenant_env: TenantEnvironment, resolver: Optional[SecretResolver] = None
) -> List[LiveResource]:
    """Read-only listing of every resource in the tenant's GCP project via Cloud Asset
    Inventory. The project is resolved from `gcp-project-id` (env `AGENT_GCP_PROJECT_ID`)
    or falls back to `tenant_env.gcp.secret_manager_project` — no new `TenantEnvironment`
    fields."""
    if tenant_env.gcp is None:
        raise ValueError("tenant_env.gcp is not set — a GCP live query needs it")

    resolver = resolver or default_resolver()
    project = (
        resolver.resolve("gcp-project-id", env_var="AGENT_GCP_PROJECT_ID", tenant_env=tenant_env)
        or tenant_env.gcp.secret_manager_project
    )
    # Federated first (R12). `None` -> the ambient-ADC path below, unchanged.
    from agent_core.cloud_credentials import (
        missing_cloud_credential_message,
        resolve_cloud_credential,
    )

    federated = resolve_cloud_credential("gcp", tenant_env.tenant_id, "infra_read")
    if not project:
        raise ValueError(
            missing_cloud_credential_message(
                "gcp",
                "set AGENT_GCP_PROJECT_ID (or a gcp-project-id secret), or "
                "tenant_env.gcp.secret_manager_project, and configure Application Default "
                "Credentials (GOOGLE_APPLICATION_CREDENTIALS or a workload identity) "
                "pre-scoped to roles/cloudasset.viewer — roles/viewer is no longer the "
                "recommended grant. The project also needs cloudasset.googleapis.com "
                "enabled."
            )
        )

    try:
        from google.cloud import asset_v1
    except ImportError as exc:
        raise ImportError(
            "google-cloud-asset isn't installed — run `uv sync --extra gcp-mgmt`"
        ) from exc

    # The kwarg is present ONLY when a grant resolved. Passing `credentials=None` is not
    # the same as omitting it for every google-cloud client, and omitting it is what keeps
    # every current ambient-ADC deployment working byte-identically (Review Note 4).
    client_kwargs = {"credentials": federated.credential} if federated is not None else {}
    client = asset_v1.AssetServiceClient(**client_kwargs)
    request = {
        "parent": f"projects/{project}",
        "content_type": asset_v1.ContentType.RESOURCE,
    }

    # Read-only: list_assets is Cloud Asset Inventory's list call; no write method is referenced.
    resources = [
        LiveResource(symbolic_name=_short_name(asset.name), resource_type=asset.asset_type)
        for asset in client.list_assets(request=request)
    ]
    return sorted(resources, key=lambda lr: (lr.resource_type, lr.symbolic_name))
