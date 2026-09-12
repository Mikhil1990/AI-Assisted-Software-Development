from typing import Optional

from agent_core.agents.base import BaseAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient


class PRReviewAgent(BaseAgent):
    """PR Review Agent — Phase 0 thin orchestrator.

    Runs offline/local PR review from a PR link:
    1. Product Understanding Agent (scoped context)
    2. Incident Learning Agent (past incidents on the touched files)
    3. Change Impact Analysis Agent (blast radius)
    4. Formats a constitution-aware PR review with merge recommendation
    """

    def __init__(self, llm_client: LLMClient, pu_client: Optional[LLMClient] = None, cia_client: Optional[LLMClient] = None):
        """`pu_client` / `cia_client` are the sub-agents' own clients (ADR 0121). This
        agent makes no model call of its own — it only formats what the two produce — so
        letting them inherit one wrapper client silently overrode their workload classes
        (ADR 0116). Callers resolve `load_config(agent=...)` per sub-agent and pass the
        result; the defaults keep the old inheriting behaviour for callers that don't."""
        super().__init__(llm_client)
        self._pu_agent = ProductUnderstandingAgent(pu_client or llm_client)
        self._cia_agent = ChangeImpactAnalysisAgent(cia_client or llm_client)

    def execute(self, context: ContextBus) -> None:
        if not context.git_diff:
            raise ValueError("ContextBus is missing 'git_diff'. Provide a PR link or local diff.")
        if not context.modified_files:
            raise ValueError("ContextBus is missing 'modified_files'.")

        self._pu_agent.execute(context)
        # G2.2 (ADR 0122 §5): the identical diff through `agent-cli impact` gets incident
        # citations and a PR review did not. Incident Learning is deterministic and takes
        # no client, so this adds no routing decision — and Change Impact's prompt already
        # has a `{{PAST_INCIDENTS}}` slot that was filled with "(none)" on this path. It
        # runs after PU so it can correlate against `related_files`, not just the diff, and
        # before CIA so CIA is what consumes it. No local clone means no `incidents/`
        # directory, and the agent then writes an empty list — never an error.
        IncidentLearningAgent().execute(context)
        if context.past_incidents:
            context.metadata.setdefault("produced_by", {})["past_incidents"] = "incident_learning"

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

        recommendation = self._merge_recommendation(context, impact_report)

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

    #: `BlastRadiusScore.severity_label` → the recommendation it earns. The labels are the
    #: deterministic scorer's own vocabulary (`codebase_map.py`), not text scraped out of a
    #: report, so rewording the narrative cannot move the recommendation.
    _RECOMMENDATION_BY_LABEL = {
        "🔴 High": "**Request changes** — high-severity or breaking impacts detected. Resolve before merge.",
        "🟡 Medium": "**Review carefully** — medium-severity behavior changes detected. Human approval recommended.",
        "🟢 Low": "**Approve with notes** — low-severity changes; standard review still advised.",
    }

    def _merge_recommendation(self, context: ContextBus, impact_report: str) -> str:
        """Prefer the structured score; fall back to the narrative text (G2.1, ADR 0122 §4).

        `blast_radius_score` is deterministic and already on the bus by this point — it is
        the same number the patch-approval gate and RICE read. The old string match on the
        LLM's markdown silently degraded to "Review required" whenever the model reworded
        its report. The text match stays as the fallback so an absent score (no codebase
        map, PU skipped) does not become a hard failure.
        """
        score = context.product_understanding.blast_radius_score if context.product_understanding else None
        if score is not None:
            recommendation = self._RECOMMENDATION_BY_LABEL.get(score.severity_label)
            if recommendation:
                return f"{recommendation}\n\n*Severity {score.severity_label} — blast radius {score.blast_radius} file(s), deterministic score {score.severity_score}.*"

        if "🔴 High" in impact_report or "breaking" in impact_report.lower():
            return self._RECOMMENDATION_BY_LABEL["🔴 High"]
        if "🟡 Medium" in impact_report:
            return self._RECOMMENDATION_BY_LABEL["🟡 Medium"]
        if "🟢 Low" in impact_report:
            return self._RECOMMENDATION_BY_LABEL["🟢 Low"]
        return "**Review required** — insufficient severity signal; human reviewer should decide."
