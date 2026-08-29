import json
import logging
import os
from pathlib import Path
from typing import List, Optional

from agent_core.models.tenant import TenantConfig

logger = logging.getLogger(__name__)

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "config" / "tenants.json"


class TenantRegistry:
    """Simple JSON-backed tenant registry for Model B webhook routing."""

    def __init__(self, registry_path: Optional[Path] = None):
        env_path = os.environ.get("TENANT_REGISTRY_PATH")
        self.registry_path = registry_path or (Path(env_path) if env_path else DEFAULT_REGISTRY_PATH)
        self._tenants: List[TenantConfig] = []
        self._load()

    def _load(self) -> None:
        if not self.registry_path.is_file():
            logger.warning("Tenant registry not found at %s — using empty registry", self.registry_path)
            self._tenants = []
            return

        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            entries = data if isinstance(data, list) else data.get("tenants", [])
            self._tenants = [TenantConfig.model_validate(entry) for entry in entries]
            logger.info("Loaded %d tenant(s) from %s", len(self._tenants), self.registry_path)
        except Exception as exc:
            logger.error("Failed to load tenant registry: %s", exc)
            self._tenants = []

    def lookup_by_repo(self, repo_full_name: str) -> Optional[TenantConfig]:
        for tenant in self._tenants:
            if repo_full_name in tenant.repos:
                return tenant
        return None

    def lookup_by_installation(self, installation_id: int) -> Optional[TenantConfig]:
        for tenant in self._tenants:
            if tenant.github_installation_id == installation_id:
                return tenant
        return None

    def lookup_by_tenant_id(self, tenant_id: str) -> Optional[TenantConfig]:
        """Resolve a tenant already identified by `handle_request` (e.g. from an
        `enqueue_job` argv) — the job-queue subprocess re-derives the full tenant config
        without re-deriving which tenant it is."""
        for tenant in self._tenants:
            if tenant.tenant_id == tenant_id:
                return tenant
        return None

    def lookup_by_ado_project(self, project: str) -> Optional[TenantConfig]:
        """ADO Boards service hook payloads carry the project name but not the
        organization name (unlike GitHub's `full_name`), so lookup keys off project."""
        for tenant in self._tenants:
            if tenant.ado_project == project:
                return tenant
        return None

    def list_tenants(self) -> List[TenantConfig]:
        return list(self._tenants)
