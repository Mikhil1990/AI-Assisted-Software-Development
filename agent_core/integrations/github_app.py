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


def exchange_user_authorization_code(client_id: str, client_secret: str, code: str) -> str:
    """Swap the one-time `code` GitHub hands the install callback for a user access token
    (ADR 0128 §1). The caller uses it once and discards it — never store or log it."""
    response = requests.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        data={"client_id": client_id, "client_secret": client_secret, "code": code},
        timeout=30,
    )
    body = response.json() if response.status_code == 200 else {}
    token = body.get("access_token")
    if not token:
        # GitHub answers a bad/expired code with 200 + {"error": ...}; never echo the code.
        raise RuntimeError(
            f"GitHub user authorization failed (HTTP {response.status_code}): {body.get('error') or 'no access_token'}"
        )
    return token


def user_can_access_installation(user_token: str, installation_id: int) -> bool:
    """True when `installation_id` is among the installations of this App the user can see
    (`GET /user/installations`) — the proof the id was not typed into the callback URL
    (ADR 0128 §1). Pages through the whole list; raises on any non-200."""
    headers = {
        "Authorization": f"Bearer {user_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    page = 1
    while True:
        response = requests.get(
            f"{GITHUB_API_BASE}/user/installations",
            headers=headers,
            params={"per_page": 100, "page": page},
            timeout=30,
        )
        if response.status_code != 200:
            raise RuntimeError(f"GitHub installation lookup failed (HTTP {response.status_code})")
        installations = response.json().get("installations") or []
        if any(i.get("id") == installation_id for i in installations):
            return True
        if len(installations) < 100:
            return False
        page += 1


def get_installation_token(
    app_id: str,
    private_key: str,
    installation_id: int,
    repositories: Optional[list[str]] = None,
) -> str:
    """Exchange GitHub App credentials for an installation access token.

    `repositories`, if given, must be bare repo names — GitHub's access-token API 422s on
    an `owner/repo` form. Callers may pass either; `owner/repo` is normalized here so a
    caller that already strips the owner (e.g. `pipeline_query_github.py`) is unaffected.
    """
    app_jwt = create_app_jwt(app_id, private_key)
    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = {}
    if repositories:
        body["repositories"] = [r.split("/")[-1] for r in repositories]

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
