import pytest

from agent_core.integrations.confluence import (
    ConfluenceClient,
    confluence_client_from_env,
    page_to_markdown_doc as confluence_page_to_markdown_doc,
)
from agent_core.integrations.notion import (
    NotionClient,
    blocks_to_markdown,
    notion_client_from_env,
    page_to_markdown_doc as notion_page_to_markdown_doc,
)
from agent_core.integrations.slack import SlackClient, slack_client_from_env


class _FakeResponse:
    def __init__(self, json_data, status_code=200):
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json_data


class _FakeSession:
    def __init__(self, responses):
        # responses: list of (url_substring, json_data) checked in order
        self._responses = responses
        self.calls = []
        self.auth = None
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        for substring, json_data in self._responses:
            if substring in url:
                return _FakeResponse(json_data)
        raise AssertionError(f"Unexpected GET {url}")

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return _FakeResponse({}, status_code=200)


# --- Confluence --------------------------------------------------------

def test_confluence_get_page_and_render():
    session = _FakeSession(
        [
            (
                "/wiki/rest/api/content/123",
                {
                    "id": "123",
                    "title": "Payments Runbook",
                    "body": {"storage": {"value": "<h1>Runbook</h1><p>Retry <strong>idempotently</strong>.</p>"}},
                    "_links": {"webui": "/spaces/ENG/pages/123"},
                },
            )
        ]
    )
    client = ConfluenceClient("https://acme.atlassian.net", "a@b.com", "token", session=session)
    page = client.get_page("123")
    doc = confluence_page_to_markdown_doc(page, client.base_url)

    assert 'source: confluence' in doc
    assert 'id: "123"' in doc
    assert "Payments Runbook" in doc
    assert "**idempotently**" in doc
    assert "https://acme.atlassian.net/spaces/ENG/pages/123" in doc


def test_confluence_list_space_pages():
    session = _FakeSession(
        [("/wiki/rest/api/content", {"results": [{"id": "1"}, {"id": "2"}]})]
    )
    client = ConfluenceClient("https://acme.atlassian.net", "a@b.com", "token", session=session)
    pages = client.list_space_pages("ENG")
    assert [p["id"] for p in pages] == ["1", "2"]


def test_confluence_client_from_env_requires_all_vars(monkeypatch):
    monkeypatch.delenv("CONFLUENCE_BASE_URL", raising=False)
    monkeypatch.delenv("CONFLUENCE_EMAIL", raising=False)
    monkeypatch.delenv("CONFLUENCE_API_TOKEN", raising=False)
    assert confluence_client_from_env() is None

    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://x.atlassian.net")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "a@b.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "tok")
    client = confluence_client_from_env()
    assert isinstance(client, ConfluenceClient)


# --- Notion --------------------------------------------------------

def test_notion_page_and_blocks_render():
    session = _FakeSession(
        [
            (
                "/pages/abc",
                {
                    "id": "abc",
                    "url": "https://notion.so/abc",
                    "properties": {"Name": {"type": "title", "title": [{"plain_text": "Onboarding Guide"}]}},
                },
            ),
            (
                "/blocks/abc/children",
                {
                    "results": [
                        {"type": "heading_1", "heading_1": {"rich_text": [{"plain_text": "Intro"}]}},
                        {
                            "type": "bulleted_list_item",
                            "bulleted_list_item": {"rich_text": [{"plain_text": "Step one"}]},
                        },
                    ],
                    "has_more": False,
                },
            ),
        ]
    )
    client = NotionClient("secret", session=session)
    page = client.get_page("abc")
    blocks = client.get_block_children("abc")
    body_md = blocks_to_markdown(blocks)
    doc = notion_page_to_markdown_doc(page, body_md)

    assert 'source: notion' in doc
    assert "Onboarding Guide" in doc
    assert "# Intro" in body_md
    assert "- Step one" in body_md


def test_notion_get_block_children_paginates():
    session = _FakeSession(
        [
            (
                "/blocks/abc/children",
                {"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "p1"}]}}], "has_more": False},
            ),
        ]
    )
    client = NotionClient("secret", session=session)
    blocks = client.get_block_children("abc")
    assert len(blocks) == 1


def test_notion_client_from_env(monkeypatch):
    monkeypatch.delenv("NOTION_API_KEY", raising=False)
    assert notion_client_from_env() is None
    monkeypatch.setenv("NOTION_API_KEY", "secret")
    assert isinstance(notion_client_from_env(), NotionClient)


# --- Slack --------------------------------------------------------

def test_slack_post_message():
    session = _FakeSession([])
    client = SlackClient("https://hooks.slack.com/services/x", session=session)
    ok = client.post_message("hello")
    assert ok is True
    assert session.calls[0][1] == {"text": "hello"}


def test_slack_client_from_env(monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    assert slack_client_from_env() is None
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/x")
    assert isinstance(slack_client_from_env(), SlackClient)
