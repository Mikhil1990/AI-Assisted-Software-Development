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


def test_input_document_is_deterministic():
    a = bd.assemble_input_document(
        "03", product_rules_text="rules", readme_text="readme", codebase_map=_CMAP
    )
    # same inputs, dict keys supplied in a different order
    shuffled = {k: _CMAP[k] for k in reversed(list(_CMAP))}
    b = bd.assemble_input_document(
        "03", codebase_map=shuffled, readme_text="readme", product_rules_text="rules"
    )
    assert bd.canonical_json(a) == bd.canonical_json(b)
    assert bd.compute_input_digest("03", a, "1") == bd.compute_input_digest("03", b, "1")

    # a real change to one field moves the digest
    c = bd.assemble_input_document(
        "03", product_rules_text="rules v2", readme_text="readme", codebase_map=_CMAP
    )
    assert bd.compute_input_digest("03", c, "1") != bd.compute_input_digest("03", a, "1")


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

    def fake_post_or_spool(body, *, api_url, pat, flush_error=""):
        store[body["arc42_section"]] = body["input_digest"]
        return {"arc42_section": body["arc42_section"], "version": 1, "status": "observed"}

    monkeypatch.setattr(cli, "_flush_baseline_spool", lambda a, p: (0, 0, ""))
    monkeypatch.setattr(cli, "_post_or_spool_baseline", fake_post_or_spool)
    monkeypatch.setattr(
        "agent_core.hosted_client.get_baseline_section_digest", fake_get_digest
    )

    client = _CountingClient()
    doc = bd.assemble_input_document(
        "03", product_rules_text="rules", readme_text="readme", codebase_map=_CMAP
    )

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
    doc2 = bd.assemble_input_document(
        "03", product_rules_text="rules CHANGED", readme_text="readme", codebase_map=_CMAP
    )
    r3 = cli.derive_and_report_baseline_section(
        "03", doc2, llm_client=client, repo_connection_id="rc1"
    )
    assert r3.get("skipped") is False and client.calls == 2
