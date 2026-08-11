"""Best-effort push notifications for new approval-inbox items.

No-ops unless SLACK_WEBHOOK_URL is set; never raises — matches the same error tolerance
as the JSONL/SQLite dual-write in agent_monitoring/history.py. Approvals stay pull-based
(the operator can always check /approvals) whether or not this fires.
"""

import logging
from typing import Optional

from agent_core.integrations.slack import slack_client_from_env

logger = logging.getLogger(__name__)

_LABELS = {
    "code_correction_pr": "Code Correction PR ready for review",
    "code_correction_patch": "Code Correction patch awaiting pre-apply approval",
}


def notify_approval_created(
    approval_type: str, run_id: Optional[str], pr_url: str = "", detail: str = ""
) -> None:
    client = slack_client_from_env()
    if not client:
        return

    label = _LABELS.get(approval_type, f"New {approval_type} approval")
    lines = [f":large_orange_diamond: *{label}*"]
    if run_id:
        lines.append(f"Run: `{run_id}`")
    if pr_url:
        lines.append(f"PR: {pr_url}")
    if detail:
        lines.append(detail)

    try:
        client.post_message("\n".join(lines))
    except Exception as exc:
        logger.error("Slack notification failed: %s", exc)
