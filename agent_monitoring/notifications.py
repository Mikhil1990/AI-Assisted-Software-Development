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
    "feature_spec_build": "Feature spec awaiting PM approval before build",
    "policy_guardrail": "Constitution guardrail proposed from an incident, awaiting approval",
    "policy_guardrail_pr": "Constitution guardrail PR ready for review",
    "pr_review": "Change Impact review ready — approve to post it to the PR, or reject with a reason",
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
        if frequency == "off":
            continue  # channel disabled for this event type — no delivery recorded at all

        existing = db.find_recent_delivery(conn, run_id, user_id, "email")
        if existing and existing["status"] in ("sent", "queued"):
            continue  # one run = one notification per recipient, not one per approval

        if frequency != "immediate":
            # Recorded as "queued" rather than sent — run_digest_pass() bundles every
            # queued row for this user into one digest email and flips it to "sent".
            db.record_notification_delivery(
                conn, str(uuid.uuid4()), run_id, user_id, "email", "queued", approval_id=approval_id
            )
            continue

        try:
            client.send(email, subject, body)
            status = "sent"
        except Exception as exc:
            logger.error("Email notification to %s failed: %s", email, exc)
            status = "failed"

        db.record_notification_delivery(
            conn, str(uuid.uuid4()), run_id, user_id, "email", status, approval_id=approval_id
        )


def run_digest_pass(conn) -> int:
    """Send one bundled email per user for everything queued at digest frequency
    (ADR 0023), then mark those deliveries "sent". Called directly by tests and by
    `agent_core.orchestrator.DigestScheduler`'s periodic thread — never on a per-event
    basis, unlike `notify_approval_created`. Returns the number of digest emails sent."""
    client = email_client_from_env()
    if not client:
        return 0

    from agent_monitoring import db

    queued = db.list_queued_notification_deliveries(conn)
    by_user: dict = {}
    for row in queued:
        by_user.setdefault(row["user_id"], []).append(row)

    app_base_url = os.environ.get("AGENT_MONITORING_APP_BASE_URL")
    sent = 0
    for user_id, entries in by_user.items():
        email = entries[0]["user_email"]
        subject = f"[Agent Platform] Digest: {len(entries)} update(s)"
        body_lines = [f"{len(entries)} update(s) since your last digest:", ""]
        for entry in entries:
            label = _LABELS.get(entry["approval_type"], f"New {entry['approval_type']} approval") \
                if entry["approval_type"] else "Update"
            line = f"- {label} (run {entry['run_id']})"
            if app_base_url and entry.get("org_id"):
                line += f" — {app_base_url}/orgs/{entry['org_id']}/approvals#run-{entry['run_id']}"
            body_lines.append(line)
        body = "\n".join(body_lines)

        try:
            client.send(email, subject, body)
            status = "sent"
        except Exception as exc:
            logger.error("Digest email to %s failed: %s", email, exc)
            status = "failed"

        for entry in entries:
            db.mark_notification_delivery_status(conn, entry["id"], status)
        if status == "sent":
            sent += 1

    return sent
