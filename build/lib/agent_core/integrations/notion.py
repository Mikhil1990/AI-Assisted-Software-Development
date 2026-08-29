"""Notion REST API connector — read-only page/block fetch for `agent-cli sync-docs`.

MVP: integration-token auth (no OAuth flow), fetch a page's properties + block children
and render to markdown. No write-back, no database queries yet (only explicit page IDs)
— see docs/status/current-implementation.md's "Connectors not yet built" table.
"""

import os
from typing import Dict, List, Optional

import requests

NOTION_API_VERSION = "2022-06-28"
NOTION_API_BASE = "https://api.notion.com/v1"


class NotionClient:
    def __init__(self, api_key: str, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self.session.headers.update(
            {"Authorization": f"Bearer {api_key}", "Notion-Version": NOTION_API_VERSION}
        )

    def get_page(self, page_id: str) -> Dict:
        resp = self.session.get(f"{NOTION_API_BASE}/pages/{page_id}", timeout=30)
        resp.raise_for_status()
        return resp.json()

    def get_block_children(self, block_id: str) -> List[Dict]:
        results: List[Dict] = []
        cursor = None
        while True:
            params = {"page_size": 100}
            if cursor:
                params["start_cursor"] = cursor
            resp = self.session.get(f"{NOTION_API_BASE}/blocks/{block_id}/children", params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            results.extend(data.get("results", []))
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return results


def notion_client_from_env() -> Optional[NotionClient]:
    api_key = os.environ.get("NOTION_API_KEY")
    if not api_key:
        return None
    return NotionClient(api_key)


def _rich_text_to_markdown(rich_text: List[Dict]) -> str:
    parts = []
    for rt in rich_text:
        text = rt.get("plain_text", "")
        annotations = rt.get("annotations", {})
        href = rt.get("href")
        if annotations.get("code"):
            text = f"`{text}`"
        if annotations.get("bold"):
            text = f"**{text}**"
        if annotations.get("italic"):
            text = f"*{text}*"
        if href:
            text = f"[{text}]({href})"
        parts.append(text)
    return "".join(parts)


def blocks_to_markdown(blocks: List[Dict]) -> str:
    lines = []
    for block in blocks:
        block_type = block.get("type", "")
        data = block.get(block_type, {})
        text = _rich_text_to_markdown(data.get("rich_text", []))
        if block_type == "heading_1":
            lines.append(f"\n# {text}\n")
        elif block_type == "heading_2":
            lines.append(f"\n## {text}\n")
        elif block_type == "heading_3":
            lines.append(f"\n### {text}\n")
        elif block_type == "bulleted_list_item":
            lines.append(f"- {text}")
        elif block_type == "numbered_list_item":
            lines.append(f"1. {text}")
        elif block_type == "to_do":
            checked = "x" if data.get("checked") else " "
            lines.append(f"- [{checked}] {text}")
        elif block_type == "code":
            language = data.get("language", "")
            lines.append(f"\n```{language}\n{text}\n```\n")
        elif block_type == "quote":
            lines.append(f"> {text}")
        elif block_type == "paragraph":
            lines.append(text)
        elif text:
            lines.append(text)
    return "\n".join(lines).strip() + "\n"


def page_to_markdown_doc(page: Dict, blocks_markdown: str) -> str:
    """Render a Notion page (from get_page + blocks_to_markdown(get_block_children(...)))
    as a markdown doc with YAML frontmatter — the shape ProductUnderstandingAgent's
    synced-docs scan expects."""
    title = "Untitled"
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            title_rich = prop.get("title", [])
            if title_rich:
                title = "".join(t.get("plain_text", "") for t in title_rich)
            break
    page_id = page.get("id", "")
    url = page.get("url", "")
    safe_title = title.replace('"', "'")
    frontmatter = (
        "---\n"
        "source: notion\n"
        f'id: "{page_id}"\n'
        f'title: "{safe_title}"\n'
        f'url: "{url}"\n'
        "---\n\n"
    )
    return frontmatter + f"# {title}\n\n" + blocks_markdown
