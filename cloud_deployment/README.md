# Cloud Deployment Platform

This directory contains cloud-specific serverless adapters, infrastructure-as-code (IaC) templates, and webhook handlers for vendor-hosted deployment (Model B).

It is structured to be completely decoupled from **local development** and the **core agent SDK** (which resides in the root directory).

## Structure

```
cloud_deployment/
├── agent_serverless/
│   ├── adapters/          # Cloud event adapters (e.g. Azure Functions HTTP webhook receiver)
│   ├── deployer/          # IaC generator (Bicep/Terraform stubs)
│   └── local_runner.py    # Local simulator for cloud webhook/Model B events
└── pyproject.toml         # Cloud package definition
```

## Setup & Running

This package requires the core `agent-platform` SDK to be installed.

### 1. Install Core SDK (from repository root)
```bash
cd ..
uv pip install -e .
```

### 2. Install Cloud Deployment (from this directory)
```bash
cd cloud_deployment
uv pip install -e .
```

### 3. Run Webhook Simulator
To test the cloud webhook logic offline without deploying to Azure/AWS:
```bash
uv run python agent_serverless/local_runner.py
```
