"""Minimal client for the hosted monitoring backend (phase-b/13, ADR 0044).

Only used by `agent-cli report-run` to POST an already-completed native-skill run to
`POST /api/runs`. Deliberately dependency-free — stdlib `urllib.request` only, mirroring
the VS Code extension's use of Node's global `fetch` for the same reason (the runtime must
not grow an HTTP dependency for one call). No retry lives here: the `report-run` local
spool is the retry mechanism.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional


class HostedClientError(Exception):
    """Any non-201 outcome from the hosted API: a network failure, a timeout, a
    rejected PAT, a 5xx. Carries the parsed `{"detail": ...}` message when the
    response had one."""


def post_run(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> str:
    """POST `body` as JSON to `{api_url}/api/runs` with `Authorization: Bearer {pat}`.

    Returns the `run_id` string on `201`. Raises `HostedClientError` on anything else,
    with the server's `detail` string when present.
    """
    url = api_url.rstrip("/") + "/api/runs"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        run_id = json.loads(payload)["run_id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HostedClientError(f"201 response had no run_id: {payload[:200]!r}") from exc
    return str(run_id)


def post_baseline_section(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/baseline/sections` with a bearer PAT
    (unit D1, ADR 0047 — sibling of `post_run`).

    Returns the server's `{arc42_section, version, status}` dict on `201`. Raises
    `HostedClientError` on anything else, with the server's `detail` when present.
    """
    url = api_url.rstrip("/") + "/api/baseline/sections"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"201 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "version" not in parsed:
        raise HostedClientError(f"201 response missing 'version': {payload[:200]!r}")
    return parsed


def get_baseline_section_digest(
    *,
    api_url: str,
    pat: str,
    repo_connection_id: str,
    arc42_section: str,
    timeout: float = 10.0,
) -> Optional[str]:
    """GET `{api_url}/api/baseline/sections/digest` — the runtime's pre-draft input-gate
    (unit D1, ADR 0048 §2).

    Returns the stored `input_digest` string, or `None` when the section has no row yet
    (`404`). Raises `HostedClientError` on any transport failure or non-404 error status —
    the caller treats that as "proceed to draft" (fail-open).
    """
    query = urllib.parse.urlencode(
        {"repo_connection_id": repo_connection_id, "arc42_section": arc42_section}
    )
    url = api_url.rstrip("/") + "/api/baseline/sections/digest?" + query
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"digest response was not JSON: {payload[:200]!r}") from exc
    digest = parsed.get("input_digest") if isinstance(parsed, dict) else None
    return str(digest) if digest else None


def _detail_from(raw: bytes) -> str:
    """Best-effort extraction of a FastAPI `{"detail": ...}` message from a response body."""
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return ""
    detail = parsed.get("detail") if isinstance(parsed, dict) else None
    if isinstance(detail, str):
        return detail
    return json.dumps(detail) if detail is not None else ""
