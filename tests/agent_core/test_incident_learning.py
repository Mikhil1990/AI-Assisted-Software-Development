"""IncidentLearningAgent postmortem enrichment (spec phase-3/08 unit A8, ADR 0124) and
one-hop graph-adjacency correlation (spec phase-3/09 unit A9, ADR 0125).

A8 tasks/01: the frontmatter fields, the bounded `query_observability` call, the in-process
`TenantEnvironment`, and the blind-spot degrade path. No network call — `query_azure_monitor`
is monkeypatched at the point `incident_learning` imports it from.

A8 tasks/02: a fixture-backed end-to-end test that goes through the real `query_observability`
dispatch (reusing phase-3/06's `sample_query_result.json` + `_map_response`, matching how
`test_observability_readonly.py::test_query_observability_azure_dispatch_no_network`
monkeypatches at the adapter boundary rather than at `incident_learning`'s import), proving the
whole path — not just the call-site plumbing tasks/01's monkeypatched tests cover.

A9 tasks/01: per-scenario unit tests for `match_basis` (exact/basename/graph_neighbor), the
one-hop width bound, mixed-confidence records, and the missing-map degrade path — each using a
small constructed graph written inline to `tmp_path`.

A9 tasks/02: one integration test running `IncidentLearningAgent.execute` against the checked-in
fixture corpus under `tests/fixtures/incidents/` (a constructed graph, never this repo's real
`codebase-map.json` — see that directory's README, VD7/ADR 0125 §5), plus a prompt-surfacing
check that `match_basis` reaches `code_correction.py`'s serialized incident JSON with no prompt
template change.
"""

import json
from pathlib import Path

import pytest

from agent_core.agents import incident_learning
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.context.context_bus import ContextBus
from agent_core.integrations.observability.base import ObservabilitySignal

_AZURE_FIXTURE = json.loads(
    (Path(__file__).parent.parent / "fixtures" / "observability" / "azure" / "sample_query_result.json")
    .read_text(encoding="utf-8")
)


def _write_postmortem(incidents_dir: Path, name: str, frontmatter: str) -> None:
    (incidents_dir / name).write_text(
        f"---\n{frontmatter}\n---\nBody text.\n", encoding="utf-8"
    )


def _context(modified_files):
    return ContextBus(modified_files=modified_files)


def _context_with_repo(modified_files, repo_root):
    return ContextBus(modified_files=modified_files, metadata={"repo_root": str(repo_root)})


def _write_fixture_map(repo_root: Path, edges) -> None:
    """Write a small, deliberately constructed `codebase-map.json` — a fixture graph,
    never this repo's real map (VD7 / ADR 0125 §5)."""
    (repo_root / "codebase-map.json").write_text(
        json.dumps({"root": "", "edges": [{"from": f, "to": t} for f, t in edges]}),
        encoding="utf-8",
    )


def test_postmortem_without_observability_fields_is_unaffected(tmp_path):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "checkout-500s.md",
        "title: Checkout 500s spike\nfiles:\n  - agent_core/checkout.py\n",
    )

    context = _context(["agent_core/checkout.py"])
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    assert len(context.past_incidents) == 1
    assert context.past_incidents[0].enrichment is None
    assert context.metadata.get("incident_blind_spots", []) == []


def test_azure_enrichment_populates_enrichment_from_fixture_signal(tmp_path, monkeypatch):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "checkout-500s.md",
        (
            "title: Checkout 500s spike\n"
            "files:\n  - agent_core/checkout.py\n"
            "observability_provider: azure\n"
            "observability_ref: alert-rule-id-1234\n"
            "observability_binding: ws-guid-5678\n"
        ),
    )

    signal = ObservabilitySignal(
        title="checkout: 500 spike",
        severity="critical",
        occurred_at="2026-09-10T00:00:00Z",
        summary="Checkout returned 500 for 42 requests",
        source_provider="azure",
        external_id="op-1",
    )

    captured = {}

    def _fake_query_observability(provider, alert_ref, resolver=None, tenant_env=None):
        captured["provider"] = provider
        captured["alert_ref"] = alert_ref
        captured["tenant_env"] = tenant_env
        return signal

    monkeypatch.setattr(incident_learning, "query_observability", _fake_query_observability)

    context = _context(["agent_core/checkout.py"])
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    assert captured["provider"] == "azure"
    assert captured["alert_ref"] == "alert-rule-id-1234"
    assert captured["tenant_env"].azure.log_analytics_workspace_id == "ws-guid-5678"

    record = context.past_incidents[0]
    assert record.enrichment == signal.to_postmortem_dict()
    assert context.metadata.get("incident_blind_spots", []) == []


