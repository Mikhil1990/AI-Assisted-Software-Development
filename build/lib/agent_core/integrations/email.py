"""Email notification connector — stdlib SMTP only, no new dependency.

Per phase-d/08's own framing, email is "the only channel that needs no prior
integration": every org member already has a verified address in `users.email`
(the same one they logged in with), so there is no OAuth app, no webhook, and no
per-user linking flow to build — unlike Slack. No-ops without SMTP config, same
tolerance as agent_core/integrations/slack.py::slack_client_from_env.
"""

import os
import smtplib
from email.message import EmailMessage
from typing import Optional


class EmailClient:
    def __init__(self, host: str, port: int, sender: str, user: Optional[str] = None, password: Optional[str] = None):
        self.host = host
        self.port = port
        self.sender = sender
        self.user = user
        self.password = password

    def send(self, to: str, subject: str, body: str) -> bool:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.sender
        msg["To"] = to
        msg.set_content(body)

        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            if self.user and self.password:
                smtp.starttls()
                smtp.login(self.user, self.password)
            smtp.send_message(msg)
        return True


def email_client_from_env() -> Optional[EmailClient]:
    host = os.environ.get("SMTP_HOST")
    sender = os.environ.get("SMTP_FROM")
    if not host or not sender:
        return None
    port = int(os.environ.get("SMTP_PORT", "587"))
    return EmailClient(
        host=host,
        port=port,
        sender=sender,
        user=os.environ.get("SMTP_USER"),
        password=os.environ.get("SMTP_PASSWORD"),
    )
