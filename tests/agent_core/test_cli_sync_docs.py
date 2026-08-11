import argparse

import pytest

from agent_core import cli
from agent_core.integrations import confluence as confluence_module
from agent_core.integrations import notion as notion_module


def test_cmd_sync_docs_confluence_by_page_id(tmp_path, monkeypatch):
    class FakeClient:
        base_url = "https://acme.atlassian.net"

        def get_page(self, page_id):
            return {
                "id": page_id,
                "title": f"Doc {page_id}",
                "body": {"storage": {"value": "<p>Hello</p>"}},
                "_links": {"webui": f"/pages/{page_id}"},
            }

    monkeypatch.setattr(confluence_module, "confluence_client_from_env", lambda: FakeClient())

    args = argparse.Namespace(
        source="confluence",
        page_id=["1", "2"],
        space_key=None,
        limit=50,
        repo_path=str(tmp_path),
        output_dir="constitution/docs",
    )
    exit_code = cli.cmd_sync_docs(args)
    assert exit_code == 0

    out_dir = tmp_path / "constitution" / "docs"
    assert (out_dir / "confluence-1.md").exists()
    assert (out_dir / "confluence-2.md").exists()
    content = (out_dir / "confluence-1.md").read_text(encoding="utf-8")
    assert "source: confluence" in content
    assert "Doc 1" in content


def test_cmd_sync_docs_confluence_missing_client_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(confluence_module, "confluence_client_from_env", lambda: None)
    args = argparse.Namespace(
        source="confluence",
        page_id=["1"],
        space_key=None,
        limit=50,
        repo_path=str(tmp_path),
        output_dir="constitution/docs",
    )
    assert cli.cmd_sync_docs(args) == 1


def test_cmd_sync_docs_confluence_requires_page_id_or_space_key(tmp_path, monkeypatch):
    class FakeClient:
        base_url = "https://acme.atlassian.net"

    monkeypatch.setattr(confluence_module, "confluence_client_from_env", lambda: FakeClient())
    args = argparse.Namespace(
        source="confluence", page_id=None, space_key=None, limit=50, repo_path=str(tmp_path), output_dir="docs"
    )
    assert cli.cmd_sync_docs(args) == 1


def test_cmd_sync_docs_notion_by_page_id(tmp_path, monkeypatch):
    class FakeClient:
        def get_page(self, page_id):
            return {
                "id": page_id,
                "url": f"https://notion.so/{page_id}",
                "properties": {"Name": {"type": "title", "title": [{"plain_text": "Notion Doc"}]}},
            }

        def get_block_children(self, page_id):
            return [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Body text"}]}}]

    monkeypatch.setattr(notion_module, "notion_client_from_env", lambda: FakeClient())

    args = argparse.Namespace(
        source="notion",
        page_id=["abc"],
        space_key=None,
        limit=50,
        repo_path=str(tmp_path),
        output_dir="constitution/docs",
    )
    exit_code = cli.cmd_sync_docs(args)
    assert exit_code == 0

    content = (tmp_path / "constitution" / "docs" / "notion-abc.md").read_text(encoding="utf-8")
    assert "source: notion" in content
    assert "Notion Doc" in content
    assert "Body text" in content


def test_cmd_sync_docs_unknown_source_errors(tmp_path):
    # argparse's `choices=` normally blocks this at parse time; cmd_sync_docs still
    # guards against it directly for callers that build a Namespace by hand (as these
    # tests do) rather than going through argparse.
    args = argparse.Namespace(
        source="sharepoint", page_id=None, space_key=None, limit=50, repo_path=str(tmp_path), output_dir="docs"
    )
    assert cli.cmd_sync_docs(args) == 1
