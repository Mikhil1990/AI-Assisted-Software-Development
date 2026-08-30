"""unit P7 / spec phase-1/08 task 02 (ADR 0065) — `TenantRegistry`'s hosted source
behind its **unchanged** method signatures.

- env unset  ⇒ the JSON file is the source, exactly as before;
- env set    ⇒ every `lookup_*` resolves through `GET /api/runtime/tenant-config`,
               cached for the life of the process (no second HTTP call for a repeat).
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_core import hosted_client
from agent_core.models.tenant import TenantConfig
from agent_core.tenant_registry import TenantRegistry
from agent_monitoring import api, auth, db


def _write_registry(tmp_path: Path) -> Path:
    p = tmp_path / "tenants.json"
    p.write_text(json.dumps([
        {"tenant_id": "file-org", "deployment_model": "B", "github_installation_id": 11,
         "repos": ["acme/from-file"], "ado_project": "FileProj"}
    ]))
    return p


def test_file_path_unchanged_when_env_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)
    reg = TenantRegistry(registry_path=_write_registry(tmp_path))
    assert reg.lookup_by_tenant_id("file-org").github_installation_id == 11
    assert reg.lookup_by_repo("acme/from-file").tenant_id == "file-org"
    assert reg.lookup_by_installation(11).tenant_id == "file-org"
    assert reg.lookup_by_ado_project("FileProj").tenant_id == "file-org"
    assert reg.lookup_by_tenant_id("nope") is None


def _mint_pat(db_path: Path, org_id: str, user_id: str) -> str:
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, org_id, name=org_id)
        db.create_user(conn, user_id, email=f"{user_id}@e.test", oidc_subject=None, display_name=user_id)
        db.add_org_member(conn, org_id, user_id, role="member")
        db.upsert_org_runtime_config(
            conn, org_id, deployment_model="B", cloud_provider="gcp",
            secret_manager_project="acme-prod-01", github_installation_id=77,
        )
        db.create_repo_connection(
            conn, "rc", org_id, "github", "https://github.com/acme/hosted.git", "main", "hosted", None
        )
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(conn, "t", user_id, org_id, "test", token_hash, prefix, None)
    finally:
        conn.close()
    return plaintext


@pytest.fixture
def hosted_env(tmp_path, monkeypatch):
    for k, v in {
        "AGENT_MONITORING_OIDC_ISSUER": "https://issuer.example.test",
        "AGENT_MONITORING_OIDC_CLIENT_ID": "test-client",
        "AGENT_MONITORING_OIDC_CLIENT_SECRET": "test-client-secret",
        "AGENT_MONITORING_SESSION_SECRET": "x" * 40,
    }.items():
        monkeypatch.setenv(k, v)
    auth.reset_auth_config_cache()
    db_path = tmp_path / "m.db"
    app = api.create_app(db_path=db_path)
    client = TestClient(app)
    pat = _mint_pat(db_path, "hosted-org", "u")

    calls = {"n": 0}
    real = hosted_client.get_runtime_tenant_config

    def routed(*, api_url, pat, timeout=10.0, **selectors):  # noqa: ARG001
        calls["n"] += 1
        params = {k: v for k, v in selectors.items() if v is not None}
        resp = client.get("/api/runtime/tenant-config", params=params,
                          headers={"Authorization": f"Bearer {pat}"})
        if resp.status_code != 200:
            raise hosted_client.HostedClientError(f"{resp.status_code}: {resp.text}")
        return resp.json()

    monkeypatch.setattr(hosted_client, "get_runtime_tenant_config", routed)
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", pat)
    yield calls
    hosted_client.get_runtime_tenant_config = real


def test_hosted_path_resolves_from_the_store(hosted_env):
    reg = TenantRegistry()
    by_id = reg.lookup_by_tenant_id("hosted-org")
    assert isinstance(by_id, TenantConfig)
    assert by_id.tenant_id == "hosted-org"
    assert by_id.environment.gcp.secret_manager_project == "acme-prod-01"

    assert reg.lookup_by_repo("acme/hosted").tenant_id == "hosted-org"
    assert reg.lookup_by_installation(77).tenant_id == "hosted-org"


def test_hosted_path_caches_per_process(hosted_env):
    reg = TenantRegistry()
    reg.lookup_by_tenant_id("hosted-org")
    n_after_first = hosted_env["n"]
    reg.lookup_by_tenant_id("hosted-org")
    reg.lookup_by_tenant_id("hosted-org")
    assert hosted_env["n"] == n_after_first  # no second HTTP request


def test_hosted_path_unknown_tenant_is_a_miss_not_a_raise(hosted_env):
    reg = TenantRegistry()
    assert reg.lookup_by_repo("nobody/nothing") is None
