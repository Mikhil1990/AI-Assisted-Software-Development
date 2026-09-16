#!/bin/sh
set -e

/usr/sbin/sshd

# Keep one daemon warm. Without it every `cli` call starts a throwaway daemon, and on this box
# that takes ~25 s of the 30 s a client is given to be accepted while claiming the whole memory
# budget — which is how an onboard fails at `codebase-map.json` (agent-context.md § 2026-09-16).
# Started with the exact binary the app calls: cbm rejects a client whose build does not match the
# running daemon's (`fingerprint_mismatch`). Bounded and best-effort on purpose — `set -e` must not
# let a daemon that will not start become a container that will not boot.
timeout 120 "$CODEBASE_MEMORY_MCP_BIN" daemon start \
    || echo "warning: cbm daemon did not start; each cli call will start a temporary one" >&2

# proxy_headers/forwarded_allow_ips: Azure App Service terminates TLS at its front end and
# forwards plain HTTP with X-Forwarded-Proto: https — without this, uvicorn builds
# http:// redirect_uris (e.g. the OIDC callback), which won't match the https:// URI
# registered on the Entra ID app.
exec uv run python -c "from agent_monitoring.api import create_app; import uvicorn, os; uvicorn.run(create_app(), host='0.0.0.0', port=int(os.environ.get('PORT', 8000)), proxy_headers=True, forwarded_allow_ips='*')"
