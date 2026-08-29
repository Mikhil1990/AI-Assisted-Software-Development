"""Secrets resolution abstraction (Vault / AWS Secrets Manager / Azure Key Vault / GCP
Secret Manager) — closes the gap tracked in docs/status/current-implementation.md's connectors
table: "Currently env vars + config/local.json + a GitHub App private key on disk.
Acceptable for solo-dev/wedge use, a real gap once multi-tenant."

Design goals, matching the rest of this codebase's config-layering conventions
(agent_core/cli_config.py::load_config, resolve_sandbox_config):
- Additive, not a replacement — every existing `os.environ.get("X")` call site keeps
  working exactly as before. A managed secret store is one more *fallback* source, tried
  only when the env var isn't set, never a required dependency.
- Each managed backend's SDK is a lazy import behind its own extra (mirrors
  agent_monitoring/db_postgres.py's psycopg import pattern) — importing this module
  never requires boto3/azure-identity/google-cloud-secret-manager to be installed;
  only actually calling into that backend does.
- `agent_core/models/tenant.py::TenantEnvironment` already carries a store locator per
  cloud (`aws.secrets_manager_arn`, `gcp.secret_manager_project`,
  `azure.key_vault_uri`) with no code that ever reads them — this module is that code.
"""

import json
import logging
import os
from functools import lru_cache
from typing import Optional

import requests

logger = logging.getLogger(__name__)


class SecretResolver:
    """Resolves a named secret, trying (in order): an explicit env var, then a
    tenant-scoped managed secret store if `tenant_env` names one, then None.

    Per-backend secret shape (see module docstring for why these differ):
    - AWS Secrets Manager (`aws.secrets_manager_arn`): the ARN/name points at a single
      JSON secret blob holding multiple named values (e.g.
      `{"github-app-id": "...", "github-app-private-key": "..."}`) — the common
      "one secret, several keys" AWS pattern. `resolve()`'s `name` is a key within it.
    - GCP Secret Manager (`gcp.secret_manager_project`): each `name` is its own GCP
      secret (`projects/<project>/secrets/<name>/versions/latest`) — GCP secrets are
      conventionally single-valued.
    - Azure Key Vault (`azure.key_vault_uri`): each `name` is its own Key Vault secret
      (`get_secret(name)`), same one-secret-per-value convention as GCP.
    - HashiCorp Vault (cloud-agnostic, `VAULT_ADDR`/`VAULT_TOKEN` env vars +
      `AGENT_SECRETS_VAULT_PATH`, default `secret/data/agent-platform`): a KV v2 path
      holding a JSON-like map of names to values, same "one secret, several keys" shape
      as AWS — plain REST via `requests`, no extra SDK/dependency needed.
    """

    def __init__(self):
        self._aws_blob_cache: dict = {}
        self._vault_blob_cache: Optional[dict] = None

    def resolve(self, name: str, env_var: Optional[str] = None, tenant_env=None) -> Optional[str]:
        env_value = os.environ.get(env_var or name)
        if env_value:
            return env_value

        vault_value = self._resolve_vault(name)
        if vault_value:
            return vault_value

        if tenant_env is None:
            return None

        if tenant_env.aws and tenant_env.aws.secrets_manager_arn:
            value = self._resolve_aws(tenant_env.aws.secrets_manager_arn, name)
            if value:
                return value

        if tenant_env.gcp and tenant_env.gcp.secret_manager_project:
            value = self._resolve_gcp(tenant_env.gcp.secret_manager_project, name)
            if value:
                return value

        if tenant_env.azure and tenant_env.azure.key_vault_uri:
            value = self._resolve_azure(tenant_env.azure.key_vault_uri, name)
            if value:
                return value

        return None

    # --- HashiCorp Vault (cloud-agnostic, no extra SDK) --------------------

    def _resolve_vault(self, name: str) -> Optional[str]:
        vault_addr = os.environ.get("VAULT_ADDR")
        vault_token = os.environ.get("VAULT_TOKEN")
        if not vault_addr or not vault_token:
            return None

        if self._vault_blob_cache is None:
            path = os.environ.get("AGENT_SECRETS_VAULT_PATH", "secret/data/agent-platform")
            url = f"{vault_addr.rstrip('/')}/v1/{path}"
            try:
                resp = requests.get(url, headers={"X-Vault-Token": vault_token}, timeout=10)
                resp.raise_for_status()
                # KV v2 nests the actual key/value map under data.data.
                self._vault_blob_cache = resp.json().get("data", {}).get("data", {}) or {}
            except Exception as exc:
                logger.warning("Vault secret lookup failed (%s): %s", url, exc)
                self._vault_blob_cache = {}

        return self._vault_blob_cache.get(name)

    # --- AWS Secrets Manager ------------------------------------------------

    def _resolve_aws(self, secret_arn: str, name: str) -> Optional[str]:
        if secret_arn not in self._aws_blob_cache:
            try:
                import boto3
            except ImportError:
                logger.warning("aws.secrets_manager_arn is set but boto3 isn't installed — run `uv sync --extra aws-secrets`.")
                self._aws_blob_cache[secret_arn] = {}
                return None
            try:
                client = boto3.client("secretsmanager")
                response = client.get_secret_value(SecretId=secret_arn)
                self._aws_blob_cache[secret_arn] = json.loads(response["SecretString"])
            except Exception as exc:
                logger.warning("AWS Secrets Manager lookup failed (%s): %s", secret_arn, exc)
                self._aws_blob_cache[secret_arn] = {}
        return self._aws_blob_cache[secret_arn].get(name)

    # --- GCP Secret Manager --------------------------------------------------

    def _resolve_gcp(self, project: str, name: str) -> Optional[str]:
        try:
            from google.cloud import secretmanager
        except ImportError:
            logger.warning("gcp.secret_manager_project is set but google-cloud-secret-manager isn't installed — run `uv sync --extra gcp-secrets`.")
            return None
        try:
            client = secretmanager.SecretManagerServiceClient()
            secret_path = f"projects/{project}/secrets/{name}/versions/latest"
            response = client.access_secret_version(request={"name": secret_path})
            return response.payload.data.decode("utf-8")
        except Exception as exc:
            logger.warning("GCP Secret Manager lookup failed (%s/%s): %s", project, name, exc)
            return None

    # --- Azure Key Vault -------------------------------------------------------

    def _resolve_azure(self, vault_uri: str, name: str) -> Optional[str]:
        try:
            from azure.identity import DefaultAzureCredential
            from azure.keyvault.secrets import SecretClient
        except ImportError:
            logger.warning("azure.key_vault_uri is set but azure-identity/azure-keyvault-secrets aren't installed — run `uv sync --extra azure-secrets`.")
            return None
        try:
            client = SecretClient(vault_url=vault_uri, credential=DefaultAzureCredential())
            return client.get_secret(name).value
        except Exception as exc:
            logger.warning("Azure Key Vault lookup failed (%s/%s): %s", vault_uri, name, exc)
            return None


@lru_cache(maxsize=1)
def default_resolver() -> SecretResolver:
    """Process-wide resolver instance so repeated resolve() calls for the same tenant
    reuse the cached secret blob rather than re-fetching per lookup."""
    return SecretResolver()
