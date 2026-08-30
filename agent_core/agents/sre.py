"""SRE agent (spec phase-b/25 unit R10, ADR 0061 — the seam ADR for Track C's three agents).

Track C's one **problem-finder** (ADR 0061 §1): it consumes the read-only signal bundle
`agent_core.sre_digest.collect_signals` assembles (cloud inventory + drift, recent pipeline
runs, the latest architecture-compliance audit, recent incidents) and emits a
**reliability-posture digest** — what is at risk, what changed, what to check before a
release.

It proposes nothing (VD1): no change plan, no command, no infrastructure-template patch, no
gate. Where a fix is warranted it names which agent (Infrastructure / DevOps) could propose
one — it does not propose it. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`. Its output is
one `audit_reports` row (`kind="reliability"`, Activity), never an approval. The §11
Deployment-View sign-off that ratifies this digest is unit D4's, not built here (VD4).
"""

from __future__ import annotations

import logging

from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the SRE Agent — a problem-finder, not a fixer.

You are given a structured, read-only bundle of reliability signals for an organisation:
- a live cloud inventory and presence/absence drift (may be absent),
- recent CI pipeline runs, with which failed (may be absent),
- the latest architecture-compliance audit findings (may be absent),
- recent incident postmortems (may be absent).

Produce a reliability-posture digest. Use these exact headings:
  ## Reliability Posture
  ## Risks
  ## Check Before Release

Rules:
- Every entry under ## Risks names its signal source (e.g. "pipeline runs", "cloud drift",
  "architecture audit", "incidents") and a severity: low | medium | high.
- Do not invent a signal that is not in the bundle. If a source is absent, say so plainly
  under ## Reliability Posture and move on — an absent source is not itself a risk.
- Propose NO remediation. No commands, no change plans. Where a fix is clearly warranted,
  write "Infrastructure could propose a change here" or "DevOps could propose a re-run /
  pipeline change here" — and stop.
- Be concise: one short bullet per risk / check.
"""

_USER_TEMPLATE = """Assemble the reliability-posture digest from this read-only signal bundle.

## Signal bundle

{BUNDLE}

## Sources absent (record, do not treat as a risk)

{ABSENT}

Produce the Markdown digest using the required headings from your system instructions.
"""


class SREAgent(BaseAgent):
    """Emits a reliability-posture digest from the read-only signal bundle. Proposes nothing."""

    def execute(self, context: ContextBus) -> None:
        bundle = context.sre_signal_bundle or {}
        import json

        absent = [
            v.get("name")
            for v in bundle.values()
            if isinstance(v, dict) and not v.get("present")
        ]
        user_content = _USER_TEMPLATE.replace(
            "{BUNDLE}", json.dumps(bundle, indent=2, default=str)
        ).replace("{ABSENT}", "\n".join(f"- {a}" for a in absent) or "(none)")
        logger.info("Calling LLM (%s) for SRE reliability digest...", self.llm_client.config.model)
        context.audit_narrative = self.llm_client.call(DEFAULT_SYSTEM_PROMPT, user_content)
