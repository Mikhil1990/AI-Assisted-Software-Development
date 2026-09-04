"""Track C read-only-by-construction boundary (spec phase-b/21 unit R6, ADR 0061 §5).

The three live-query adapters must never reference a cloud-mutation method, and
`cloud_query.query_live_resources` must route on `tenant_env.cloud_provider`.
"""

import re
from pathlib import Path

import pytest

from agent_core.integrations import cloud_query
from agent_core.integrations.cloud_query import LiveResource
from agent_core.models.tenant import (
    AwsEnvironment,
    AzureEnvironment,
    GcpEnvironment,
    TenantEnvironment,
)

_INTEGRATIONS = Path(cloud_query.__file__).parent
# unit R12 (spec phase-b/30 VD8): the federated credential seam joins the FILE LIST, never
# by loosening the pattern. `AssumeRoleWithWebIdentity` mints a token and reads nothing, and
# it is not a `verb_` method name, so the existing regex covers this module as written.
# `cloud_credentials` was one file and is now a package, so the seam joins the list as a
# *glob* — every module in it, including any per-cloud module added later, is covered
# without anyone having to remember to add a row here.
_CLOUD_CREDENTIALS = sorted((_INTEGRATIONS.parent / "cloud_credentials").glob("*.py"))
assert _CLOUD_CREDENTIALS, "cloud_credentials package not found — the grep list would be silently empty"
_QUERY_MODULES = [
    _INTEGRATIONS / "azure_resource_query.py",
    _INTEGRATIONS / "aws_resource_query.py",
    _INTEGRATIONS / "gcp_resource_query.py",
    *_CLOUD_CREDENTIALS,
]

# unit R7 (phase-b/22 tasks/02): the whole cloud_ops package must also be read-only /
# propose-only — no shell-out to a cloud CLI, no mutating SDK method. The only sanctioned
# exception, `expected_check` execution, goes through the R6 read adapters, not a raw CLI.
import agent_core.cloud_ops as _cloud_ops  # noqa: E402

_CLOUD_OPS_DIR = Path(_cloud_ops.__file__).parent
_CLOUD_OPS_MODULES = sorted(_CLOUD_OPS_DIR.glob("*.py"))
_SHELL_OR_MUTATE_RE = re.compile(
    r"subprocess|os\.system|Popen|shell=True|boto3.*(create|update|delete)"
    r"|\baz \b|\bgcloud \b|\baws \b|start-pipeline|start_pipeline_execution"
)


@pytest.mark.parametrize("path", _CLOUD_OPS_MODULES, ids=lambda p: p.name)
def test_cloud_ops_module_issues_no_mutating_call(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _SHELL_OR_MUTATE_RE.search(line)
    ]
    assert not hits, f"{path.name} shells out / mutates: {hits}"

# Method-name-shaped mutation verbs (verb + underscore) — matches `create_bucket`,
# `delete_stack`, `begin_create_or_update`, `start_instances`, etc., without tripping on
# the word "create" in prose.
_MUTATION_RE = re.compile(
    r"\b(create|update|delete|put|begin|modify|start|stop|terminate|remove|patch)_"
)


@pytest.mark.parametrize("path", _QUERY_MODULES, ids=lambda p: p.name)
def test_query_module_references_no_mutation_verb(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _MUTATION_RE.search(line)
    ]
    assert not hits, f"{path.name} references a mutation verb: {hits}"


# spec phase-b/23 unit R8: the pipeline read adapters must be read-only too — only GET /
# list_*, never a trigger. The re-run invocation is text inside a ChangeProposal.commands[]
# (agent_core/agents/devops.py), never a call these modules make.
_PIPELINE_MODULES = sorted(_INTEGRATIONS.glob("pipeline_query*.py"))
_PIPELINE_TRIGGER_RE = re.compile(
    r"workflow_dispatch|start[-_]pipeline[-_]execution|run rerun|az pipelines run"
    r"|requests\.post|\.post\(|dispatches"
)


@pytest.mark.parametrize("path", _PIPELINE_MODULES, ids=lambda p: p.name)
def test_pipeline_query_module_triggers_nothing(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _PIPELINE_TRIGGER_RE.search(line)
    ]
    assert not hits, f"{path.name} triggers a pipeline / mutates: {hits}"


@pytest.mark.parametrize("path", _PIPELINE_MODULES, ids=lambda p: p.name)
def test_pipeline_query_module_references_no_mutation_verb(path: Path):
    hits = [
        (n, line.strip())
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _MUTATION_RE.search(line)
    ]
    assert not hits, f"{path.name} references a mutation verb: {hits}"


# ============ spec phase-b/25 tasks/02 — the consolidated Track C read-only proof ============
# One place that scans the ENTIRE Track C surface (cloud_ops, the three cloud read adapters,
# the pipeline read adapters, the three agents, the SRE digest collector) for a mutating /
# triggering call. Command *text* a human runs — inside a `ChangeProposal.commands[]` list
# literal or an LLM prompt string — is allowed; a call the code makes is not.

_AGENT_CORE = _INTEGRATIONS.parent
_TRACK_C_SURFACE = (
    sorted(_CLOUD_OPS_DIR.glob("*.py"))
    + [
        _INTEGRATIONS / "azure_resource_query.py",
        _INTEGRATIONS / "aws_resource_query.py",
        _INTEGRATIONS / "gcp_resource_query.py",
    ]
    + sorted(_INTEGRATIONS.glob("pipeline_query*.py"))
    + _CLOUD_CREDENTIALS
    + [
        _AGENT_CORE / "agents" / "infrastructure.py",
        _AGENT_CORE / "agents" / "devops.py",
        _AGENT_CORE / "agents" / "sre.py",
        _AGENT_CORE / "sre_digest.py",
    ]
)

