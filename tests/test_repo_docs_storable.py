"""The storable-text guard on repo docs pages (ADR 0232 §2, spec phase-b/84 VD4)."""
import pytest

from agent_core.repo_docs import UnstorableText, assert_storable, redact_secrets

COPIED = "    result = compute_the_weighted_score(items, weights, normalise=True, floor=0.0)"


def test_a_fenced_code_block_is_refused():
    with pytest.raises(UnstorableText):
        assert_storable("# Page\n```python\nx = 1\n```\n", {})


def test_a_long_line_copied_from_a_read_file_is_refused():
    assert len(COPIED.strip()) >= 60
    with pytest.raises(UnstorableText):
        assert_storable(f"# Page\n{COPIED.strip()}\n", {"src/scoring.py": f"def f():\n{COPIED}\n"})


def test_a_secret_shaped_assignment_is_masked_not_refused():
    out = redact_secrets("# Page\nAPI_KEY=abc123\n")
    assert "abc123" not in out and "**•••**" in out


def test_a_clean_folder_page_passes():
    body = (
        "# `agent_core/`\n\nWhat it does: scores changes.\n\n"
        "- `agent_core/scoring.py` defines `ChangeScorer`\n"
        "- reads the env var `SCORING_API_KEY` (name only)\n"
    )
    assert_storable(body, {"agent_core/scoring.py": f"def f():\n{COPIED}\n"})
