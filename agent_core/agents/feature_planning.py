import logging
import re
from pathlib import Path
from typing import List, Optional

from agent_core.agents.base import BaseAgent, effective_prompt_hash
from agent_core.context.context_bus import ContextBus, FeaturePlanResult
from agent_core.models.client import LLMClient

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106). Rendered verbatim
# into claude_plugin/skills/feature-planning/SKILL.md between GENERATED markers by
# scripts/render_agent_rules.py. Before ADR 0106 the native planning skill carried NO
# quoted rules at all, so this block is a behaviour change for that path — it is now told
# scope is settled upstream (ADR 0104's level-1 gate) and must ask about *how*, never
# *whether*. What stays OUT of this block (ADR 0106 §4): the Format A / Format B output
# mechanics that _parse_plan_output's regexes need.
# unit D16 (ADR 0108 §1): adds the persona-tagging bullet below. DEFAULT_SYSTEM_PROMPT
# was byte-identical to its pre-ADR-0106 form until this change — the first edit to
# SHARED_RULES since ADR 0106 shipped it, so effective_prompt_hash now moves.
SHARED_RULES = """- Progressive clarification, not a big upfront questionnaire: ask at most 2-3 targeted
  questions, only when missing information would produce a bad plan (unclear scope,
  missing acceptance criteria, or a conflict with product rules) — do not ask about
  things you can reasonably infer from the Product Understanding context.
- Scope is settled before you are called: the request reaching you has been ratified by
  its stakeholders. Ask clarifying questions about *how* to build it, never about whether
  it should be built.
- Tag each clarifying question with the persona who should answer it, in the format
  `[persona] <question>`: `product_manager` for a question about product intent,
  `domain_expert` for one about a business rule or edge case.
- The "Product rules / constitution" section is the target repository's repo profile
  (`.sdlc-agent*/AGENTS.md`) — its authoritative execution contract (build/test commands,
  local conventions). Plan within it; where it conflicts with a convention you would
  otherwise assume, it wins.
- The repository may be in any language or stack. Do not assume a framework, build tool,
  or directory layout the context does not show.
- Ground every claim in the provided context; do not invent files, modules, or endpoints
  that aren't in the Product Understanding context."""

DEFAULT_SYSTEM_PROMPT = f"""You are the Feature Planning Agent.

A user has described a feature they want built, in plain language. Using the provided
Product Understanding context (dependency graph + product rules) and any prior
clarifying answers, turn the request into a Spec Plan and a Task File — or, if the
request is underspecified, ask a short list of clarifying questions instead.

Rules:
{SHARED_RULES}
- Output ONLY ONE of the two formats below, never both, and use these exact headings:

  Format A — need more information:
  ## Clarifying Questions
  - [persona] <question 1>
  - [persona] <question 2>

  Format B — ready to plan:
  ## Spec Plan
  <goal, scope, acceptance criteria, out-of-scope>
  ## Task File
  <ordered checklist of concrete implementation tasks, referencing real files/modules
  from the Product Understanding context where possible>
"""

DEFAULT_USER_TEMPLATE = """## Feature request

{{FEATURE_REQUEST}}

## Prior clarifying answers (may be empty)

{{CLARIFYING_ANSWERS}}

## Product Understanding context

{{PU_CONTEXT}}

## Product rules / constitution

{{PRODUCT_RULES}}

Produce Format A or Format B per your system instructions.
"""

CLARIFY_RE = re.compile(r"##\s*Clarifying Questions\s*\n(.*)", re.DOTALL)
SPEC_RE = re.compile(r"##\s*Spec Plan\s*\n(.*?)(?=\n##\s*Task File|\Z)", re.DOTALL)
TASK_RE = re.compile(r"##\s*Task File\s*\n(.*)", re.DOTALL)
_QUESTION_LINE_RE = re.compile(r"^-\s*(?:\[\s*([^\]]*?)\s*\]\s*)?(.+)$")

