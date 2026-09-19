"""Unit D1 / ADR 0048 — the two tests the spec's `tasks/03` Evaluation Criteria name:

1. `assemble_input_document` is deterministic (same inputs → same `input_digest`).
2. the input-gate actually gates: an unchanged re-derivation over the report-baseline
   path makes **no** second LLM call.

Everything else (`upsert_baseline_section` no-op, the digest endpoint, the migration) is
covered by the spec's manual Evaluation Criteria and the API tests, not new coverage (K7).
"""

import agent_core.cli as cli
from agent_core import baseline_deriver as bd


_CMAP = {
    "root": "src",
    "files": [{"path": "a.py"}, {"path": "b.py"}],
    "entities": [{"name": "User", "file": "user.py"}, {"name": "Order", "file": "order.py"}],
    "endpoints": [{"method": "GET", "path": "/users"}],
    "edges": [{"from": "a.py", "to": "requests"}, {"from": "b.py", "to": "boto3"}],
}


# The product-scoped inputs 01/03/12 are assembled from (unit G4, ADR 0135 §1) — the
# shape `product_import._load_product_inputs` returns.
_PRODUCT_INPUTS = {
    "roster": {
        "blocks": [{"block_key": "acme-api", "name": "api", "purpose": "Realizes the backend."}],
        "seams": [{"seam_key": "acme-api:GET:/users", "provider_block_key": "acme-api"}],
        "realizations": [{"repo_connection_id": "rc1", "block_key": "acme-api", "path": "."}],
    },
    "connections": [
        {
            "repo_connection_id": "rc1",
            "remote_url": "https://example.test/acme/api",
            "doc_files": [{"path": "README.md", "text": "readme"}],
            "omitted_doc_paths": [],
        },
        {
            "repo_connection_id": "rc2",
            "remote_url": "https://example.test/acme/web",
            "doc_files": [],
            "omitted_doc_paths": [],
        },
    ],
    "profile_answers": {"product_name": "Acme", "users": ["ops"]},
}


def _changed_readme(text: str) -> dict:
    """The same product inputs with one mirrored document rewritten. `readme_files`
    became `doc_files` — the whole mirrored corpus under a budget rather than the
    top-level README alone (ADR 0158 §1)."""
    connections = [dict(c, doc_files=list(c["doc_files"])) for c in _PRODUCT_INPUTS["connections"]]
    connections[0]["doc_files"] = [{"path": "README.md", "text": text}]
    return {**_PRODUCT_INPUTS, "connections": connections}


def test_input_document_is_deterministic():
    # 01/03/12 are product-scoped since unit G4 (ADR 0135 §1): the input is the stored
    # connections + their mirrored documentation + the profile answers + the roster, never
    # a clone. Row order out of the database must not move the digest (spec phase-d/28
    # Review Note 2).
    a = bd.assemble_input_document("03", **_PRODUCT_INPUTS)
    b = bd.assemble_input_document(
        "03",
        roster=_PRODUCT_INPUTS["roster"],
        connections=list(reversed(_PRODUCT_INPUTS["connections"])),
        profile_answers=dict(reversed(list(_PRODUCT_INPUTS["profile_answers"].items()))),
    )
    assert bd.canonical_json(a) == bd.canonical_json(b)
    assert bd.compute_input_digest("03", a, "1") == bd.compute_input_digest("03", b, "1")

    # a real change to one field moves the digest
    c = bd.assemble_input_document("03", **_changed_readme("rules v2"))
    assert bd.compute_input_digest("03", c, "1") != bd.compute_input_digest("03", a, "1")


def test_structural_artifacts_is_deterministic():
    a = bd.structural_artifacts("03", product_rules_text="r", readme_text="rm", codebase_map=_CMAP)
    shuffled = {k: _CMAP[k] for k in reversed(list(_CMAP))}
    b = bd.structural_artifacts("03", codebase_map=shuffled, readme_text="rm", product_rules_text="r")
    assert a == b == sorted(a)
    assert "user.py" in a and "order.py" in a


def test_derive_never_uses_a_malformed_reply_as_the_section():
    # ADR 0170 §5: the raw-prose fallback is gone — with no repair tier, a malformed
    # change list is unusable and the caller writes nothing.
    class _Raw:
        def call(self, s, u):
            return "not json at all"

    d = bd.BaselineDeriver(_Raw()).derive("03", {"section": "03"})
    assert d.text is None and d.realized_by == []


def test_derive_parses_the_change_list():
    class _Json:
        def call(self, s, u):
            return (
                '{"ops": [{"op": "add", "heading": "Business Context", "body": "x"}], '
                '"realized_by": ["user.py", "/etc/passwd"]}'
            )

    d = bd.BaselineDeriver(_Json()).derive("03", {"section": "03"})
    assert d.text == "## Business Context\n\nx"
    assert d.realized_by == ["user.py", "/etc/passwd"]  # filtering happens in the CLI, not here


