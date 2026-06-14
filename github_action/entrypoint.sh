#!/bin/sh
set -e

# Map GitHub Action inputs to environment variables
export FIREWORKS_API_KEY="${INPUT_FIREWORKS_API_KEY}"
export FIREWORKS_MODEL="${INPUT_FIREWORKS_MODEL:-accounts/fireworks/models/qwen3p7-plus}"
export FIREWORKS_API_URL="${INPUT_FIREWORKS_API_URL:-https://api.fireworks.ai/inference/v1/chat/completions}"

# Build arguments array
ARGS=""

if [ -n "${INPUT_BASE_BRANCH}" ]; then
  ARGS="${ARGS} --base ${INPUT_BASE_BRANCH}"
fi

if [ -n "${INPUT_OUTPUT_PATH}" ]; then
  ARGS="${ARGS} --output ${INPUT_OUTPUT_PATH}"
fi

if [ "${INPUT_LOCAL_MODE}" = "true" ]; then
  ARGS="${ARGS} --local"
fi

# Execute the CLI
echo "Executing agent-cli with arguments: ${ARGS}"
# We use sh -c to expand the arguments properly
sh -c "agent-cli ${ARGS}"
