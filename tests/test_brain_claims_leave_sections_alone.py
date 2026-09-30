"""A brain-claims check whose claims are all found changes nothing (ADR 0236, spec phase-b/85 VD15)."""
import json
import uuid

from agent_core.brain_claims import check_brain_claims
from agent_core.ontology import CURRENT_ONTOLOGY_VERSION
from agent_monitoring import db

SECTIONS = {
    "01": "## Introduction\n\nThe EventSink collects events.\n",
    "03": "## Technical Context\n\nThe EventSink stores events.\n",
    "12": "| Term | Definition |\n|---|---|\n| EventSink | The single interface every collector emits into. |\n",
}
CLAIMS = {
    "Introduction": {"kind": "name", "unit_key": "Introduction", "quote": "The EventSink collects events.", "target": "EventSink"},
    "Technical Context": {"kind": "name", "unit_key": "Technical Context", "quote": "The EventSink stores events.", "target": "EventSink"},
    "EventSink": {"kind": "name", "unit_key": "EventSink", "quote": "EventSink", "target": "EventSink"},
}


class StubClient:
    """Every extraction returns one name claim that the seeded verified link backs."""

    last_usage = None

    def call(self, system, user):
        for unit, claim in CLAIMS.items():
            if f"### {unit}" in user:
                return json.dumps({"claims": [claim]})
        raise AssertionError("unexpected model call")


def test_a_check_with_every_claim_found_changes_no_section_and_no_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "t.db"))
    conn = db.get_connection()
    db.create_org(conn, "org1", "Acme")
    db.create_repo_connection(conn, "conn1", "org1", "github", "https://github.com/acme/app", "main", "none", None)
    db.replace_repo_docs_pages(
        conn, "org1", "conn1",
        [{"page_key": "contracts", "kind": "contracts", "title": "Contracts", "origin": "ai",
          "body_md": "# Contracts\n\n- `EventSink` is the interface every collector emits into.\n"}],
        [{"page_key": "contracts", "line_no": 3, "target_kind": "class", "target_path": "app/EventSink.kt",
          "target_name": "EventSink", "status": "verified"}],
    )
    pid = db.get_or_create_org_product_profile(conn, "org1", name="app", ontology_version=CURRENT_ONTOLOGY_VERSION)["id"]
    for sec, text in SECTIONS.items():
        row = db.upsert_baseline_section(conn, "org1", id=uuid.uuid4().hex, product_id=pid, arc42_section=sec,
                                         text=text, produced_by="test", input_digest="d" + sec)
        section = db.get_baseline_section(conn, "org1", pid, sec)
        gate = db.create_section_ratification_approval(
            conn, "org1", baseline_section_id=section["id"], arc42_section=sec,
            target_version=section["version"], persona="product_manager", assigned_to="pm@example.test")
        db.resolve_approval(conn, gate, "approved", resolved_by="pm@example.test")

    def snapshot():
        sections = [tuple(r) for r in conn.execute(
            "SELECT arc42_section, text, content_hash, version, input_digest FROM baseline_sections ORDER BY 1")]
        approvals = conn.execute("SELECT count(*), coalesce(sum(stale), 0) FROM approvals").fetchone()
        return sections, tuple(approvals)

    before_sections, (before_count, _) = snapshot()
    result = check_brain_claims(conn, "org1", pid, StubClient())
    after_sections, (after_count, stale_count) = snapshot()

    assert {r["outcome"] for r in result.values()} == {"extracted"}
    assert all(c["mark"] == "found" for r in result.values() for c in r["claims"])
    assert after_sections == before_sections
    assert after_count == before_count == 3
    assert stale_count == 0
