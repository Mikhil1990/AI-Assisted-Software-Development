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


def test_derive_falls_back_on_malformed_json():
    class _Raw:
        def call(self, s, u):
            return "not json at all"

    d = bd.BaselineDeriver(_Raw()).derive("03", {"section": "03"})
    assert d.text == "not json at all" and d.realized_by == []


def test_derive_parses_the_json_object():
    class _Json:
        def call(self, s, u):
            return '{"prose": "## Business Context\\n\\nx", "realized_by": ["user.py", "/etc/passwd"]}'

    d = bd.BaselineDeriver(_Json()).derive("03", {"section": "03"})
    assert d.text.startswith("## Business Context")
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
            return '{"prose": "p", "realized_by": ["user.py", "/etc/passwd"]}'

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
        return f"## Business Context\n\ndraft #{self.calls}\n"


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
