#!/usr/bin/env python3
import hashlib
import hmac
import json
import os
import sys
from pathlib import Path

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


if __name__ == "__main__":
    simulate_webhook()
