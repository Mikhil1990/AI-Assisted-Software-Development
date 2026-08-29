"""Compliance & Architecture Audit (Phase 4 spec 01, task 02) — the LLM narration pass.

Narrates Task 01's (`agent_core/audit.py::run_deterministic_pass`) capped, ranked candidate
findings. Per Verified Decisions 1/2/4 (spec-plan.md) and ADR 0006, this agent never sees the
repository, the full codebase-map, or `product-rules.md` text — only the reduced candidate
set already computed deterministically, so the LLM call's cost is bounded by construction.
"""

import logging
from typing import List

from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the Compliance & Architecture Audit Agent.

You are given a bounded list of candidate findings computed deterministically from the
codebase's whole-map dependency graph: files whose structural degree (in+out edges) crosses
a keystone threshold. You do not see the repository or its source code — only this list.

Your job is judgment, not detection: for each candidate, say whether it reads as an expected
architectural seam (a hub that's supposed to be a hub — e.g. a shared client, a base class,
a router) or a genuine layering/coupling concern worth an operator's attention, and why.

Rules:
- Do not invent files or findings not present in the candidate list.
- Be concise; prefer a short bullet per finding over prose.
- Required sections (use these exact headings):
  ## Summary
  ## Findings
  ## Recommended Actions
"""

DEFAULT_USER_TEMPLATE = """Narrate the following candidate findings from this week's
architecture audit.

## Candidate findings (file, whole-map degree)

{{FINDINGS}}

Produce the Markdown report using the required section headings from your system instructions.
"""


class ArchitectureAuditAgent(BaseAgent):
    """Narrates Task 01's deterministic keystone/layering-concentration candidates."""

    def execute(self, context: ContextBus) -> None:
        if not context.audit_findings:
            raise ValueError("ContextBus is missing 'audit_findings'. Run the deterministic pass first.")

        findings_text = "\n".join(
            f"- `{f['file']}` (degree {f['degree']})" for f in context.audit_findings
        )
        user_content = DEFAULT_USER_TEMPLATE.replace("{{FINDINGS}}", findings_text)

        logger.info(f"Calling LLM ({self.llm_client.config.model}) for Architecture Audit narration...")
        context.audit_narrative = self.llm_client.call(DEFAULT_SYSTEM_PROMPT, user_content)
