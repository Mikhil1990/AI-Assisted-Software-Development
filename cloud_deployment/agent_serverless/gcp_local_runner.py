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
import sys
import tempfile
from pathlib import Path

from agent_serverless.adapters import gcp_functions

ADO_AUTH_HEADER = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="


class _FakeFlaskRequest:
    """Duck-types the subset of flask.Request that gcp_functions.main() uses."""

    def __init__(self, body: bytes, headers: dict, path: str = "/github-webhook"):
        self._body = body
        self.headers = headers
        self.path = path

    def get_data(self) -> bytes:
        return self._body


def _write_demo_registry() -> str:
    path = Path(tempfile.mkdtemp()) / "tenants.json"
    path.write_text(
        json.dumps({"tenants": [{"tenant_id": "tenant-demo", "ado_organization": "your-org", "ado_project": "eShop"}]}),
        encoding="utf-8",
    )
    return str(path)


def _ado_payload(new_state: str) -> bytes:
    return json.dumps(
        {
            "eventType": "workitem.updated",
            "resource": {
                "workItemId": 412,
                "fields": {"System.State": {"oldValue": "Doing", "newValue": new_state}},
                "revision": {"fields": {"System.TeamProject": "eShop"}},
            },
        }
    ).encode("utf-8")


def simulate_ado_webhook():
    print("==================================================")
    print("   GCP CLOUD FUNCTIONS ADO ROUTE LOCAL SIMULATOR  ")
    print("==================================================")

    os.environ["ADO_WEBHOOK_AUTH_HEADER"] = ADO_AUTH_HEADER
    os.environ["TENANT_REGISTRY_PATH"] = _write_demo_registry()
    gcp_functions._ado_handler = None  # re-read env

    def invoke(body: bytes, authorization: str):
        request = _FakeFlaskRequest(body, headers={"Authorization": authorization}, path="/ado-webhook")
        out, status, _ = gcp_functions.main(request)
        return status, json.loads(out)

    print("Simulating ADO event -> 'Ready for Spec' (trigger)")
    status, result = invoke(_ado_payload("Ready for Spec"), ADO_AUTH_HEADER)
    print(f"Response ({status}):\n{json.dumps(result, indent=2)}\n")

    print("Simulating ADO event -> 'Doing' (non-trigger, ignored)")
    status, result = invoke(_ado_payload("Doing"), ADO_AUTH_HEADER)
    print(f"Response ({status}):\n{json.dumps(result, indent=2)}\n")

    print("Testing authorization rejection with an invalid header...")
    status, result = invoke(_ado_payload("Ready for Spec"), "Basic invalid")
    print(f"Response ({status}, expected 401):\n{json.dumps(result, indent=2)}")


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
    if len(sys.argv) > 1 and sys.argv[1] == "ado":
        simulate_ado_webhook()
    else:
        simulate_webhook()
