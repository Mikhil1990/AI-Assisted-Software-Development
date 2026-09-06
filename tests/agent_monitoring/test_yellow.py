"""unit D10 (ADR 0099 §4, ADR 0039, spec phase-d/19 `tasks/04`) — the derived yellow flag.

The two ways an implementation that passes naive tests is still wrong (Review Notes 2/3):
  2. yellow must have **no stored column** anywhere — no backfill, no "update yellow", no
     reconciliation.
  3. yellow must **not be readable as a gate** — no caller raises, returns non-zero, or
     branches to a refusal on it.

Both are asserted here directly: by grep, by schema inspection, by counting writes during a
computation, and by enumerating every call site.
"""
import re
import subprocess
from pathlib import Path

import pytest

from agent_monitoring import db, yellow

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def conn(tmp_path: Path):
    connection = db.get_connection(tmp_path / "test.db")
    yield connection
    connection.close()


def _dossier(conn, dossier_id="dos-1"):
    if db.get_org(conn, "local") is None:
        db.create_org(conn, "local", name="local")
    profile = db.get_or_create_org_product_profile(conn, "local", name="P", ontology_version=1)
    db.create_dossier(conn, dossier_id, "local", profile["id"], None)
    return dossier_id


# --- Review Note 2 / Criteria 1-2: yellow is stored nowhere ---------------------------


def test_grep_finds_no_stored_yellow_field():
    out = subprocess.run(
        ["grep", "-rn", r"is_yellow\|yellow_flag\|yellow_at",
         "agent_monitoring/", "agent_core/", "--include=*.py"],
        cwd=REPO, capture_output=True, text=True,
    ).stdout
    # Shown in the implementation log. No stored field name anywhere.
    assert out.strip() == "", out


def test_neither_backend_schema_has_a_yellow_column(conn):
    _dossier(conn)
    cols = [
        row[1]
        for tbl in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for row in conn.execute(f"PRAGMA table_info({tbl[0]})").fetchall()
    ]
    assert not [c for c in cols if "yellow" in c.lower()], [c for c in cols if "yellow" in c.lower()]
    # db_postgres.py's CREATE TABLE statements — same check, statically.
    pg_sql = (REPO / "agent_monitoring" / "db_postgres.py").read_text()
    assert "yellow" not in pg_sql.lower() or "yellow.py" in pg_sql  # only an import, if anything
    migrations = (REPO / "agent_monitoring" / "migrations" / "versions").glob("*.py")
    assert not [m for m in migrations if "yellow" in m.read_text().lower()]


# --- Criterion 3: absent -> yellow with one reason; supply+sign -> not-yellow, no write ---


