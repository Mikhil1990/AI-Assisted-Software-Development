import logging
from typing import TYPE_CHECKING, Optional

import anyio
from pydantic import BaseModel, Field

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    query,
)

if TYPE_CHECKING:
    from agent_core.models.client import LLMUsage

logger = logging.getLogger(__name__)


class AgentSDKConfig(BaseModel):
    """Config for the Claude Agent SDK engine (spawns the `claude` CLI as a subprocess)."""

    provider: str = Field(default="claude-agent-sdk")
    model: Optional[str] = Field(
        default=None, description="Claude model id, e.g. 'claude-sonnet-5'. None uses the CLI's default model."
    )
    max_turns: int = Field(default=1, description="Agent turns per call; 1 is enough for single-shot report/patch generation.")
    cwd: Optional[str] = Field(default=None, description="Working directory for the underlying `claude` CLI process.")
    api_key: Optional[str] = Field(
        default=None,
        description="Optional ANTHROPIC_API_KEY override passed to the CLI subprocess; unset relies on the CLI's own `claude login` auth.",
    )
    max_retries: int = Field(default=3, description="Retries on a failed/erroring query before giving up (see orchestrator.retry_with_backoff).")
    retry_delay: float = Field(default=2.0, description="Initial delay between retries in seconds (doubles each attempt).")


class ClaudeAgentSDKClient:
    """LLM client backed by the Claude Agent SDK.

    Same `.call(system_prompt, user_content) -> str` interface as UnifiedLLMClient, so it
    is a drop-in replacement for the agents in agent_core/agents/. Runs single-shot,
    tool-free queries (max_turns=1, tools=[]) since these agents only need text/diff
    generation, not autonomous multi-step tool use.
    """

    def __init__(self, config: AgentSDKConfig):
        self.config = config
        # Set after each call() from the non-error ResultMessage (task 02):
        # real cost + tokens for this engine (ADR 0046 §2).
        self.last_usage: "Optional[LLMUsage]" = None

    def call(self, system_prompt: str, user_content: str) -> str:
        """Call the SDK, retrying on failure — the SDK itself has no retry logic (a
        single subprocess hiccup or transient API error fails immediately), unlike
        UnifiedLLMClient which already retries with backoff. See
        agent_core/orchestrator.py::retry_with_backoff (same exponential-backoff shape,
        shared helper rather than a second copy of the retry loop)."""
        from agent_core.orchestrator import retry_with_backoff

        return retry_with_backoff(
            lambda: anyio.run(self._call_async, system_prompt, user_content),
            max_attempts=self.config.max_retries,
            base_delay=self.config.retry_delay,
            exceptions=(RuntimeError,),
            description="Claude Agent SDK query",
        )

    async def _call_async(self, system_prompt: str, user_content: str) -> str:
        options = ClaudeAgentOptions(
            system_prompt=system_prompt,
            model=self.config.model,
            max_turns=self.config.max_turns,
            tools=[],
            permission_mode="bypassPermissions",
            cwd=self.config.cwd,
            env={"ANTHROPIC_API_KEY": self.config.api_key} if self.config.api_key else {},
        )

        text_parts = []
        async for message in query(prompt=user_content, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)
            elif isinstance(message, ResultMessage) and message.is_error:
                raise RuntimeError(f"Claude Agent SDK query failed: {message.result or message.subtype}")

        if not text_parts:
            raise RuntimeError("Claude Agent SDK query returned no assistant text.")
        return "".join(text_parts)
