"""Slack notification connector — Incoming Webhook only (no OAuth app/bot token needed).

MVP for the "Notification / approval routing" gap: pushes a message when a new approval
item lands in the inbox, so the operator doesn't have to poll `/approvals`. No Teams/email
yet, no SLA tracking, no interactive Slack buttons — see
docs/status/current-implementation.md's "Connectors not yet built" table.
"""

import os
from typing import Optional

import requests


class SlackClient:
    def __init__(self, webhook_url: str, session: Optional[requests.Session] = None):
        self.webhook_url = webhook_url
        self.session = session or requests.Session()

    def post_message(self, text: str) -> bool:
        resp = self.session.post(self.webhook_url, json={"text": text}, timeout=10)
        return resp.status_code == 200


def slack_client_from_env() -> Optional[SlackClient]:
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL")
    if not webhook_url:
        return None
    return SlackClient(webhook_url)
