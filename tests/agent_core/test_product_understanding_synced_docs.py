from pathlib import Path

from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.context.context_bus import ContextBus


def _write_codebase_map(repo_root: Path) -> None:
    (repo_root / "codebase-map.json").write_text(
        '{"root": "", "files": [], "edges": [], "endpoints": [], "entities": []}',
        encoding="utf-8",
    )


def test_synced_docs_are_listed_when_present(tmp_path):
    _write_codebase_map(tmp_path)
    docs_dir = tmp_path / "constitution" / "docs"
    docs_dir.mkdir(parents=True)
    (docs_dir / "confluence-1.md").write_text(
        '---\nsource: confluence\nid: "1"\ntitle: "Payments Runbook"\nurl: "https://x/1"\n---\n\n# Payments Runbook\n',
        encoding="utf-8",
    )
    (docs_dir / "notion-2.md").write_text(
        '---\nsource: notion\nid: "2"\ntitle: "Onboarding"\nurl: "https://y/2"\n---\n\n# Onboarding\n',
        encoding="utf-8",
    )

    context = ContextBus(modified_files=["app.py"], metadata={"repo_root": str(tmp_path)})
    ProductUnderstandingAgent().execute(context)

    titles = {d["title"] for d in context.product_understanding.synced_docs}
    sources = {d["source"] for d in context.product_understanding.synced_docs}
    assert titles == {"Payments Runbook", "Onboarding"}
    assert sources == {"confluence", "notion"}


def test_synced_docs_empty_when_dir_missing(tmp_path):
    _write_codebase_map(tmp_path)
    context = ContextBus(modified_files=["app.py"], metadata={"repo_root": str(tmp_path)})
    ProductUnderstandingAgent().execute(context)
    assert context.product_understanding.synced_docs == []


def test_synced_docs_skip_files_without_frontmatter(tmp_path):
    _write_codebase_map(tmp_path)
    docs_dir = tmp_path / "constitution" / "docs"
    docs_dir.mkdir(parents=True)
    (docs_dir / "not-a-doc.md").write_text("# Just a heading, no frontmatter\n", encoding="utf-8")

    context = ContextBus(modified_files=["app.py"], metadata={"repo_root": str(tmp_path)})
    ProductUnderstandingAgent().execute(context)
    assert context.product_understanding.synced_docs == []
