"""Unit D10 / ADR 0100 §1–§2 — spec phase-d/19 `tasks/05` Evaluation Criteria.

`ProductUnderstandingAgent.compute_required_personas` computes an over-inclusive,
per-feature required-persona set **from documents only**. It computes and returns; it
applies nothing (ratification and gate opening are `tasks/06`).
"""

import json
from unittest.mock import Mock

import pytest

import agent_core.agents.product_understanding as pu
from agent_core.agents.product_understanding import ProductUnderstandingAgent


class _FakeLLM:
    """Minimal `LLMClient` — returns a canned string, records the prompt it saw."""

    def __init__(self, response: str):
        self._response = response
        self.config = None
        self.last_usage = None
        self.calls = []

    def call(self, system_prompt: str, user_content: str) -> str:
        self.calls.append((system_prompt, user_content))
        return self._response


_DEP_BUMP_PROFILE = {
    "product_name": "Acme Billing",
    "summary": "A hosted invoicing product.",
    "personas": ["product_manager", "ux_designer", "qa_test_owner"],
}


def test_dependency_bump_returns_an_explicit_empty_set():
    """Criterion 1: a 'bump a pinned dependency' description against a fixture profile
    returns an **empty** set with `over_inclusive` False — never `None`, never a
    fixed-five fallback."""
    fake = _FakeLLM(json.dumps({"required_personas": [], "over_inclusive": False, "over_inclusive_note": None}))
    agent = ProductUnderstandingAgent(llm_client=fake)

    result = agent.compute_required_personas(
        "Bump the pinned `requests` dependency from 2.31.0 to 2.32.3; no API or behaviour change.",
        product_profile=_DEP_BUMP_PROFILE,
        mirrored_docs=[],
        repo_profile="Python service. Dependencies pinned in pyproject.toml.",
    )

    assert result == {
        "required_personas": [], "over_inclusive": False, "over_inclusive_note": None,
        "brief": None, "brief_error": "the model returned no brief",
        "terms": [], "terms_error": "the model returned no terms",
        "constraints": [], "constraints_error": "the model returned no constraints",
        "ux_intent": [], "ux_intent_error": "the model returned no ux_intent",
        "stage_path": [], "stage_path_error": "the model returned no stage_path",
        "suggested_kind": None, "suggested_kind_reason": None, "kind_suggestion_error": None,
    }
    assert result["required_personas"] == []  # explicit list, not None
    assert isinstance(result["required_personas"], list)


def test_ambiguous_feature_is_over_inclusive_and_a_superset_of_the_minimum():
    """Criterion 2: an ambiguous description (plausibly UI *and* billing) yields a set
    that is a **superset** of the minimal correct answer, flags itself over-inclusive,
    and names the marginal personas. Assert superset, not equality."""
    model_set = [
        {"persona": "product_manager", "reason": "scopes the billing change", "confidence_note": "clear"},
        {"persona": "ux_designer", "reason": "the checkout screen may change", "confidence_note": "marginal — description does not confirm a UI change"},
        {"persona": "business_stakeholder", "reason": "pricing-adjacent", "confidence_note": "marginal"},
        {"persona": "qa_test_owner", "reason": "payment paths need a test plan", "confidence_note": "clear"},
    ]
    fake = _FakeLLM(json.dumps({
        "required_personas": model_set,
        "over_inclusive": True,
        "over_inclusive_note": "ux_designer and business_stakeholder are the marginal calls",
    }))
    agent = ProductUnderstandingAgent(llm_client=fake)

    result = agent.compute_required_personas(
        "Add a discount code field near the payment step.",
        product_profile=_DEP_BUMP_PROFILE,
        mirrored_docs=[{"title": "Checkout flow", "body": "..."}],
        repo_profile="Billing service + React SPA.",
    )

    returned = {e["persona"] for e in result["required_personas"]}
    minimal_correct = {"product_manager"}  # the one persona this feature unambiguously needs
    assert minimal_correct <= returned  # superset, not equality
    assert result["over_inclusive"] is True
    assert "ux_designer" in result["over_inclusive_note"]
    # reasons are carried through, not flattened
    assert all(e["reason"] for e in result["required_personas"])


