# Multi-stage build for the agent_monitoring dashboard + API (single-process, same-origin
# serving — see infra/dashboard/main.bicep and the Azure App Service deploy plan).

FROM node:20-slim AS frontend
WORKDIR /frontend
COPY agent_monitoring/frontend/package.json agent_monitoring/frontend/package-lock.json ./
RUN npm ci
COPY agent_monitoring/frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app

# SSH server for Azure App Service's built-in web SSH (`az webapp ssh` / Kudu). Port 2222 is
# App Service's documented convention for custom Linux containers and is reachable only through
# the platform's authenticated SCM/Kudu tunnel, never the public internet — so a fixed root
# password here (Microsoft's own quickstart pattern) doesn't expose a public attack surface.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-server git \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /run/sshd \
    && echo "root:Docker!" | chpasswd \
    && sed -i 's/#PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config \
    && sed -i 's/#Port 22/Port 2222/' /etc/ssh/sshd_config

RUN pip install --no-cache-dir uv

# The codebase graph engine `agent-cli onboard-repo` builds each connected repo's
# codebase-map.json with (ADR 0010, 0111). The PyPI package is a shim that downloads the
# real binary on first run into $XDG_CACHE_HOME — `--version` runs it once here into a fixed
# path so the binary is baked into the image (not re-downloaded per restart, whatever HOME the
# platform sets), and CODEBASE_MEMORY_MCP_BIN points codebase_map_project.resolve_binary at it.
RUN pip install --no-cache-dir codebase-memory-mcp==0.10.8 \
    && XDG_CACHE_HOME=/opt/cbm codebase-memory-mcp --version
ENV CODEBASE_MEMORY_MCP_BIN=/opt/cbm/codebase-memory-mcp/0.10.8/codebase-memory-mcp

COPY pyproject.toml uv.lock README.md alembic.ini ./
COPY agent_core/ agent_core/
COPY agent_monitoring/ agent_monitoring/
COPY agent_human/ agent_human/
# ADR 0116's per-agent workload-class table (read by cli_config.load_config, ADR 0130) —
# never config/local.json (N16).
COPY config/config.example.json config/config.example.json
# The shipped skills: wiki seeding (agent_monitoring/wiki.py) and skill_materializer read them.
COPY claude_plugin/skills/ claude_plugin/skills/

# `aws-mgmt` is boto3, and the hosted worker needs it to exercise a customer's federated
# AWS cloud grant (unit R12, ADR 0078 §7 — a read-only federated grant MAY be exercised
# from the hosted app, since there is no credential to take custody of). Without it
# `resolve_cloud_credential` raises the lazy-import error and every grant validates as
# `invalid`. The gcp and azure extras joined it in tasks/03 and tasks/04.
# azure-mgmt/azure-observability are here for tasks/04: the Azure validator's
# exchange needs `azure.identity.ClientAssertionCredential` and
# `ManagedIdentityCredential`, and its observability probe needs
# `azure.monitor.query`. Omitting them would repeat the boto3 failure exactly.
# unit R12: the hosted API runs the cloud-grant validator, so the SDKs its live reads use
# must be IN THE IMAGE. `--no-dev` bit once already — `boto3` was absent and the first live
# AWS validate returned `invalid` with "exchange: boto3 isn't installed", costing a deploy.
# gcp-mgmt/gcp-observability are here for the same reason: the GCP validator's probes call
# Cloud Asset, Error Reporting and Cloud Logging, and its exchange needs google-auth.
# supabase (psycopg) is the Supabase observability adapter's driver — same rule: an adapter
# reachable from the hosted app needs its SDK in the image.
RUN uv sync --extra monitoring --extra aws-mgmt --extra gcp-mgmt --extra gcp-observability \
    --extra azure-mgmt --extra azure-observability --extra supabase --no-dev

COPY --from=frontend /frontend/dist/ agent_monitoring/frontend/dist/

COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENV PORT=8000
EXPOSE 8000 2222

ENTRYPOINT ["/docker-entrypoint.sh"]
