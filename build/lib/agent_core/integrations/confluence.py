"""Confluence Cloud REST API connector — read-only page fetch for `agent-cli sync-docs`.

MVP: API-token auth (Confluence Cloud's basic-auth-with-token model), fetch by page ID
or list+fetch a whole space. No write-back, no webhook/live-sync — see
docs/status/current-implementation.md's "Connectors not yet built" table for the on-demand
sync decision this matches.
"""

import os
from typing import Dict, List, Optional

import requests

from agent_core.integrations.html_markdown import html_to_markdown


class ConfluenceClient:
    def __init__(self, base_url: str, email: str, api_token: str, session: Optional[requests.Session] = None):
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.session.auth = (email, api_token)
        self.session.headers.update({"Accept": "application/json"})

    def get_page(self, page_id: str) -> Dict:
        resp = self.session.get(
            f"{self.base_url}/wiki/rest/api/content/{page_id}",
            params={"expand": "body.storage,version"},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def list_space_pages(self, space_key: str, limit: int = 50) -> List[Dict]:
        resp = self.session.get(
            f"{self.base_url}/wiki/rest/api/content",
            params={"spaceKey": space_key, "type": "page", "limit": limit},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json().get("results", [])


def confluence_client_from_env() -> Optional[ConfluenceClient]:
    base_url = os.environ.get("CONFLUENCE_BASE_URL")
    email = os.environ.get("CONFLUENCE_EMAIL")
    api_token = os.environ.get("CONFLUENCE_API_TOKEN")
    if not (base_url and email and api_token):
        return None
    return ConfluenceClient(base_url, email, api_token)


def page_to_markdown_doc(page: Dict, base_url: str) -> str:
    """Render a Confluence page (from get_page/list_space_pages) as a markdown doc with
    YAML frontmatter — the shape ProductUnderstandingAgent's synced-docs scan expects."""
    title = page.get("title", "Untitled")
    page_id = page.get("id", "")
    storage_html = page.get("body", {}).get("storage", {}).get("value", "")
    body_md = html_to_markdown(storage_html) if storage_html else "(no content — page summary only, run get_page for full body)\n"
    webui = page.get("_links", {}).get("webui", "")
    url = f"{base_url.rstrip('/')}{webui}" if webui else ""
    safe_title = title.replace('"', "'")
    frontmatter = (
        "---\n"
        "source: confluence\n"
        f'id: "{page_id}"\n'
        f'title: "{safe_title}"\n'
        f'url: "{url}"\n'
        "---\n\n"
    )
    return frontmatter + f"# {title}\n\n" + body_md
