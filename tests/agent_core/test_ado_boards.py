import pytest

from agent_core.integrations import ado_boards


# Anonymized fixture, shaped like a real `GET .../_apis/wit/workitems/{id}?$expand=all`
# response (phase-2/03 task 01, step 5).
ADO_WORK_ITEM_FIXTURE = {
    "id": 412,
    "fields": {
        "System.Title": "Add CSV export to the billing report",
        "System.Description": "<div>Finance needs to export the monthly billing report as CSV.</div>",
        "System.Tags": "billing; reporting",
        "Microsoft.VSTS.Common.AcceptanceCriteria": (
            "<div>- Export button appears on the billing report page<br>"
            "- CSV includes every column shown in the UI table<br>"
            "- Export respects the currently applied date filter</div>"
        ),
    },
}


class _FakeResponse:
    def __init__(self, json_data, status_code=200, text=""):
        self._json_data = json_data
        self.status_code = status_code
        self.text = text or str(json_data)

    def json(self):
        return self._json_data


def test_get_ticket_round_trips_from_url(monkeypatch):
    captured = {}

    def fake_get(url, headers=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        return _FakeResponse(ADO_WORK_ITEM_FIXTURE)

    monkeypatch.setattr(ado_boards.requests, "get", fake_get)
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = ado_boards.get_ticket(
        "https://dev.azure.com/acme/Billing/_workitems/edit/412"
    )

    assert ticket.id == "412"
    assert ticket.key == "412"
    assert ticket.title == "Add CSV export to the billing report"
    assert "CSV" in ticket.body
    assert ticket.labels == ["billing", "reporting"]
    assert ticket.url == "https://dev.azure.com/acme/Billing/_workitems/edit/412"
    assert ticket.provider == "ado"
    assert ticket.raw == ADO_WORK_ITEM_FIXTURE
    assert "412" in captured["url"] and "acme" in captured["url"] and "Billing" in captured["url"]
    assert captured["headers"]["Authorization"].startswith("Basic ")


def test_get_ticket_accepts_bare_id_with_org_project(monkeypatch):
    monkeypatch.setattr(
        ado_boards.requests, "get", lambda url, headers=None, timeout=None: _FakeResponse(ADO_WORK_ITEM_FIXTURE)
    )
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = ado_boards.get_ticket("412", organization="acme", project="Billing")

    assert ticket.key == "412"


def test_get_ticket_bare_id_without_org_project_raises(monkeypatch):
    monkeypatch.delenv("ADO_ORGANIZATION", raising=False)
    monkeypatch.delenv("ADO_PROJECT", raising=False)

    with pytest.raises(ValueError):
        ado_boards.get_ticket("412")


def test_acceptance_criteria_normalize_to_a_list(monkeypatch):
    monkeypatch.setattr(
        ado_boards.requests, "get", lambda url, headers=None, timeout=None: _FakeResponse(ADO_WORK_ITEM_FIXTURE)
    )
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = ado_boards.get_ticket("412", organization="acme", project="Billing")

    assert ticket.acceptance_criteria == [
        "Export button appears on the billing report page",
        "CSV includes every column shown in the UI table",
        "Export respects the currently applied date filter",
    ]


def test_get_ticket_missing_pat_raises(monkeypatch):
    monkeypatch.delenv("ADO_PAT", raising=False)

    with pytest.raises(RuntimeError):
        ado_boards.get_ticket("412", organization="acme", project="Billing")


def test_get_ticket_http_error_raises(monkeypatch):
    monkeypatch.setattr(
        ado_boards.requests,
        "get",
        lambda url, headers=None, timeout=None: _FakeResponse({}, status_code=404, text="not found"),
    )
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    with pytest.raises(RuntimeError):
        ado_boards.get_ticket("412", organization="acme", project="Billing")


def test_post_spec_posts_marked_comment(monkeypatch):
    from agent_core.models.ticket import Ticket

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeResponse({}, status_code=200)

    monkeypatch.setattr(ado_boards.requests, "post", fake_post)
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = Ticket(
        id="412", key="412", title="x",
        url="https://dev.azure.com/acme/Billing/_workitems/edit/412", provider="ado",
    )
    ado_boards.post_spec(ticket, "# Spec Plan\n\nDo the thing.")

    assert "412/comments" in captured["url"] and "acme" in captured["url"] and "Billing" in captured["url"]
    assert captured["headers"]["Authorization"].startswith("Basic ")
    assert ado_boards.AGENT_COMMENT_MARKER in captured["json"]["text"]
    assert "Do the thing." in captured["json"]["text"]
    assert "thin ticket" not in captured["json"]["text"]


def test_post_spec_thin_note_prepended(monkeypatch):
    from agent_core.models.ticket import Ticket

    captured = {}
    monkeypatch.setattr(
        ado_boards.requests,
        "post",
        lambda url, headers=None, json=None, timeout=None: captured.update(json=json) or _FakeResponse({}, 200),
    )
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = Ticket(
        id="412", key="412", title="x",
        url="https://dev.azure.com/acme/Billing/_workitems/edit/412", provider="ado",
    )
    ado_boards.post_spec(ticket, "# Spec Plan", thin=True)

    assert "thin ticket" in captured["json"]["text"]


def test_post_spec_http_error_raises(monkeypatch):
    from agent_core.models.ticket import Ticket

    monkeypatch.setattr(
        ado_boards.requests,
        "post",
        lambda url, headers=None, json=None, timeout=None: _FakeResponse({}, status_code=403, text="forbidden"),
    )
    monkeypatch.setenv("ADO_PAT", "fake-pat")

    ticket = Ticket(
        id="412", key="412", title="x",
        url="https://dev.azure.com/acme/Billing/_workitems/edit/412", provider="ado",
    )
    with pytest.raises(RuntimeError):
        ado_boards.post_spec(ticket, "# Spec Plan")


def test_ticket_is_thin_flag():
    from agent_core.models.ticket import Ticket

    thin = Ticket(id="1", key="1", title="x", body="too short", url="https://example.com", provider="ado")
    assert thin.is_thin is True

    rich = Ticket(
        id="2",
        key="2",
        title="y",
        body="A" * 41,
        acceptance_criteria=[],
        url="https://example.com",
        provider="ado",
    )
    assert rich.is_thin is False

    thin_but_has_criteria = Ticket(
        id="3",
        key="3",
        title="z",
        body="short",
        acceptance_criteria=["one criterion"],
        url="https://example.com",
        provider="ado",
    )
    assert thin_but_has_criteria.is_thin is False
