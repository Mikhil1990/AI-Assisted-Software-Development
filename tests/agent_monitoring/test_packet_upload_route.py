"""unit D10 (ADR 0099 §5, spec phase-d/19 `tasks/07`) — `POST /api/packets/upload` and
the bounded shape-review pass.

Review Note 10: **the review must not sign.** A `usable` verdict leaves the packet
`draft`; only the human `POST /api/packets/{id}/sign` route moves it to `signed`.
"""
import subprocess
from pathlib import Path

import pytest

from agent_core import packet_shape_review as sr
from agent_monitoring import db, yellow

REPO = Path(__file__).resolve().parents[2]


class _FakeClient:
    def __init__(self, reply=None, raises=None):
        self._reply, self._raises = reply, raises
        self.last_usage = None

    def call(self, system, user):
        if self._raises:
            raise self._raises
        return self._reply


@pytest.fixture
def dossier(client):
    _, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.get_or_create_org_product_profile(conn, "local", name="P", ontology_version=1)
        db.create_dossier(conn, "dos-1", "local", profile["id"], None)
    finally:
        conn.close()
    return "dos-1"


def _claim(db_path, dossier_id, persona):
    """ADR 0151 §1: signing a packet is its producer persona's step — the dossier's own
    assignment decides who that is (§2)."""
    conn = db.get_connection(db_path)
    try:
        db.update_dossier_claims(conn, "local", dossier_id, {persona: "test-user"})
    finally:
        conn.close()


def _use_client(monkeypatch, **kw):
    monkeypatch.setattr(sr, "_resolve_client", lambda: _FakeClient(**kw))


# --- Criterion 1 + Review Note 10: usable upload -> customer_upload, verdict, DRAFT -----


def test_usable_upload_is_customer_upload_and_draft_not_signed(client, dossier, monkeypatch):
    api_client, _ = client
    _use_client(monkeypatch, reply='{"verdict": "usable", "thin_fields": []}')
    resp = api_client.post(
        "/api/packets/upload",
        json={
            "type": "feature_spec", "subject_id": dossier,
            "document": {"summary": "a real summary here", "acceptance_criteria": "AC1; AC2"},
        },
    )
    assert resp.status_code == 201, resp.text
    packet = resp.json()
    assert packet["producer"] == "customer_upload"
    assert packet["produced_by"] == "test-user"
    assert packet["payload_json"]["shape_review"] == {"verdict": "usable", "fields": []}
    # Review Note 10 — assert the status explicitly.
    assert packet["status"] == "draft"
    assert packet["signed_by"] is None


def test_a_usable_upload_never_reaches_signed_without_a_sign_call(client, dossier, monkeypatch):
    api_client, db_path = client
    _use_client(monkeypatch, reply='{"verdict": "usable"}')
    packet = api_client.post(
        "/api/packets/upload",
        json={"type": "feature_intent", "subject_id": dossier, "document": {"summary": "the feature"}},
    ).json()

    conn = db.get_connection(db_path)
    try:
        assert db.get_packet(conn, "local", packet["id"])["status"] == "draft"
    finally:
        conn.close()

    # Only the human route signs it.
    _claim(db_path, dossier, "business_stakeholder")
    signed = api_client.post(f"/api/packets/{packet['id']}/sign", json={})
    assert signed.status_code == 200
    assert signed.json()["status"] == "signed"
    assert signed.json()["signed_by"] == "test-user@example.test"


def test_no_code_path_signs_a_packet_from_the_review():
    """grep every caller of `sign_packet`: the only one is the human sign route."""
    out = subprocess.run(
        ["grep", "-rn", "sign_packet", "agent_monitoring/", "agent_core/", "--include=*.py"],
        cwd=REPO, capture_output=True, text=True,
    ).stdout
    call_lines = [
        ln for ln in out.splitlines()
        if "def " not in ln  # both backend definitions + the route handler def
        and "db.py:" not in ln  # the re-export list
        and "test" not in ln.split(":", 1)[0]
        and ("sign_packet(" in ln.split(":", 2)[-1])
    ]
    # The call sites are human-ratification paths only: `api_sign_packet` (the sign
    # route, `_app.py`) and — unit D11 / ADR 0101 — `_approve_feature_spec_build_approval`
    # (`_helpers.py`), where a PM approving the `feature_spec_build` gate signs the
    # `feature_spec` packet. No agent/service/review path signs.
    assert call_lines, out
    for ln in call_lines:
        assert "api/_app.py" in ln or "api/_helpers.py" in ln, ln
    # And the upload route / the shape-review pass never mention it.
    assert "sign_packet" not in (REPO / "agent_core" / "packet_shape_review.py").read_text()


