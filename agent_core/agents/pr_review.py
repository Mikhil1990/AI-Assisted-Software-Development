from agent_core.agents.base import BaseAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import UnifiedLLMClient


class PRReviewAgent(BaseAgent):
    """PR Review Agent — Phase 0 thin orchestrator.

    Runs offline/local PR review from a PR link:
    1. Product Understanding Agent (scoped context)
    2. Change Impact Analysis Agent (blast radius)
    3. Formats a constitution-aware PR review with merge recommendation
    """

    def __init__(self, llm_client: UnifiedLLMClient):
        super().__init__(llm_client)
        self._pu_agent = ProductUnderstandingAgent(llm_client)
        self._cia_agent = ChangeImpactAnalysisAgent(llm_client)

    def execute(self, context: ContextBus) -> None:
        if not context.git_diff:
            raise ValueError("ContextBus is missing 'git_diff'. Provide a PR link or local diff.")
        if not context.modified_files:
            raise ValueError("ContextBus is missing 'modified_files'.")

        self._pu_agent.execute(context)
        self._cia_agent.execute(context)

        impact = context.change_impact_report or "No change impact analysis produced."
        context.metadata["pr_review_report"] = self._format_pr_review(context, impact)

    def _format_pr_review(self, context: ContextBus, impact_report: str) -> str:
        pr_meta = context.metadata.get("pr", {})
        title = pr_meta.get("title", "Unknown PR")
        pr_url = pr_meta.get("url") or pr_meta.get("pr_url", "")
        base = pr_meta.get("baseRefName", "main")
        head = pr_meta.get("headRefName", "head")
        author = (pr_meta.get("author") or {}).get("login", "unknown")

        recommendation = self._merge_recommendation(impact_report)

        return f"""# PR Review Report

**PR:** [{title}]({pr_url})
**Author:** @{author}
**Branch:** `{head}` → `{base}`
**Files changed:** {len(context.modified_files)}

## Merge Recommendation

{recommendation}

---

{impact_report}
"""

    def _merge_recommendation(self, impact_report: str) -> str:
        if "🔴 High" in impact_report or "breaking" in impact_report.lower():
            return "**Request changes** — high-severity or breaking impacts detected. Resolve before merge."
        if "🟡 Medium" in impact_report:
            return "**Review carefully** — medium-severity behavior changes detected. Human approval recommended."
        if "🟢 Low" in impact_report:
            return "**Approve with notes** — low-severity changes; standard review still advised."
        return "**Review required** — insufficient severity signal; human reviewer should decide."
