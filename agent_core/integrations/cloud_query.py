"""Read-only live cloud-resource query — the shared entry point for Track C
([ADR 0061](../../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md),
spec phase-b/21 unit R6).

`query_live_resources(tenant_env)` dispatches on `tenant_env.cloud_provider` to the Azure,
AWS or GCP adapter, each of which returns the identical normalized `LiveResource` shape so
`agent_core.infra_audit.diff_declared_vs_actual` compares any cloud's live set against a
declared set without change.

Read-only by construction (ADR 0061 §5): every adapter calls only a `list` / `get` /
`describe` SDK method — grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

Each cloud SDK is a lazy import behind its own extra (`azure-mgmt` / `aws-mgmt` / `gcp-mgmt`),
mirroring `agent_core/secrets.py` — importing this module never requires any of them.
"""

from dataclasses import dataclass
from typing import List, Optional

from agent_core.models.tenant import TenantEnvironment
from agent_core.secrets import SecretResolver


@dataclass(frozen=True)
class LiveResource:
    """One resource read from a live cloud account, normalized to the same
    `(resource_type, symbolic_name)` shape `agent_core.infra_audit.DeclaredResource` uses so
    the two sides are directly comparable. Defined here (not in a per-cloud module) so every
    adapter and `infra_audit` share one type.

    `region` is the AWS source region a federated multi-region read fanned out to (unit R16,
    ADR 0087 §4) — `None` for Azure/GCP (neither adapter's read API is region-partitioned)
    and for AWS's own non-federated `SecretResolver` path (still single-region)."""

    symbolic_name: str
    resource_type: str
    region: Optional[str] = None


def query_live_resources(
    tenant_env: TenantEnvironment, resolver: Optional[SecretResolver] = None
) -> List[LiveResource]:
    """Read-only listing of a tenant's live cloud resources, dispatched on
    `tenant_env.cloud_provider`. Raises `ValueError` for an unset/unknown provider. The
    per-cloud adapter raises `ValueError` (missing binding / unresolved credentials) or
    `ImportError` (SDK extra not installed) with a named remediation."""
    provider = getattr(tenant_env, "cloud_provider", None)
    if provider == "azure":
        from agent_core.integrations.azure_resource_query import query_live_resources as _azure

        return _azure(tenant_env, resolver)
    if provider == "aws":
        from agent_core.integrations.aws_resource_query import query_live_resources_aws as _aws

        return _aws(tenant_env, resolver)
    if provider == "gcp":
        from agent_core.integrations.gcp_resource_query import query_live_resources_gcp as _gcp

        return _gcp(tenant_env, resolver)
    raise ValueError(
        f"tenant_env.cloud_provider must be one of azure|aws|gcp for a live query (got {provider!r})"
    )
