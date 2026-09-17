"""Unit D6 (ADR 0071 §4/§5) — `product_profile_answers` versioning and the
`status='ratified'` write-guard, plus two tasks/02 behaviors: a detected-but-unconfirmed
value must not move completeness, and "I don't know" leaves a field missing. Only the
tests each task's Evaluation Criteria name ship here (K7); the rest is verified manually.
"""

import pytest

from agent_core.ontology import UNKNOWN_ANSWER, compute_completeness, load_ontology
from agent_monitoring import db


def test_upsert_profile_answer_versions_on_change(client):
    _tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.create_product_profile(
            conn, "local", id="pp-1", name="Test Product", ontology_version=1
        )

        row = db.upsert_profile_answer(
            conn, "local", id="pa-1", product_profile_id=profile["id"],
            field_key="product_name", value="Acme Widgets", produced_by="interview",
        )
        assert row["version"] == 1
        assert row["status"] == "observed"

        # Same value again → no version bump.
        row2 = db.upsert_profile_answer(
            conn, "local", id="pa-1b", product_profile_id=profile["id"],
            field_key="product_name", value="Acme Widgets", produced_by="interview",
        )
        assert row2["version"] == 1

        # Changed value → version bumps, status stays observed.
        row3 = db.upsert_profile_answer(
            conn, "local", id="pa-1c", product_profile_id=profile["id"],
            field_key="product_name", value="Acme Widgets Pro", produced_by="interview",
        )
        assert row3["version"] == 2
        assert row3["status"] == "observed"
    finally:
        conn.close()


def test_upsert_profile_answer_refuses_to_write_ratified_status(client):
    """The unit D6 invariant (ADR 0071 §5, mirrors ADR 0047 §5): `status='ratified'` is
    written only by `ratify_profile_answers`, called from the approvals-resolve path."""
    _tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.create_product_profile(
            conn, "local", id="pp-2", name="Test Product 2", ontology_version=1
        )
        row = db.upsert_profile_answer(
            conn, "local", id="pa-2", product_profile_id=profile["id"],
            field_key="product_name", value="Acme",
        )
        assert row["status"] == "observed"

        with pytest.raises(ValueError):
            db.upsert_profile_answer(
                conn, "local", id="pa-2b", product_profile_id=profile["id"],
                field_key="product_name", value="Acme Changed", status="ratified",
            )
    finally:
        conn.close()


def test_auto_detected_answer_does_not_count_toward_completeness_until_confirmed(client):
    """Unit D6 tasks/02 Evaluation Criteria — a `produced_by='auto'` proposal is stored
    (`status='observed'`) but must not move `completeness.overall` until an admin
    confirms it by re-submitting under a different `produced_by` (Review Note 4)."""
    _tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.create_product_profile(
            conn, "local", id="pp-3", name="Test Product 3", ontology_version=1
        )
        db.upsert_profile_answer(
            conn, "local", id="pa-3", product_profile_id=profile["id"],
            field_key="product_name", value="Acme", produced_by="auto",
        )
        ontology = load_ontology()
        answers = db.get_profile_answers(conn, "local", profile["id"])
        before = compute_completeness(ontology, answers)
        assert "product_name" in before["missing_required"]

        # Admin confirms the unchanged proposed value.
        db.upsert_profile_answer(
            conn, "local", id="pa-3b", product_profile_id=profile["id"],
            field_key="product_name", value="Acme", produced_by="interview",
        )
        answers = db.get_profile_answers(conn, "local", profile["id"])
        after = compute_completeness(ontology, answers)
        assert "product_name" not in after["missing_required"]
    finally:
        conn.close()


def test_unknown_answer_state_counts_as_answered_but_warns_when_critical(client):
    """ADR 0155 — an "I don't know" answer now always counts as answered (never blocks
    `missing_required`), for every field. A non-critical field (`product_name`)
    resolved this way produces no warning at all; a critical field
    (`cloud_provider`, v3) is instead reported in `unresolved_critical`."""
    _tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.create_product_profile(
            conn, "local", id="pp-4", name="Test Product 4", ontology_version=1
        )
        db.upsert_profile_answer(
            conn, "local", id="pa-4", product_profile_id=profile["id"],
            field_key="product_name", value=UNKNOWN_ANSWER, produced_by="interview",
        )
        ontology = load_ontology()
        answers = db.get_profile_answers(conn, "local", profile["id"])
        completeness = compute_completeness(ontology, answers)
        assert "product_name" not in completeness["missing_required"]
        assert "product_name" not in completeness["unresolved_critical"]

        profile_v3 = db.create_product_profile(
            conn, "local", id="pp-5", name="Test Product 5", ontology_version=3
        )
        db.upsert_profile_answer(
            conn, "local", id="pa-5", product_profile_id=profile_v3["id"],
            field_key="cloud_provider", value=UNKNOWN_ANSWER, produced_by="interview",
        )
        ontology_v3 = load_ontology(version=3)
        answers_v3 = db.get_profile_answers(conn, "local", profile_v3["id"])
        completeness_v3 = compute_completeness(ontology_v3, answers_v3)
        assert "cloud_provider" not in completeness_v3["missing_required"]
        assert "cloud_provider" in completeness_v3["unresolved_critical"]
    finally:
        conn.close()