# unit D16 (ADR 0108 §1, VD3): the closed vocabulary a clarifying question's persona tag
# may name — row 2 (product intent) and row 3 (business rule / edge case) of
# hitl-decision-model.md. Mirrors compute_required_personas's discipline
# (product_understanding.py:441): an out-of-vocabulary or missing tag is never dropped —
# the question is kept with its persona unset, routed by the assignment fallback chain
# instead (Review Note 6).
QUESTION_PERSONA_VOCABULARY = {"product_manager", "domain_expert"}


def _parse_plan_output(text: str) -> FeaturePlanResult:
    spec_match = SPEC_RE.search(text)
    task_match = TASK_RE.search(text)
    if spec_match or task_match:
        return FeaturePlanResult(
            status="planned",
            spec_plan=spec_match.group(1).strip() if spec_match else "",
            task_file=task_match.group(1).strip() if task_match else "",
            raw_output=text,
        )

    clarify_match = CLARIFY_RE.search(text)
    questions: List[dict] = []
    if clarify_match:
        for line in clarify_match.group(1).strip().splitlines():
            line = line.strip()
            if not line.startswith("-"):
                continue
            body = line.lstrip("-").strip()
            if not body:
                continue
            match = _QUESTION_LINE_RE.match(line)
            raw_persona = match.group(1) if match else None
            question_text = match.group(2).strip() if match else body
            persona = (raw_persona or "").strip().lower() or None
            if persona and persona not in QUESTION_PERSONA_VOCABULARY:
                logger.warning(
                    "feature_planning._parse_plan_output: out-of-vocabulary persona tag "
                    "%r on a clarifying question — the question is kept, its persona left "
                    "unset for the assignment fallback chain.",
                    raw_persona,
                )
                persona = None
            questions.append({"question": question_text, "persona": persona})
    return FeaturePlanResult(status="needs_clarification", questions=questions, raw_output=text)


class FeaturePlanningAgent(BaseAgent):
    """Feature Planning Agent.

    Takes a plain-language feature request and, using Product Understanding's repo
    context and the product constitution, produces a Spec Plan + Task File before any
    code is written — or a short list of clarifying questions if the request is
    underspecified. Pulled forward from Phase 2 into the wedge's six-agent loop; scoped
    narrow (single-repo, plain-language input, human approves the resulting task file
    before FeatureBuildAgent acts on it).
    """

    def __init__(self, llm_client: LLMClient, prompt_dir: Optional[Path] = None):
        super().__init__(llm_client)
        self.prompt_dir = prompt_dir

    def execute(self, context: ContextBus) -> None:
        if not context.feature_request:
            raise ValueError("ContextBus is missing 'feature_request'. Cannot plan a feature.")
        if not context.product_understanding:
            raise ValueError("ContextBus is missing 'product_understanding'. Run ProductUnderstandingAgent first.")

        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "feature_planning")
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

        pu_context_json = context.product_understanding.model_dump_json(indent=2)
        rules_text = "\n".join(context.product_understanding.rules) if context.product_understanding.rules else self._full_rules_fallback(context)
        clarifying_answers = context.metadata.get("clarifying_answers") or "(none)"

        user_content = (
            user_template.replace("{{FEATURE_REQUEST}}", context.feature_request)
            .replace("{{CLARIFYING_ANSWERS}}", clarifying_answers)
            .replace("{{PU_CONTEXT}}", pu_context_json)
            .replace("{{PRODUCT_RULES}}", rules_text or "(none)")
        )

        logger.info(f"Calling LLM ({self.llm_client.config.model}) for Feature Planning...")
        context.prompt_hash = effective_prompt_hash(system_prompt, user_content)
        output = self.llm_client.call(system_prompt, user_content)
        context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))
        context.feature_plan = _parse_plan_output(output)

    def _full_rules_fallback(self, context: ContextBus) -> str:
        """PU's scoped rule extraction is keyword-matched against modified files; a
        feature request usually has no modified files yet, so fall back to the whole
        product-rules.md rather than showing the planner an empty rules section."""
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        from agent_core.agents.onboarding import resolve_repo_profile_dir

        rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
        if rules_file.is_file():
            try:
                return rules_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read fallback product rules file: {e}")
        return ""
