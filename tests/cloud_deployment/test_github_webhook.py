import argparse
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "cloud_deployment"))

from agent_serverless.adapters import azure_functions as gh_module  # noqa: E402
from agent_serverless.adapters.azure_functions import GitHubWebhookHandler  # noqa: E402

from agent_core.models.tenant import TenantConfig  # noqa: E402
from agent_core.tenant_registry import TenantRegistry  # noqa: E402

SECRET = "super-secret-webhook-key"


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def _registry():
    registry = TenantRegistry(registry_path=Path("/nonexistent-for-tests.json"))
    registry._tenants = [
        TenantConfig(
            tenant_id="tenant-demo",
            deployment_model="B",
            repos=["octo/hello"],
            codebase_map_uri="s3://x/codebase-map.json",
            constitution_uri="s3://x/rules.md",
        )
    ]
    return registry


def _handler(monkeypatch, enqueue_calls):
    def fake_enqueue_webhook_job(action, argv, *, org_id):
        enqueue_calls.append({"action": action, "argv": argv, "org_id": org_id})
        return "job-123"

    monkeypatch.setattr(gh_module, "enqueue_webhook_job", fake_enqueue_webhook_job)

    # Any enrichment DB access in the request path is a bug — make it explode.
    import agent_monitoring.db as monitoring_db

    for name in ("get_connection", "find_repo_connections_by_remote_url", "record_repo_connection_push_seen"):
        monkeypatch.setattr(
            monitoring_db, name,
            lambda *a, **k: (_ for _ in ()).throw(AssertionError(f"{name} called in the request path")),
            raising=False,
        )
    return GitHubWebhookHandler(webhook_secret=SECRET, fireworks_api_key="x", tenant_registry=_registry())


def _pr_payload():
    return json.dumps({
        "action": "opened",
        "pull_request": {"number": 7},
        "repository": {"full_name": "octo/hello"},
    }).encode("utf-8")


def _push_payload():
    return json.dumps({
        "ref": "refs/heads/main",
        "commits": [{"id": "abc"}],
        "repository": {"full_name": "octo/hello"},
    }).encode("utf-8")


def test_pr_opened_enqueues_impact_pr_without_io(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, calls)
    body = _pr_payload()

    result = handler.handle_request(body, _sign(body))

    assert result["status"] == "success"
    assert len(calls) == 1
    assert calls[0]["action"] == "impact-pr"
    assert calls[0]["org_id"] == "tenant-demo"
    assert calls[0]["argv"][calls[0]["argv"].index("--pr") + 1] == "7"


def test_push_enqueues_single_reindex_push_under_sentinel(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, calls)
    body = _push_payload()

    result = handler.handle_request(body, _sign(body))

    assert result["status"] == "success"
    assert calls == [{
        "action": "reindex-push",
        "argv": ["--repo-full-name", "octo/hello"],
        "org_id": "_webhook",
    }]


def test_push_returns_fast_when_lookup_would_hang(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, calls)
    # even if the (now worker-side) lookup were reachable and slow, the request path
    # must not wait on it — it never calls it at all.
    monkeypatch.setattr(gh_module, "enqueue_webhook_job", lambda *a, **k: "job-x")
    body = _push_payload()

    start = time.monotonic()
    handler.handle_request(body, _sign(body))
    assert time.monotonic() - start < 1.0


def test_invalid_signature_rejected_before_enqueue(monkeypatch):
    calls = []
    handler = _handler(monkeypatch, calls)
    body = _pr_payload()

    result = handler.handle_request(body, "sha256=deadbeef")

    assert result["status"] == "error"
    assert calls == []


def test_reindex_push_no_match_exits_zero(monkeypatch, capsys):
    from agent_core import cli

    conn = type('C', (), {'close': lambda self: None})()
    monkeypatch.setattr(cli.monitoring_db, "get_connection", lambda: conn)
    monkeypatch.setattr(cli.monitoring_db, "find_repo_connections_by_remote_url", lambda c, urls: [])

    rc = cli.cmd_reindex_push(argparse.Namespace(repo_full_name="octo/none"))

    assert rc == 0
    assert "nothing to reindex" in capsys.readouterr().out


def test_reindex_push_fans_out_per_connection(monkeypatch):
    from agent_core import cli

    conn = type('C', (), {'close': lambda self: None})()
    created = []
    monkeypatch.setattr(cli.monitoring_db, "get_connection", lambda: conn)
    monkeypatch.setattr(
        cli.monitoring_db, "find_repo_connections_by_remote_url",
        lambda c, urls: [
            {"org_id": "o1", "id": "c1", "remote_url": "https://github.com/octo/hello", "execution_mode": "hosted"},
            {"org_id": "o2", "id": "c2", "remote_url": "https://github.com/octo/hello", "execution_mode": "hosted"},
        ],
    )
    stamped = []
    monkeypatch.setattr(cli.monitoring_db, "record_repo_connection_push_seen", lambda c, o, i: stamped.append((o, i)))
    monkeypatch.setattr(cli.monitoring_db, "list_jobs", lambda *a, **k: [])
    monkeypatch.setattr(cli.monitoring_db, "create_job", lambda *a, **k: created.append((a, k)) or f"job-{len(created)}")
    monkeypatch.setattr(cli.monitoring_db, "update_repo_connection_onboarding_state", lambda c, o, cid, state: True)

    rc = cli.cmd_reindex_push(argparse.Namespace(repo_full_name="octo/hello"))

    assert rc == 0
    assert stamped == [("o1", "c1"), ("o2", "c2")]
    assert len(created) == 2
    assert all(k["action"] == "onboard-repo" for _, k in created)


class _FakeTicket:
    title = "Add CSV export"
    body = "Finance needs a CSV export."
    acceptance_criteria = ["exports all columns"]
    labels: list = []
    url = "https://dev.azure.com/your-org/eShop/_workitems/edit/412"
    provider = "ado"
    key = "412"
    is_thin = False


def test_ticket_to_request_text_carries_thin_prefix():
    from agent_core import cli

    text = cli._ticket_to_request_text(_FakeTicket())
    assert "Add CSV export" in text and "exports all columns" in text
    assert not text.startswith("[low-confidence:")

    _FakeTicket.is_thin = True
    try:
        assert cli._ticket_to_request_text(_FakeTicket()).startswith("[low-confidence:")
    finally:
        _FakeTicket.is_thin = False


def test_plan_from_ticket_requires_ticket_key(tmp_path):
    from agent_core import cli

    ns = argparse.Namespace(
        repo_path=str(tmp_path), from_ticket=True, ticket_key=None,
        ticket_provider="ado", request=None, request_file=None,
        ado_organization=None, ado_project=None, ticket_url=None, ticket_thin=False,
    )
    assert cli.cmd_plan(ns) == 1
