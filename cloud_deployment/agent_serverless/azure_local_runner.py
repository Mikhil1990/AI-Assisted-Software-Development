#!/usr/bin/env python3
"""Local simulator for the Azure Functions adapter (azure_functions.py::main).

Mirrors gcp_local_runner.py / aws_local_runner.py: exercises the Azure-specific HTTP
entry point itself (the part that's actually new versus the GCP/AWS adapters it's built
alongside), using a real `azure.functions.HttpRequest` — this one, unlike the GCP/AWS
runners, needs the `azure-functions` package installed (`uv pip install azure-functions`)
since `main()` constructs a real `func.HttpResponse`.
"""
import hashlib
import hmac
import json
import os
import sys
import tempfile
from pathlib import Path

import azure.functions as func

from agent_serverless.adapters import azure_functions

ADO_AUTH_HEADER = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="


def _write_demo_registry() -> str:
    path = Path(tempfile.mkdtemp()) / "tenants.json"
    path.write_text(
        json.dumps({"tenants": [{"tenant_id": "tenant-demo", "ado_organization": "your-org", "ado_project": "eShop"}]}),
        encoding="utf-8",
    )
    return str(path)


def _ado_payload(new_state: str, event_type: str = "workitem.updated") -> bytes:
    return json.dumps(
        {
            "eventType": event_type,
            "resource": {
                "workItemId": 412,
                "fields": {"System.State": {"oldValue": "Doing", "newValue": new_state}},
                "revision": {"fields": {"System.TeamProject": "eShop"}},
            },
        }
    ).encode("utf-8")


def simulate_ado_webhook():
    print("==================================================")
    print("   AZURE FUNCTIONS ADO ROUTE LOCAL SIMULATOR      ")
    print("==================================================")

    os.environ["ADO_WEBHOOK_AUTH_HEADER"] = ADO_AUTH_HEADER
    os.environ["TENANT_REGISTRY_PATH"] = _write_demo_registry()
    azure_functions._azure_ado_handler = None  # re-read env

    def invoke(body: bytes, authorization: str):
        request = func.HttpRequest(
            method="POST",
            url="/api/ado-webhook",
            headers={"Authorization": authorization},
            body=body,
        )
        response = azure_functions.ado_main(request)
        return response.status_code, json.loads(response.get_body())

    print("Simulating ADO event: workitem.updated -> 'Ready for Spec' (trigger)")
    status, result = invoke(_ado_payload("Ready for Spec"), ADO_AUTH_HEADER)
    print(f"Response ({status}):\n{json.dumps(result, indent=2)}\n")

    print("Simulating ADO event: workitem.updated -> 'Doing' (non-trigger, ignored)")
    status, result = invoke(_ado_payload("Doing"), ADO_AUTH_HEADER)
    print(f"Response ({status}):\n{json.dumps(result, indent=2)}\n")

    print("Testing authorization rejection with an invalid header...")
    status, result = invoke(_ado_payload("Ready for Spec"), "Basic invalid")
    print(f"Response ({status}, expected 401):\n{json.dumps(result, indent=2)}")


def simulate_webhook():
    print("==================================================")
    print("   AZURE FUNCTIONS ADAPTER LOCAL SIMULATOR        ")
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

    print("Simulating an Azure Functions HTTP invocation for pull_request.opened")
    request = func.HttpRequest(
        method="POST",
        url="/api/github-webhook",
        headers={"X-Hub-Signature-256": signature},
        body=payload_bytes,
    )
    response = azure_functions.main(request)
    print(f"Response ({response.status_code}):\n{json.dumps(json.loads(response.get_body()), indent=2)}")

    print("\nTesting signature validation with an invalid signature...")
    bad_request = func.HttpRequest(
        method="POST",
        url="/api/github-webhook",
        headers={"X-Hub-Signature-256": "sha256=invalid"},
        body=payload_bytes,
    )
    response = azure_functions.main(bad_request)
    print(f"Response ({response.status_code}, expected 401):\n{json.dumps(json.loads(response.get_body()), indent=2)}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ado":
        simulate_ado_webhook()
    else:
        simulate_webhook()
