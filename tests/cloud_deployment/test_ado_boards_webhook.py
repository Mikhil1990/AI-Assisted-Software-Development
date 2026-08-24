import json
import sys
from pathlib import Path

import pytest

# `cloud_deployment` is a separate uv-managed package (its own pyproject.toml, not part of
# the main dev install — see cloud_deployment/README.md) whose `agent_serverless` module
# expects to be run from inside that directory. Add it to sys.path so this test can import
# it from the main test suite without requiring a second `uv pip install -e .`.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cloud_deployment"))

from agent_serverless.adapters import ado_boards_webhook as webhook_module  # noqa: E402
from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler  # noqa: E402

from agent_core.models.tenant import TenantConfig  # noqa: E402
from agent_core.models.ticket import Ticket  # noqa: E402
from agent_core.tenant_registry import TenantRegistry  # noqa: E402

SECRET = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="


def _registry():
    registry = TenantRegistry(registry_path=Path("/nonexistent-for-tests.json"))
    registry._tenants = [
        TenantConfig(
            tenant_id="tenant-demo",
            ado_organization="your-org",
            ado_project="eShop",
        )
    ]
    return registry


def _payload(new_state="Ready for Spec", event_type="workitem.updated", work_item_id=412, project="eShop"):
    return json.dumps(
        {
            "eventType": event_type,
            "resource": {
                "workItemId": work_item_id,
                "fields": {"System.State": {"oldValue": "Doing", "newValue": new_state}},
                "revision": {"fields": {"System.TeamProject": project}},
            },
        }
    ).encode("utf-8")


def _handler(monkeypatch, ticket=None, enqueue_calls=None):
    if ticket is not None:
        monkeypatch.setattr(webhook_module, "get_ticket", lambda *a, **k: ticket)
    if enqueue_calls is not None:

        def fake_enqueue_job(action, argv, org_id=None, **kwargs):
            enqueue_calls.append({"action": action, "argv": argv, "org_id": org_id})
            return "job-123"

        import agent_core.orchestrator as orchestrator_module

        monkeypatch.setattr(orchestrator_module, "enqueue_job", fake_enqueue_job)
    return AdoBoardsWebhookHandler(webhook_secret=SECRET, tenant_registry=_registry())


def _ticket(body="Finance needs a CSV export.", acceptance_criteria=None):
    return Ticket(
        id="412",
        key="412",
        title="Add CSV export",
        body=body,
        acceptance_criteria=acceptance_criteria or [],
        labels=[],
        url="https://dev.azure.com/your-org/eShop/_workitems/edit/412",
        provider="ado",
        raw={},
    )


def test_invalid_signature_rejected_before_parsing(monkeypatch):
    calls = []
    monkeypatch.setattr(webhook_module, "get_ticket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("body was parsed")))
    handler = _handler(monkeypatch, enqueue_calls=calls)

    result = handler.handle_request(_payload(), "Basic invalid")

    assert result["status"] == "error"
    assert "signature" in result["message"].lower()
    assert calls == []


def test_non_trigger_event_ignored(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, ticket=_ticket(), enqueue_calls=calls)

    result = handler.handle_request(_payload(new_state="Doing"), SECRET)

    assert result["status"] == "ignored"
    assert calls == []


def test_trigger_transition_enqueues_exactly_one_job(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, ticket=_ticket(), enqueue_calls=calls)

    result = handler.handle_request(_payload(new_state="Ready for Spec"), SECRET)

    assert result["status"] == "success"
    assert len(calls) == 1
    assert calls[0]["action"] == "plan"
    assert calls[0]["org_id"] == "tenant-demo"


def test_thin_ticket_still_enqueues_with_low_confidence_signal(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, ticket=_ticket(body="", acceptance_criteria=[]), enqueue_calls=calls)

    result = handler.handle_request(_payload(), SECRET)

    assert result["status"] == "success"
    assert result["details"]["is_thin"] is True
    assert len(calls) == 1
    request_text = calls[0]["argv"][calls[0]["argv"].index("--request") + 1]
    assert "low-confidence" in request_text


def test_no_provider_specific_field_reaches_argv(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, ticket=_ticket(), enqueue_calls=calls)

    handler.handle_request(_payload(), SECRET)

    request_text = calls[0]["argv"][calls[0]["argv"].index("--request") + 1]
    assert "System.State" not in request_text
    assert "System.TeamProject" not in request_text
    assert "workItemId" not in request_text


def test_simulator_reproduces_full_path_offline():
    from agent_serverless import local_runner

    # Should run through signature validation, filtering, and tenant lookup without
    # raising, even with no live ADO board reachable (get_ticket fails, handled gracefully).
    local_runner.simulate_ado_webhook()
