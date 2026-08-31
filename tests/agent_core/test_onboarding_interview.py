"""Unit D6 tasks/02 (ADR 0071 §2, VD1) — the interview validates every model answer
against the loaded ontology before persisting. Only the one test the Evaluation
Criteria name for this behavior ships here (K7): an unknown `field_key` is rejected and
never reaches the persistence hook.
"""

import json

from agent_core.ontology import load_ontology
from agent_core.onboarding_interview import OnboardingInterview


class _StubLLMClient:
    """Returns one valid answer and one answer for a field_key the ontology has never
    heard of, in a single turn, then nothing more (so the loop terminates)."""

    def __init__(self):
        self.calls = 0

    def call(self, system: str, user: str) -> str:
        self.calls += 1
        if self.calls == 1:
            return json.dumps(
                {
                    "answers": [
                        {"field_key": "product_name", "value": "Acme Widgets", "unknown": False},
                        {"field_key": "totally_made_up_field", "value": "x", "unknown": False},
                    ]
                }
            )
        return json.dumps({"answers": []})


def test_unknown_field_key_is_rejected_and_not_persisted():
    ontology = load_ontology()
    client = _StubLLMClient()
    interview = OnboardingInterview(client, ontology)
    reported = []

    stats = interview.run(
        existing_answers={},
        detected={},
        report_answer=lambda field_key, value, produced_by: reported.append((field_key, value, produced_by)),
    )

    reported_keys = {field_key for field_key, _, _ in reported}
    assert "product_name" in reported_keys
    assert "totally_made_up_field" not in reported_keys
    assert stats["rejected_unknown_field"] == 1
    assert stats["answered"] == 1
