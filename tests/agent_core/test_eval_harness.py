from pathlib import Path

from agent_core import eval_harness

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "eval_cases"

GOOD_REPORT = (
    "## Change Impact Analysis\n\n"
    "This diff touches `payments/retry.py`, which was implicated in the 2024-11 payment\n"
    "retry outage. Recommend adding an idempotency key check before merging."
)


class _StubConfig:
    model = "stub-model"


class StubLLMClient:
    def __init__(self, response: str):
        self.config = _StubConfig()
        self.response = response

    def call(self, system_prompt: str, user_content: str) -> str:
        return self.response


def test_discover_cases_finds_payment_retry_fixture():
    cases = eval_harness.discover_cases(FIXTURES_DIR)
    assert any(c.name == "payment-retry" for c in cases)


def test_run_case_passes_when_output_matches_saved_good():
    case_dir = FIXTURES_DIR / "payment-retry"

    result = eval_harness.run_case(case_dir, StubLLMClient(GOOD_REPORT))

    assert result.passed is True
    assert result.error is None


def test_run_case_fails_when_output_drifts():
    case_dir = FIXTURES_DIR / "payment-retry"

    result = eval_harness.run_case(case_dir, StubLLMClient("Something completely different."))

    assert result.passed is False
    assert result.actual == "Something completely different."


def test_run_case_missing_files_reports_error(tmp_path):
    empty_case = tmp_path / "empty-case"
    empty_case.mkdir()

    result = eval_harness.run_case(empty_case, StubLLMClient(GOOD_REPORT))

    assert result.passed is False
    assert result.error is not None
    assert "missing required file" in result.error


def test_run_eval_over_fixtures_dir():
    results = eval_harness.run_eval(FIXTURES_DIR, StubLLMClient(GOOD_REPORT))

    assert len(results) == 1
    assert results[0].name == "payment-retry"
    assert results[0].passed is True


def test_format_results_summarizes_pass_fail():
    results = eval_harness.run_eval(FIXTURES_DIR, StubLLMClient(GOOD_REPORT))

    output = eval_harness.format_results(results)

    assert "[PASS] payment-retry" in output
    assert "1/1 cases passed." in output
