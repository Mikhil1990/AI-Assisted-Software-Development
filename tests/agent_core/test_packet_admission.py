"""The one shared admission check (unit D11, ADR 0101, spec phase-d/20 tasks/01).

Covers, by Evaluation Criterion:
  - `cmd_build` with no `--packet-id` exits non-zero, no run record (argparse).
  - the six refusal modes, each non-zero — including **hosted app unreachable**
    (`HostedClientError`), Review Note 1.
  - a `producer='absent'` signed packet PASSES; a missing packet REFUSES; the two go
    through visibly different code paths, Review Note 2.
  - a yellow-making packet still admits the build; the check never calls `compute_yellow`,
    Review Note 3.
  - the refusal names the type, the persona, the assignment state and three routes,
    Review Note 6 / VD6.
  - no override flag anywhere under `agent_core/cli/`, VD3.
"""

import argparse
import subprocess
from pathlib import Path

import pytest

import agent_core.packet_admission as pa
from agent_core import cli
from agent_core.hosted_client import HostedClientError
from agent_monitoring import db


@pytest.fixture
def hosted_env(monkeypatch):
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-xyz")


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "history.jsonl"))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "monitoring.db"))


def _packet(**over):
    p = {
        "id": "pkt-1",
        "type": "feature_spec",
        "status": "signed",
        "producer": "agent",
        "tenant_id": "local",
        "repo_connection_ids": [],
        "subject_id": "dossier-9",
        "payload_json": {},
    }
    p.update(over)
    return p


def _init_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print(1)\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=repo_root, check=True)


def _build_args(repo_root, packet_id="pkt-1"):
    return argparse.Namespace(
        task_file=str(repo_root / "task.md"),
        packet_id=packet_id,
        repo_path=str(repo_root),
        test_command=["true"],
        dry_run=True,
        no_self_check=True,
        initiated_by=None,
    )


# --------------------------------------------------------------------------- unit level

def test_expected_type_typo_raises_before_any_io(hosted_env):
    with pytest.raises(ValueError):
        pa.require_admitted_packet("pkt-1", expected_type="not_a_real_type")


@pytest.mark.parametrize(
    "packet, kwargs, reason",
    [
        (None, {}, pa.REFUSAL_MISSING),
        (_packet(status="draft"), {}, pa.REFUSAL_UNSIGNED),
        (_packet(type="test_plan"), {}, pa.REFUSAL_WRONG_TYPE),
        (_packet(tenant_id="other-org"), {"org_id": "local"}, pa.REFUSAL_WRONG_ORG),
        (
            _packet(repo_connection_ids=["conn-b"]),
            {"repo_connection_id": "conn-a"},
            pa.REFUSAL_WRONG_ADDRESSEE,
        ),
    ],
)
def test_five_refusal_modes(hosted_env, packet, kwargs, reason):
    with pytest.raises(pa.PacketAdmissionError) as exc:
        pa.require_admitted_packet(
            "pkt-1",
            expected_type="feature_spec",
            _get_packet=lambda pid, **_: packet,
            **kwargs,
        )
    assert exc.value.reason == reason


def test_sixth_refusal_mode_is_transport_unreachable(hosted_env):
    """Review Note 1 — the branch a naive suite misses. The client raises; the check
    must refuse, not proceed."""

    def _boom(pid, **_):
        raise HostedClientError("could not reach https://hosted.test: [Errno 111]")

    with pytest.raises(pa.PacketAdmissionError) as exc:
        pa.require_admitted_packet(
            "pkt-1", expected_type="feature_spec", _get_packet=_boom
        )
    assert exc.value.reason == pa.REFUSAL_UNREACHABLE


def test_no_creds_is_also_unreachable_no_offline_pass(monkeypatch):
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)
    with pytest.raises(pa.PacketAdmissionError) as exc:
        pa.require_admitted_packet("pkt-1", expected_type="feature_spec")
    assert exc.value.reason == pa.REFUSAL_UNREACHABLE


