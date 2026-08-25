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

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md alembic.ini ./
COPY agent_core/ agent_core/
COPY agent_monitoring/ agent_monitoring/
COPY agent_human/ agent_human/

RUN uv sync --extra monitoring --no-dev

COPY --from=frontend /frontend/dist/ agent_monitoring/frontend/dist/

ENV PORT=8000
EXPOSE 8000

# proxy_headers/forwarded_allow_ips: Azure App Service terminates TLS at its front end and
# forwards plain HTTP with X-Forwarded-Proto: https — without this, uvicorn builds
# http:// redirect_uris (e.g. the OIDC callback), which won't match the https:// URI
# registered on the Entra ID app.
CMD ["uv", "run", "python", "-c", "from agent_monitoring.api import create_app; import uvicorn, os; uvicorn.run(create_app(), host='0.0.0.0', port=int(os.environ.get('PORT', 8000)), proxy_headers=True, forwarded_allow_ips='*')"]
