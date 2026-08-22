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

import azure.functions as func

from agent_serverless.adapters import azure_functions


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
    simulate_webhook()
