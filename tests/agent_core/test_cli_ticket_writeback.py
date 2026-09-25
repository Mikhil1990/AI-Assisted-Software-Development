"""cmd_plan's ticket write-back (D3) and the marker it embeds in the task file for
cmd_build to pick back up (D6) — phase-2/03 task 03."""

import argparse
import subprocess
from pathlib import Path

import pytest

from agent_core import cli
from agent_monitoring import db


class _StubConfig:
    model = "stub-model"


class StubLLMClient:
    def __init__(self, response: str):
        self.config = _StubConfig()
        self.response = response

    def call(self, system_prompt: str, user_content: str) -> str:
        return self.response


PLAN_RESPONSE = (
    "## Spec Plan\nAdd CSV export.\n\n"
    "## Task File\nStep 1: implement CSV export.\n"
)


def _init_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "history.jsonl"))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "monitoring.db"))
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_HOSTED_WORKER", raising=False)


def _plan_args(repo_root, **overrides) -> argparse.Namespace:
    defaults = dict(
        request="Add CSV export to the billing report",
        request_file=None,
        from_ticket=False,
        files=[],
        clarifying_answers=None,
        repo_path=str(repo_root),
        output_dir="feature-plans",
        initiated_by=None,
        # Unit D13 (ADR 0103 §2/VD5): the human --request path now requires a signed
        # `feature_intent` packet id. Tests stub `require_admitted_packet` to pass — the
        # packet machinery is covered by tests/agent_core/test_packet_admission.py.
        packet_id="pkt-feature-intent-1",
        dossier_id=None,
        ticket_key=None,
        ticket_url=None,
        ticket_provider=None,
        ticket_thin=False,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


@pytest.fixture
def _admit_ok(monkeypatch):
    """Stub the shared admission check so the human --request plan path passes it
    (unit D13, ADR 0103 §2/VD5)."""
    import agent_core.packet_admission as _pa

    monkeypatch.setattr(
        _pa,
        "require_admitted_packet",
        lambda packet_id, **kw: _pa.AdmittedPacket(packet={"id": packet_id}, declared_absent=False),
    )


def test_plan_embeds_ticket_marker_in_task_file(tmp_path, monkeypatch, monitoring_paths, _admit_ok):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda config: StubLLMClient(PLAN_RESPONSE))
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda config: True)

    args = _plan_args(
        repo_root,
        ticket_key="ADO-412",
        ticket_url="https://dev.azure.com/acme/Billing/_workitems/edit/412",
        ticket_provider="ado",
    )

    def fake_post_spec(ticket, spec_markdown, thin=False):
        fake_post_spec.calls.append((ticket, spec_markdown, thin))

    fake_post_spec.calls = []
    monkeypatch.setattr("agent_core.integrations.ado_boards.post_spec", fake_post_spec)

    exit_code = cli.cmd_plan(args)

    assert exit_code == 0
    task_text = (repo_root / "feature-plans" / "task.md").read_text(encoding="utf-8")
    ticket_key, ticket_url = cli._extract_ticket_marker(task_text)
    assert ticket_key == "ADO-412"
    assert ticket_url == "https://dev.azure.com/acme/Billing/_workitems/edit/412"

    assert len(fake_post_spec.calls) == 1
    posted_ticket, posted_spec, posted_thin = fake_post_spec.calls[0]
    assert posted_ticket.key == "ADO-412"
    assert "CSV export" in posted_spec
    assert posted_thin is False


def test_plan_write_back_failure_is_non_fatal(tmp_path, monkeypatch, monitoring_paths, _admit_ok):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda config: StubLLMClient(PLAN_RESPONSE))
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda config: True)

    def boom(ticket, spec_markdown, thin=False):
        raise RuntimeError("403 Forbidden")

    monkeypatch.setattr("agent_core.integrations.ado_boards.post_spec", boom)

    args = _plan_args(
        repo_root,
        ticket_key="ADO-412",
        ticket_url="https://dev.azure.com/acme/Billing/_workitems/edit/412",
        ticket_provider="ado",
    )

    exit_code = cli.cmd_plan(args)

    assert exit_code == 0
    assert (repo_root / "feature-plans" / "spec.md").is_file()
    conn = db.get_connection()
    try:
        runs = db.list_runs(conn, "local")
    finally:
        conn.close()
    assert runs[0]["status"] == "succeeded"


def test_plan_thin_flag_reaches_write_back(tmp_path, monkeypatch, monitoring_paths, _admit_ok):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda config: StubLLMClient(PLAN_RESPONSE))
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda config: True)

    calls = []
    monkeypatch.setattr(
        "agent_core.integrations.ado_boards.post_spec",
        lambda ticket, spec_markdown, thin=False: calls.append(thin),
    )

    args = _plan_args(
        repo_root,
        ticket_key="ADO-412",
        ticket_url="https://dev.azure.com/acme/Billing/_workitems/edit/412",
        ticket_provider="ado",
        ticket_thin=True,
    )

    cli.cmd_plan(args)

    assert calls == [True]


def test_plan_without_ticket_key_skips_write_back(tmp_path, monkeypatch, monitoring_paths, _admit_ok):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda config: StubLLMClient(PLAN_RESPONSE))
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda config: True)

    calls = []
    monkeypatch.setattr(
        "agent_core.integrations.ado_boards.post_spec",
        lambda ticket, spec_markdown, thin=False: calls.append(1),
    )

    exit_code = cli.cmd_plan(_plan_args(repo_root))

    assert exit_code == 0
    assert calls == []
    task_text = (repo_root / "feature-plans" / "task.md").read_text(encoding="utf-8")
    assert cli._extract_ticket_marker(task_text) == ("", "")


def test_build_extracts_ticket_marker_and_threads_to_agent(tmp_path, monkeypatch, monitoring_paths):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    task_path = tmp_path / "task.md"
    task_path.write_text(
        "Step 1: do the thing.\n\n"
        "<!-- agent-platform:ticket key=ADO-412 "
        "url=https://dev.azure.com/acme/Billing/_workitems/edit/412 -->\n",
        encoding="utf-8",
    )

    # Unit D11 (ADR 0101): cmd_build now admission-checks a signed `feature_spec` packet
    # before doing anything. Stub the shared check to pass — the packet machinery itself
    # is covered by tests/agent_core/test_packet_admission.py.
    import agent_core.packet_admission as _pa

    monkeypatch.setattr(
        _pa,
        "require_admitted_packet",
        lambda packet_id, **kw: _pa.AdmittedPacket(packet={"id": packet_id}, declared_absent=False),
    )

    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda config: StubLLMClient("## Explanation\nNothing to build."))
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda config: True)

    captured_kwargs = {}
    real_init = cli.FeatureBuildAgent.__init__

    def spy_init(self, *args, **kwargs):
        captured_kwargs.update(kwargs)
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(cli.plan_build.FeatureBuildAgent, "__init__", spy_init)

    args = argparse.Namespace(
        task_file=str(task_path),
        packet_id="pkt-feature-spec-1",
        repo_path=str(repo_root),
        test_command=["true"],
        dry_run=True,
        no_self_check=True,
        initiated_by=None,
    )

    cli.cmd_build(args)

    assert captured_kwargs["ticket_key"] == "ADO-412"
    assert captured_kwargs["ticket_url"] == "https://dev.azure.com/acme/Billing/_workitems/edit/412"
