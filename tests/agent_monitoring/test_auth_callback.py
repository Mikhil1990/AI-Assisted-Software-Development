"""The OIDC callback's org-founding behavior (ADR 0091, spec phase-b/36) and the
founder-link mint/consume pair (tasks/02).

`_personal_org` is gone: a fresh sign-in with no founder-link token creates a user
with zero org memberships, not a personal org (tasks/01). Org founding now happens
only by consuming a founder link the product owner mints (tasks/02). These mock only
the authlib client's network calls (`authorize_access_token` / `userinfo` /
`authorize_redirect`) — everything downstream, including the session cookie mint, the
transient OIDC-round-trip session cookie, and the DB writes, runs for real.
"""

from pathlib import Path
from unittest.mock import AsyncMock, patch

from authlib.integrations.starlette_client.apps import StarletteOAuth2App
from fastapi.testclient import TestClient
from starlette.responses import RedirectResponse

from agent_monitoring import api, auth, db
from agent_monitoring.auth import Identity


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _https_client(app) -> TestClient:
    """The OIDC-round-trip session cookie (and the session/CSRF cookies
    `_auth_callback_impl` sets) are all `secure=True`/`https_only=True` — real browser
    behavior, but httpx's cookie jar (which TestClient uses) will not resend a Secure
    cookie over a plain `http://` base URL. `base_url="https://testserver"` keeps the
    same in-process ASGI transport (no real network) while making cookie persistence
    across requests on the same client behave like it does for a real browser."""
    return TestClient(app, base_url="https://testserver")


def _mock_oidc(userinfo: dict):
    return patch.multiple(
        StarletteOAuth2App,
        authorize_access_token=AsyncMock(return_value={"userinfo": userinfo}),
        userinfo=AsyncMock(return_value=userinfo),
    )


def _mock_authorize_redirect():
    """`/auth/founder/{token}` and `/auth/login` both end in a real network call to
    Auth0 via `authorize_redirect` — mocked here so `/auth/founder/{token}` can be
    exercised without one. The route's own logic (stashing the token in
    `request.session`) runs before this mock is ever reached."""
    return patch.object(
        StarletteOAuth2App,
        "authorize_redirect",
        AsyncMock(return_value=RedirectResponse("https://issuer.example.test/authorize")),
    )


def _override_identity(app, email: str, user_id: str = "owner-1"):
    ident = lambda: Identity(org_id=None, user_id=user_id, email=email, auth_source="cookie", csrf="test-csrf")
    app.dependency_overrides[api.get_identity] = ident
    app.dependency_overrides[api.require_csrf_header] = ident


def test_fresh_sign_in_creates_a_user_with_zero_orgs(tmp_path):
    app, db_path = _app(tmp_path)
    client = _https_client(app)

    userinfo = {
        "sub": "auth0|brand-new-subject",
        "email": "new-signup@example.test",
        "email_verified": True,
        "name": "New Signup",
    }
    with _mock_oidc(userinfo):
        resp = client.get("/auth/callback", follow_redirects=False)

    assert resp.status_code in (302, 307)

    conn = db.get_connection(db_path)
    try:
        user = db.get_user_by_oidc_subject(conn, "auth0|brand-new-subject")
        assert user is not None
        orgs = db.list_orgs_for_user(conn, user["id"])
    finally:
        conn.close()

    assert orgs == []

    conn2 = db.get_connection(db_path)
    try:
        rows = conn2.execute("SELECT COUNT(*) AS c FROM users").fetchone()
        assert rows["c"] == 1
        org_member_rows = conn2.execute("SELECT COUNT(*) AS c FROM org_members").fetchone()
        assert org_member_rows["c"] == 0
    finally:
        conn2.close()


# --- Founder link mint (tasks/02, VD1) ---------------------------------------

