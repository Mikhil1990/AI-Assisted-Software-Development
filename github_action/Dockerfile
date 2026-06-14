FROM python:3.12-slim

# Install git since we need it to run git diff
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy package files
COPY pyproject.toml README.md ./
COPY agent_core/ ./agent_core/

# Install the package and dependencies
RUN pip install --no-cache-dir .

# Copy and set entrypoint
COPY github_action/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
