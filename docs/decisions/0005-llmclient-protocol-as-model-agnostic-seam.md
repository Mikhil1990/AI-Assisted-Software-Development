# 0005. `LLMClient` protocol is the model-agnostic seam; no agent knows its provider

**Status:** Accepted (retrofitted 2026-08-22; decided incrementally through 2026-08-16)
**Date:** 2026-08-22

## Context

The Claude Agent SDK is the default engine and `ClaudeAgentSDKClient` works by spawning the `claude`
CLI subprocess, which authenticates against Anthropic (or Bedrock/Vertex if the CLI is configured
for those). There is no supported way to point that subprocess at another provider. Meanwhile
Fireworks was needed as a genuine first-class option, not an emergency fallback, and the long-term
vision explicitly frames `agent_core` as a standalone SDK core with providers as thin wrappers —
a framing the wedge had implicitly narrowed by defaulting to one SDK.

## Decision

Every `BaseAgent` subclass depends on the `LLMClient` **protocol**
(`agent_core/models/client.py`), never a concrete client class. `ClaudeAgentSDKClient` and
`UnifiedLLMClient` (Fireworks/OpenAI/Anthropic-direct HTTP) both implement it;
`cli_config.py::build_llm_client` selects one from config (`AGENT_LLM_PROVIDER` or `llm.provider`).
Swapping providers is a config change and zero lines of agent code.

The swap point is *alongside* the SDK, not inside it: "Fireworks in the Claude Agent SDK" is not a
thing, and the constraint that `ClaudeAgentSDKClient` is Anthropic-only is permanent, not a gap.

## Consequences

- No agent may assume the `claude` CLI subprocess is present, or reference a concrete client type.
- Claude Code plugin packaging is a distribution choice, not an architectural dependency
  ([0008](0008-local-first-distribution-via-claude-code-plugin.md)).
- Per-agent model choice ("Feature Build on a cheaper model, Code Correction on Claude") is
  structurally supported and **not built** — `AGENT_LLM_PROVIDER` is one process-wide setting.
- The eval harness exercises only whichever provider is configured, so cross-provider quality
  comparison on the same fixtures does not exist.
- The same shape was later reused verbatim for storage
  ([0007](0007-storage-backend-router.md)) — protocol/router at the seam, config picks the
  implementation, call sites unchanged.
