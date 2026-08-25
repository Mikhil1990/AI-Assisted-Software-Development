#!/bin/sh
set -e

/usr/sbin/sshd

# proxy_headers/forwarded_allow_ips: Azure App Service terminates TLS at its front end and
# forwards plain HTTP with X-Forwarded-Proto: https — without this, uvicorn builds
# http:// redirect_uris (e.g. the OIDC callback), which won't match the https:// URI
# registered on the Entra ID app.
exec uv run python -c "from agent_monitoring.api import create_app; import uvicorn, os; uvicorn.run(create_app(), host='0.0.0.0', port=int(os.environ.get('PORT', 8000)), proxy_headers=True, forwarded_allow_ips='*')"
