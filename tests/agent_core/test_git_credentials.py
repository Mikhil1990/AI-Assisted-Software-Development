"""Unit X3 / ADR 0070 §1-§3 — the provider credential dispatch.

Two Evaluation Criteria from `tasks/02` land here:
- `resolve_git_credential` returns `None` when nothing is configured (→ ambient git auth,
  the public-repo / local-mode path unchanged);
- the dispatch is a frozen module-level mapping, no `if provider ==` branching.
"""

import re
from pathlib import Path

from agent_core import git_credentials
from agent_monitoring import db

REPO_ROOT = Path(__file__).resolve().parents[2]


def _conn(tmp_path):
    conn = db.get_connection(tmp_path / "m.db")  # get_connection() brings schema to head
    db.create_org(conn, "org-x", name="org-x")
    return conn


def test_returns_none_when_nothing_configured(tmp_path):
    conn = _conn(tmp_path)
    connection = {"provider": "github", "remote_url": "https://github.com/o/r.git"}
    assert git_credentials.resolve_git_credential("github", "org-x", connection, conn) is None
    assert git_credentials.resolve_git_credential("ado", "org-x", connection, conn) is None
    assert git_credentials.resolve_git_credential("gitlab", "org-x", connection, conn) is None
    assert git_credentials.resolve_git_credential("weird-provider", "org-x", connection, conn) is None


def test_ado_pat_from_env_resolves(tmp_path, monkeypatch):
    conn = _conn(tmp_path)
    monkeypatch.setenv("ADO_PAT", "pat-abc-123")
    cred = git_credentials.resolve_git_credential(
        "ado", "org-x", {"provider": "ado", "remote_url": "https://dev.azure.com/o/_git/r"}, conn
    )
    assert cred == ("pat", "pat-abc-123")


def test_missing_credential_message_names_the_binding(tmp_path):
    conn = _conn(tmp_path)
    msg = git_credentials.missing_credential_message("ado", "org-x", {"provider": "ado"}, conn)
    assert "secret store" in msg
    gh = git_credentials.missing_credential_message("github", "org-x", {"provider": "github"}, conn)
    assert "installation" in gh


def test_dispatch_is_a_frozen_module_level_mapping():
    src = (REPO_ROOT / "agent_core" / "git_credentials.py").read_text()
    assert re.search(r"^_ADAPTERS = \{", src, re.M), "expected a module-level _ADAPTERS mapping"
    # ADR 0068's frozen-dispatch rule: provider branching lives ONLY in git_credentials.py.
    # The clone path itself (onboarding.py) must dispatch, never branch.
    onboarding = (REPO_ROOT / "agent_core" / "agents" / "onboarding.py").read_text()
    assert not re.search(r"\bprovider\b\s*==", onboarding), "onboarding.py branches on provider"
