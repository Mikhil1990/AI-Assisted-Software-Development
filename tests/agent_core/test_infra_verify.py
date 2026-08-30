"""unit R7 (spec phase-b/22) tasks/02 — the read-only `expected_check` verification loop.

Criteria 1 & 2: a matching stubbed state → `pass`; a non-matching state → `fail`; a check
with no comparable observation → `unverified` (never a silent `pass`).
"""

from agent_core.cloud_ops.proposal import ChangeProposal, ExpectedCheck, ProposedCommand
from agent_core.cloud_ops.verify import run_expected_checks

_P = ChangeProposal(
    summary="add applogs",
    rationale="r",
    risk="low",
    commands=[ProposedCommand(cloud="azure", argv=["az", "storage", "account", "create"])],
    expected_check=[
        ExpectedCheck(argv=["az", "storage", "account", "show", "--name", "applogs"], expect="applogs")
    ],
)


def test_matching_state_passes():
    result = run_expected_checks(_P, reader=lambda argv: '{"name": "applogs", "provisioningState": "Succeeded"}')
    assert result.status_for(["az", "storage", "account", "show", "--name", "applogs"]) == "pass"
    assert result.ok


def test_non_matching_state_fails():
    result = run_expected_checks(_P, reader=lambda argv: '{"name": "otherthing"}')
    assert result.status_for(["az", "storage", "account", "show", "--name", "applogs"]) == "fail"
    assert not result.ok


def test_no_observation_is_unverified_never_silent_pass():
    result = run_expected_checks(_P, reader=lambda argv: None)
    assert result.status_for(["az", "storage", "account", "show", "--name", "applogs"]) == "unverified"
    assert not result.ok  # absence of a failure is not success


def test_default_reader_observes_nothing():
    result = run_expected_checks(_P)
    assert all(o.status == "unverified" for o in result.outcomes)
    assert not result.ok


def test_reader_exception_is_unverified_not_pass():
    def boom(argv):
        raise RuntimeError("read failed")

    result = run_expected_checks(_P, reader=boom)
    assert result.outcomes[0].status == "unverified"
