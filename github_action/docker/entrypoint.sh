#!/bin/sh
set -e

export FIREWORKS_API_KEY="${INPUT_FIREWORKS_API_KEY}"
export FIREWORKS_MODEL="${INPUT_FIREWORKS_MODEL:-accounts/fireworks/models/qwen3p7-plus}"
export FIREWORKS_API_URL="${INPUT_FIREWORKS_API_URL:-https://api.fireworks.ai/inference/v1/chat/completions}"

PLATFORM_REPO="${INPUT_PLATFORM_REPO:-https://github.com/Mikhil1990/AI-Assisted-Software-Development.git}"
PLATFORM_REF="${INPUT_PLATFORM_REF:-main}"

echo "Installing agent-platform from ${PLATFORM_REPO}@${PLATFORM_REF} (Docker fallback runner)"
pip install --disable-pip-version-check --quiet "git+${PLATFORM_REPO}@${PLATFORM_REF}"

ARGS=""

while [ $# -gt 0 ]; do
  ARGS="${ARGS} $1"
  shift
done

if [ -n "${INPUT_BASE_BRANCH}" ] && [ -z "$(echo ${ARGS} | grep -- '--base')" ]; then
  ARGS="${ARGS} --base ${INPUT_BASE_BRANCH}"
fi

if [ -n "${INPUT_OUTPUT_PATH}" ] && [ -z "$(echo ${ARGS} | grep -- '--output')" ]; then
  ARGS="${ARGS} --output ${INPUT_OUTPUT_PATH}"
fi

if [ "${INPUT_LOCAL_MODE}" = "true" ] && [ -z "$(echo ${ARGS} | grep -- '--local')" ]; then
  ARGS="${ARGS} --local"
fi

echo "Executing agent-cli with arguments:${ARGS}"
# shellcheck disable=SC2086
exec agent-cli ${ARGS}
