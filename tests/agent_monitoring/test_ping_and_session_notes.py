"""POST /api/ping and request-scoped session notes (ADR 0227). Real `get_identity` end to end
(no dependency override) — the boundary is exactly what is under test."""

import os

import pytest
from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db

from .conftest import SEED_CSRF, SEED_ORG_ID, session_headers
from .test_auth_boundary import _mint_pat


@pytest.fixture
def env(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    monkeypatch.setenv("INTERNAL_CREDENTIAL_ENCRYPTION_KEY", Fernet.generate_key().decode())
    db_path = tmp_path / "monitoring.db"
    app = api.create_app(db_path=db_path)
    return TestClient(app, raise_server_exceptions=False), db_path


def _bearer(pat):
    return {"Authorization": f"Bearer {pat}"}


def _dossier(db_path, org_id, dossier_id="dos-1"):
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        profile = db.get_or_create_org_product_profile(conn, org_id, name="P", ontology_version=1)
        db.create_dossier(conn, dossier_id, org_id, profile["id"], None)
    finally:
        conn.close()
    return dossier_id


def test_ping_echoes_identity(env):
    client, db_path = env
    pat = _mint_pat(db_path, SEED_ORG_ID, "u1")
    resp = client.post("/api/ping", headers=_bearer(pat))
    assert resp.status_code == 200
    assert resp.json() == {
        "org_id": SEED_ORG_ID, "org_name": "Local",
        "user_email": "u1@example.test", "auth_source": "bearer",
    }


def test_ping_unauthenticated_is_401(env):
    client, _ = env
    assert client.post("/api/ping").status_code == 401


def test_ping_refuses_internal_credential(env):
    client, db_path = env
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "org-i", name="Org I")
        plaintext = auth.resolve_internal_credential(conn, "org-i")
    finally:
        conn.close()
    assert client.post("/api/ping", headers=_bearer(plaintext)).status_code == 403


def test_ping_cookie_requires_csrf(env):
    client, db_path = env
    _mint_pat(db_path, SEED_ORG_ID, "u1")
    headers = session_headers(SEED_ORG_ID, "u1")
    assert client.post("/api/ping", headers={"Cookie": headers["Cookie"]}).status_code == 403
    assert client.post("/api/ping", headers=headers).json()["auth_source"] == "cookie"


def test_notes_append_and_list_oldest_first(env):
    client, db_path = env
    pat = _mint_pat(db_path, SEED_ORG_ID, "u1")
    did = _dossier(db_path, SEED_ORG_ID)
    url = f"/api/dossiers/{did}/notes"
    assert client.post(url, headers=_bearer(pat), json={"text": "one", "kind": "progress"}).status_code == 201
    assert client.post(url, headers=_bearer(pat), json={"text": "two", "kind": "blocker"}).status_code == 201
    assert client.post(url, headers=_bearer(pat), json={"text": "three"}).json()["kind"] == "note"
    notes = client.get(url, headers=_bearer(pat)).json()
    assert [n["text"] for n in notes] == ["one", "two", "three"]
    assert notes[0]["author_email"] == "u1@example.test" and notes[0]["auth_source"] == "bearer"
    assert notes[0]["tenant_id"] == SEED_ORG_ID
    # also rides the dossier read the page already polls
    assert len(client.get(f"/api/dossiers/{did}", headers=_bearer(pat)).json()["session_notes"]) == 3


def test_notes_reject_bad_kind_and_empty_text(env):
    client, db_path = env
    pat = _mint_pat(db_path, SEED_ORG_ID, "u1")
    did = _dossier(db_path, SEED_ORG_ID)
    url = f"/api/dossiers/{did}/notes"
    assert client.post(url, headers=_bearer(pat), json={"text": "x", "kind": "approve"}).status_code == 422
    assert client.post(url, headers=_bearer(pat), json={"text": ""}).status_code == 422


def test_notes_cookie_write_enforces_csrf(env):
    client, db_path = env
    _mint_pat(db_path, SEED_ORG_ID, "u1")
    did = _dossier(db_path, SEED_ORG_ID)
    headers = session_headers(SEED_ORG_ID, "u1")
    url = f"/api/dossiers/{did}/notes"
    assert client.post(url, headers={"Cookie": headers["Cookie"]}, json={"text": "x"}).status_code == 403
    assert client.post(url, headers=headers, json={"text": "x"}).status_code == 201


def test_notes_are_org_scoped(env):
    client, db_path = env
    pat_a = _mint_pat(db_path, "org-a", "ua")
    pat_b = _mint_pat(db_path, "org-b", "ub")
    did = _dossier(db_path, "org-a")
    url = f"/api/dossiers/{did}/notes"
    assert client.post(url, headers=_bearer(pat_a), json={"text": "secret"}).status_code == 201
    assert client.get(url, headers=_bearer(pat_b)).status_code == 404
    assert client.post(url, headers=_bearer(pat_b), json={"text": "x"}).status_code == 404
    assert len(client.get(url, headers=_bearer(pat_a)).json()) == 1


def test_internal_credential_cannot_touch_notes(env):
    client, db_path = env
    did = _dossier(db_path, "org-i")
    conn = db.get_connection(db_path)
    try:
        plaintext = auth.resolve_internal_credential(conn, "org-i")
    finally:
        conn.close()
    url = f"/api/dossiers/{did}/notes"
    assert client.get(url, headers=_bearer(plaintext)).status_code == 403
    assert client.post(url, headers=_bearer(plaintext), json={"text": "x"}).status_code == 403


def test_notes_never_touch_gates(env):
    client, db_path = env
    pat = _mint_pat(db_path, SEED_ORG_ID, "u1")
    did = _dossier(db_path, SEED_ORG_ID)
    conn = db.get_connection(db_path)
    try:
        before = (db.list_approvals(conn, SEED_ORG_ID), db.get_dossier(conn, SEED_ORG_ID, did)["sections_json"])
    finally:
        conn.close()
    client.post(f"/api/dossiers/{did}/notes", headers=_bearer(pat),
                json={"text": "approved, signed, ratified", "kind": "note"})
    conn = db.get_connection(db_path)
    try:
        after = (db.list_approvals(conn, SEED_ORG_ID), db.get_dossier(conn, SEED_ORG_ID, did)["sections_json"])
    finally:
        conn.close()
    assert before == after


def test_notes_postgres_round_trip():
    if not (os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL")):
        pytest.skip("no live Postgres configured (DATABASE_URL/SUPABASE_DB_URL unset)")
    from agent_monitoring import db_postgres

    conn = db_postgres.get_connection()
    try:
        db_postgres.create_dossier_note(
            conn, "local", "dos-pg", author_user_id=None, author_email=None,
            auth_source="bearer", kind="progress", text="x",
        )
        assert db_postgres.list_dossier_notes(conn, "local", "dos-pg")[-1]["text"] == "x"
    finally:
        conn.close()
