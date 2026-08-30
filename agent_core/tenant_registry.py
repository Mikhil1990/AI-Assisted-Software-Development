import json
import logging
import os
from pathlib import Path
from typing import List, Optional

from agent_core.models.tenant import TenantConfig

logger = logging.getLogger(__name__)

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "config" / "tenants.json"


class TenantRegistryError(RuntimeError):
    """A contradictory or broken tenant registry — a *config* error (ADR 0065 §5).

    Raised loudly at load (file path) or first-resolve (hosted path), naming the
    offending entry, rather than letting a typo route silently to no tenant and
    surface later as a webhook `404`. This is **not** an authorization decision
    (ADR 0065 §6): a genuine lookup miss against a valid, possibly-empty registry
    still returns `None`.
    """


def _hosted_enabled() -> bool:
    """The hosted source is active only when both the hosted-API URL and a scoped PAT
    are in the environment (ADR 0065 §3 / ADR 0044). Unset ⇒ the JSON file is the source,
    exactly as before — which is why every existing file-backed test keeps passing."""
    return bool(
        os.environ.get("AGENT_PLATFORM_API_URL", "").strip()
        and os.environ.get("AGENT_PLATFORM_PAT", "").strip()
    )


class TenantRegistry:
    """Tenant routing table for Model B. Two interchangeable sources behind one set of
    unchanged lookup methods (ADR 0065 §3):

    - **hosted** — when `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` are set, each
      lookup resolves through `GET /api/runtime/tenant-config` (the runtime never reads
      the hosted DB — ADR 0060) and is cached for the life of the process/run;
    - **file** — otherwise, `config/tenants.json` (`TENANT_REGISTRY_PATH`), the local-dev,
      test, and self-hosted single-tenant path.
    """

    def __init__(self, registry_path: Optional[Path] = None):
        env_path = os.environ.get("TENANT_REGISTRY_PATH")
        self.registry_path = registry_path or (Path(env_path) if env_path else DEFAULT_REGISTRY_PATH)
        self._tenants: List[TenantConfig] = []
        # hosted-path per-run cache, keyed by the (selector, value) pair — a run is
        # short-lived so a plain dict with no TTL is enough (ADR 0065 §3).
        self._hosted_cache: dict = {}
        self._hosted = _hosted_enabled()
        if not self._hosted:
            self._load()

    def _load(self) -> None:
        if not self.registry_path.is_file():
            logger.warning("Tenant registry not found at %s — using empty registry", self.registry_path)
            self._tenants = []
            return

        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise TenantRegistryError(
                f"tenant registry {self.registry_path} is not readable JSON: {exc}"
            ) from exc

        entries = data if isinstance(data, list) else data.get("tenants", [])
        tenants: List[TenantConfig] = []
        for i, entry in enumerate(entries):
            try:
                tenants.append(TenantConfig.model_validate(entry))
            except Exception as exc:
                label = entry.get("tenant_id") if isinstance(entry, dict) else None
                raise TenantRegistryError(
                    f"tenant registry {self.registry_path}: entry #{i}"
                    + (f" ('{label}')" if label else "")
                    + f" is malformed: {exc}"
                ) from exc

        self._check_no_contradictions(tenants)
        self._tenants = tenants
        logger.info("Loaded %d tenant(s) from %s", len(self._tenants), self.registry_path)

    def _check_no_contradictions(self, tenants: List[TenantConfig]) -> None:
        """A repo full-name, a GitHub App installation id, or a `tenant_id` mapped to
        more than one tenant is a contradiction the config cannot resolve — raise here,
        naming both, rather than let one of them win silently (ADR 0065 §5)."""
        seen_ids: dict = {}
        seen_repos: dict = {}
        seen_installs: dict = {}
        for t in tenants:
            if t.tenant_id in seen_ids:
                raise TenantRegistryError(
                    f"tenant registry {self.registry_path}: tenant_id '{t.tenant_id}' "
                    "appears on more than one entry"
                )
            seen_ids[t.tenant_id] = t
            for repo in t.repos:
                if repo in seen_repos:
                    raise TenantRegistryError(
                        f"tenant registry {self.registry_path}: repo '{repo}' is mapped "
                        f"to both '{seen_repos[repo]}' and '{t.tenant_id}'"
                    )
                seen_repos[repo] = t.tenant_id
            if t.github_installation_id is not None:
                if t.github_installation_id in seen_installs:
                    raise TenantRegistryError(
                        f"tenant registry {self.registry_path}: github_installation_id "
                        f"{t.github_installation_id} is mapped to both "
                        f"'{seen_installs[t.github_installation_id]}' and '{t.tenant_id}'"
                    )
                seen_installs[t.github_installation_id] = t.tenant_id

    def _hosted_lookup(
        self, selector: str, value, *, required: bool = False
    ) -> Optional[TenantConfig]:
        if value is None:
            return None
        key = (selector, value)
        if key in self._hosted_cache:
            return self._hosted_cache[key]

        from agent_core import hosted_client

        try:
            body = hosted_client.get_runtime_tenant_config(
                api_url=os.environ["AGENT_PLATFORM_API_URL"].strip(),
                pat=os.environ["AGENT_PLATFORM_PAT"].strip(),
                **{selector: value},
            )
            config: Optional[TenantConfig] = TenantConfig.model_validate(body)
        except hosted_client.HostedClientError as exc:
            logger.error("hosted tenant-config lookup (%s=%r) failed: %s", selector, value, exc)
            if required:
                # An asserted identity (a `tenant_id` already resolved upstream and
                # carried on the job argv) that the hosted API will not confirm is a
                # contradiction, not a miss — fail loudly (ADR 0065 §5), never a silent
                # `None` that becomes a downstream `404` / an invisible approval.
                raise TenantRegistryError(
                    f"tenant_id '{value}' does not resolve to a hosted org: {exc}"
                ) from exc
            # A discovery lookup (repo / installation / ADO project) that matches no
            # connected org is a legitimate miss — not our customer. Keep returning
            # `None` so the caller 404s / ignores, exactly as the file path does.
            config = None

        self._hosted_cache[key] = config
        return config

    def lookup_by_repo(self, repo_full_name: str) -> Optional[TenantConfig]:
        if self._hosted:
            return self._hosted_lookup("repo", repo_full_name)
        for tenant in self._tenants:
            if repo_full_name in tenant.repos:
                return tenant
        return None

    def lookup_by_installation(self, installation_id: int) -> Optional[TenantConfig]:
        if self._hosted:
            return self._hosted_lookup("installation_id", installation_id)
        for tenant in self._tenants:
            if tenant.github_installation_id == installation_id:
                return tenant
        return None

    def lookup_by_tenant_id(self, tenant_id: str) -> Optional[TenantConfig]:
        """Resolve a tenant already identified by `handle_request` (e.g. from an
        `enqueue_job` argv) — the job-queue subprocess re-derives the full tenant config
        without re-deriving which tenant it is."""
        if self._hosted:
            return self._hosted_lookup("tenant_id", tenant_id, required=True)
        for tenant in self._tenants:
            if tenant.tenant_id == tenant_id:
                return tenant
        return None

    def lookup_by_ado_project(self, project: str) -> Optional[TenantConfig]:
        """ADO Boards service hook payloads carry the project name but not the
        organization name (unlike GitHub's `full_name`), so lookup keys off project."""
        if self._hosted:
            return self._hosted_lookup("ado_project", project)
        for tenant in self._tenants:
            if tenant.ado_project == project:
                return tenant
        return None

    def list_tenants(self) -> List[TenantConfig]:
        return list(self._tenants)
