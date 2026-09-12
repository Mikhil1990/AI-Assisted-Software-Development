"""unit D10 (ADR 0099 §5, ADR 0069 class C, spec phase-d/19 `tasks/07`) — the bounded
shape-review pass for a customer-uploaded packet.

It returns exactly one of `usable｜thin｜missing_fields` + a field list, it is workload
class C, and **every** failure path raises `ShapeReviewUnavailable` so the caller can
store the document with no verdict (Step 6 / Criterion 5).
"""
import dataclasses

import pytest

from agent_core import packet_shape_review as sr


class _FakeClient:
    def __init__(self, reply=None, raises=None):
        self._reply = reply
        self._raises = raises
        self.last_usage = None
        self.calls = 0

    def call(self, system, user):
        self.calls += 1
        if self._raises is not None:
            raise self._raises
        return self._reply


SPEC = {"required_fields": ["summary", "acceptance_criteria"], "optional_fields": ["out_of_scope"]}


def _inp(document, declared_shape=SPEC, packet_type="feature_spec"):
    return sr.ShapeReviewInput(packet_type=packet_type, declared_shape=declared_shape, document=document)


# --- Criterion 6: the pass resolves to workload class C, no new agent key outside it ---


def test_workload_config_matches_adr_0116_class_c_row():
    cfg = sr.shape_review_workload_config()
    assert cfg["workload_class"] == "C"
    assert cfg["agent_key"] == "shape_review"
    # ADR 0116 class-C row (supersedes ADR 0069, whose qwen3p7-plus is a live 404):
    # model glm-5p3-flash, temperature 0.0-0.2, grammar mode.
    assert cfg["model"] == "accounts/fireworks/models/glm-5p3-flash"
    assert 0.0 <= cfg["temperature"] <= 0.2
    assert cfg["grammar_mode"] is True


def test_no_new_agent_key_is_introduced_outside_class_c():
    """The only per-agent config key this unit adds is `shape_review`, and it is class C
    (ADR 0069 §3.3 — the class table is the unit of change, not per-agent opinions)."""
    from pathlib import Path

    src = Path(sr.__file__).read_text()
    # The single per-agent config key this module resolves.
    assert 'SHAPE_REVIEW_AGENT_KEY = "shape_review"' in src
    assert "load_config(repo_root, agent=SHAPE_REVIEW_AGENT_KEY)" in src
    # It pins the class-C model + temperature explicitly and does not name any other key.
    assert 'setattr(cfg, "model", SHAPE_REVIEW_MODEL)' in src
    assert sr.SHAPE_REVIEW_WORKLOAD_CLASS == "C"


# --- Criterion 3 / Step 2: missing required fields -> missing_fields, no model call ----


def test_missing_two_required_fields_is_missing_fields_naming_exactly_those_two():
    client = _FakeClient(reply='{"verdict": "usable"}')
    v = sr.review_shape(_inp({"out_of_scope": "none"}), llm_client=client)
    assert v.verdict == "missing_fields"
    assert set(v.fields) == {"summary", "acceptance_criteria"}
    assert client.calls == 0  # deterministic — the model is never consulted


def test_empty_string_required_field_counts_as_missing():
    client = _FakeClient(reply='{"verdict": "usable"}')
    v = sr.review_shape(_inp({"summary": "  ", "acceptance_criteria": "a"}), llm_client=client)
    assert v.verdict == "missing_fields"
    assert v.fields == ("summary",)


# --- usable / thin come from the one model call ----------------------------------------


def test_all_fields_present_and_model_says_usable():
    client = _FakeClient(reply='{"verdict": "usable", "thin_fields": []}')
    v = sr.review_shape(_inp({"summary": "a real summary", "acceptance_criteria": "AC1, AC2"}), llm_client=client)
    assert v.verdict == "usable"
    assert v.fields == ()
    assert client.calls == 1


def test_model_says_thin_naming_fields():
    client = _FakeClient(reply='{"verdict": "thin", "thin_fields": ["acceptance_criteria"]}')
    v = sr.review_shape(_inp({"summary": "ok", "acceptance_criteria": "TODO"}), llm_client=client)
    assert v.verdict == "thin"
    assert v.fields == ("acceptance_criteria",)


def test_thin_with_no_nameable_field_degrades_to_usable():
    client = _FakeClient(reply='{"verdict": "thin", "thin_fields": []}')
    v = sr.review_shape(_inp({"summary": "ok", "acceptance_criteria": "ok"}), llm_client=client)
    assert v.verdict == "usable"


# --- Criterion 5 / Step 6: every failure path raises ShapeReviewUnavailable ------------


@pytest.mark.parametrize(
    "client",
    [
        _FakeClient(raises=RuntimeError("boom")),
        _FakeClient(reply=""),
        _FakeClient(reply="not json at all"),
        _FakeClient(reply='{"verdict": "maybe"}'),
        _FakeClient(reply='{"no_verdict": true}'),
    ],
)
def test_model_failure_or_off_contract_reply_raises_unavailable(client):
    with pytest.raises(sr.ShapeReviewUnavailable):
        sr.review_shape(
            _inp({"summary": "ok", "acceptance_criteria": "ok"}), llm_client=client
        )


def test_no_credentials_raises_unavailable(monkeypatch):
    def _boom():
        raise sr.ShapeReviewUnavailable("no creds")

    monkeypatch.setattr(sr, "_resolve_client", _boom)
    with pytest.raises(sr.ShapeReviewUnavailable):
        sr.review_shape(_inp({"summary": "ok", "acceptance_criteria": "ok"}))


# --- the input gate is a closed set ----------------------------------------------------


def test_input_is_a_closed_field_set():
    assert {f.name for f in dataclasses.fields(sr.ShapeReviewInput)} == {
        "packet_type", "declared_shape", "document",
    }


def test_review_shape_never_imports_a_db_or_signs():
    src = __import__("pathlib").Path(sr.__file__).read_text()
    assert "sign_packet" not in src
    assert "import agent_monitoring" not in src
    assert "from agent_monitoring" not in src
    assert "import sqlite3" not in src
