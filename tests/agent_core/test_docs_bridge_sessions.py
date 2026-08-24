from pathlib import Path

from agent_core.context import docs_bridge


def _write_codebase_map(repo_root: Path) -> None:
    (repo_root / "codebase-map.json").write_text(
        '{"root": "", "files": [], "edges": [{"from": "checkout.py", "to": "cart.py"}], "endpoints": [], "entities": []}',
        encoding="utf-8",
    )


def _digest_md(session_id: str, files) -> str:
    files_yaml = "\n".join(f"  - {f}" for f in files)
    return f"---\ntitle: Session {session_id}\nsession_id: {session_id}\nfiles:\n{files_yaml}\n---\n\n# Session {session_id}\n"


def test_materialize_writes_one_file_per_session(tmp_path):
    sessions = [
        {"id": "sess-1", "digest_markdown": _digest_md("sess-1", ["checkout.py"]), "expires_at": None},
        {"id": "sess-2", "digest_markdown": _digest_md("sess-2", ["cart.py"]), "expires_at": None},
    ]
    written = docs_bridge.materialize_session_digests(tmp_path, sessions)

    assert written == 2
    digests_dir = tmp_path / "session-digests"
    assert (digests_dir / "sess-1.md").is_file()
    assert (digests_dir / "sess-2.md").is_file()


def test_materialize_skips_expired_sessions(tmp_path):
    sessions = [
        {"id": "sess-old", "digest_markdown": _digest_md("sess-old", ["a.py"]), "expires_at": "2020-01-01T00:00:00"},
        {"id": "sess-new", "digest_markdown": _digest_md("sess-new", ["b.py"]), "expires_at": "2099-01-01T00:00:00"},
    ]
    written = docs_bridge.materialize_session_digests(tmp_path, sessions, now="2026-08-24T00:00:00")

    assert written == 1
    digests_dir = tmp_path / "session-digests"
    assert not (digests_dir / "sess-old.md").exists()
    assert (digests_dir / "sess-new.md").is_file()


def test_materialize_prunes_stale_files_from_prior_run(tmp_path):
    digests_dir = tmp_path / "session-digests"
    digests_dir.mkdir()
    (digests_dir / "gone.md").write_text("stale", encoding="utf-8")

    docs_bridge.materialize_session_digests(tmp_path, [])

    assert not (digests_dir / "gone.md").exists()


def test_materialized_digest_is_indexed_and_retrievable(tmp_path):
    _write_codebase_map(tmp_path)
    sessions = [{"id": "sess-1", "digest_markdown": _digest_md("sess-1", ["checkout.py"]), "expires_at": None}]
    docs_bridge.materialize_session_digests(tmp_path, sessions)

    docs_bridge.build_index(tmp_path, doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + ("session-digests",))

    relevant = docs_bridge.docs_relevant_to_files(tmp_path, {"checkout.py"})
    assert relevant == {"session-digests/sess-1.md"}


def test_default_build_index_call_unaffected_by_session_digests(tmp_path):
    """DEFAULT_DOC_ROOTS itself must stay unchanged — build_index() with no doc_roots
    argument must not walk session-digests/."""
    _write_codebase_map(tmp_path)
    sessions = [{"id": "sess-1", "digest_markdown": _digest_md("sess-1", ["checkout.py"]), "expires_at": None}]
    docs_bridge.materialize_session_digests(tmp_path, sessions)

    stats = docs_bridge.build_index(tmp_path)
    assert stats["docs_indexed"] == 0
