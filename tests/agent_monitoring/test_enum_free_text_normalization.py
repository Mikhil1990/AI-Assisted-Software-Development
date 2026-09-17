"""ADR 0148 / ADR 0150 — free-text ("Other") answers to enum-backed interview questions
always have somewhere to land.

ADR 0148: every asked enum field has an `"other"` member, so a typed answer is never a 422.
ADR 0150: matching a typed answer to an option is one small LLM call; an exact code or
label skips the call, and a no-match or a model failure lands on `"other"`. The model is
faked here — these tests pin the wiring, not the model's judgement.
"""

import pytest

from agent_core import enum_answer_match
from agent_core.ontology import load_ontology
from agent_core.ontology.loader import Field
from agent_monitoring.api._helpers import _normalize_enum_free_text, ingest_profile_answer

_V3 = load_ontology(version=3)

# ADR 0149 (unit R19) deleted `deployment_model` — the one v3 field with no `"other"`
# value (a connect-flow-written field, never asked — ADR 0148's exception). Every
# remaining enum field in v3 now carries `"other"`, so the no-"other" shape this test
# pins is built directly rather than read off the live ontology.
_NO_OTHER_FIELD = Field(
    key="no_other_test_field", label="Test", question="?", type="enum",
    required=True, consumed_by="test", enum_values=["a", "b"], asked=False,
)


class _FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def call(self, system_prompt, user_content):
        self.calls.append(user_content)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def fake_model(monkeypatch):
    def install(reply):
        client = _FakeClient(reply)
        monkeypatch.setattr(enum_answer_match, "_resolve_client", lambda: client)
        return client

    return install


def test_model_pick_is_stored_and_sees_the_options(fake_model):
    client = fake_model('{"value": "datadog"}')
    field = _V3.field("observability_provider")
    assert _normalize_enum_free_text(field, "Datadog on Azure") == "datadog"
    assert "Datadog on Azure" in client.calls[0] and "app_insights" in client.calls[0]


def test_no_match_or_model_failure_lands_on_other(fake_model):
    fake_model('{"value": "other"}')
    for key, text in [
        ("observability_provider", "Grafana against our own Loki"),
        ("ticketing_system", "we track work in a spreadsheet"),
        ("notification_channel", "pager on my phone"),
    ]:
        assert _normalize_enum_free_text(_V3.field(key), text) == "other"

    for reply in ('{"value": "grafana"}', "not json", RuntimeError("down")):
        fake_model(reply)
        assert _normalize_enum_free_text(_V3.field("ticketing_system"), "a spreadsheet") == "other"


def test_field_with_no_other_still_raises_the_friendly_valueerror(fake_model):
    """The friendly-422 path stays for fields without `"other"` (the connect-flow-written
    enums, `asked: false`)."""
    fake_model('{"value": "other"}')
    with pytest.raises(ValueError, match="doesn't match one of the options"):
        _normalize_enum_free_text(_NO_OTHER_FIELD, "in our infrastructure which is gcp cloud")


def test_exact_code_or_label_skips_the_model(fake_model):
    client = fake_model(RuntimeError("must not be called"))
    field = _V3.field("ticketing_system")
    label = (field.option_labels or {}).get("jira", "jira")
    assert _normalize_enum_free_text(field, "JIRA") == "jira"
    assert _normalize_enum_free_text(field, f"  {label} ") == "jira"
    assert client.calls == []


def test_ingest_profile_answer_stores_typed_text_without_error(client, fake_model):
    """End to end through the storage path an interview answer takes."""
    _tc, db_path = client
    from agent_monitoring import db

    conn = db.get_connection(db_path)
    try:
        profile = db.create_product_profile(
            conn, "local", id="pp-148", name="P", ontology_version=3
        )
        fake_model('{"value": "gcp_error_reporting"}')
        row = ingest_profile_answer(
            conn, "local",
            product_profile_id=profile["id"],
            field_key="observability_provider",
            value="Cloud Logging",
            produced_by="interview",
        )
        assert row["value_json"] == '"gcp_error_reporting"'
        assert "warning" not in row

        fake_model('{"value": "other"}')
        row = ingest_profile_answer(
            conn, "local",
            product_profile_id=profile["id"],
            field_key="notification_channel",
            value="text me, whatever we end up with",
            produced_by="interview",
        )
        assert row["value_json"] == '"other"'
        assert row["warning"]
    finally:
        conn.close()
