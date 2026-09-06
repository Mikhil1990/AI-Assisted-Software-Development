import hashlib
import re
from abc import ABC, abstractmethod
from typing import Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient

DIFF_BLOCK_RE = re.compile(r"```diff\s*\n(.*?)```", re.DOTALL)
EXPLANATION_RE = re.compile(r"##\s*Explanation\s*\n(.*)", re.DOTALL)


def extract_patch(llm_output: str) -> Tuple[str, str]:
    """Split an LLM response into ``(unified_diff, explanation)`` — shared by the
    Code Correction and Feature Build agents, whose output contracts are identical."""
    diff_match = DIFF_BLOCK_RE.search(llm_output)
    patch = diff_match.group(1).strip() + "\n" if diff_match else ""

    explanation_match = EXPLANATION_RE.search(llm_output)
    explanation = explanation_match.group(1).strip() if explanation_match else llm_output.strip()

    return patch, explanation


def effective_prompt_hash(system_prompt: str, user_content: str) -> str:
    """Stable short hash of the *effective* prompt a run's primary agent sent to the
    LLM — the override-or-packaged ``system.md`` plus any appended detection-mode block,
    plus the resolved user template (phase-b/11 / ADR 0046 §3, VD7).

    Computed on the exact strings passed to ``LLMClient.call(...)`` so it changes when a
    repo override or ``--detection-mode`` changes. Returns ``"sha256:" + <16 hex>`` — 23
    chars total. Hash-only: resolving it back to prompt text needs a prompt registry (a
    later unit).
    """
    digest = hashlib.sha256((system_prompt + "\x00" + user_content).encode("utf-8")).hexdigest()
    return "sha256:" + digest[:16]


class BaseAgent(ABC):
    """Base Agent class with trigger-agnostic lifecycle."""

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    @abstractmethod
    def execute(self, context: ContextBus) -> None:
        """Execute the agent's core reasoning and update the context bus.

        Args:
            context: The shared ContextBus instance.
        """
        pass
