"""Infrastructure agent (spec phase-b/21 unit R6, ADR 0061 — the seam ADR for Track C's
three agents; see docs/decisions/).

The read half of Track C's "cloud operations" role: narrate a live cloud inventory (Azure,
AWS or GCP — `agent_core.integrations.cloud_query` dispatch), narrate presence/absence drift
when a Bicep diff ran, and answer a `--question` grounded **only** in that structured read.

It is a superset of `InfraDigestAgent` (phase-4/02's §07-digest drafter): for the
pure-drift-digest path — no inventory, no question, only `context.audit_findings` — it
delegates to `InfraDigestAgent` unchanged so the scheduled digest does not regress.

Read-only by construction (ADR 0061 §5): this agent emits no `commands[]` and no change
plan. Change-plan authoring is a separate later unit. Grep-enforced by
`tests/agent_core/test_cloud_query_readonly.py`.
"""

import json
import logging
import re

from agent_core.agents.base import BaseAgent
from agent_core.agents.infra_audit import InfraDigestAgent
from agent_core.cloud_ops.proposal import ChangeProposal
from agent_core.context.context_bus import ContextBus

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the Infrastructure Agent.

You are given a structured, read-only view of an organisation's cloud account:
- a live resource inventory (resource type + symbolic name only — never configuration),
- optionally, presence/absence drift against declared infrastructure templates,
- optionally, a question to answer.

You do not see the cloud account, the templates, or any API response directly — only the
lists below. Your job is judgement, not detection: narrate what is running, call out what
looks risky (an undeclared resource that could be a manual change or leftover; a declared
resource missing live that could be a failed or reverted deploy), and, if a question is
given, answer it using only these lists.

Rules:
- Do not invent a resource, service, or region that is not in the lists below.
- You recommend nothing actionable. You emit no commands and no change plan. Where a
  change looks warranted, say so in words and stop.
- Be concise; prefer one short bullet per item.
- Required sections (use these exact headings):
  ## Summary
  ## Inventory
  ## Drift
  ## Answer
  (write "## Answer\\n(no question asked)" when no question is given)
"""

_USER_TEMPLATE = """Narrate the following read-only cloud view.

## Live inventory

{INVENTORY}

## Drift — declared but missing live

{MISSING}

## Drift — live but undeclared

{UNDECLARED}

## Question

{QUESTION}

