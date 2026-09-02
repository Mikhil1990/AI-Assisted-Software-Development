"""A6 read-only-by-construction boundary (spec phase-3/06, ADR 0068) — every observability
adapter must never reference a mutation-verb-shaped method name, mirroring Track C's own
`test_cloud_query_readonly.py`. Extended one file per task (01: azure_monitor.py; 02:
cloudwatch.py; 03: gcp_errors.py; 04: supabase_logs.py — final, all four adapters).

`tasks/04` also extends the check with a SQL-statement mutation pattern (`INSERT INTO`,
`UPDATE … SET`, `DELETE FROM`, `DROP`, `TRUNCATE`, `ALTER TABLE`, `GRANT`, `REVOKE`) alongside
the Python method-name verbs, since the Supabase adapter issues raw SQL rather than SDK method
calls. The SQL pattern is statement-shaped so it does not trip on the prose "no write/delete/
update method" comments the SDK adapters carry.
"""

import json
import re
from pathlib import Path

import pytest

from agent_core.integrations import observability
from agent_core.integrations.observability.azure_monitor import _map_response
from agent_core.integrations.observability.base import ObservabilitySignal
from agent_core.models.tenant import AzureEnvironment, TenantEnvironment

_INTEGRATIONS = Path(observability.__file__).parent
_ADAPTER_MODULES = [
    _INTEGRATIONS / "azure_monitor.py",
    _INTEGRATIONS / "cloudwatch.py",
    _INTEGRATIONS / "gcp_errors.py",
    _INTEGRATIONS / "supabase_logs.py",
]

# Method-name-shaped mutation verbs (verb + underscore) — matches `create_bucket`,
# `delete_stack`, `begin_create_or_update`, `start_instances`, etc., without tripping on the
# word "create" in prose. Same pattern as Track C's test_cloud_query_readonly.py.
_MUTATION_RE = re.compile(
    r"\b(create|update|delete|put|begin|modify|start|stop|terminate|remove|patch)_"
)

# tasks/04: raw-SQL mutation statements — the Supabase adapter issues SQL, not SDK method
# calls. Statement-shaped so it does not match the prose "no write/delete/update method"
# comments the SDK adapters carry.
_SQL_MUTATION_RE = re.compile(
    r"\b(insert\s+into|update\s+\S+\s+set|delete\s+from|drop\s+(table|database|schema)"
    r"|truncate\s+table|alter\s+table|grant\s+|revoke\s+)",
    re.IGNORECASE,
)

_FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "observability"
_FIXTURE = json.loads(
    (_FIXTURES_DIR / "azure" / "sample_query_result.json").read_text(encoding="utf-8")
)
_AWS_FIXTURE = json.loads(
    (_FIXTURES_DIR / "aws" / "sample_query_result.json").read_text(encoding="utf-8")
)
_GCP_FIXTURE = json.loads(
    (_FIXTURES_DIR / "gcp" / "sample_query_result.json").read_text(encoding="utf-8")
)
_SUPABASE_FIXTURE = json.loads(
    (_FIXTURES_DIR / "supabase" / "sample_query_result.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("path", _ADAPTER_MODULES, ids=lambda p: p.name)
def test_adapter_module_references_no_mutation_verb(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _MUTATION_RE.search(line)
    ]
    assert not hits, f"{path.name} references a mutation verb: {hits}"


@pytest.mark.parametrize("path", _ADAPTER_MODULES, ids=lambda p: p.name)
def test_adapter_module_references_no_sql_mutation_statement(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _SQL_MUTATION_RE.search(line)
    ]
    assert not hits, f"{path.name} contains a SQL mutation statement: {hits}"


def test_to_postmortem_dict_has_no_commit_key():
    signal = ObservabilitySignal(
        title="t", severity="error", occurred_at="2026-09-01T00:00:00Z", summary="s",
        source_provider="azure", external_id="e",
    )
    d = signal.to_postmortem_dict()
    assert set(d.keys()) == {"title", "date", "severity", "summary", "body", "files"}


def test_azure_map_response_against_fixture():
    signal = _map_response(_FIXTURE)
    assert isinstance(signal, ObservabilitySignal)
    assert signal.source_provider == "azure"
    assert signal.events and signal.events[0].source_provider == "azure"


def test_query_observability_azure_dispatch_no_network(monkeypatch):
    from agent_core.integrations.observability import azure_monitor

    def _fake(alert_ref, resolver=None, tenant_env=None):
        return _map_response(_FIXTURE)

    monkeypatch.setattr(azure_monitor, "query_azure_monitor", _fake)
    tenant_env = TenantEnvironment(
        tenant_id="t", cloud_provider="azure",
        azure=AzureEnvironment(log_analytics_workspace_id="w"),
    )
    result = observability.query_observability("azure", "fixture-alert", tenant_env=tenant_env)
    assert isinstance(result, ObservabilitySignal)


def test_cloudwatch_map_response_against_fixture():
    from agent_core.integrations.observability.cloudwatch import _map_response as _cw_map

    signal = _cw_map(_AWS_FIXTURE)
    assert isinstance(signal, ObservabilitySignal)
    assert signal.source_provider == "aws"
    assert signal.events and signal.events[0].source_provider == "aws"


def test_query_observability_aws_dispatch_no_network(monkeypatch):
    from agent_core.integrations.observability import cloudwatch

    def _fake(alert_ref, resolver=None, tenant_env=None):
        return cloudwatch._map_response(_AWS_FIXTURE)

    monkeypatch.setattr(cloudwatch, "query_cloudwatch", _fake)
    result = observability.query_observability("aws", "/aws/lambda/checkout-api")
    assert isinstance(result, ObservabilitySignal)
    assert result.source_provider == "aws"


def test_gcp_map_response_against_fixture():
    from agent_core.integrations.observability.gcp_errors import _map_response as _gcp_map

    signal = _gcp_map(_GCP_FIXTURE)
    assert isinstance(signal, ObservabilitySignal)
    assert signal.source_provider == "gcp"
    assert signal.events and signal.events[0].source_provider == "gcp"
    assert signal.external_id == _GCP_FIXTURE["groupId"]
    assert "/srv/checkout/cart.js" in signal.files


def test_query_observability_gcp_dispatch_no_network(monkeypatch):
    from agent_core.integrations.observability import gcp_errors

    def _fake(alert_ref, resolver=None, tenant_env=None):
        return gcp_errors._map_response(_GCP_FIXTURE)

    monkeypatch.setattr(gcp_errors, "query_gcp_errors", _fake)
    result = observability.query_observability("gcp", "COuc2s-checkout-cart-total")
    assert isinstance(result, ObservabilitySignal)
    assert result.source_provider == "gcp"


def test_supabase_map_response_against_fixture():
    from agent_core.integrations.observability.supabase_logs import _map_response as _sb_map

    signal = _sb_map(_SUPABASE_FIXTURE)
    assert isinstance(signal, ObservabilitySignal)
    assert signal.source_provider == "supabase"
    assert signal.events and signal.events[0].source_provider == "supabase"
    assert signal.external_id == "err_2f8a11c4"
    assert "payments/client.py" in signal.files


def test_query_observability_supabase_dispatch_no_network(monkeypatch):
    from agent_core.integrations.observability import supabase_logs

    def _fake(alert_ref, resolver=None, tenant_env=None):
        return supabase_logs._map_response(_SUPABASE_FIXTURE)

    monkeypatch.setattr(supabase_logs, "query_supabase_logs", _fake)
    result = observability.query_observability("supabase", "checkout.payments:PaymentTimeout")
    assert isinstance(result, ObservabilitySignal)
    assert result.source_provider == "supabase"


def test_query_observability_rejects_unknown_provider():
    with pytest.raises(ValueError, match="azure.*aws.*gcp.*supabase"):
        observability.query_observability("nope", "x")


def test_import_observability_package_without_azure_sdk():
    import importlib
    import sys

    for mod in list(sys.modules):
        if mod.startswith("azure.monitor.query"):
            del sys.modules[mod]
    importlib.reload(observability)