def test_non_candidate_llm_path_is_dropped_from_the_report(monkeypatch):
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://backend.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-xyz")
    captured = {}

    def fake_post_or_spool(body, *, api_url, pat, flush_error="", org_id=None):
        captured["body"] = body
        return {"arc42_section": body["arc42_section"], "version": 1, "status": "observed"}

    monkeypatch.setattr(cli.reporting, "_flush_baseline_spool", lambda a, p: (0, 0, ""))
    monkeypatch.setattr(cli.reporting, "_post_or_spool_baseline", fake_post_or_spool)
    monkeypatch.setattr(
        "agent_core.hosted_client.get_baseline_section_digest",
        lambda **k: None,
    )

    class _Json:
        def call(self, s, u):
            return '{"ops": [{"op": "add", "heading": "Business Context", "body": "p"}], "realized_by": ["user.py", "/etc/passwd"]}'

    doc = bd.assemble_input_document("03", product_rules_text="r", readme_text="rm", codebase_map=_CMAP)
    cli.derive_and_report_baseline_section(
        "03", doc, llm_client=_Json(), repo_connection_id="rc1",
        structural_paths=bd.structural_artifacts("03", product_rules_text="r", readme_text="rm", codebase_map=_CMAP),
    )
    edges = captured["body"]["correspondence"]
    paths = {e["artifact_path"] for e in edges}
    assert "user.py" in paths
    assert "/etc/passwd" not in paths
    assert {e["artifact_path"] for e in edges if e["source"] == "structural"} >= {"user.py", "order.py"}


class _CountingClient:
    def __init__(self):
        self.calls = 0

    def call(self, system_prompt: str, user_content: str) -> str:
        self.calls += 1
        return (
            '{"ops": [{"op": "add", "heading": "Business Context", "body": "draft #%d"}]}' % self.calls
        )


def test_input_gate_skips_the_llm_on_an_unchanged_rederivation(monkeypatch):
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://backend.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-xyz")

    # a tiny in-memory stand-in for the backend: section -> stored input_digest
    store: dict[str, str] = {}

    def fake_get_digest(*, api_url, pat, repo_connection_id, arc42_section, timeout=10.0):
        return store.get(arc42_section)

    def fake_post_or_spool(body, *, api_url, pat, flush_error="", org_id=None):
        store[body["arc42_section"]] = body["input_digest"]
        return {"arc42_section": body["arc42_section"], "version": 1, "status": "observed"}

    monkeypatch.setattr(cli.reporting, "_flush_baseline_spool", lambda a, p: (0, 0, ""))
    monkeypatch.setattr(cli.reporting, "_post_or_spool_baseline", fake_post_or_spool)
    monkeypatch.setattr(
        "agent_core.hosted_client.get_baseline_section_digest", fake_get_digest
    )

    client = _CountingClient()
    doc = bd.assemble_input_document("03", **_PRODUCT_INPUTS)

    r1 = cli.derive_and_report_baseline_section(
        "03", doc, llm_client=client, repo_connection_id="rc1"
    )
    assert r1.get("skipped") is False and client.calls == 1

    # unchanged input document → digest matches what the backend stored → no LLM call
    r2 = cli.derive_and_report_baseline_section(
        "03", doc, llm_client=client, repo_connection_id="rc1"
    )
    assert r2.get("skipped") is True and client.calls == 1

    # a changed input document → a second LLM call
    doc2 = bd.assemble_input_document("03", **_changed_readme("readme CHANGED"))
    r3 = cli.derive_and_report_baseline_section(
        "03", doc2, llm_client=client, repo_connection_id="rc1"
    )
    assert r3.get("skipped") is False and client.calls == 2


# --- ADR 0169: §12 is an anchored change list that code applies (spec phase-d/31) -------

import json as _json

_PRIOR_12 = (
    "| Term | Definition |\n"
    "|---|---|\n"
    "| `Follow-up` | A question the interview asks again. |\n"
    "| Block | A building block of the product. |\n"
    "| Seam | A connection between blocks. |"
)
_DOC_12 = {"blocks": [{"key": "Follow-up"}, {"key": "billing-api"}]}


