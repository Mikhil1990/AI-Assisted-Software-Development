#!/usr/bin/env python3
"""Local simulator for the GCP Cloud Functions adapter (gcp_functions.py::main).

Unlike local_runner.py (which calls GitHubWebhookHandler directly), this exercises the
GCP-specific request-parsing wrapper itself — the part that's actually new versus the
Azure adapter it's built alongside. Uses a minimal stub in place of a real Flask
`Request` so this has no dependency on `functions-framework` being installed locally;
the real deployed function receives an actual Flask `Request` with the same `.headers`/
`.get_data()` interface.
"""
import hashlib
import hmac
import json
import os

from agent_serverless.adapters import gcp_functions


class _FakeFlaskRequest:
    """Duck-types the subset of flask.Request that gcp_functions.main() uses."""

    def __init__(self, body: bytes, headers: dict, path: str = "/github-webhook"):
        self._body = body
        self.headers = headers
        self.path = path

    def get_data(self) -> bytes:
        return self._body


def simulate_webhook():
    print("==================================================")
    print("   GCP CLOUD FUNCTIONS ADAPTER LOCAL SIMULATOR    ")
    print("==================================================")

    os.environ.setdefault("GITHUB_WEBHOOK_SECRET", "super-secret-webhook-key")
    os.environ.setdefault("FIREWORKS_API_KEY", os.environ.get("FIREWORKS_API_KEY", "mock-key"))

    payload = {
        "action": "opened",
        "number": 1,
        "pull_request": {
            "number": 42,
            "title": "Fix CatalogItem Price serialization bug",
            "state": "open",
        },
        "repository": {
            "name": "eShop",
            "full_name": "dotnet/eShop",
            "html_url": "https://github.com/dotnet/eShop",
        },
    }
    payload_bytes = json.dumps(payload).encode("utf-8")
    secret = os.environ["GITHUB_WEBHOOK_SECRET"]
    mac = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256)
    signature = "sha256=" + mac.hexdigest()

    print("Simulating a GCP Cloud Functions HTTP invocation for pull_request.opened")
    request = _FakeFlaskRequest(payload_bytes, headers={"X-Hub-Signature-256": signature})
    body, status_code, headers = gcp_functions.main(request)
    print(f"Response ({status_code}):\n{json.dumps(json.loads(body), indent=2)}")

    print("\nTesting signature validation with an invalid signature...")
    bad_request = _FakeFlaskRequest(payload_bytes, headers={"X-Hub-Signature-256": "sha256=invalid"})
    body, status_code, headers = gcp_functions.main(bad_request)
    print(f"Response ({status_code}, expected 401):\n{json.dumps(json.loads(body), indent=2)}")


if __name__ == "__main__":
    simulate_webhook()
