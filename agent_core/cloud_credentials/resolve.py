"""The frozen `cloud -> adapter` dispatch and the resolver every call site uses.

Split out of the former single-file `agent_core/cloud_credentials.py`. `_ADAPTERS` stays a
module-level mapping of one thin function per cloud (ADR 0078 §3) — adding a cloud is a new
adapter module plus one row here, never a branch inside the resolver.
"""

import logging
import os
from typing import Optional

from agent_core.cloud_credentials.aws import _aws_adapter
from agent_core.cloud_credentials.azure import _azure_adapter
from agent_core.cloud_credentials.gcp import _gcp_adapter
from agent_core.cloud_credentials.types import CloudCredential, _AdapterContext

logger = logging.getLogger(__name__)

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

    Checks `AGENT_MONITORING_DB_BACKEND` directly rather than probing `resolve_db_path`'s
    presence: `db_postgres.py::resolve_db_path` exists (ADR 0007 mirrors the name across
    backends) but raises, since a Postgres connection has no local file path.
    """
    backend = (os.environ.get("AGENT_MONITORING_DB_BACKEND") or "sqlite").strip().lower()
    if backend != "sqlite":  # hosted backend — the store is there
        return True
    try:
        return monitoring_db.resolve_db_path().exists()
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
