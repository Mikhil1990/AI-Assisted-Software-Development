"""Unit U3 tasks/03 (ADR 0140 §2/§4, VD11) — the AI-led interview validates every model
proposal/question against the loaded v3 ontology before returning it. Only the one test
the Evaluation Criteria name for this behavior ships here (K7): a proposal for a
`fact_key` the v3 ontology has never heard of is rejected and never reaches the
caller.

Updated from unit D6's original assertion (`OnboardingInterview.run`, the fixed
questionnaire loop) to match the AI-led interview's replacement API
(`run_repo_pass`) — the fixed-questionnaire class this test exercised no longer
exists (unit U3 tasks/03 rewrote `onboarding_interview.py`).
"""

import json

from agent_core.ontology import load_ontology
from agent_core.onboarding_interview import run_repo_pass


class _StubLLMClient:
    """Returns one valid proposal and one proposal for a fact_key the ontology has
    never heard of, in a single turn, then nothing more (so the loop terminates)."""

    def __init__(self):
        self.calls = 0

    def call(self, system: str, user: str) -> str:
        self.calls += 1
        if self.calls == 1:
            return json.dumps(
                {
                    "proposals": [
                        {"fact_key": "product_name", "value": "Acme Widgets", "evidence": "README title"},
                        {"fact_key": "totally_made_up_field", "value": "x", "evidence": "nowhere"},
                    ],
                    "questions": [],
                }
            )
        return json.dumps({"proposals": [], "questions": []})


def test_unknown_fact_key_is_rejected_and_not_returned():
    ontology = load_ontology(version=3)
    client = _StubLLMClient()

    result = run_repo_pass(
        client, ontology,
        {"repo_connection_id": "r1", "remote_url": "https://example/r1", "detected": {},
         "readmes": [], "config_file_names": [], "folders": []},
        existing_answers={},
    )

    proposed_keys = {p["fact_key"] for p in result.proposals}
    assert "product_name" in proposed_keys
    assert "totally_made_up_field" not in proposed_keys
    assert result.stats["rejected_unknown_fact_key"] == 1
    assert result.stats["proposed"] == 1
