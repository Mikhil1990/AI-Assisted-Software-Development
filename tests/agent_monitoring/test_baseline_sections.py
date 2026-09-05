"""Unit D1 (ADR 0047) — the version-bump rule is a pure content-hash check.

Only the two tests the spec's Success Criteria name ship here: normalization is stable
(same prose in → same hash), and a real edit is detected. The store-level behaviour
(idempotent upsert, version increment) is covered by the spec's manual Evaluation
Criteria, not new coverage here (K7).
"""

import pytest

from agent_monitoring import db
from agent_monitoring.baseline_sections import normalize_section_text, section_content_hash

_SECTION = "Section 03 — Context and Scope\n\nThe system talks to GitHub and Slack.\n"


def test_normalization_is_stable():
    base = section_content_hash(_SECTION)
    assert section_content_hash(_SECTION + "\n\n") == base
    assert section_content_hash("  " + _SECTION) == base
    assert section_content_hash(_SECTION.replace("\n", "\r\n")) == base
    assert normalize_section_text(_SECTION).endswith("\n")


def test_real_change_is_detected():
    assert section_content_hash(_SECTION) != section_content_hash(
        _SECTION + "It also reads Confluence."
    )


def test_upsert_baseline_section_refuses_to_write_ratified_status(client):
    """The unit D1 invariant (tasks/02, ADR 0047 §5): `status='ratified'` is written only
    by the section_ratification approval-resolve path. Every other write path — the ingest
    upsert included — refuses it."""
    _tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        product = db.get_or_create_org_product_profile(
            conn, "local", name="local", ontology_version=1
        )
        # A first, legitimate `observed` write succeeds.
        row = db.upsert_baseline_section(
            conn,
            "local",
            id="bs-guard-1",
            product_id=product["id"],
            arc42_section="01",
            text=_SECTION,
        )
        assert row["status"] == "observed"

        # An attempt to force `ratified` through the same call raises.
        with pytest.raises(ValueError):
            db.upsert_baseline_section(
                conn,
                "local",
                id="bs-guard-2",
                product_id=product["id"],
                arc42_section="01",
                text=_SECTION + " changed",
                status="ratified",
            )
    finally:
        conn.close()