_TRACK_C_FORBIDDEN_RE = re.compile(
    r"subprocess|os\.system|Popen|shell=True"
    r"|requests\.post|\.post\(|httpx\."
    r"|start[_-]pipeline[_-]execution|workflow_dispatch|run[_-]?rerun\("
    r"|\b(create|update|delete|put|begin|modify|start|stop|terminate|remove|patch)_[a-z]"
    r"|boto3.*\.(create|update|delete|start|stop)"
)


def _strip_literals(text: str) -> str:
    """Remove triple-quoted strings, then bracketed list literals, then remaining string
    literals and `#` comments — what's left is code that actually executes."""
    text = re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', " ", text)
    for _ in range(3):  # a couple of passes for adjacent / short lists
        text = re.sub(r"\[[^\[\]]*\]", " ", text)
    text = re.sub(r'"[^"\n]*"|\'[^\'\n]*\'', " ", text)
    text = re.sub(r"#.*", " ", text)
    return text


@pytest.mark.parametrize("path", _TRACK_C_SURFACE, ids=lambda p: p.name)
def test_track_c_surface_issues_no_mutating_call(path: Path):
    residue = _strip_literals(path.read_text(encoding="utf-8"))
    hits = [
        (n, ln.strip())
        for n, ln in enumerate(residue.splitlines(), 1)
        if _TRACK_C_FORBIDDEN_RE.search(ln)
    ]
    assert not hits, f"{path.name} makes a mutating / triggering call (not just command text): {hits}"


def test_live_resource_is_shared_with_azure_module():
    from agent_core.integrations.azure_resource_query import LiveResource as AzureLiveResource

    assert AzureLiveResource is LiveResource


def _sentinel(name):
    def _fn(tenant_env, resolver=None):
        return [LiveResource(symbolic_name=name, resource_type=name)]

    return _fn


@pytest.mark.parametrize(
    "provider, env_kwargs",
    [
        ("azure", {"azure": AzureEnvironment(subscription_id="s", resource_group="g")}),
        ("aws", {"aws": AwsEnvironment(region="us-east-1")}),
        ("gcp", {"gcp": GcpEnvironment(secret_manager_project="p")}),
    ],
)
def test_dispatch_routes_on_cloud_provider(monkeypatch, provider, env_kwargs):
    monkeypatch.setattr(
        "agent_core.integrations.azure_resource_query.query_live_resources",
        _sentinel("azure"),
    )
    monkeypatch.setattr(
        "agent_core.integrations.aws_resource_query.query_live_resources_aws",
        _sentinel("aws"),
    )
    monkeypatch.setattr(
        "agent_core.integrations.gcp_resource_query.query_live_resources_gcp",
        _sentinel("gcp"),
    )
    tenant_env = TenantEnvironment(tenant_id="t", cloud_provider=provider, **env_kwargs)
    result = cloud_query.query_live_resources(tenant_env)
    assert [r.symbolic_name for r in result] == [provider]


def test_dispatch_rejects_unknown_provider():
    tenant_env = TenantEnvironment.model_construct(tenant_id="t", cloud_provider="openstack")
    with pytest.raises(ValueError, match="azure|aws|gcp"):
        cloud_query.query_live_resources(tenant_env)


def test_aws_adapter_raises_without_binding():
    from agent_core.integrations.aws_resource_query import query_live_resources_aws

    with pytest.raises(ValueError, match="tenant_env.aws"):
        query_live_resources_aws(TenantEnvironment(tenant_id="t", cloud_provider="aws"))


def test_gcp_adapter_raises_without_binding():
    from agent_core.integrations.gcp_resource_query import query_live_resources_gcp

    with pytest.raises(ValueError, match="tenant_env.gcp"):
        query_live_resources_gcp(TenantEnvironment(tenant_id="t", cloud_provider="gcp"))


def test_aws_adapter_raises_without_credentials(monkeypatch):
    from agent_core.integrations import aws_resource_query

    monkeypatch.setattr(aws_resource_query, "default_resolver", lambda: _NullResolver())
    with pytest.raises(ValueError, match="AWS read credentials"):
        aws_resource_query.query_live_resources_aws(
            TenantEnvironment(
                tenant_id="t", cloud_provider="aws", aws=AwsEnvironment(region="us-east-1")
            )
        )


def test_gcp_adapter_raises_without_project(monkeypatch):
    """R12 (tasks/03) rewrote this message to name BOTH remediations — connect a cloud
    grant, or configure ADC — so the assertion moved with it (spec Review Note 5)."""
    from agent_core.integrations import gcp_resource_query

    monkeypatch.setattr(gcp_resource_query, "default_resolver", lambda: _NullResolver())
    with pytest.raises(ValueError, match="AGENT_GCP_PROJECT_ID"):
        gcp_resource_query.query_live_resources_gcp(
            TenantEnvironment(
                tenant_id="t", cloud_provider="gcp", gcp=GcpEnvironment()
            )
        )


class _NullResolver:
    def resolve(self, name, env_var=None, tenant_env=None):
        return None