def test_computation_never_touches_the_code_index():
    """Criterion 3: the pass reads documents only — the codebase-map accessor is never
    constructed or called during the computation."""
    sentinel = Mock(side_effect=AssertionError("CodebaseMap must not be touched by compute_required_personas"))
    fake = _FakeLLM(json.dumps({"required_personas": [{"persona": "tech_lead", "reason": "x", "confidence_note": "clear"}], "over_inclusive": False}))
    agent = ProductUnderstandingAgent(llm_client=fake, map_path=None)

    orig = pu.CodebaseMap
    pu.CodebaseMap = sentinel
    try:
        agent.compute_required_personas(
            "Refactor the internal logging helper.",
            product_profile=_DEP_BUMP_PROFILE,
            mirrored_docs=[],
            repo_profile="svc",
        )
    finally:
        pu.CodebaseMap = orig

    assert sentinel.call_count == 0
    # the prompt carried the documents, not a code index
    _system, user = fake.calls[0]
    assert "codebase-map" not in user
    assert "Repo profile" in user


def test_out_of_vocabulary_persona_is_dropped_and_logged(monkeypatch):
    """Criterion 4: a persona outside the closed vocabulary, injected into the model's
    response, is dropped and a warning is emitted; the returned set is legal values
    only."""
    fake = _FakeLLM(json.dumps({
        "required_personas": [
            {"persona": "product_manager", "reason": "owns the spec", "confidence_note": "clear"},
            {"persona": "release_wizard", "reason": "hallucinated role", "confidence_note": "clear"},
        ],
        "over_inclusive": False,
    }))
    agent = ProductUnderstandingAgent(llm_client=fake)

    warnings = []
    real_warning = pu.logger.warning
    monkeypatch.setattr(pu.logger, "warning", lambda msg, *a, **k: (warnings.append(msg % a if a else msg), real_warning(msg, *a, **k)))

    result = agent.compute_required_personas(
        "Ship the new spec.", product_profile=_DEP_BUMP_PROFILE, mirrored_docs=[], repo_profile="svc",
    )

    assert [e["persona"] for e in result["required_personas"]] == ["product_manager"]
    assert all(e["persona"] in pu.REQUIRED_PERSONA_VOCABULARY for e in result["required_personas"])
    dropped = " ".join(warnings)
    assert "release_wizard" in dropped
    assert "vocabulary" in dropped.lower()


def test_running_the_computation_opens_no_approval(monkeypatch):
    """Criterion 5: nothing in this pass opens a gate — it makes no `create_approval`
    call on either backend, and no database call at all."""
    import agent_monitoring.db as mdb

    boom = Mock(side_effect=AssertionError("compute_required_personas must not create an approval"))
    monkeypatch.setattr(mdb, "create_approval", boom, raising=False)
    monkeypatch.setattr(mdb, "get_connection", Mock(side_effect=AssertionError("compute_required_personas must not open a DB connection")), raising=False)

    fake = _FakeLLM(json.dumps({"required_personas": [{"persona": "qa_test_owner", "reason": "x", "confidence_note": "clear"}], "over_inclusive": False}))
    agent = ProductUnderstandingAgent(llm_client=fake)

    result = agent.compute_required_personas(
        "Add a test plan gate.", product_profile=_DEP_BUMP_PROFILE, mirrored_docs=[], repo_profile="svc",
    )
    assert boom.call_count == 0
    assert result["required_personas"][0]["persona"] == "qa_test_owner"


def test_malformed_json_degrades_to_an_empty_set():
    """A non-JSON response degrades to a legal empty set rather than raising — the
    empty set is always a valid answer."""
    fake = _FakeLLM("I think you should ask the product manager and maybe QA.")
    agent = ProductUnderstandingAgent(llm_client=fake)
    result = agent.compute_required_personas("x", product_profile={}, mirrored_docs=[], repo_profile="")
    assert result == {
        "required_personas": [], "over_inclusive": False, "over_inclusive_note": None,
        "brief": None, "brief_error": None, "terms": [], "terms_error": None,
        "constraints": [], "constraints_error": None, "ux_intent": [], "ux_intent_error": None,
        "stage_path": [], "stage_path_error": None,
        "suggested_kind": None, "suggested_kind_reason": None, "kind_suggestion_error": None,
    }


def test_missing_llm_client_is_a_loud_error():
    agent = ProductUnderstandingAgent()  # no client
    with pytest.raises(ValueError, match="LLMClient"):
        agent.compute_required_personas("x", product_profile={}, mirrored_docs=[], repo_profile="")
