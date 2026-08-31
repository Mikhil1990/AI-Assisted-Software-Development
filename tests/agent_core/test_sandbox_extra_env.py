"""Unit X3 / ADR 0070 §5 — the sandboxed onboarding clone's `extra_env` (its `GIT_ASKPASS`
secret) survives, while every sensitive-prefixed var (LLM keys, DB URL, GitHub App key) is
stripped from the subprocess — and cannot be smuggled back in through `extra_env` itself.
`DEFAULT_NETWORK`/`DEFAULT_MEMORY`/`DEFAULT_CPUS`/`DEFAULT_TIMEOUT_SECONDS` are untouched by
adding this parameter (Review Note 3 — a new caller, not a loosening, `K10` does not apply).
"""

import inspect

from agent_core import sandbox


def test_sandboxed_env_strips_sensitive_prefixes_and_keeps_extra(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "leak")
    monkeypatch.setenv("DATABASE_URL", "leak")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "leak")

    env = sandbox._sandboxed_env({"AGENT_PLATFORM_ONBOARD_GIT_SECRET": "kept", "ANTHROPIC_API_KEY": "smuggled"})

    assert "DATABASE_URL" not in env
    assert "GITHUB_APP_PRIVATE_KEY" not in env
    assert env["AGENT_PLATFORM_ONBOARD_GIT_SECRET"] == "kept"
    assert "ANTHROPIC_API_KEY" not in env  # extra_env cannot reintroduce a stripped var


def test_run_test_command_subprocess_env_stripped_with_extra_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("DATABASE_URL", "postgres://should-not-leak")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "priv-should-not-leak")

    code, out, err = sandbox.run_test_command(
        [
            "python3", "-c",
            "import os; print(os.environ.get('ANTHROPIC_API_KEY'), os.environ.get('DATABASE_URL'), "
            "os.environ.get('GITHUB_APP_PRIVATE_KEY'), os.environ.get('AGENT_PLATFORM_ONBOARD_GIT_SECRET'))",
        ],
        repo_root=".",
        extra_env={"AGENT_PLATFORM_ONBOARD_GIT_SECRET": "the-git-secret"},
        network="bridge",
    )
    assert code == 0, err
    assert out.strip() == "None None None the-git-secret"


def test_run_test_command_defaults_unchanged_by_extra_env_param():
    sig = inspect.signature(sandbox.run_test_command)
    assert sig.parameters["network"].default == sandbox.DEFAULT_NETWORK == "none"
    assert sig.parameters["timeout_seconds"].default == sandbox.DEFAULT_TIMEOUT_SECONDS == 1800
    assert sig.parameters["memory"].default == sandbox.DEFAULT_MEMORY == "2g"
    assert sig.parameters["cpus"].default == sandbox.DEFAULT_CPUS == "2"
    assert sig.parameters["extra_env"].default is None