def test_founder_invite_mint_requires_allowlist(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MONITORING_FOUNDER_EMAILS", "owner@example.test")
    auth.reset_auth_config_cache()
    app, _ = _app(tmp_path)
    _override_identity(app, email="not-the-owner@example.test")
    client = _https_client(app)

    resp = client.post("/api/founder-invites", json={"email": "customer@example.test"})

    assert resp.status_code == 403


def test_founder_invite_mint_succeeds_for_allowlisted_email(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MONITORING_FOUNDER_EMAILS", "Owner@Example.test")
    auth.reset_auth_config_cache()
    app, db_path = _app(tmp_path)
    _override_identity(app, email="owner@example.test")
    client = _https_client(app)

    resp = client.post("/api/founder-invites", json={"email": "Customer@Example.test"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == "customer@example.test"
    assert "/auth/founder/" in body["url"]
    assert body["expires_at"]

    token = body["url"].rsplit("/", 1)[-1]
    conn = db.get_connection(db_path)
    try:
        link = db.get_founder_link(conn, token)
    finally:
        conn.close()
    assert link is not None
    assert link["email"] == "customer@example.test"
    assert link["minted_by"] == "owner-1"
    assert link["consumed_at"] is None


# --- Founder link consume (tasks/02, VD2-VD5, VD14) --------------------------

def _mint_founder_link(db_path: Path, email: str, minted_by: str = "owner-1") -> str:
    from datetime import datetime, timedelta, timezone

    token = auth.new_founder_token()
    now = datetime.now(timezone.utc)
    conn = db.get_connection(db_path)
    try:
        db.create_founder_link(
            conn, token, email.lower(), minted_by, now.isoformat(), (now + timedelta(days=7)).isoformat()
        )
    finally:
        conn.close()
    return token


def test_founder_link_consume_creates_org_admin_and_marks_consumed(tmp_path):
    app, db_path = _app(tmp_path)
    client = _https_client(app)
    token = _mint_founder_link(db_path, "new-admin@example.test")

    with _mock_authorize_redirect():
        start_resp = client.get(f"/auth/founder/{token}", follow_redirects=False)
    assert start_resp.status_code in (302, 307)

    userinfo = {
        "sub": "auth0|new-admin-subject",
        "email": "new-admin@example.test",
        "email_verified": True,
        "name": "New Admin",
    }
    with _mock_oidc(userinfo):
        callback_resp = client.get("/auth/callback", follow_redirects=False)
    assert callback_resp.status_code in (302, 307)
    assert "founder_error" not in callback_resp.headers.get("location", "")

    conn = db.get_connection(db_path)
    try:
        user = db.get_user_by_oidc_subject(conn, "auth0|new-admin-subject")
        assert user is not None
        orgs = db.list_orgs_for_user(conn, user["id"])
        assert len(orgs) == 1
        members = db.list_org_members(conn, orgs[0]["id"])
        assert len(members) == 1
        assert members[0]["user_id"] == user["id"]
        assert members[0]["role"] == "admin"
        link = db.get_founder_link(conn, token)
        assert link["consumed_at"] is not None
        assert link["consumed_by_user_id"] == user["id"]
    finally:
        conn.close()


def test_founder_link_consume_is_idempotent_at_the_db_layer(tmp_path):
    """The DB-level guard VD3 actually relies on: `consume_founder_link`'s
    `WHERE consumed_at IS NULL` makes a second call on the same token a no-op rather
    than a race. This is the mechanism the HTTP-level test below exercises indirectly —
    tested directly here so the atomic guard itself has coverage independent of the
    callback's own email-adoption behavior (see that test's docstring)."""
    app, db_path = _app(tmp_path)
    token = _mint_founder_link(db_path, "new-admin@example.test")

    conn = db.get_connection(db_path)
    try:
        first = db.consume_founder_link(conn, token, "user-a", "2026-09-05T00:00:00+00:00")
        second = db.consume_founder_link(conn, token, "user-b", "2026-09-05T00:01:00+00:00")
        link = db.get_founder_link(conn, token)
    finally:
        conn.close()

    assert first is True
    assert second is False
    assert link["consumed_by_user_id"] == "user-a"


def test_founder_link_replay_by_a_bystander_creates_no_second_org(tmp_path):
    """Once a founder link is consumed, a *different, unrelated* sign-in that still
    carries the (now-consumed) token in its browser session — e.g. the link was
    forwarded, or a second tab reused it — must not found a second org.

    A replay attempt using the *same* target email instead would exercise a different
    code path first: `_resolve_user` adopts the existing account by email match before
    founder-link consumption is ever considered (existing, unrelated behavior — the
    account's `oidc_subject` gets rebound, same as any other re-sign-in from a new
    device), so it always ends up with the org from the first consume and never reaches
    the token's own `consumed_at` guard. Using an unrelated bystander email exercises
    that guard directly: `org_id` is `None` for a brand-new bystander account, so
    founder-link consumption is attempted, and only there does `consumed_at` reject it.
    """
    app, db_path = _app(tmp_path)
    client = _https_client(app)

    conn = db.get_connection(db_path)
    try:
        org_count_before = conn.execute("SELECT COUNT(*) AS c FROM orgs").fetchone()["c"]
    finally:
        conn.close()

    token = _mint_founder_link(db_path, "new-admin@example.test")

    first_userinfo = {
        "sub": "auth0|first-subject",
        "email": "new-admin@example.test",
        "email_verified": True,
        "name": "First Signer",
    }
    with _mock_authorize_redirect():
        client.get(f"/auth/founder/{token}", follow_redirects=False)
    with _mock_oidc(first_userinfo):
        client.get("/auth/callback", follow_redirects=False)

    conn = db.get_connection(db_path)
    try:
        org_count_after_first = conn.execute("SELECT COUNT(*) AS c FROM orgs").fetchone()["c"]
    finally:
        conn.close()
    # Migration 0003 seeds one org ("local") unconditionally, so the count starts at 1,
    # not 0 — the assertion that matters is "exactly one new org" (+1), not an absolute.
    assert org_count_after_first == org_count_before + 1

    bystander_userinfo = {
        "sub": "auth0|bystander-subject",
        "email": "bystander@example.test",
        "email_verified": True,
        "name": "Bystander",
    }
    with _mock_authorize_redirect():
        client.get(f"/auth/founder/{token}", follow_redirects=False)
    with _mock_oidc(bystander_userinfo):
        client.get("/auth/callback", follow_redirects=False)

    conn = db.get_connection(db_path)
    try:
        org_count_after_replay = conn.execute("SELECT COUNT(*) AS c FROM orgs").fetchone()["c"]
        bystander = db.get_user_by_oidc_subject(conn, "auth0|bystander-subject")
        assert bystander is not None
        assert db.list_orgs_for_user(conn, bystander["id"]) == []
    finally:
        conn.close()

    assert org_count_after_replay == org_count_after_first


def test_founder_link_mismatched_email_does_not_consume_and_falls_through(tmp_path):
    app, db_path = _app(tmp_path)
    client = _https_client(app)
    token = _mint_founder_link(db_path, "intended@example.test")

    with _mock_authorize_redirect():
        client.get(f"/auth/founder/{token}", follow_redirects=False)

    wrong_userinfo = {
        "sub": "auth0|wrong-subject",
        "email": "someone-else@example.test",
        "email_verified": True,
        "name": "Someone Else",
    }
    with _mock_oidc(wrong_userinfo):
        resp = client.get("/auth/callback", follow_redirects=False)

    assert resp.status_code in (302, 307)
    assert "founder_error=email_mismatch" in resp.headers["location"]

    conn = db.get_connection(db_path)
    try:
        user = db.get_user_by_oidc_subject(conn, "auth0|wrong-subject")
        assert user is not None
        assert db.list_orgs_for_user(conn, user["id"]) == []
        link = db.get_founder_link(conn, token)
        assert link["consumed_at"] is None
    finally:
        conn.close()


def test_founder_link_vd14_minters_own_org_untouched_by_invitee_consume(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MONITORING_FOUNDER_EMAILS", "owner@example.test")
    auth.reset_auth_config_cache()
    app, db_path = _app(tmp_path)

    # The minter already has an org of their own before minting anything (VD14).
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "owner-org", "Owner's Existing Org")
        db.create_user(conn, "owner-1", email="owner@example.test", oidc_subject="auth0|owner-subject")
        db.add_org_member(conn, "owner-org", "owner-1", role="admin")
        owner_orgs_before = db.list_orgs_for_user(conn, "owner-1")
        owner_members_before = db.list_org_members(conn, "owner-org")
    finally:
        conn.close()

    _override_identity(app, email="owner@example.test", user_id="owner-1")
    client = _https_client(app)
    mint_resp = client.post("/api/founder-invites", json={"email": "brand-new-customer@example.test"})
    assert mint_resp.status_code == 200
    token = mint_resp.json()["url"].rsplit("/", 1)[-1]

    # Consuming the link is a completely separate signer/session — the mint identity
    # override above has nothing to do with the consuming client below.
    consume_client = _https_client(api.create_app(db_path=db_path))
    with _mock_authorize_redirect():
        consume_client.get(f"/auth/founder/{token}", follow_redirects=False)
    invitee_userinfo = {
        "sub": "auth0|brand-new-customer-subject",
        "email": "brand-new-customer@example.test",
        "email_verified": True,
        "name": "Brand New Customer",
    }
    with _mock_oidc(invitee_userinfo):
        consume_resp = consume_client.get("/auth/callback", follow_redirects=False)
    assert consume_resp.status_code in (302, 307)

    conn = db.get_connection(db_path)
    try:
        invitee = db.get_user_by_oidc_subject(conn, "auth0|brand-new-customer-subject")
        assert invitee is not None
        invitee_orgs = db.list_orgs_for_user(conn, invitee["id"])
        assert len(invitee_orgs) == 1
        assert invitee_orgs[0]["id"] != "owner-org"

        owner_orgs_after = db.list_orgs_for_user(conn, "owner-1")
        owner_members_after = db.list_org_members(conn, "owner-org")
    finally:
        conn.close()

    assert owner_orgs_after == owner_orgs_before
    assert owner_members_after == owner_members_before
