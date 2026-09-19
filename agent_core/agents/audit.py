"""Whole-repo critical-promise audit (phase-b/46, ADR 0171) — the two bounded LLM passes.

`PromiseExtractionAgent` only extracts promises from stored documents; it never judges.
`ArchitectureAuditAgent` ranks and explains the capped broken-promise set that
`agent_core/audit.py` already computed. Both read and write only the context bus
(`audit_findings` in, `audit_narrative` out — the raw reply, parsed by the caller), never
`agent_core/audit.py` or the repository, so each call's cost is bounded by construction
(ADR 0006). A truncated reply raises at the client (ADR 0122) and is never caught here.
"""

import json
import logging
import re
from pathlib import Path
from typing import Tuple

from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus

logger = logging.getLogger(__name__)

_PROMPT_ROOT = Path(__file__).resolve().parent.parent / "prompts" / "audit_promises"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")


def load_extraction_prompt() -> Tuple[str, str, str]:
    """`(system_prompt, user_template, prompt_version)`; the version feeds the promise
    cache's document hash, so bumping it re-extracts."""
    system = (_PROMPT_ROOT / "system.md").read_text(encoding="utf-8")
    user = (_PROMPT_ROOT / "user.md").read_text(encoding="utf-8")
    match = _PROMPT_VERSION_RE.search(system)
    if not match:
        raise RuntimeError(f"{_PROMPT_ROOT / 'system.md'} has no '<!-- prompt_version: N -->' marker")
    return system, user, match.group(1)


class PromiseExtractionAgent(BaseAgent):
    """Extract-only pass over the document set (`audit_findings` = `{path, text}` dicts)."""

    def execute(self, context: ContextBus) -> None:
        if not context.audit_findings:
            raise ValueError("ContextBus is missing 'audit_findings' (the document set).")
        system, user, _ = load_extraction_prompt()
        documents = "\n\n".join(
            f"=== DOCUMENT: {d['path']} ===\n{d['text']}" for d in context.audit_findings
        )
        logger.info(f"Calling LLM ({self.llm_client.config.model}) for promise extraction...")
        context.audit_narrative = self.llm_client.call(system, user.replace("{{DOCUMENTS}}", documents))


NARRATION_SYSTEM_PROMPT = """You are the Critical-Promise Audit Agent.

You are given a bounded list of promises that the product's own documents make and that a
deterministic check found the code does NOT keep. You do not see the repository — only this
list. Your job is ranking and explanation, not detection: you may not add, change or invent a
promise.

Reply with a JSON list and nothing else, most critical first. Each element has exactly:
- "id": a promise id from the list.
- "document": that promise's document, copied exactly.
- "code_anchor": that promise's code anchor, copied exactly.
- "why_critical": one line on why this broken promise matters.
Leave out any promise that is not worth an operator's attention.
"""


class ArchitectureAuditAgent(BaseAgent):
    """Ranks and explains the capped broken-promise candidates."""

    def execute(self, context: ContextBus) -> None:
        if not context.audit_findings:
            raise ValueError("ContextBus is missing 'audit_findings'. Run the deterministic pass first.")
        candidates = json.dumps(context.audit_findings, indent=2, sort_keys=True)
        user_content = f"Rank and explain these broken promises.\n\n{candidates}\n\nReply with the JSON list only."
        logger.info(f"Calling LLM ({self.llm_client.config.model}) for critical-promise narration...")
        context.audit_narrative = self.llm_client.call(NARRATION_SYSTEM_PROMPT, user_content)
