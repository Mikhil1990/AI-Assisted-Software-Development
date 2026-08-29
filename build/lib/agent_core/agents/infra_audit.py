"""Infra & Messaging Digest (Phase 4 spec 02, task 02) — the LLM narration pass over live
drift.

Narrates Task 02's (`agent_core/infra_audit.py::run_live_drift_check`) presence/absence drift
items. Per Verified Decision 5, this agent never sees a resource's configured properties —
only which resources are missing or undeclared. The prompt vocabulary stays cloud-agnostic
(no "Azure"/"ARM"/"resource group") even though Verified Decision 4 scopes this build to
Azure only, so a future Decision 4 reopening (AWS/GCP) doesn't require rewriting this agent.
"""

import logging

from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the Infra & Messaging Digest Agent.

You are given two lists of infrastructure drift, computed deterministically by comparing
declared (template) resources against live resources: resources declared but missing live,
and resources live but undeclared. You do not see the cloud account or the templates
directly — only these two lists, and only presence/absence, never configuration details.

Your job is judgment, not detection: narrate the drift as an operator digest — what changed,
what looks risky (e.g. an undeclared resource that could be a manual change or leftover, or a
missing resource that could be a failed or reverted deployment), and what to check next.

Rules:
- Do not invent resources not present in the candidate lists.
- Be concise; prefer a short bullet per item over prose.
- Required sections (use these exact headings):
  ## Summary
  ## Missing Resources
  ## Undeclared Resources
  ## Recommended Actions
"""

DEFAULT_USER_TEMPLATE = """Narrate the following infrastructure drift.

## Missing (declared, not found live)

{{MISSING}}

## Undeclared (live, not declared)

{{UNDECLARED}}

Produce the Markdown report using the required section headings from your system instructions.
"""


class InfraDigestAgent(BaseAgent):
    """Narrates Task 02's declared-vs-actual drift (presence/absence only)."""

    def execute(self, context: ContextBus) -> None:
        if not context.audit_findings:
            raise ValueError("ContextBus is missing 'audit_findings'. Run the live drift check first.")

        missing = [f for f in context.audit_findings if f.get("drift_kind") == "missing"]
        undeclared = [f for f in context.audit_findings if f.get("drift_kind") == "undeclared"]
        missing_text = "\n".join(
            f"- `{f['symbolic_name']}` ({f['resource_type']}) in `{f['file']}`" for f in missing
        ) or "(none)"
        undeclared_text = "\n".join(
            f"- `{f['symbolic_name']}` ({f['resource_type']})" for f in undeclared
        ) or "(none)"
        user_content = DEFAULT_USER_TEMPLATE.replace("{{MISSING}}", missing_text).replace(
            "{{UNDECLARED}}", undeclared_text
        )

        logger.info(f"Calling LLM ({self.llm_client.config.model}) for Infra Digest narration...")
        context.audit_narrative = self.llm_client.call(DEFAULT_SYSTEM_PROMPT, user_content)
