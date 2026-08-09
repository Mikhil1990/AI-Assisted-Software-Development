from abc import ABC, abstractmethod
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient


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
