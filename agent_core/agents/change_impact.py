import logging
from pathlib import Path
from typing import Optional
from agent_core.agents.base import BaseAgent, effective_prompt_hash
from agent_core.context.context_bus import BlastRadiusScore, ContextBus
from agent_core.models.client import LLMClient

logger = logging.getLogger(__name__)

# Prefix on the deterministic section appended after the LLM narrative — a stable marker
# so callers (e.g. the eval harness) can split it back off without re-deriving the format.
DETERMINISTIC_SECTION_MARKER = "\n\n## Deterministic Blast-Radius Score"

# Extra system-prompt instructions per Detection Mode (Macroscope-style "Prefer Coverage"
# vs "Prefer Precision" toggle) — appended to whichever system prompt is in effect, not a
# separate prompt file, so a repo's own prompt override still applies.
_DETECTION_MODE_INSTRUCTIONS = {
    "coverage": (
        "\n\nDetection Mode: Prefer Coverage. When in doubt about whether a change is "
        "breaking, flag it (raise severity) rather than staying silent — false positives "
        "here are cheaper than a missed breaking change."
    ),
    "precision": (
        "\n\nDetection Mode: Prefer Precision. Only flag a change as breaking/high-severity "
        "when the diff, edges, or entities give clear, specific evidence — do not raise "
        "severity on speculation. Prefer 🟢/🟡 over 🔴 when evidence is ambiguous."
    ),
}


def format_deterministic_section(score: Optional[BlastRadiusScore], incident_blind_spots: Optional[list] = None) -> str:
    """Render the deterministic, graph-degree-based blast-radius section — computed
    directly from codebase-map.json, not by the LLM, so it's reproducible across runs on
    the same diff. Appended after the LLM narrative rather than folded into its prompt
    output, so its numbers can never drift from what was actually computed."""
    lines = ["## Deterministic Blast-Radius Score", ""]
    if score is None:
        lines.append("_(unavailable — no Product Understanding context)_")
    else:
        lines.append(f"- **Blast radius:** {score.blast_radius} related file(s) reachable from the diff")
        lines.append(f"- **Severity:** {score.severity_label} (max whole-map degree among modified files: {score.severity_score})")
        if score.keystones_touched:
            keystone_list = ", ".join(f"`{k['file']}` (degree {k['degree']})" for k in score.keystones_touched)
            lines.append(f"- **Keystones touched:** {keystone_list}")
        else:
            lines.append("- **Keystones touched:** none")
        if score.confidence_notes:
            lines.append("- **Confidence notes:**")
            for note in score.confidence_notes:
                lines.append(f"  - {note}")
    if incident_blind_spots:
        lines.append("- **Incident correlation blind spots:**")
        for note in incident_blind_spots:
            lines.append(f"  - {note}")
    return "\n".join(lines)

# The agent's behavioural rules — the single authored copy (ADR 0106). Rendered verbatim
# into claude_plugin/skills/change-impact/SKILL.md between GENERATED markers by
# scripts/render_agent_rules.py, so the native skill path reasons from this exact text and
# not a hand-typed second copy. What stays OUT of this block (ADR 0106 §4): the role-framing
# line, and the output mechanics — the "Required sections" heading list the subprocess
# parser needs. Those are transport, not behaviour, and each path composes its own.
SHARED_RULES = """- The target repository may be in any language or stack. Infer its conventions from the provided context — never assume a framework, build tool, or directory layout the context does not show.
- The product rules in the context are the repository's repo profile (`.sdlc-agent*/AGENTS.md`) — its authoritative execution contract. Where it conflicts with a convention you would otherwise assume, it wins.
- Trace blast radius using provided edges, endpoints, and entities — do not invent files not in context.
- Flag breaking changes to DTOs, domain aggregates, schemas, API contracts, and integration events.
- Assign severity: 🔴 High (breaking API/contract/events/database schemas), 🟡 Medium (behavior change, non-breaking API), 🟢 Low (cosmetic/docs/refactoring).
- If past incidents are provided, and any of their files overlap the diff or blast radius, cite them by title/date in Recommended Actions (e.g. "Last time this changed, it caused ... — recommend ...") and raise severity if the diff touches an incident's root-cause files without addressing its recommended safeguard.
- A past-incidents entry with kind "known_unfixed" is not an incident: it is an error already known and left unfixed. Say "known unfixed error here (marked by <marked_by>, <date>)" for it, never "last time this caused" or a title-and-date citation, and do not raise severity for it alone.
- Be concise; prefer bullet lists over prose."""

DEFAULT_SYSTEM_PROMPT = f"""You are the Change Impact Analysis Agent.

Given a git diff and Product Understanding context (dependency graph + product rules), produce a precise pre-merge impact report in Markdown.

Rules:
{SHARED_RULES}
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

## Past incidents touching this code (may be empty)

{{PAST_INCIDENTS}}

Produce the Markdown report using the required section headings from your system instructions.
"""


class ChangeImpactAnalysisAgent(BaseAgent):
    """Change Impact Analysis Agent.

    Analyzes a git diff with Product Understanding context to predict the blast
    radius and downstream impacts of code changes.
    """

    def __init__(self, llm_client: LLMClient, prompt_dir: Optional[Path] = None, detection_mode: Optional[str] = None):
        super().__init__(llm_client)
        self.prompt_dir = prompt_dir
        if detection_mode is not None and detection_mode not in _DETECTION_MODE_INSTRUCTIONS:
            raise ValueError(f"detection_mode must be one of {list(_DETECTION_MODE_INSTRUCTIONS)} or None, got {detection_mode!r}")
        self.detection_mode = detection_mode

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

        if self.detection_mode:
            system_prompt += _DETECTION_MODE_INSTRUCTIONS[self.detection_mode]

        # 2. Format user content
        pu_context_json = context.product_understanding.render_for_prompt()
        past_incidents_json = (
            "\n".join(record.model_dump_json(indent=2) for record in context.past_incidents)
            if context.past_incidents
            else "(none)"
        )
        user_content = (
            user_template.replace("{{DIFF}}", context.git_diff)
            .replace("{{PU_CONTEXT}}", pu_context_json)
            .replace("{{PAST_INCIDENTS}}", past_incidents_json)
        )

        # 3. Call LLM
        logger.info(f"Calling LLM ({self.llm_client.config.model}) for Change Impact Analysis...")
        context.prompt_hash = effective_prompt_hash(system_prompt, user_content)
        report = self.llm_client.call(system_prompt, user_content)
        context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))

        # 4. Append the deterministic (non-LLM) blast-radius section and save to context bus
        deterministic_section = format_deterministic_section(
            context.product_understanding.blast_radius_score if context.product_understanding else None,
            context.metadata.get("incident_blind_spots"),
        )
        context.change_impact_report = f"{report}\n\n{deterministic_section}\n"