Produce the Markdown report using the required section headings from your system instructions.
"""


def _bullets(rows, fmt) -> str:
    return "\n".join(fmt(r) for r in rows) or "(none)"


class InfrastructureAgent(BaseAgent):
    """Narrates a read-only cloud inventory + drift and answers a grounded question."""

    def execute(self, context: ContextBus) -> None:
        pure_drift_digest = (
            context.infra_question is None
            and not context.infra_inventory
            and not context.infra_drift
            and bool(context.audit_findings)
        )
        if pure_drift_digest:
            # phase-4/02's scheduled drift digest — unchanged behaviour.
            InfraDigestAgent(self.llm_client).execute(context)
            return

        inventory = context.infra_inventory or []
        drift = context.infra_drift or {}
        missing = drift.get("missing") or []
        undeclared = drift.get("undeclared") or []

        user_content = (
            _USER_TEMPLATE.replace(
                "{INVENTORY}",
                _bullets(
                    inventory,
                    lambda r: f"- `{r['symbolic_name']}` ({r['resource_type']})",
                ),
            )
            .replace(
                "{MISSING}",
                _bullets(
                    missing,
                    lambda d: f"- `{d['symbolic_name']}` ({d['resource_type']})"
                    + (f" declared in `{d['file']}`" if d.get("file") else ""),
                ),
            )
            .replace(
                "{UNDECLARED}",
                _bullets(
                    undeclared,
                    lambda d: f"- `{d['symbolic_name']}` ({d['resource_type']})",
                ),
            )
            .replace("{QUESTION}", context.infra_question or "(none)")
        )

        logger.info(
            "Calling LLM (%s) for Infrastructure narration...", self.llm_client.config.model
        )
        context.audit_narrative = self.llm_client.call(DEFAULT_SYSTEM_PROMPT, user_content)

    # -- unit R7 (phase-b/22): config-change proposals --------------------------------

    def propose_change(self, context: ContextBus) -> ChangeProposal:
        """Given the read-only inventory (`context.infra_inventory`) and a change intent
        (`context.infra_change_intent`), produce a `ChangeProposal` (VD1): a plan, literal
        `az`/`gcloud`/`aws` commands **for a human to run**, a rollback, and at least one
        read-only `expected_check`. This method issues **no** cloud call and returns **no**
        command the platform runs (ADR 0057 / VD2). `context.infra_iac_declared` tells the
        model whether an `iac_patch` is wanted (the CLI renders the actual diff, VD3)."""
        intent = (context.infra_change_intent or "").strip()
        if not intent:
            raise ValueError("propose_change requires context.infra_change_intent")
        cloud = (context.metadata or {}).get("cloud", "azure")
        inventory = context.infra_inventory or []

        user_content = _PROPOSE_USER_TEMPLATE.format(
            CLOUD=cloud,
            INVENTORY=_bullets(
                inventory, lambda r: f"- `{r['symbolic_name']}` ({r['resource_type']})"
            ),
            INTENT=intent,
            IAC=("yes — include an `iac_patch` sketch" if context.infra_iac_declared else "no"),
        )
        logger.info(
            "Calling LLM (%s) for Infrastructure change proposal...", self.llm_client.config.model
        )
        raw = self.llm_client.call(_PROPOSE_SYSTEM_PROMPT.replace("{CLOUD}", cloud), user_content)
        proposal = ChangeProposal.from_dict(_extract_json(raw)).validate()
        context.infra_change_proposal = proposal.to_dict()
        return proposal


def _extract_json(text: str) -> dict:
    """Parse the first JSON object out of an LLM response — a fenced ```json block if
    present, else the first balanced `{...}`."""
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fence.group(1) if fence else None
    if candidate is None:
        start = text.find("{")
        end = text.rfind("}")
        candidate = text[start : end + 1] if start != -1 and end != -1 else text
    return json.loads(candidate)


_PROPOSE_SYSTEM_PROMPT = """You are the Infrastructure Agent producing a CHANGE PROPOSAL.

You are given a read-only inventory of a {CLOUD} account and a change the operator wants.
Produce a single JSON object — nothing else — with these keys:

  summary        one line: what changes
  rationale      why, grounded in the inventory and the intent
  risk           one sentence on the risk
  risk_level     "low" | "medium" | "high"
  commands       [ { "cloud": "{CLOUD}", "argv": ["az"|"gcloud"|"aws", ...], "purpose": "..." } ]
                 — the LITERAL invocation, as an argv list, never a shell string. A HUMAN
                 runs these; you never run them.
  iac_patch      a short unified-diff sketch against an IaC template, or null
  rollback       the command(s) or note to undo the change
  expected_check [ { "argv": ["az"|"gcloud"|"aws", "...", "show"|"list"|"describe"|"get", ...],
                    "expect": "what a passing read looks like" } ]
                 — READ-ONLY verification the platform runs AFTER the human applies. At
                 least one is REQUIRED, and every applying command must have one.

Rules:
- Every `commands` entry's argv[0] is exactly "az", "gcloud" or "aws".
- Never a destructive command unless the intent explicitly asks for a deletion.
- Do not invent a resource that is not in the inventory unless the intent creates it.
- Keep it minimal — the smallest change that satisfies the intent.
"""

_PROPOSE_USER_TEMPLATE = """## Cloud

{CLOUD}

## Live inventory (read-only)

{INVENTORY}

## Change the operator wants

{INTENT}

## Is the target resource IaC-declared?

{IAC}

Return the JSON object now."""