# --- Criterion 3: missing two required fields -> missing_fields naming exactly those two ---


def test_missing_two_required_fields_returns_missing_fields_verdict(client, dossier):
    api_client, _ = client
    # No monkeypatch: the deterministic path needs no model.
    resp = api_client.post(
        "/api/packets/upload",
        json={"type": "feature_spec", "subject_id": dossier, "document": {"out_of_scope": "x"}},
    )
    assert resp.status_code == 201, resp.text
    review = resp.json()["payload_json"]["shape_review"]
    assert review["verdict"] == "missing_fields"
    assert set(review["fields"]) == {"summary", "acceptance_criteria"}


# --- Criterion 4: thin/missing -> yellow; usable re-upload + signature -> not-yellow ----


def test_thin_verdict_is_yellow_then_usable_reupload_and_signature_clears_it(client, dossier, monkeypatch):
    api_client, db_path = client
    _use_client(monkeypatch, reply='{"verdict": "thin", "thin_fields": ["acceptance_criteria"]}')
    api_client.post(
        "/api/packets/upload",
        json={
            "type": "feature_spec", "subject_id": dossier,
            "document": {"summary": "ok", "acceptance_criteria": "TODO"},
        },
    )
    conn = db.get_connection(db_path)
    try:
        y = yellow.compute_yellow(conn, "local", ("dossier", dossier))
        assert y.yellow is True
        assert any(r.packet_type == "feature_spec" for r in y.reasons)
        assert y.reasons[0].condition == "shape_review_thin_or_missing"
    finally:
        conn.close()

    _use_client(monkeypatch, reply='{"verdict": "usable"}')
    good = api_client.post(
        "/api/packets/upload",
        json={
            "type": "feature_spec", "subject_id": dossier,
            "document": {"summary": "a proper summary", "acceptance_criteria": "AC1; AC2; AC3"},
        },
    ).json()
    _claim(db_path, dossier, "tech_lead")
    api_client.post(f"/api/packets/{good['id']}/sign", json={})

    conn = db.get_connection(db_path)
    try:
        assert yellow.compute_yellow(conn, "local", ("dossier", dossier)).yellow is False
    finally:
        conn.close()


# --- Criterion 5 / Step 6: model raises -> document stored, no verdict, yellow ----------


def test_review_failure_still_stores_the_document_with_no_verdict_and_reads_yellow(client, dossier, monkeypatch):
    api_client, db_path = client
    _use_client(monkeypatch, raises=RuntimeError("model down"))
    resp = api_client.post(
        "/api/packets/upload",
        json={
            "type": "feature_intent", "subject_id": dossier,
            "document": {"summary": "the customer's own intent doc"},
        },
    )
    assert resp.status_code == 201, resp.text
    packet = resp.json()
    # 1. the document is stored
    assert packet["payload_json"]["summary"] == "the customer's own intent doc"
    # 2. there is no verdict
    assert "shape_review" not in packet["payload_json"]
    # 3. the feature reads yellow for an unreviewed upload
    conn = db.get_connection(db_path)
    try:
        y = yellow.compute_yellow(conn, "local", ("dossier", dossier))
        assert y.yellow is True
        assert [r.condition for r in y.reasons] == ["unreviewed_upload"]
    finally:
        conn.close()


# --- Criterion 7: an upload above the size bound is 413 and stores nothing -------------


def test_oversized_upload_is_413_and_stores_nothing(client, dossier, monkeypatch):
    api_client, db_path = client
    _use_client(monkeypatch, reply='{"verdict": "usable"}')
    huge = {"summary": "x" * (300 * 1024)}
    resp = api_client.post(
        "/api/packets/upload",
        json={"type": "feature_intent", "subject_id": dossier, "document": huge},
    )
    assert resp.status_code == 413
    conn = db.get_connection(db_path)
    try:
        assert db.list_packets(conn, "local", subject_type="dossier", subject_id=dossier) == []
    finally:
        conn.close()


def test_unregistered_type_is_400(client, dossier):
    api_client, _ = client
    resp = api_client.post(
        "/api/packets/upload",
        json={"type": "security", "subject_id": dossier, "document": {}},
    )
    assert resp.status_code == 400
