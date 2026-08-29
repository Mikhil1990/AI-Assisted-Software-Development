import base64
import logging
import os
import re
from typing import Dict, Optional

import requests

from agent_core.models.ticket import Ticket

logger = logging.getLogger(__name__)

ADO_API_VERSION = "7.1"

# Prefix on every comment this codebase posts back to a work item (Verified Decision D3,
# phase-2/03 task 03 step 5) — lets a team `grep`/filter agent-authored comments apart
# from human ones in the ADO Boards UI or via the Comments REST API.
AGENT_COMMENT_MARKER = "[agent-platform:spec]"

_WORK_ITEM_URL_RE = re.compile(
    r"^https://dev\.azure\.com/(?P<org>[^/]+)/(?P<project>[^/]+)/_workitems/edit/(?P<id>\d+)/?$"
)


def _api_headers(pat: str) -> Dict[str, str]:
    token = base64.b64encode(f":{pat}".encode("utf-8")).decode("ascii")
    return {
        "Authorization": f"Basic {token}",
        "Accept": "application/json",
    }


def _resolve_pat() -> str:
    from agent_core.secrets import default_resolver

    pat = default_resolver().resolve("ado-pat", env_var="ADO_PAT")
    if not pat:
        raise RuntimeError(
            "ADO_PAT is required to call Azure DevOps Boards (set as an env var, or "
            "configure a secret store for this tenant)"
        )
    return pat


def _parse_work_item_ref(
    key_or_url: str, organization: Optional[str], project: Optional[str]
) -> tuple:
    match = _WORK_ITEM_URL_RE.match(key_or_url)
    if match:
        return match.group("org"), match.group("project"), match.group("id")

    organization = organization or os.environ.get("ADO_ORGANIZATION")
    project = project or os.environ.get("ADO_PROJECT")
    if not organization or not project:
        raise ValueError(
            f"'{key_or_url}' is a bare work-item id, not a work-item URL — pass "
            "organization/project, or set ADO_ORGANIZATION/ADO_PROJECT"
        )
    return organization, project, key_or_url


def _map_acceptance_criteria(raw_field: str) -> list:
    """ADO's Acceptance Criteria custom field is a single HTML/markdown blob, not a
    list — split into lines so `Ticket.acceptance_criteria` is a flat list like every
    other provider's normalized shape."""
    if not raw_field:
        return []
    text = re.sub(r"<[^>]+>", "\n", raw_field)
    return [line.strip("-*• \t") for line in text.splitlines() if line.strip(" \t-*•")]


def get_ticket(
    key_or_url: str, organization: Optional[str] = None, project: Optional[str] = None
) -> Ticket:
    """Fetch one ADO Boards work item and normalize it into a `Ticket`."""
    org, proj, work_item_id = _parse_work_item_ref(key_or_url, organization, project)
    pat = _resolve_pat()

    url = (
        f"https://dev.azure.com/{org}/{proj}/_apis/wit/workitems/{work_item_id}"
        f"?$expand=all&api-version={ADO_API_VERSION}"
    )
    resp = requests.get(url, headers=_api_headers(pat), timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to fetch ADO work item (HTTP {resp.status_code}): {resp.text}")

    raw = resp.json()
    fields = raw.get("fields", {})
    acceptance_criteria = _map_acceptance_criteria(
        fields.get("Microsoft.VSTS.Common.AcceptanceCriteria", "")
    )
    tags = fields.get("System.Tags", "")
    labels = [t.strip() for t in tags.split(";") if t.strip()]

    return Ticket(
        id=str(raw["id"]),
        key=str(raw["id"]),
        title=fields.get("System.Title", ""),
        body=fields.get("System.Description", "") or "",
        acceptance_criteria=acceptance_criteria,
        labels=labels,
        url=f"https://dev.azure.com/{org}/{proj}/_workitems/edit/{raw['id']}",
        provider="ado",
        raw=raw,
    )


def post_spec(ticket: Ticket, spec_markdown: str, thin: bool = False) -> None:
    """Write a generated spec back to the ticket as a work-item comment (Verified
    Decision D3, phase-2/03). Raises on failure — callers must treat write-back as
    non-fatal (task 03 step 3: the spec artifact already exists whether or not the
    comment lands) and catch this themselves rather than the run failing over a 403.
    """
    org, proj, work_item_id = _parse_work_item_ref(ticket.url, None, None)
    pat = _resolve_pat()

    thin_note = (
        "\n\n**Note:** generated from a thin ticket — verify acceptance criteria before "
        "building.\n" if thin else ""
    )
    comment_text = f"{AGENT_COMMENT_MARKER}{thin_note}\n\n{spec_markdown}"

    url = (
        f"https://dev.azure.com/{org}/{proj}/_apis/wit/workitems/{work_item_id}/comments"
        f"?api-version=7.1-preview.3"
    )
    resp = requests.post(url, headers=_api_headers(pat), json={"text": comment_text}, timeout=30)
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Failed to post ADO comment (HTTP {resp.status_code}): {resp.text}")
