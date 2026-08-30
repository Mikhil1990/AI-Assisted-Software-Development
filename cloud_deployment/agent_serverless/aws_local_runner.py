#!/usr/bin/env python3
"""Local simulator for the AWS Lambda adapter (aws_lambda.py::handler).

Mirrors gcp_local_runner.py: exercises the AWS-specific event-parsing wrapper itself
(the part that's actually new versus the Azure/GCP adapters it's built alongside), using
a plain dict in the API Gateway HTTP API payload-format-2.0 shape — no dependency on the
`aws-lambda-python-runtime-interface-client` or any AWS SDK being installed locally; a
real deployed Lambda receives an event dict with this same shape from either a Function
URL or an API Gateway HTTP API integration.
"""
import hashlib
import hmac
import json
import os
import sys
import tempfile
from pathlib import Path

from agent_serverless.adapters import aws_lambda

ADO_AUTH_HEADER = "Basic bW9jay11c2VyOm1vY2stcGFzcw=="


def _make_event(body_bytes: bytes, signature: str) -> dict:
    return {
        "headers": {"x-hub-signature-256": signature},
        "body": body_bytes.decode("utf-8"),
        "isBase64Encoded": False,
        "requestContext": {"http": {"method": "POST"}},
    }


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
    print("     AWS LAMBDA ADO ROUTE LOCAL SIMULATOR         ")
    print("==================================================")

    os.environ["ADO_WEBHOOK_AUTH_HEADER"] = ADO_AUTH_HEADER
    os.environ["TENANT_REGISTRY_PATH"] = _write_demo_registry()
    aws_lambda._ado_handler = None  # re-read env

    def invoke(body: bytes, authorization: str):
        event = {
            "rawPath": "/ado-webhook",
            "headers": {"authorization": authorization},
            "body": body.decode("utf-8"),
            "isBase64Encoded": False,
            "requestContext": {"http": {"method": "POST", "path": "/ado-webhook"}},
        }
        response = aws_lambda.handler(event, context=None)
        return response["statusCode"], json.loads(response["body"])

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
    print("     AWS LAMBDA ADAPTER LOCAL SIMULATOR           ")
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

    print("Simulating an AWS Lambda invocation for pull_request.opened")
    event = _make_event(payload_bytes, signature)
    response = aws_lambda.handler(event, context=None)
    print(f"Response ({response['statusCode']}):\n{json.dumps(json.loads(response['body']), indent=2)}")

    print("\nTesting signature validation with an invalid signature...")
    bad_event = _make_event(payload_bytes, "sha256=invalid")
    response = aws_lambda.handler(bad_event, context=None)
    print(f"Response ({response['statusCode']}, expected 401):\n{json.dumps(json.loads(response['body']), indent=2)}")

    print("\nTesting base64-encoded body (API Gateway may deliver binary/base64 bodies)...")
    import base64

    b64_event = {
        "headers": {"x-hub-signature-256": signature},
        "body": base64.b64encode(payload_bytes).decode("ascii"),
        "isBase64Encoded": True,
        "requestContext": {"http": {"method": "POST"}},
    }
    response = aws_lambda.handler(b64_event, context=None)
    print(f"Response ({response['statusCode']}, expected 200, same as first):\n{json.dumps(json.loads(response['body']), indent=2)}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ado":
        simulate_ado_webhook()
    else:
        simulate_webhook()
