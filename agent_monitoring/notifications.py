"""Best-effort push notifications for new approval-inbox items.

Slack: no-ops unless SLACK_WEBHOOK_URL is set — an unrouted broadcast to one channel,
unchanged since before Phase D (phase-d/08 D2 keeps it this way for v1; per-user Slack
routing needs a Slack OAuth app, deferred).

Email: only attempted when a `conn`/`org_id` are supplied (i.e. a hosted-mode caller that
actually has an org to resolve recipients from) and SMTP is configured — this is the one
channel phase-d/08 routes per user in v1, per D5 ("everyone in the org") and D4 ("immediate
for approvals, digest for everything else"). The local, no-login CLI path (ADR 0016) never
passes conn/org_id, so it only ever gets the Slack broadcast, exactly as before.

Neither channel raises, and a channel outage degrades to the pull-based inbox — matches
the same error tolerance as the JSONL/SQLite dual-write in agent_monitoring/history.py.
Approvals stay pull-based (the operator can always check /approvals) whether or not either
fires.
"""

import logging
import os
import uuid
from typing import Optional

from agent_core.integrations.email import email_client_from_env
from agent_core.integrations.slack import slack_client_from_env

logger = logging.getLogger(__name__)

_LABELS = {
    "code_correction_pr": "Code Correction PR ready for review",
    "code_correction_patch": "Code Correction patch awaiting pre-apply approval",
}

_DEFAULT_FREQUENCY = {
    "approval": "immediate",
}


def notify_approval_created(
    approval_type: str,
    run_id: Optional[str],
    pr_url: str = "",
    detail: str = "",
    conn=None,
    org_id: Optional[str] = None,
    approval_id: Optional[str] = None,
) -> None:
    label = _LABELS.get(approval_type, f"New {approval_type} approval")

    _notify_slack(label, run_id, pr_url, detail)

    if conn is not None and org_id is not None and run_id is not None:
        _notify_email_recipients(conn, org_id, run_id, approval_id, label, pr_url, detail)


def _notify_slack(label: str, run_id: Optional[str], pr_url: str, detail: str) -> None:
    client = slack_client_from_env()
    if not client:
        return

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


def _notify_email_recipients(
    conn, org_id: str, run_id: str, approval_id: Optional[str], label: str, pr_url: str, detail: str
) -> None:
    client = email_client_from_env()
    if not client:
        return

    from agent_monitoring import db

    try:
        members = db.list_org_members(conn, org_id)
    except Exception as exc:
        logger.error("Notification recipient resolution failed: %s", exc)
        return

    subject = f"[Agent Platform] {label}"
    body_lines = [label]
    if run_id:
        body_lines.append(f"Run: {run_id}")
    if pr_url:
        body_lines.append(f"PR: {pr_url}")
    if detail:
        body_lines.append(detail)
    app_base_url = os.environ.get("AGENT_MONITORING_APP_BASE_URL")
    if app_base_url:
        body_lines.append(f"View: {app_base_url}/orgs/{org_id}/approvals#run-{run_id}")
    body = "\n".join(body_lines)

    for member in members:
        user_id = member["user_id"]
        email = member["email"]

        frequency = db.get_notification_preference(conn, user_id, org_id, "approval", "email")
        if frequency is None:
            frequency = _DEFAULT_FREQUENCY["approval"]
        if frequency != "immediate":
            continue  # digest delivery is handled by the scheduler, not here

        existing = db.find_recent_delivery(conn, run_id, user_id, "email")
        if existing and existing["status"] == "sent":
            continue  # one run = one notification per recipient, not one per approval

        try:
            client.send(email, subject, body)
            status = "sent"
        except Exception as exc:
            logger.error("Email notification to %s failed: %s", email, exc)
            status = "failed"

        db.record_notification_delivery(
            conn, str(uuid.uuid4()), run_id, user_id, "email", status, approval_id=approval_id
        )
