import argparse

from agent_core.cli import jobs
from tests.agent_core.test_eval_harness import GOOD_REPORT, StubLLMClient


def _args(cases_dir):
    return argparse.Namespace(cases_dir=str(cases_dir))


def test_cmd_eval_exits_zero_when_all_cases_pass(monkeypatch):
    monkeypatch.setattr(jobs, "build_llm_client", lambda config: StubLLMClient(GOOD_REPORT))

    exit_code = jobs.cmd_eval(_args("tests/fixtures/eval_cases"))

    assert exit_code == 0


def test_cmd_eval_exits_one_when_a_case_fails(monkeypatch):
    monkeypatch.setattr(jobs, "build_llm_client", lambda config: StubLLMClient("Something completely different."))

    exit_code = jobs.cmd_eval(_args("tests/fixtures/eval_cases"))

    assert exit_code == 1


def test_cmd_eval_exits_zero_with_no_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "build_llm_client", lambda config: StubLLMClient(GOOD_REPORT))

    exit_code = jobs.cmd_eval(_args(tmp_path / "no-such-dir"))

    assert exit_code == 0
