"""Provider-agnostic git credential resolution for the hosted onboarding clone
(unit X3 / [ADR 0070](../docs/decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§1–§3).

There is **one** clone path — `agent_core/agents/onboarding.py::RepoOnboarder._clone` — for
every provider (VD1). Only *credential resolution* is provider-specific, and it lives here,
built to the frozen-dispatch adapter shape `agent_core/integrations/cloud_query.py` proved
and [ADR 0068](../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
froze: a module-level mapping `provider → adapter function`, thin adapters, and no provider
branching anywhere else. Adding a provider is one dict entry plus one function.

`resolve_git_credential(...)` returns `(username, secret)` to inject via `GIT_ASKPASS`, or
`None` meaning "use whatever git credentials the environment already has" — which is the
local-mode path and the public-repo path (both untouched by this module).

No credential is ever persisted (ADR 0070 §2): the secret store holds it, `SecretResolver`
resolves a *reference* at use time, and the value is held only for the duration of one clone.
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


class GitCredentialError(RuntimeError):
    """A provider that needs a credential is configured (e.g. a GitHub installation id is
    set) but the credential itself cannot be resolved — raised with a message naming what
    to configure, so onboarding fails fast and legibly rather than on a raw git 401."""


@dataclass(frozen=True)
class _AdapterContext:
    provider: str
    org_id: str
    connection: dict
    runtime_config: dict
    tenant_env: object  # agent_core.models.tenant.TenantEnvironment | None
    repo_full_name: Optional[str]


def repo_full_name_from_url(url: Optional[str]) -> Optional[str]:
    """`owner/repo` from `https://host/owner/repo(.git)` or `git@host:owner/repo(.git)`."""
    if not url:
        return None
    v = str(url).strip().removesuffix(".git")
    m = re.search(r"[:/]([^/:]+/[^/:]+)$", v)
    return m.group(1) if m else None


def _tenant_env_from_runtime_config(runtime_config: dict):
    """A minimal `TenantEnvironment` carrying only the org's secret-store binding
    reference, so `SecretResolver` can reach the managed store. `None` when nothing is
    configured (resolution then falls back to env vars only)."""
    if not runtime_config:
        return None
    from agent_core.models.tenant import (
        AwsEnvironment,
        AzureEnvironment,
        GcpEnvironment,
        TenantEnvironment,
    )

    cloud = runtime_config.get("cloud_provider")
    kwargs = {"tenant_id": runtime_config.get("org_id") or "unknown"}
    if cloud in ("azure", "aws", "gcp"):
        kwargs["cloud_provider"] = cloud
    binding_builders = {
        "azure": lambda: {"azure": AzureEnvironment(key_vault_uri=runtime_config["key_vault_uri"])},
        "aws": lambda: {"aws": AwsEnvironment(secrets_manager_arn=runtime_config["secrets_manager_arn"])},
        "gcp": lambda: {"gcp": GcpEnvironment(secret_manager_project=runtime_config["secret_manager_project"])},
    }
    binding_field = {"azure": "key_vault_uri", "aws": "secrets_manager_arn", "gcp": "secret_manager_project"}
    if cloud in binding_builders and runtime_config.get(binding_field[cloud]):
        kwargs.update(binding_builders[cloud]())
    return TenantEnvironment(**kwargs)


# --- per-provider adapters -------------------------------------------------------------
# Each takes an `_AdapterContext` and returns `(username, secret) | None`. `None` = no
# credential configured for this provider on this org → fall back to ambient git auth.


def _github_adapter(ctx: _AdapterContext) -> Optional[Tuple[str, str]]:
    # unit X1 / ADR 0127 §2: the connection's own install wins; a NULL column falls back to
    # the org-level id (every pre-0051 row), and neither set means ambient git auth.
    installation_id = (ctx.connection or {}).get("github_installation_id") or (
        ctx.runtime_config or {}
    ).get("github_installation_id")
    if not installation_id:
        return None
    from agent_core.integrations.github_app import get_installation_token
    from agent_core.secrets import default_resolver

    resolver = default_resolver()
    app_id = resolver.resolve("github-app-id", env_var="GITHUB_APP_ID", tenant_env=ctx.tenant_env)
    private_key = resolver.resolve(
        "github-app-private-key", env_var="GITHUB_APP_PRIVATE_KEY", tenant_env=ctx.tenant_env
    )
    if not app_id or not private_key:
        raise GitCredentialError(
            "This org has a GitHub App installation id configured but the App credentials "
            "could not be resolved — set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY (env vars, "
            "or keys 'github-app-id' / 'github-app-private-key' in the org's secret store)."
        )
    repos = [ctx.repo_full_name] if ctx.repo_full_name else None
    token = get_installation_token(app_id, private_key, int(installation_id), repositories=repos)
    return ("x-access-token", token)


def _pat_adapter(secret_name: str, env_var: str, username: str):
    """Build a PAT-style adapter: resolve one named secret, return `(username, pat)` or
    `None`. The per-provider `username` convention (ADO: any string; GitLab: `oauth2`;
    Bitbucket: `x-token-auth`) is captured here and nowhere else."""

    def _adapter(ctx: _AdapterContext) -> Optional[Tuple[str, str]]:
        from agent_core.secrets import default_resolver

        pat = default_resolver().resolve(secret_name, env_var=env_var, tenant_env=ctx.tenant_env)
        if not pat:
            return None
        return (username, pat)

    return _adapter


_ADAPTERS = {
    "github": _github_adapter,
    "ado": _pat_adapter("ado-pat", "ADO_PAT", "pat"),
    "azure_devops": _pat_adapter("ado-pat", "ADO_PAT", "pat"),
    "gitlab": _pat_adapter("gitlab-token", "GITLAB_TOKEN", "oauth2"),
    "bitbucket": _pat_adapter("bitbucket-token", "BITBUCKET_TOKEN", "x-token-auth"),
    "generic": _pat_adapter("git-pat", "GIT_PAT", "git"),
}


def _missing_credential_hint(provider: str, runtime_config: dict) -> str:
    rc = runtime_config or {}
    if provider == "github":
        return (
            "no GitHub App installation is configured for this org — set its "
            "`github_installation_id` in runtime config, or onboard from a local runtime."
        )
    binding = (
        rc.get("key_vault_uri")
        or rc.get("secrets_manager_arn")
        or rc.get("secret_manager_project")
    )
    where = f"the org's secret store ({binding})" if binding else "the org's secret store binding (none configured)"
    return (
        f"no {provider} credential could be resolved from {where} — configure a PAT there, "
        "or onboard from a local runtime with ambient git credentials."
    )


def resolve_git_credential(
    provider: str, org_id: str, connection: dict, conn
) -> Optional[Tuple[str, str]]:
    """Resolve `(username, secret)` for a hosted clone, or `None` for ambient credentials.

    `conn` is the monitoring-DB connection (to read `org_runtime_config`). Raises
    `GitCredentialError` when a provider that requires a credential is half-configured.
    """
    from agent_monitoring import db as monitoring_db

    runtime_config = monitoring_db.get_org_runtime_config(conn, org_id) or {}
    tenant_env = _tenant_env_from_runtime_config(runtime_config)
    adapter = _ADAPTERS.get((provider or "").lower().strip(), _ADAPTERS["generic"])
    ctx = _AdapterContext(
        provider=provider,
        org_id=org_id,
        connection=connection or {},
        runtime_config=runtime_config,
        tenant_env=tenant_env,
        repo_full_name=repo_full_name_from_url((connection or {}).get("remote_url")),
    )
    return adapter(ctx)


def missing_credential_message(provider: str, org_id: str, connection: dict, conn) -> str:
    """A one-line remediation string for the `onboarding_state` error when a clone fails
    and no credential was resolved (ADR 0070 §, task 02 step 6)."""
    from agent_monitoring import db as monitoring_db

    runtime_config = monitoring_db.get_org_runtime_config(conn, org_id) or {}
    return _missing_credential_hint((provider or "").lower().strip(), runtime_config)