def test_absent_signed_packet_passes_through_a_distinct_branch(hosted_env):
    """Review Note 2 — a human-declared `absent` packet is valid and signed; the agent
    proceeds and the feature reads yellow. This is NOT the `packet is None` path."""
    admitted = pa.require_admitted_packet(
        "pkt-1",
        expected_type="feature_spec",
        _get_packet=lambda pid, **_: _packet(producer="absent", produced_by=None),
    )
    assert admitted.declared_absent is True
    assert admitted.packet["producer"] == "absent"


def test_ordinary_signed_packet_passes_not_marked_absent(hosted_env):
    admitted = pa.require_admitted_packet(
        "pkt-1", expected_type="feature_spec", _get_packet=lambda pid, **_: _packet()
    )
    assert admitted.declared_absent is False


def test_check_never_consults_yellow():
    """Review Note 3 — the check reads the packet, never the yellow computation."""
    src = Path(pa.__file__).read_text(encoding="utf-8")
    assert "compute_yellow" not in src
    assert "agent_monitoring.yellow" not in src
    assert "import yellow" not in src


def test_no_override_flag_under_cli(hosted_env):
    """VD3 — grep the CLI package for an escape hatch and find none."""
    hits = subprocess.run(
        ["grep", "-rn", "no_packet_check\\|skip_packet\\|--no-packet-check\\|--force-packet",
         str(Path(cli.__file__).parent)],
        capture_output=True, text=True,
    )
    assert hits.stdout == "", hits.stdout


def test_refusal_is_a_diagnosis_with_all_four_fields():
    """Review Note 6 / VD6."""
    err = pa.PacketAdmissionError(
        reason=pa.REFUSAL_MISSING,
        expected_type="feature_spec",
        detail="no packet 'pkt-x' exists for this org.",
    )
    msg = pa.format_refusal(err, api_url="https://hosted.test", pat=None)
    assert "feature_spec" in msg                       # 1. packet type
    assert "feature_planning" in msg                   # 2. owing persona
    assert "assignee" in msg                           # 3. assignment state
    assert "sign it" in msg and "upload it" in msg and "declare it absent" in msg  # 4. routes
    assert "/api/packets/" in msg and "/sign" in msg
    assert "/api/packets/upload" in msg
    assert "/api/packets/absent" in msg


