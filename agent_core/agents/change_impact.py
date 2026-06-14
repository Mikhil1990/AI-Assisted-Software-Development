import json
import logging
from pathlib import Path
from typing import Optional
from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import UnifiedLLMClient

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the Change Impact Analysis Agent.

Given a git diff and Product Understanding context (dependency graph + product rules), produce a precise pre-merge impact report in Markdown.

Rules:
- Trace blast radius using provided edges, endpoints, and entities — do not invent files not in context.
- Flag breaking changes to DTOs, domain aggregates, schemas, API contracts, and integration events.
- Assign severity: 🔴 High (breaking API/contract/events/database schemas), 🟡 Medium (behavior change, non-breaking API), 🟢 Low (cosmetic/docs/refactoring).
- Be concise; prefer bullet lists over prose.
- Required sections (use these exact headings):
  ## Summary
  ## Severity
  ## Downstream API Impact
  ## Database / Schema Impact
  ## Affected Files
  ## Recommended Actions
"""

DEFAULT_USER_TEMPLATE = """Analyze the following change for blast radius.

## Git diff

{{DIFF}}

## Product Understanding context (graph + rules)

{{PU_CONTEXT}}

Produce the Markdown report using the required section headings from your system instructions.
"""


class ChangeImpactAnalysisAgent(BaseAgent):
    """Change Impact Analysis Agent.

    Analyzes a git diff with Product Understanding context to predict the blast
    radius and downstream impacts of code changes.
    """

    def __init__(self, llm_client: UnifiedLLMClient, prompt_dir: Optional[Path] = None):
        super().__init__(llm_client)
        self.prompt_dir = prompt_dir

    def execute(self, context: ContextBus) -> None:
        """Analyze the git diff and product understanding context, generating the report."""
        if not context.git_diff:
            raise ValueError("ContextBus is missing 'git_diff'. Cannot run analysis.")
        if not context.product_understanding:
            raise ValueError("ContextBus is missing 'product_understanding'. Run ProductUnderstandingAgent first.")

        # 1. Load prompts
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "change_impact")
        sys_file = prompt_path / "system.md"
        user_file = prompt_path / "user_template.md"

        if sys_file.is_file():
            try:
                system_prompt = sys_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read system prompt file: {e}")

        if user_file.is_file():
            try:
                user_template = user_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read user template file: {e}")

        # 2. Format user content
        pu_context_json = context.product_understanding.model_dump_json(indent=2)
        user_content = user_template.replace("{{DIFF}}", context.git_diff).replace(
            "{{PU_CONTEXT}}", pu_context_json
        )

        # 3. Call LLM
        logger.info(f"Calling LLM ({self.llm_client.config.model}) for Change Impact Analysis...")
        report = self.llm_client.call(system_prompt, user_content)

        # 4. Save report back to context bus
        context.change_impact_report = report
