"""Shared value types for the cloud-grant package.

Split out of the former single-file `agent_core/cloud_credentials.py` so the per-cloud
modules have one place to import the credential shape from without importing each other.
Nothing cloud-specific lives here: the AWS/GCP/Azure constant tables stay beside the
adapter and validator that read them.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

#: The feature scopes a grant may carry (ADR 0078 §5). `pipeline_read` is AWS-only and that
#: asymmetry is deliberate — Azure Pipelines is an ADO PAT and GitHub Actions a GitHub App
#: token, so neither is on a cloud IAM plane (Review Note 7).
FEATURE_SCOPES = ("infra_read", "observability_read", "pipeline_read")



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


# --- Template generation (VD2) ---------------------------------------------------------


def _issuer_host(issuer_url: str) -> str:
    """`https://app.vyomgrid.com` -> `app.vyomgrid.com`. IAM's OIDC condition keys are
    prefixed with the provider's host, without a scheme and without a trailing slash."""
    return (issuer_url or "").split("://", 1)[-1].strip().rstrip("/")


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_list(value) -> list:
    return list(value) if isinstance(value, (list, tuple)) else [value]


def grant_name_suffix(external_id: str) -> str:
    """The first 8 characters of the grant's opaque `external_id`, alnum-filtered — the
    per-grant suffix AWS's role/stack names (ADR 0084 §1) and GCP's pool/provider/service-
    account IDs (ADR 0090 §2) both derive from, so two orgs sharing one AWS account or one
    GCP project never collide on a fixed resource name. `external_id` is CSPRNG hex
    (`cloud_issuer.mint_opaque_identifier`), so the slice is always lowercase `[0-9a-f]` —
    safe verbatim in both an IAM name and a GCP resource id. An empty `external_id` yields no
    suffix — the pre-per-grant-naming name — which is only reachable for a grant minted
    before `external_id` existed; those are never re-rendered."""
    return "".join(c for c in (external_id or "") if c.isalnum())[:8]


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
