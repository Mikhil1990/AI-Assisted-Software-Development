import logging
import time
from typing import Optional

import jwt
import requests

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"


def create_app_jwt(app_id: str, private_key: str, lifetime_seconds: int = 600) -> str:
    """Create a short-lived JWT for GitHub App authentication."""
    now = int(time.time())
    payload = {
        "iat": now - 60,
        "exp": now + lifetime_seconds,
        "iss": app_id,
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


def get_installation_token(
    app_id: str,
    private_key: str,
    installation_id: int,
    repositories: Optional[list[str]] = None,
) -> str:
    """Exchange GitHub App credentials for an installation access token."""
    app_jwt = create_app_jwt(app_id, private_key)
    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = {}
    if repositories:
        body["repositories"] = repositories

    url = f"{GITHUB_API_BASE}/app/installations/{installation_id}/access_tokens"
    response = requests.post(url, headers=headers, json=body or None, timeout=30)
    if response.status_code != 201:
        raise RuntimeError(
            f"Failed to get installation token (HTTP {response.status_code}): {response.text}"
        )

    token = response.json().get("token")
    if not token:
        raise RuntimeError("GitHub installation token response missing 'token' field")
    return token