class _CountingConn:
    """Forwards everything to the real connection but counts write statements."""

    def __init__(self, real):
        self._real = real
        self.writes = 0

    def _maybe_count(self, sql):
        if re.match(r"\s*(INSERT|UPDATE|DELETE)\b", sql, re.IGNORECASE):
            self.writes += 1

    def execute(self, sql, *args, **kwargs):
        self._maybe_count(sql)
        return self._real.execute(sql, *args, **kwargs)

    def executemany(self, sql, *args, **kwargs):
        self._maybe_count(sql)
        return self._real.executemany(sql, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_one_absent_packet_is_yellow_with_one_reason_then_signing_clears_it_with_no_write(conn):
    dossier_id = _dossier(conn)
    absent = db.create_packet(
        conn, "local", type="ux_intent", producer="absent", produced_by=None,
        subject_type="dossier", subject_id=dossier_id,
        payload_json={"reason": "no designer"}, status="signed",
    )

    counting = _CountingConn(conn)
    result = yellow.compute_yellow(counting, "local", ("dossier", dossier_id))
    assert counting.writes == 0
    assert result.yellow is True
    assert len(result.reasons) == 1
    assert result.reasons[0].packet_type == "ux_intent"
    assert result.reasons[0].persona == "ux_designer"
    assert result.reasons[0].condition == "absent"

    # Supply and sign the real packet: supersede the absent one, then a human signs.
    replacement = db.supersede_packet(
        conn, "local", absent["id"], payload_json={"summary": "the flows"}, producer="customer_upload",
    )
    db.sign_packet(conn, "local", replacement["id"], signed_by="ana@x.com")

    counting = _CountingConn(conn)
    cleared = yellow.compute_yellow(counting, "local", ("dossier", dossier_id))
    assert counting.writes == 0  # the SAME call, no write in between
    assert cleared.yellow is False
    assert cleared.reasons == ()


def test_an_unsigned_draft_packet_is_yellow_unsigned(conn):
    dossier_id = _dossier(conn)
    db.create_packet(
        conn, "local", type="feature_spec", producer="agent", subject_type="dossier",
        subject_id=dossier_id, payload_json={"summary": "s"}, status="draft",
    )
    result = yellow.compute_yellow(conn, "local", ("dossier", dossier_id))
    assert result.yellow is True
    assert [r.condition for r in result.reasons] == ["unsigned"]


def test_shape_review_conditions_are_wired_by_tasks_07(conn):
    """`tasks/07` wired the bounded shape reviewer, so the two shape-review reasons now
    fire for real off `payload_json["shape_review"]["verdict"]`:

    - a `customer_upload` with **no** verdict (review could not be produced) is yellow as
      `unreviewed_upload` — this used to be asserted as *not* yellow, changed deliberately
      here because the condition became reachable (spec Review Note 9 shape);
    - a `thin` / `missing_fields` verdict is yellow as `shape_review_thin_or_missing`;
    - a `usable` verdict + a human signature is not yellow.
    """
    dossier_id = _dossier(conn)
    p = db.create_packet(
        conn, "local", type="feature_intent", producer="customer_upload", produced_by="u-1",
        subject_type="dossier", subject_id=dossier_id, payload_json={"summary": "s"}, status="draft",
    )
    r = yellow.compute_yellow(conn, "local", ("dossier", dossier_id))
    assert r.yellow is True
    assert [x.condition for x in r.reasons] == ["unreviewed_upload"]

    thin = db.supersede_packet(
        conn, "local", p["id"],
        payload_json={"summary": "s", "shape_review": {"verdict": "thin", "fields": ["summary"]}},
        producer="customer_upload",
    )
    r = yellow.compute_yellow(conn, "local", ("dossier", dossier_id))
    assert [x.condition for x in r.reasons] == ["shape_review_thin_or_missing"]
    assert r.reasons[0].packet_type == "feature_intent"

    usable = db.supersede_packet(
        conn, "local", thin["id"],
        payload_json={"summary": "a fuller summary", "shape_review": {"verdict": "usable", "fields": []}},
        producer="customer_upload",
    )
    db.sign_packet(conn, "local", usable["id"], signed_by="ana@x.com")
    assert yellow.compute_yellow(conn, "local", ("dossier", dossier_id)).yellow is False


# --- Criterion 4: propagation by walking, no write ---------------------------------------


def test_downstream_artifact_is_yellow_from_a_yellow_input_and_clears_on_next_read(conn):
    upstream = _dossier(conn, "dos-up")
    downstream = _dossier(conn, "dos-down")
    absent = db.create_packet(
        conn, "local", type="ux_intent", producer="absent", produced_by=None,
        subject_type="dossier", subject_id=upstream, payload_json={"reason": "x"}, status="signed",
    )

    counting = _CountingConn(conn)
    d = yellow.compute_yellow(counting, "local", ("dossier", downstream), inputs=[("dossier", upstream)])
    assert counting.writes == 0
    assert d.yellow is True
    assert any(r.packet_type == "ux_intent" for r in d.reasons)

    replacement = db.supersede_packet(conn, "local", absent["id"], payload_json={"summary": "y"}, producer="agent")
    db.sign_packet(conn, "local", replacement["id"], signed_by="ana@x.com")

    counting = _CountingConn(conn)
    d2 = yellow.compute_yellow(counting, "local", ("dossier", downstream), inputs=[("dossier", upstream)])
    assert counting.writes == 0
    assert d2.yellow is False


# --- Review Note 3 / Criterion 5: no caller gates on it ---------------------------------


def test_every_compute_yellow_call_site_is_a_render_or_response_field():
    out = subprocess.run(
        ["grep", "-rn", "compute_yellow", "agent_monitoring/", "agent_core/", "--include=*.py"],
        cwd=REPO, capture_output=True, text=True,
    ).stdout.splitlines()

    call_sites = [
        ln for ln in out
        if "compute_yellow(" in ln
        and "def compute_yellow" not in ln
        and not ln.split(":", 1)[0].endswith("yellow.py")  # the module's own recursion
    ]

    # Every remaining call site is in _app.py, and every one is a value handed straight
    # into an API response — never a condition, never an argument to raise/return-nonzero.
    assert call_sites, "expected the API routes to call compute_yellow"
    for ln in call_sites:
        path = ln.split(":", 1)[0]
        assert path.endswith("_app.py"), ln
        body = ln.split(":", 2)[2]
        is_response_value = (
            '"yellow":' in body or '["yellow"] =' in body or "yellow.compute_yellow(" in body
        )
        assert is_response_value, f"call site is not a plain response value: {ln}"
        for forbidden in ("if ", "raise ", "assert ", "return not ", "sys.exit", "!= 0", "== 0"):
            assert forbidden not in body, f"call site branches/gates on yellow: {ln}"


def test_compute_yellow_result_is_json_serialisable():
    r = yellow.YellowResult(True, (yellow.YellowReason("ux_intent", "ux_designer", "absent"),))
    d = r.as_dict()
    assert d == {"yellow": True, "reasons": [{"packet_type": "ux_intent", "persona": "ux_designer", "condition": "absent"}]}