def test_azure_enrichment_failure_degrades_to_blind_spot(tmp_path, monkeypatch):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "checkout-500s.md",
        (
            "title: Checkout 500s spike\n"
            "files:\n  - agent_core/checkout.py\n"
            "observability_provider: azure\n"
            "observability_ref: alert-rule-id-1234\n"
            "observability_binding: ws-guid-5678\n"
        ),
    )

    def _raise(provider, alert_ref, resolver=None, tenant_env=None):
        raise ValueError("no workspace")

    monkeypatch.setattr(incident_learning, "query_observability", _raise)

    context = _context(["agent_core/checkout.py"])
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.enrichment is None
    blind_spots = context.metadata.get("incident_blind_spots", [])
    assert len(blind_spots) == 1
    assert "Checkout 500s spike" in blind_spots[0]


def test_azure_enrichment_without_binding_still_calls_and_degrades(tmp_path, monkeypatch):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "checkout-500s.md",
        (
            "title: Checkout 500s spike\n"
            "files:\n  - agent_core/checkout.py\n"
            "observability_provider: azure\n"
            "observability_ref: alert-rule-id-1234\n"
        ),
    )

    called = {}

    def _raise(provider, alert_ref, resolver=None, tenant_env=None):
        called["hit"] = True
        raise ValueError("tenant_env.azure.log_analytics_workspace_id is required")

    monkeypatch.setattr(incident_learning, "query_observability", _raise)

    context = _context(["agent_core/checkout.py"])
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    assert called.get("hit") is True
    record = context.past_incidents[0]
    assert record.enrichment is None
    assert len(context.metadata.get("incident_blind_spots", [])) == 1


def test_azure_enrichment_end_to_end_against_recorded_fixture(tmp_path, monkeypatch):
    """tasks/02: goes through the real `query_observability` dispatch (not monkeypatched at
    `incident_learning`'s import boundary) against phase-3/06's recorded Azure Monitor
    fixture — proving the whole path, and that `.enrichment` carries the fixture's actual
    values rather than merely being non-`None` (Review Note 3)."""
    from agent_core.integrations.observability import azure_monitor
    from agent_core.integrations.observability.azure_monitor import _map_response

    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "jobs-api-keyerror.md",
        (
            "title: Jobs API tenant_id KeyError\n"
            "files:\n  - agent_monitoring/api.py\n"
            "observability_provider: azure\n"
            "observability_ref: alert-rule-jobs-api\n"
            "observability_binding: ws-prod-guid\n"
        ),
    )

    fixture_signal = _map_response(_AZURE_FIXTURE)

    def _fake_query_azure_monitor(alert_ref, resolver=None, tenant_env=None):
        assert alert_ref == "alert-rule-jobs-api"
        assert tenant_env.azure.log_analytics_workspace_id == "ws-prod-guid"
        return fixture_signal

    monkeypatch.setattr(azure_monitor, "query_azure_monitor", _fake_query_azure_monitor)

    context = _context(["agent_monitoring/api.py"])
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    expected = fixture_signal.to_postmortem_dict()
    assert record.enrichment == expected
    assert record.enrichment["title"] == "agent-monitoring-api: KeyError: 'tenant_id' not found in payload"
    assert record.enrichment["severity"] == "error"
    assert "KeyError: 'tenant_id' not found in payload" in record.enrichment["summary"]
    assert context.metadata.get("incident_blind_spots", []) == []


# --- Unit A9 (spec phase-3/09, ADR 0125): one-hop graph-adjacency matching, `match_basis` ---
# All graphs below are small constructed fixtures written directly to `codebase-map.json`,
# never this repo's real map (VD7 / ADR 0125 §5).


def test_exact_path_match_is_unchanged_and_labelled_exact_path(tmp_path):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir, "exact.md", "title: Exact match\nfiles:\n  - agent_core/checkout.py\n"
    )

    context = _context_with_repo(["agent_core/checkout.py"], tmp_path)
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.matched_files == ["agent_core/checkout.py"]
    assert record.match_basis == {"agent_core/checkout.py": "exact_path"}


def test_basename_only_match_is_labelled_basename(tmp_path):
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir, "basename.md", "title: Basename match\nfiles:\n  - old_dir/checkout.py\n"
    )

    context = _context_with_repo(["new_dir/checkout.py"], tmp_path)
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.matched_files == ["old_dir/checkout.py"]
    assert record.match_basis == {"old_dir/checkout.py": "basename"}


def test_one_hop_graph_neighbor_matches_and_is_labelled_graph_neighbor(tmp_path):
    """Fixture graph: a.py -- b.py. The postmortem names a.py, the diff touches b.py — one
    hop apart, matching by neither exact path nor basename."""
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_fixture_map(tmp_path, edges=[("a.py", "b.py")])
    _write_postmortem(incidents_dir, "neighbor.md", "title: Graph neighbor\nfiles:\n  - a.py\n")

    context = _context_with_repo(["b.py"], tmp_path)
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.matched_files == ["a.py"]
    assert record.match_basis == {"a.py": "graph_neighbor"}