class _Scripted:
    """Returns its replies in order and counts the calls."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def call(self, s, u):
        self.calls += 1
        return self.replies.pop(0)


def _ops(*ops):
    return _json.dumps({"ops": list(ops), "realized_by": []})


def _derive_12(planner, prior=_PRIOR_12, repair=None):
    return bd.BaselineDeriver(planner, repair_client=repair).derive("12", _DOC_12, prior_text=prior)


def test_anchored_empty_change_list_returns_the_stored_text_byte_for_byte():
    for reply in (_ops(), _ops({"op": "keep", "term": "Block"})):
        d = _derive_12(_Scripted(reply))
        assert d.text == _PRIOR_12
        assert d.passes[0]["pass_kind"] == "baseline_draft:12"
        assert d.passes[0]["disposition"] == "applied"


def test_anchored_ops_are_applied_mechanically_and_untouched_rows_keep_their_bytes():
    d = _derive_12(_Scripted(_ops(
        {"op": "amend", "term": "seam", "definition": "A typed connection between two blocks."},
        {"op": "drop", "term": "Block", "evidence": "The roster no longer has blocks."},
        {"op": "add", "term": "`billing-api`", "definition": "The billing service."},
    )))
    assert d.text.split("\n") == [
        "| Term | Definition |",
        "|---|---|",
        "| `Follow-up` | A question the interview asks again. |",
        "| Seam | A typed connection between two blocks. |",
        "| `billing-api` | The billing service. |",
    ]


def test_anchored_rejects_an_evidence_free_drop_and_an_unevidenced_identifier():
    d = _derive_12(_Scripted(_ops(
        {"op": "drop", "term": "`Follow-up`"},
        {"op": "add", "term": "`made-up-service`", "definition": "Not in the input."},
    )))
    assert d.text == _PRIOR_12


def test_anchored_first_draft_builds_the_table_from_adds():
    d = _derive_12(_Scripted(_ops({"op": "add", "term": "Block", "definition": "A part."})), prior=None)
    assert d.text == "| Term | Definition |\n|---|---|\n| Block | A part. |"


def test_anchored_well_formed_plan_never_calls_the_repair_client():
    repair = _Scripted()
    _derive_12(_Scripted(_ops({"op": "keep", "term": "Block"})), repair=repair)
    assert repair.calls == 0


def test_anchored_malformed_plan_is_repaired_once_and_the_grounded_ops_apply():
    broken = 'Here you go: {"ops": [{"op": "add", "term": "Tenant", "definition": "One org."}'
    repair = _Scripted(_ops({"op": "add", "term": "Tenant", "definition": "One org."}))
    d = _derive_12(_Scripted(broken), repair=repair)
    assert repair.calls == 1
    assert d.text.endswith("| Tenant | One org. |")
    assert [p["disposition"] for p in d.passes] == ["repaired", "repaired"]
    assert d.passes[1]["pass_kind"] == "baseline_ops_repair:12"


def test_anchored_repair_that_invents_an_op_is_unusable():
    broken = '{"ops": [{"op": "add", "term": "Tenant", "definition": "One org."}'
    repair = _Scripted(_ops({"op": "add", "term": "Invented", "definition": "Not in the reply."}))
    d = _derive_12(_Scripted(broken), repair=repair)
    assert d.text is None
    assert [p["disposition"] for p in d.passes] == ["unusable", "rejected"]


def test_unusable_section_12_writes_nothing_but_telemetry(tmp_path, monkeypatch):
    from agent_core.agents import product_import
    from agent_monitoring import db

    monkeypatch.setattr(product_import, "PRODUCT_DESCRIPTION_SECTIONS", ("12",))
    conn = db.get_connection(tmp_path / "m.db")
    db.init_db(conn)
    try:
        product = db.get_or_create_org_product_profile(conn, "local", name="local", ontology_version=1)
        db.upsert_baseline_section(
            conn, "local", id="bs-12", product_id=product["id"], arc42_section="12",
            text=_PRIOR_12, input_digest="old-digest",
        )
        result = product_import.derive_product_sections_from_inputs(
            conn, "local", product["id"],
            llm_client=_Scripted("not json"), repair_client=_Scripted("still not json"),
        )
        assert result["sections"][0]["reason"] == "draft_unusable"
        row = db.get_baseline_section(conn, "local", product["id"], "12")
        assert (row["text"], row["input_digest"], row["version"]) == (_PRIOR_12, "old-digest", 1)
        kinds = {(r["pass_kind"], r["disposition"]) for r in db.list_model_pass_telemetry(conn, "local")}
        assert kinds == {("baseline_draft:12", "unusable"), ("baseline_ops_repair:12", "rejected")}
    finally:
        conn.close()


# --- ADR 0170: every agent-drafted section goes through one shape-agnostic core (phase-d/32) --

import pytest

_PRIOR_PROSE = {
    "01": "## Introduction\n\nAcme is `acme-api`.\n\n## Requirements Overview\n\n- Ingest.\n\n"
    "## Quality Goals\n\nFast.\n\n## Stakeholders\n\nOps.\n",
    "03": "## Business Context\n\nx\n\n## Technical Context\n\ny\n\n## External Interfaces\n\nz\n",
    "05": "## Whitebox Overall System\n\nw\n\n## Building Blocks\n\n- `acme-api`\n\n"
    "## Seams and Contracts\n\nNone.\n",
    "11": "## Risks\n\nr\n\n## Technical Debt\n\nd\n\n## Mitigations in Progress\n\nm\n",
}
_DOC_PROSE = {"blocks": [{"block_key": "acme-api"}]}


def _derive_prose(section, planner, prior=None, repair=None):
    return bd.BaselineDeriver(planner, repair_client=repair).derive(
        section, _DOC_PROSE, prior_text=_PRIOR_PROSE[section] if prior is None else prior
    )


@pytest.mark.parametrize("section", ["01", "03", "05", "11"])
def test_prose_keep_only_list_returns_the_stored_text_byte_for_byte(section):
    first_heading = _PRIOR_PROSE[section].split("\n", 1)[0][3:]
    for reply in (_ops(), _ops({"op": "keep", "heading": first_heading})):
        d = _derive_prose(section, _Scripted(reply))
        assert d.text == _PRIOR_PROSE[section]
        assert d.passes[0]["pass_kind"] == f"baseline_draft:{section}"


def test_prose_amend_replaces_one_subsection_and_leaves_the_rest_byte_identical():
    d = _derive_prose("01", _Scripted(_ops(
        {"op": "amend", "heading": "quality goals", "body": "Fast, and `acme-api` stays up."}
    )))
    before, after = _PRIOR_PROSE["01"].split("\n"), d.text.split("\n")
    assert len(before) == len(after)
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [10]
    assert after[10] == "Fast, and `acme-api` stays up."


def test_prose_rejects_unknown_headings_required_drops_and_unevidenced_identifiers():
    for bad in (
        {"op": "add", "heading": "Roadmap", "body": "Not a heading of this section."},
        {"op": "drop", "heading": "Stakeholders", "evidence": "a required heading"},
        {"op": "drop", "heading": "Introduction"},
        {"op": "amend", "heading": "Introduction", "body": "Uses `made-up-service`."},
        {"op": "amend", "heading": "Introduction", "body": "a\n## Smuggled\nb"},
    ):
        assert _derive_prose("01", _Scripted(_ops(bad))).text == _PRIOR_PROSE["01"], bad


def test_prose_first_draft_orders_added_headings_as_the_section_declares_them():
    d = _derive_prose("11", _Scripted(_ops(
        {"op": "add", "heading": "Mitigations in Progress", "body": "m"},
        {"op": "add", "heading": "Risks", "body": "r"},
    )), prior="")
    assert d.text == "## Risks\n\nr\n\n## Mitigations in Progress\n\nm"


def test_prose_malformed_plan_is_repaired_once_and_an_invented_op_is_unusable():
    broken = '{"ops": [{"op": "amend", "heading": "Risks", "body": "r2"}'
    ok = _derive_prose("11", _Scripted(broken), repair=_Scripted(_ops(
        {"op": "amend", "heading": "Risks", "body": "r2"}
    )))
    assert ok.text.startswith("## Risks\n\nr2\n\n## Technical Debt")
    assert [(p["pass_kind"], p["disposition"]) for p in ok.passes] == [
        ("baseline_draft:11", "repaired"), ("baseline_ops_repair:11", "repaired"),
    ]
    bad = _derive_prose("11", _Scripted(broken), repair=_Scripted(_ops(
        {"op": "amend", "heading": "Risks", "body": "Invented."}
    )))
    assert bad.text is None


def test_a_section_without_a_shape_adapter_cannot_be_derived():
    with pytest.raises(bd.BaselineDeriverError):
        bd.BaselineDeriver(_Scripted()).derive("10", {})


def test_unusable_section_05_writes_nothing_but_telemetry(tmp_path, monkeypatch):
    from agent_core.agents import product_import
    from agent_monitoring import db

    monkeypatch.setattr(product_import, "_baseline_ops_repair_client", lambda: _Scripted("still not json"))
    conn = db.get_connection(tmp_path / "m.db")
    db.init_db(conn)
    try:
        product = db.get_or_create_org_product_profile(conn, "local", name="local", ontology_version=1)
        db.upsert_baseline_section(
            conn, "local", id="bs-05", product_id=product["id"], arc42_section="05",
            text=_PRIOR_PROSE["05"], input_digest="old-digest",
        )
        result = product_import.derive_section_05_from_roster(
            conn, "local", product["id"], llm_client=_Scripted("not json"),
        )
        assert result["reason"] == "draft_unusable"
        row = db.get_baseline_section(conn, "local", product["id"], "05")
        assert (row["text"], row["input_digest"], row["version"]) == (_PRIOR_PROSE["05"], "old-digest", 1)
        kinds = {(r["pass_kind"], r["disposition"]) for r in db.list_model_pass_telemetry(conn, "local")}
        assert kinds == {("baseline_draft:05", "unusable"), ("baseline_ops_repair:05", "rejected")}
    finally:
        conn.close()
