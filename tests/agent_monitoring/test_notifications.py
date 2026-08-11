from agent_monitoring import notifications


class _RecordingClient:
    def __init__(self):
        self.messages = []

    def post_message(self, text: str) -> bool:
        self.messages.append(text)
        return True


def test_notify_approval_created_noop_without_webhook(monkeypatch):
    monkeypatch.setattr(notifications, "slack_client_from_env", lambda: None)
    # Should not raise even though nothing is configured.
    notifications.notify_approval_created("code_correction_pr", "run-1", pr_url="https://example.com/pr/1")


def test_notify_approval_created_posts_when_configured(monkeypatch):
    client = _RecordingClient()
    monkeypatch.setattr(notifications, "slack_client_from_env", lambda: client)

    notifications.notify_approval_created("code_correction_pr", "run-1", pr_url="https://example.com/pr/1")

    assert len(client.messages) == 1
    assert "Code Correction PR ready for review" in client.messages[0]
    assert "run-1" in client.messages[0]
    assert "https://example.com/pr/1" in client.messages[0]


def test_notify_approval_created_swallows_post_errors(monkeypatch):
    class _BoomClient:
        def post_message(self, text):
            raise RuntimeError("network down")

    monkeypatch.setattr(notifications, "slack_client_from_env", lambda: _BoomClient())
    # Must not raise.
    notifications.notify_approval_created("code_correction_patch", "run-2", detail="Approval ID: abc")


def test_notify_approval_created_unknown_type_uses_generic_label(monkeypatch):
    client = _RecordingClient()
    monkeypatch.setattr(notifications, "slack_client_from_env", lambda: client)

    notifications.notify_approval_created("something_else", None)

    assert "New something_else approval" in client.messages[0]
