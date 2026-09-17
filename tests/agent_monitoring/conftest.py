"""Shared fixtures for the monitoring API tests.

phase-b/12 retired the `local` auth mode: there is no longer an unauthenticated
path through `/api/*`. Tests that exercise the app inject a synthetic `Identity`
through `app.dependency_overrides` (VD2) — this is test scaffolding, not a runtime
mode. The auth boundary itself is covered without the override in
`test_auth_boundary.py`, which mints a real credential.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db
from agent_monitoring.auth import Identity

# Migration 0003 creates the org with id "local" unconditionally and never drops it.
SEED_ORG_ID = "local"
SEED_USER_ID = "test-user"
SEED_EMAIL = "test-user@example.test"
# A few routes (e.g. POST /api/approvals/{id}/reject) take the CSRF token as a form
# field and call `_check_csrf` directly, so the overridden identity carries one.
SEED_CSRF = "test-csrf-token"


@pytest.fixture(autouse=True)
def _oidc_env(monkeypatch):
    """`load_auth_config()` now requires OIDC issuer/client id/secret and a
    >=32-byte session secret unconditionally (VD1). Overridden tests never make an
    OIDC round trip, so dummy values are enough to get the app to boot."""
    monkeypatch.setenv("AGENT_MONITORING_OIDC_ISSUER", "https://issuer.example.test")
    monkeypatch.setenv("AGENT_MONITORING_OIDC_CLIENT_ID", "test-client")
    monkeypatch.setenv("AGENT_MONITORING_OIDC_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("AGENT_MONITORING_SESSION_SECRET", "x" * 40)
    auth.reset_auth_config_cache()
    yield
    auth.reset_auth_config_cache()


def seed_identity_member(db_path: Path, org_id: str = SEED_ORG_ID, user_id: str = SEED_USER_ID) -> None:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(conn, user_id, email=SEED_EMAIL, oidc_subject=None, display_name="Test User")
        db.add_org_member(conn, org_id, user_id)
    finally:
        conn.close()


def override_identity(app, org_id: str = SEED_ORG_ID, user_id: str = SEED_USER_ID) -> None:
    """Point both auth dependencies at a fixed cookie identity. `require_csrf_header`
    is overridden too so the existing POST tests don't need to carry a CSRF header —
    the CSRF path has its own coverage in the phase-d/01 suite."""
    ident = lambda: Identity(
        org_id=org_id, user_id=user_id, email=SEED_EMAIL, auth_source="cookie", csrf=SEED_CSRF
    )
    app.dependency_overrides[api.get_identity] = ident
    app.dependency_overrides[api.require_csrf_header] = ident


def override_identity_bearer(app, org_id: str = SEED_ORG_ID, user_id: str = SEED_USER_ID) -> None:
    """Bearer/PAT identity — the runtime (`agent-cli report-baseline` and friends)
    reporting a real derivation, not a human authoring text through the web app (unit
    D5, ADR 0076 §1 changed cookie-authenticated `/api/baseline/sections` semantics: it
    now ignores client-supplied `produced_by`/`input_digest`). Tests
    that rely on those fields being honored must run as this identity, not the default
    cookie one — `_check_csrf` is a no-op for a non-cookie `auth_source` so no CSRF
    header is needed either."""
    ident = lambda: Identity(org_id=org_id, user_id=user_id, email=SEED_EMAIL, auth_source="bearer")
    app.dependency_overrides[api.get_identity] = ident
    app.dependency_overrides[api.require_csrf_header] = ident


def session_headers(org_id: str, user_id: str, csrf: str = SEED_CSRF) -> dict:
    """A real signed-in browser session for `user_id` in `org_id`, for suites that mint
    PATs: a decision route refuses a PAT (ADR 0151 §4), so approving goes through this."""
    token = auth.create_session_token(auth.load_auth_config(), user_id, org_id, csrf)
    return {"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}", "x-csrf-token": csrf}


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "monitoring.db"
    # GitHub PR writes must never hit the network in tests.
    monkeypatch.setattr(api._helpers, "_github_pr_write", lambda *a, **k: (0, "", ""))
    app = api.create_app(db_path=db_path)
    seed_identity_member(db_path)
    override_identity(app)
    return TestClient(app), db_path
