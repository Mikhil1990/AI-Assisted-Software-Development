"""GCP live resource query (spec phase-b/21 unit R6) — one of the three read-only
cloud-resource adapters behind `agent_core.integrations.cloud_query.query_live_resources`.

Read-only by construction (ADR 0061 §5): the only call this module makes is Cloud Asset
Inventory `list_assets` — a list. No write/create/update/delete method is referenced
anywhere in this file (grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`).

Auth is Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS` or a workload
identity). The credential must be pre-scoped to `roles/viewer` (or the narrower
`roles/cloudasset.viewer`), and the project needs the Cloud Asset API
(`cloudasset.googleapis.com`) enabled — see `cloud_deployment/README.md`.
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
    if not project:
        raise ValueError(
            "GCP project not resolved — set AGENT_GCP_PROJECT_ID (or a gcp-project-id secret), "
            "or tenant_env.gcp.secret_manager_project. Auth is Application Default Credentials "
            "scoped to roles/viewer, and the project needs cloudasset.googleapis.com enabled."
        )

    try:
        from google.cloud import asset_v1
    except ImportError as exc:
        raise ImportError(
            "google-cloud-asset isn't installed — run `uv sync --extra gcp-mgmt`"
        ) from exc

    client = asset_v1.AssetServiceClient()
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
