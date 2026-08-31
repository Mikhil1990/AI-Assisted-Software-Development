"""Unit X3 / ADR 0070 §3 — git output is redacted before it reaches onboarding_state,
an API response or a log line."""

from agent_core.git_redaction import redact_git_output, url_has_embedded_credentials


def test_redacts_named_secret_and_url_credential_form():
    out = redact_git_output("fatal: https://u:abc123@h/r not found", ["abc123"])
    assert "abc123" not in out
    assert "u:" not in out
    assert "***" in out


def test_redacts_embedded_credential_with_no_secret_in_hand():
    # A legacy stored URL may carry a PAT no caller passed in `secrets` (Review Note 1).
    out = redact_git_output("Cloning https://ghp_deadbeef@github.com/o/r.git ...")
    assert "ghp_deadbeef" not in out
    assert "https://***@github.com/o/r.git" in out


def test_passes_clean_text_through():
    assert redact_git_output("fatal: repository not found") == "fatal: repository not found"
    assert redact_git_output(None) is None


def test_url_has_embedded_credentials():
    assert url_has_embedded_credentials("https://u:t@github.com/o/r.git")
    assert url_has_embedded_credentials("https://token@github.com/o/r.git")
    assert not url_has_embedded_credentials("https://github.com/o/r.git")
    assert not url_has_embedded_credentials("git@github.com:o/r.git")
    assert not url_has_embedded_credentials("")
