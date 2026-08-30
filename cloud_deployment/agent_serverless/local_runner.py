#!/usr/bin/env python3
import hashlib
import hmac
import json
import os
import sys
from pathlib import Path

from agent_serverless.adapters.ado_boards_webhook import AdoBoardsWebhookHandler
from agent_serverless.adapters.azure_functions import GitHubWebhookHandler


def simulate_webhook():
    print("==================================================")
    print("     MODEL B WEBHOOK LOCAL RUNNER SIMULATOR       ")
    print("==================================================")

    # 1. Prepare mock payload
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
        }
    }
    
    payload_bytes = json.dumps(payload).encode("utf-8")
    secret = "super-secret-webhook-key"

    # 2. Calculate HMAC SHA-256 signature
    mac = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256)
    signature = "sha256=" + mac.hexdigest()

    print(f"Simulating GitHub Webhook event: pull_request.opened")
    print(f"Payload Size: {len(payload_bytes)} bytes")
    print(f"Generated Signature: {signature}\n")

    # 3. Instantiate handler and process request
    handler = GitHubWebhookHandler(
        webhook_secret=secret,
        fireworks_api_key=os.environ.get("FIREWORKS_API_KEY", "mock-key")
    )

    print("Sending webhook request to handler...")
    result = handler.handle_request(payload_bytes, signature)
    print(f"Handler Response:\n{json.dumps(result, indent=2)}")

    # 4. Test invalid signature rejection
    print("\nTesting signature validation with invalid key...")
    bad_result = handler.handle_request(payload_bytes, "sha256=invalid_signature_hash")
    print(f"Handler Response (Expected Error):\n{json.dumps(bad_result, indent=2)}")


def simulate_ado_webhook():
    print("==================================================")
    print("   ADO BOARDS WEBHOOK LOCAL RUNNER SIMULATOR       ")
    print("==================================================")

    from agent_core.models.tenant import TenantConfig
    from agent_core.tenant_registry import TenantRegistry

    secret = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="

    def make_payload(new_state: str, event_type: str = "workitem.updated"):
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

    registry = TenantRegistry(registry_path=Path("/nonexistent-for-simulator.json"))
    registry._tenants = [
        TenantConfig(
            tenant_id="tenant-demo",
            github_installation_id=None,
            ado_organization="your-org",
            ado_project="eShop",
        )
    ]
    handler = AdoBoardsWebhookHandler(webhook_secret=secret, tenant_registry=registry)

    print("Simulating ADO event: workitem.updated -> 'Ready for Spec' (trigger)")
    trigger_payload = make_payload("Ready for Spec")
    # The handler does no ADO fetch in the request path any more (ADR 0059) — it just
    # validates, filters, resolves the tenant, and enqueues the work-item reference. With
    # no monitoring DB reachable the enqueue fails cleanly and the handler returns an
    # error dict rather than raising.
    result = handler.handle_request(trigger_payload, secret)
    print(f"Handler Response:\n{json.dumps(result, indent=2)}\n")

    print("Simulating ADO event: workitem.updated -> 'Doing' (non-trigger, should be ignored)")
    ignored_result = handler.handle_request(make_payload("Doing"), secret)
    print(f"Handler Response:\n{json.dumps(ignored_result, indent=2)}\n")

    print("Testing signature validation with invalid Authorization header...")
    bad_result = handler.handle_request(trigger_payload, "Basic invalid")
    print(f"Handler Response (Expected Error):\n{json.dumps(bad_result, indent=2)}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ado":
        simulate_ado_webhook()
    else:
        simulate_webhook()