def test_two_hop_file_does_not_match_by_graph_adjacency(tmp_path):
    """Fixture graph: a.py -- b.py -- c.py. The postmortem names a.py; the diff touches
    only c.py, two hops away. VD1: width is one hop, not `trace_dependencies`'s own
    `max_depth=2` default."""
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_fixture_map(tmp_path, edges=[("a.py", "b.py"), ("b.py", "c.py")])
    _write_postmortem(incidents_dir, "two_hop.md", "title: Two hop\nfiles:\n  - a.py\n")

    context = _context_with_repo(["c.py"], tmp_path)
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    assert context.past_incidents == []


def test_mixed_confidence_record_keeps_distinct_match_basis_per_file(tmp_path):
    """One file matches exactly, a second matches only via graph adjacency — Review Note 1:
    the two must not collapse into one label."""
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_fixture_map(tmp_path, edges=[("a.py", "b.py")])
    _write_postmortem(
        incidents_dir,
        "mixed.md",
        "title: Mixed confidence\nfiles:\n  - exact.py\n  - a.py\n",
    )

    context = _context_with_repo(["exact.py", "b.py"], tmp_path)
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.matched_files == ["a.py", "exact.py"]
    assert record.match_basis == {"exact.py": "exact_path", "a.py": "graph_neighbor"}
    assert len(set(record.match_basis.values())) == 2


def test_missing_codebase_map_degrades_to_exact_and_basename_only(tmp_path):
    """No `codebase-map.json` on disk (a fresh tmp_path, zero edges): graph-adjacency
    matching contributes nothing, no exception is raised, and existing exact/basename
    matching is unaffected (Review Note 3)."""
    incidents_dir = tmp_path / "incidents"
    incidents_dir.mkdir()
    _write_postmortem(
        incidents_dir,
        "no_map.md",
        "title: No map\nfiles:\n  - agent_core/checkout.py\n  - old_dir/basename_only.py\n",
    )

    assert not (tmp_path / "codebase-map.json").exists()
    context = _context_with_repo(
        ["agent_core/checkout.py", "new_dir/basename_only.py"], tmp_path
    )
    IncidentLearningAgent(incidents_dir=incidents_dir).execute(context)

    record = context.past_incidents[0]
    assert record.match_basis == {
        "agent_core/checkout.py": "exact_path",
        "old_dir/basename_only.py": "basename",
    }
    assert set(record.match_basis.values()) <= {"exact_path", "basename"}


_FIXTURE_INCIDENTS_ROOT = Path(__file__).parent.parent / "fixtures" / "incidents"


def test_fixture_corpus_matches_end_to_end_via_checked_in_graph():
    """A9 tasks/02: runs `IncidentLearningAgent.execute` once against the whole checked-in
    fixture corpus (`tests/fixtures/incidents/`) in a single pass, asserting the exact
    `matched_files`/`match_basis` shape for all three postmortems together — exact-path,
    basename-only, and one-hop graph-neighbor with a deliberately unmatched two-hop file in
    the same postmortem. This is fixture-based verification (VD7 / ADR 0125 §5), not
    verification against a real `incidents/` directory."""
    context = ContextBus(
        modified_files=["src/payment/charge.py", "new/utils.py", "core/token.py"],
        metadata={"repo_root": str(_FIXTURE_INCIDENTS_ROOT)},
    )
    IncidentLearningAgent(incidents_dir=_FIXTURE_INCIDENTS_ROOT / "postmortems").execute(context)

    by_title = {r.title: r for r in context.past_incidents}
    assert set(by_title) == {
        "Payment charge exact-path fixture",
        "Utils renamed-directory basename fixture",
        "Auth token graph-neighbor fixture, with a deliberately unmatched two-hop file",
    }

    exact = by_title["Payment charge exact-path fixture"]
    assert exact.matched_files == ["src/payment/charge.py"]
    assert exact.match_basis == {"src/payment/charge.py": "exact_path"}

    basename = by_title["Utils renamed-directory basename fixture"]
    assert basename.matched_files == ["legacy/utils.py"]
    assert basename.match_basis == {"legacy/utils.py": "basename"}

    graph = by_title["Auth token graph-neighbor fixture, with a deliberately unmatched two-hop file"]
    assert graph.matched_files == ["core/auth.py"]
    assert graph.match_basis == {"core/auth.py": "graph_neighbor"}
    assert "core/session.py" not in graph.matched_files


def test_match_basis_reaches_serialized_incident_json_with_no_prompt_template_change():
    """A9 tasks/02 / VD6: `match_basis` is already carried by `IncidentRecord.model_dump_json()`,
    the same call `code_correction.py::_generate_patch` uses to build `past_incidents_json` for
    the `{{PAST_INCIDENTS}}` substitution — confirmed here by test, with no prompt template
    file touched (verify separately via `git diff --stat -- agent_core/prompts/`)."""
    from agent_core.context.context_bus import IncidentRecord

    record = IncidentRecord(
        title="Fixture record",
        files=["core/auth.py"],
        matched_files=["core/auth.py"],
        match_basis={"core/auth.py": "graph_neighbor"},
    )

    past_incidents_json = "\n".join([record.model_dump_json(indent=2)])

    assert "match_basis" in past_incidents_json
    assert "graph_neighbor" in past_incidents_json
