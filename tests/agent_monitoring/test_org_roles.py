"""phase-b/10 unit S1, task 01 — the `role` column and the two auth helpers.

Scope is task 01 only: `db.get_org_role`, `db.add_org_member(role=...)`, and
`api._require_org_admin`'s 404-vs-403 split. Route enforcement is task 02.
"""

import pytest
from fastapi import HTTPException

from agent_monitoring import api, db
from agent_monitoring.auth import Identity

from .conftest import SEED_CSRF


def _conn(tmp_path):
    db_path = tmp_path / "monitoring.db"
    conn = db.get_connection(db_path)
    db.create_org(conn, "org-1", name="Org One")
    db.create_user(conn, "u-admin", email="a@example.test", oidc_subject=None, display_name="A")
    db.create_user(conn, "u-member", email="m@example.test", oidc_subject=None, display_name="M")
    db.create_user(conn, "u-outsider", email="o@example.test", oidc_subject=None, display_name="O")
    db.add_org_member(conn, "org-1", "u-admin", role="admin")
    db.add_org_member(conn, "org-1", "u-member")
    return conn


def test_get_org_role_cases(tmp_path):
    conn = _conn(tmp_path)
    assert db.get_org_role(conn, "org-1", "u-admin") == "admin"
    assert db.get_org_role(conn, "org-1", "u-member") == "member"
    assert db.get_org_role(conn, "org-1", "u-outsider") is None  # not a member
    assert db.get_org_role(conn, "org-absent", "u-admin") is None  # absent org


def test_add_org_member_role_roundtrips(tmp_path):
    conn = _conn(tmp_path)
    db.create_org(conn, "org-2", name="Org Two")
    db.create_user(conn, "u2", email="u2@example.test", oidc_subject=None, display_name="U2")
    db.add_org_member(conn, "org-2", "u2", role="admin")
    assert db.get_org_role(conn, "org-2", "u2") == "admin"


def _identity(user_id):
    return Identity(
        org_id="org-1", user_id=user_id, email="x@example.test", auth_source="cookie", csrf=SEED_CSRF
    )


def test_require_org_admin_allows_admin(tmp_path):
    conn = _conn(tmp_path)
    org = api._require_org_admin(conn, _identity("u-admin"), "org-1")
    assert org["id"] == "org-1"


def test_require_org_admin_403_for_member(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(HTTPException) as exc:
        api._require_org_admin(conn, _identity("u-member"), "org-1")
    assert exc.value.status_code == 403


def test_require_org_admin_403_for_non_member(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(HTTPException) as exc:
        api._require_org_admin(conn, _identity("u-outsider"), "org-1")
    assert exc.value.status_code == 403


def test_require_org_admin_404_for_absent_org(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(HTTPException) as exc:
        api._require_org_admin(conn, _identity("u-admin"), "org-absent")
    assert exc.value.status_code == 404
