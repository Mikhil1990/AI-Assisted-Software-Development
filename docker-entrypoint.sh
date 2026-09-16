#!/bin/sh
set -e

/usr/sbin/sshd

# cbm keeps its graph store under $CBM_CACHE_DIR (default `$HOME/.cache`). HOME is /root here —
# the container layer, which App Service discards on every restart and redeploy — so each restart
# threw away the indexed graph of every connected repo and the next onboard paid a full clone +
# index again. `/home` is the only mount that survives (07-deployment-view.md § Persistence), and
# it is where the SQLite DB already lives. Exported, so the API, the job worker and the sandboxed
# onboarding child all agree: cbm refuses a client whose cache dir differs from the running
# daemon's, and `sandbox._sandboxed_env` strips by prefix list, which CBM_CACHE_DIR is not on.
export CBM_CACHE_DIR="${CBM_CACHE_DIR:-/home/data/cbm-cache}"
mkdir -p "$CBM_CACHE_DIR"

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