def test_hosted_get_packet_404_is_none_transport_is_error(monkeypatch):
    """The real urllib chain behind the injected `_get_packet`: a 404 becomes `None`
    (a missing packet and another org's are indistinguishable — the server enforcing
    tenancy); any other transport failure becomes `HostedClientError`, which the check
    turns into a fail-closed refusal (Review Note 1)."""
    import urllib.error

    from agent_core import hosted_client

    def _raise_404(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(hosted_client.urllib.request, "urlopen", _raise_404)
    assert hosted_client.get_packet("pkt-x", api_url="https://h.test", pat="p") is None

    def _raise_conn(req, timeout=None):
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(hosted_client.urllib.request, "urlopen", _raise_conn)
    with pytest.raises(HostedClientError):
        hosted_client.get_packet("pkt-x", api_url="https://h.test", pat="p")


# ------------------------------------------------------------------- cmd_build integration

def test_cmd_build_without_packet_id_is_argparse_error_and_no_run(
    monitoring_paths, monkeypatch, capsys
):
    monkeypatch.setattr("sys.argv", ["agent-cli", "build", "--task-file", "x.md", "--repo-path", "."])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code != 0
    assert "--packet-id" in capsys.readouterr().err
    conn = db.get_connection()
    try:
        assert db.list_runs(conn, "local") == []
    finally:
        conn.close()


def _stub_build(monkeypatch):
    monkeypatch.setattr(cli.plan_build, "config_has_credentials", lambda c: True)

    class _R:
        status = "dry_run"
        detail = ""
        patch = ""
        explanation = "ok"
        self_check_report = ""
        self_check_error = ""
        test_output = ""
        pr_url = ""

    class _Agent:
        def __init__(self, *a, **k):
            pass

        def execute(self, context):
            context.feature_build = _R()

    monkeypatch.setattr(cli.plan_build, "FeatureBuildAgent", _Agent)
    monkeypatch.setattr(cli.plan_build, "build_llm_client", lambda c: object())
    monkeypatch.setattr(cli.plan_build.ProductUnderstandingAgent, "execute", lambda self, c: None)


@pytest.mark.parametrize(
    "get_packet, expected_reason",
    [
        (lambda pid, **_: None, pa.REFUSAL_MISSING),
        (lambda pid, **_: _packet(status="draft"), pa.REFUSAL_UNSIGNED),
        (lambda pid, **_: _packet(type="ux_intent"), pa.REFUSAL_WRONG_TYPE),
        (lambda pid, **_: _packet(tenant_id="elsewhere"), pa.REFUSAL_WRONG_ORG),
        (lambda pid, **_: _packet(repo_connection_ids=["z"]), pa.REFUSAL_WRONG_ADDRESSEE),
        (lambda pid, **_: (_ for _ in ()).throw(HostedClientError("down")), pa.REFUSAL_UNREACHABLE),
    ],
)
def test_cmd_build_refuses_each_mode_nonzero_no_run(
    monitoring_paths, hosted_env, monkeypatch, capsys, tmp_path, get_packet, expected_reason
):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "task.md").write_text("Step 1.\n", encoding="utf-8")

    # cmd_build's org/addressee args are not wired through in the phase-2 path, so the
    # wrong_org / wrong_addressee modes are asserted at unit level above; here we force
    # them by having require_admitted_packet receive the identity via a partial.
    orig = pa.require_admitted_packet

    def _checked(packet_id, **kw):
        kw.setdefault("org_id", "local")
        kw.setdefault("repo_connection_id", "conn-a")
        return orig(packet_id, _get_packet=get_packet, **kw)

    monkeypatch.setattr("agent_core.packet_admission.require_admitted_packet", _checked)
    monkeypatch.setattr(
        "agent_core.packet_admission._resolve_assignment",
        lambda err, **kw: "assignee: unassigned (stubbed)",
    )

    rc = cli.plan_build.cmd_build(_build_args(repo_root))
    assert rc == 1
    err = capsys.readouterr().err
    assert "REFUSED" in err
    assert expected_reason in err
    conn = db.get_connection()
    try:
        assert db.list_runs(conn, "local") == []
    finally:
        conn.close()


def test_cmd_build_absent_packet_proceeds_missing_refuses_different_paths(
    monitoring_paths, hosted_env, monkeypatch, tmp_path, capsys
):
    """Review Note 2, at the command level: `absent` → a run record is created and the
    build proceeds; missing → no run record. Different code paths, asserted in one test."""
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "task.md").write_text("Step 1.\n", encoding="utf-8")
    _stub_build(monkeypatch)

    # missing → refuse, no run
    monkeypatch.setattr(
        "agent_core.packet_admission._hosted_get_packet", lambda pid, **_: None
    )
    assert cli.plan_build.cmd_build(_build_args(repo_root)) == 1
    conn = db.get_connection()
    try:
        assert db.list_runs(conn, "local") == []
    finally:
        conn.close()

    # absent + signed → proceed, a run record IS created
    monkeypatch.setattr(
        "agent_core.packet_admission._hosted_get_packet",
        lambda pid, **_: _packet(producer="absent", produced_by=None),
    )
    assert cli.plan_build.cmd_build(_build_args(repo_root)) == 0
    conn = db.get_connection()
    try:
        runs = db.list_runs(conn, "local")
    finally:
        conn.close()
    assert len(runs) == 1 and runs[0]["action"] == "build"


def test_cmd_build_yellow_making_packet_still_runs(
    monitoring_paths, hosted_env, monkeypatch, tmp_path
):
    """Review Note 3 — an `absent` packet makes the feature yellow (CONDITION_ABSENT);
    the build must still run. If the check consulted yellow, this would refuse."""
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "task.md").write_text("Step 1.\n", encoding="utf-8")
    _stub_build(monkeypatch)
    monkeypatch.setattr(
        "agent_core.packet_admission._hosted_get_packet",
        lambda pid, **_: _packet(producer="absent", produced_by=None),
    )
    assert cli.plan_build.cmd_build(_build_args(repo_root)) == 0
