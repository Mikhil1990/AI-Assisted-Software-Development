"""`agent-cli doctor`'s hosted-reachability probe (unit D11, ADR 0101 §Consequences,
spec phase-d/20 tasks/02) — an operator hitting a fail-closed admission refusal needs to
be able to tell that is what happened."""

import argparse

import pytest

from agent_core.cli import jobs


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("AGENT_PLATFORM_API_URL", "AGENT_PLATFORM_PAT"):
        monkeypatch.delenv(k, raising=False)
    from agent_core.context import codebase_map_project as cmp

    monkeypatch.setattr(
        cmp, "resolve_binary_with_reason", lambda explicit=None: ("/usr/bin/codebase-memory-mcp", "found on PATH")
    )
    monkeypatch.setattr(cmp, "binary_version", lambda _path: "0.10.8")


def _run(monkeypatch, capsys):
    rc = jobs.cmd_doctor(argparse.Namespace(repo_path=None))
    return rc, capsys.readouterr().out


def test_doctor_reports_reachable_and_authenticated(monkeypatch, capsys):
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-xyz")
    monkeypatch.setattr(
        "agent_core.hosted_client.probe_hosted",
        lambda **_: (True, True, "reachable and authenticated as dev@vyomgrid.com"),
    )
    rc, out = _run(monkeypatch, capsys)
    assert rc == 0
    assert "hosted app reachable + authenticated" in out
    assert "authenticated as dev@vyomgrid.com" in out


def test_doctor_reports_unreachable_and_exits_nonzero(monkeypatch, capsys):
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-xyz")
    monkeypatch.setattr(
        "agent_core.hosted_client.probe_hosted",
        lambda **_: (False, False, "could not reach https://hosted.test: [Errno 111] Connection refused"),
    )
    rc, out = _run(monkeypatch, capsys)
    assert rc == 1
    assert "could not reach https://hosted.test" in out
    assert "fail closed" in out
