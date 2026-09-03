"""unit R12 / spec phase-b/30 `tasks/04` — the two Azure call sites, federated-first.

Only the tests this task's Evaluation Criteria name (K7). The property they exist to hold
is the one a naive reading passes and reality fails:

**Both call sites must swap what they are handed, not change shape.**
`ClientAssertionCredential` and `ClientSecretCredential` are both
`azure.core.credentials.TokenCredential`, so `ResourceManagementClient` and
`LogsQueryClient` take either — which means a regression here is invisible unless a test
asserts *which* credential was constructed. So each test below asserts on the credential
type the client actually received, and the fallback tests assert that
`ClientSecretCredential` was constructed **at all** — a federated path that silently also
built one would still pass a "did the query work?" test.

The three-way split matters because Azure has a `None` case the other clouds do not: a
managed-identity token is unobtainable off Azure compute (ADR 0080 §4), so an org may hold
an `active` grant on a laptop and MUST still reach the `SecretResolver` path.
"""

import sys
import types
from datetime import datetime, timedelta, timezone

import pytest

from agent_core import cloud_credentials
from agent_core.models.tenant import AzureEnvironment, TenantEnvironment

SUBSCRIPTION = "99999999-8888-7777-6666-555555555555"
RESOURCE_GROUP = "rg-customer-app"
WORKSPACE = "abcdabcd-1234-5678-9012-abcdabcdabcd"


def _tenant_env() -> TenantEnvironment:
    return TenantEnvironment(
        tenant_id="org-1",
        cloud_provider="azure",
        azure=AzureEnvironment(
            subscription_id=SUBSCRIPTION,
            resource_group=RESOURCE_GROUP,
            log_analytics_workspace_id=WORKSPACE,
        ),
    )


class _FederatedCredential:
    """Stands in for `ClientAssertionCredential` — a distinct type, so a test can tell it
    apart from the secret path rather than merely observing that *a* credential arrived."""


@pytest.fixture
def stub_azure_sdks(monkeypatch):
    """Stub both Azure SDKs and record which credential type each client was handed."""
    seen = {"resource_credential": None, "logs_credential": None, "secret_built": 0}

    class _ClientSecretCredential:
        def __init__(self, tenant_id, client_id, client_secret):
            seen["secret_built"] += 1
            seen["secret_args"] = (tenant_id, client_id, client_secret)

    identity = types.ModuleType("azure.identity")
    identity.ClientSecretCredential = _ClientSecretCredential
    monkeypatch.setitem(sys.modules, "azure.identity", identity)

    class _Resources:
        @staticmethod
        def list_by_resource_group(group):
            assert group == RESOURCE_GROUP
            return [types.SimpleNamespace(name="fn-a", type="Microsoft.Web/sites")]

    class _ResourceManagementClient:
        def __init__(self, credential, subscription_id):
            seen["resource_credential"] = credential
            seen["subscription_id"] = subscription_id
            self.resources = _Resources()

    mgmt = types.ModuleType("azure.mgmt.resource")
    mgmt.ResourceManagementClient = _ResourceManagementClient
    monkeypatch.setitem(sys.modules, "azure.mgmt.resource", mgmt)

    class _Table:
        name = "PrimaryResult"
        columns = ["TimeGenerated", "Message"]
        rows = [["2026-09-03T00:00:00Z", "boom"]]

    class _LogsQueryClient:
        def __init__(self, credential):
            seen["logs_credential"] = credential

        @staticmethod
        def query_workspace(workspace_id, query, timespan):
            assert workspace_id == WORKSPACE
            return types.SimpleNamespace(tables=[_Table()])

    query = types.ModuleType("azure.monitor.query")
    query.LogsQueryClient = _LogsQueryClient
    monkeypatch.setitem(sys.modules, "azure.monitor.query", query)

    return seen


def _federated(monkeypatch, credential):
    """Patch the seam itself rather than the store, so these tests are about the call
    sites' behaviour on each outcome and not about grant resolution (covered elsewhere)."""
    calls = []

    def _resolve(cloud, org_id, feature, conn=None):
        calls.append((cloud, org_id, feature))
        return credential

    import agent_core.cloud_credentials as module

    monkeypatch.setattr(module, "resolve_cloud_credential", _resolve)
    return calls


def _credential():
    return cloud_credentials.CloudCredential(
        cloud="azure",
        grant_id="org-1:azure",
        credential=_FederatedCredential(),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )


