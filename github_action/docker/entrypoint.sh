#!/bin/sh
set -e

export FIREWORKS_API_KEY="${INPUT_FIREWORKS_API_KEY}"
export FIREWORKS_MODEL="${INPUT_FIREWORKS_MODEL:-accounts/fireworks/models/glm-5p3-flash}"
export FIREWORKS_API_URL="${INPUT_FIREWORKS_API_URL:-https://api.fireworks.ai/inference/v1/chat/completions}"

PLATFORM_REPO="${INPUT_PLATFORM_REPO:-https://github.com/Mikhil1990/AI-Assisted-Software-Development.git}"
PLATFORM_REF="${INPUT_PLATFORM_REF:-main}"

echo "Installing agent-platform from ${PLATFORM_REPO}@${PLATFORM_REF} (Docker fallback runner)"
pip install --disable-pip-version-check --quiet "git+${PLATFORM_REPO}@${PLATFORM_REF}"

if [ -n "${INPUT_PR_URL}" ]; then
  exec agent-cli review \
    --pr-url "${INPUT_PR_URL}" \
    --repo-path /github/workspace \
    --output "${INPUT_OUTPUT_PATH:-pr-review-report.md}"
fi

set -- impact \
  --base "${INPUT_BASE_BRANCH:-main}" \
  --output "${INPUT_OUTPUT_PATH:-impact-report.md}" \
  --repo-path /github/workspace

if [ "${INPUT_LOCAL_MODE}" = "true" ]; then
  set -- "$@" --local
fi

exec agent-cli "$@"
