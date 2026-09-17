import json
import sys
import time
from pathlib import Path

# `cloud_deployment` is a separate uv-managed package (its own pyproject.toml, not part of
# the main dev install — see cloud_deployment/README.md) whose `agent_serverless` module
# expects to be run from inside that directory. Add it to sys.path so this test can import
# it from the main test suite without requiring a second `uv pip install -e .`.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cloud_deployment"))

from agent_serverless.adapters import ado_boards_webhook as webhook_module  # noqa: E402
from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler  # noqa: E402

from agent_core.models.tenant import TenantConfig  # noqa: E402
from agent_core.tenant_registry import TenantRegistry  # noqa: E402

SECRET = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="


def _registry():
    registry = TenantRegistry(registry_path=Path("/nonexistent-for-tests.json"))
    registry._tenants = [
        TenantConfig(
            tenant_id="tenant-demo",
            ado_organization="your-org",
            ado_project="eShop",
            # unit R19 tasks/05 (VD11): `plan` now clones through a repo connection —
            # exactly one connected repo lets the webhook resolve which one.
            repo_connection_ids=["conn-demo"],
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


def _handler(monkeypatch, enqueue_calls=None):
    if enqueue_calls is not None:

        def fake_enqueue_webhook_job(action, argv, *, org_id):
            enqueue_calls.append({"action": action, "argv": argv, "org_id": org_id})
            return "job-123"

        monkeypatch.setattr(webhook_module, "enqueue_webhook_job", fake_enqueue_webhook_job)
    return AdoBoardsWebhookHandler(webhook_secret=SECRET, tenant_registry=_registry())


def test_invalid_signature_rejected_before_enqueue(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, enqueue_calls=calls)

    result = handler.handle_request(_payload(), "Basic invalid")

    assert result["status"] == "error"
    assert "signature" in result["message"].lower()
    assert calls == []


def test_non_trigger_event_ignored(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, enqueue_calls=calls)

    result = handler.handle_request(_payload(new_state="Doing"), SECRET)

    assert result["status"] == "ignored"
    assert calls == []


def test_trigger_transition_enqueues_reference_only(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, enqueue_calls=calls)

    result = handler.handle_request(_payload(new_state="Ready for Spec"), SECRET)

    assert result["status"] == "success"
    assert len(calls) == 1
    call = calls[0]
    assert call["action"] == "plan"
    assert call["org_id"] == "tenant-demo"
    assert "--from-ticket" in call["argv"]
    assert call["argv"][call["argv"].index("--ticket-key") + 1] == "412"
    assert call["argv"][call["argv"].index("--ado-project") + 1] == "eShop"
    # The ticket body is never fetched or embedded in the request path.
    assert "--request" not in call["argv"]


def test_get_ticket_is_never_called_in_the_request_path(monkeypatch):
    import agent_core.integrations.ado_boards as ado_boards

    monkeypatch.setattr(
        ado_boards,
        "get_ticket",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("get_ticket ran in the request path")),
    )
    calls = []
    handler = _handler(monkeypatch, enqueue_calls=calls)

    result = handler.handle_request(_payload(), SECRET)

    assert result["status"] == "success"
    assert len(calls) == 1


def test_returns_fast_when_get_ticket_would_hang(monkeypatch):
    import agent_core.integrations.ado_boards as ado_boards

    monkeypatch.setattr(ado_boards, "get_ticket", lambda *a, **k: time.sleep(30))
    handler = _handler(monkeypatch, enqueue_calls=[])

    start = time.monotonic()
    result = handler.handle_request(_payload(), SECRET)
    elapsed = time.monotonic() - start

    assert result["status"] == "success"
    assert elapsed < 1.0


def test_no_provider_specific_field_reaches_argv(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, enqueue_calls=calls)

    handler.handle_request(_payload(), SECRET)

    argv_text = " ".join(calls[0]["argv"])
    assert "System.State" not in argv_text
    assert "System.TeamProject" not in argv_text
    assert "workItemId" not in argv_text


def test_simulator_reproduces_full_path_offline(monkeypatch):
    from agent_serverless import local_runner

    monkeypatch.setattr(webhook_module, "enqueue_webhook_job", lambda *a, **k: "job-sim")

    # Should run through signature validation, filtering, tenant lookup, and the enqueue
    # call without raising, with no live ADO board reachable — no `get_ticket` in the path.
    local_runner.simulate_ado_webhook()