# --- The federated path: the resolved TokenCredential reaches the client ----------------


def test_resource_query_uses_the_federated_credential(monkeypatch, stub_azure_sdks):
    from agent_core.integrations import azure_resource_query

    calls = _federated(monkeypatch, _credential())
    resources = azure_resource_query.query_live_resources(_tenant_env())

    assert [r.symbolic_name for r in resources] == ["fn-a"]
    assert isinstance(stub_azure_sdks["resource_credential"], _FederatedCredential)
    assert stub_azure_sdks["secret_built"] == 0, "no ClientSecretCredential may be built"
    assert calls == [("azure", "org-1", "infra_read")]


def test_observability_query_uses_the_federated_credential(monkeypatch, stub_azure_sdks):
    from agent_core.integrations.observability import azure_monitor

    calls = _federated(monkeypatch, _credential())
    signal = azure_monitor.query_azure_monitor("op-1", tenant_env=_tenant_env())

    assert signal.source_provider == "azure"
    assert isinstance(stub_azure_sdks["logs_credential"], _FederatedCredential)
    assert stub_azure_sdks["secret_built"] == 0, "no ClientSecretCredential may be built"
    assert calls == [("azure", "org-1", "observability_read")]


# --- The `None` path: the pre-existing ClientSecretCredential path, unchanged -----------


@pytest.mark.parametrize(
    "why",
    [
        "the org has no azure grant at all",
        "the org has an active grant but no managed identity is reachable here",
    ],
)
def test_resource_query_falls_back_to_the_secret_path_on_none(
    monkeypatch, stub_azure_sdks, why
):
    """Both `None` causes are indistinguishable to the call site, and must be: this is the
    `execution_mode=local` and self-hosted path that every deployment uses today."""
    from agent_core.integrations import azure_resource_query

    _federated(monkeypatch, None)
    monkeypatch.setenv("AGENT_AZURE_TENANT_ID", "t")
    monkeypatch.setenv("AGENT_AZURE_CLIENT_ID", "c")
    monkeypatch.setenv("AGENT_AZURE_CLIENT_SECRET", "s")

    resources = azure_resource_query.query_live_resources(_tenant_env())

    assert [r.symbolic_name for r in resources] == ["fn-a"], why
    assert stub_azure_sdks["secret_built"] == 1
    assert stub_azure_sdks["secret_args"] == ("t", "c", "s")


def test_observability_query_falls_back_to_the_secret_path_on_none(
    monkeypatch, stub_azure_sdks
):
    from agent_core.integrations.observability import azure_monitor

    _federated(monkeypatch, None)
    monkeypatch.setenv("AGENT_AZURE_TENANT_ID", "t")
    monkeypatch.setenv("AGENT_AZURE_CLIENT_ID", "c")
    monkeypatch.setenv("AGENT_AZURE_CLIENT_SECRET", "s")

    azure_monitor.query_azure_monitor("op-1", tenant_env=_tenant_env())

    assert stub_azure_sdks["secret_built"] == 1
    assert stub_azure_sdks["secret_args"] == ("t", "c", "s")


# --- Neither path resolved: the message names BOTH remediations (Review Note 5) ---------


@pytest.mark.parametrize(
    "call",
    [
        pytest.param("infra", id="azure_resource_query"),
        pytest.param("observability", id="azure_monitor"),
    ],
)
def test_both_failure_messages_name_the_cloud_grant_and_the_secret_store(
    monkeypatch, stub_azure_sdks, call
):
    """The fallback chain is two-deep now, so a single-remediation message sends the admin
    to the wrong screen (ADR 0079 *Consequences*)."""
    _federated(monkeypatch, None)
    for var in ("AGENT_AZURE_TENANT_ID", "AGENT_AZURE_CLIENT_ID", "AGENT_AZURE_CLIENT_SECRET"):
        monkeypatch.delenv(var, raising=False)

    if call == "infra":
        from agent_core.integrations import azure_resource_query

        run = lambda: azure_resource_query.query_live_resources(_tenant_env())  # noqa: E731
    else:
        from agent_core.integrations.observability import azure_monitor

        run = lambda: azure_monitor.query_azure_monitor("op-1", tenant_env=_tenant_env())  # noqa: E731

    with pytest.raises(ValueError) as excinfo:
        run()
    message = str(excinfo.value)
    assert "cloud grant" in message, "the federated remediation must be named"
    assert "AGENT_AZURE_TENANT_ID" in message, "the secret-store remediation must be named"
