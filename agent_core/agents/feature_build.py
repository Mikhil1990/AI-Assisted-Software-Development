import logging
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.agents.base import BaseAgent, effective_prompt_hash, extract_patch
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.code_correction import apply_and_propose_patch
from agent_core.context.context_bus import ContextBus, FeatureBuildResult
from agent_core.models.client import LLMClient

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106). Rendered verbatim
# into claude_plugin/skills/feature-build/SKILL.md between GENERATED markers by
# scripts/render_agent_rules.py, so the native skill path reasons from this exact text.
# What stays OUT of this block (ADR 0106 §4): the output mechanics — the fenced ```diff
# block and the "## Explanation" heading that agent_core/agents/base.py::extract_patch
# parses. Those are transport; the native path writes a patch file and an explanation file
# instead. DEFAULT_SYSTEM_PROMPT is not byte-identical to its pre-ADR-0106 form: bullet 1
# and the two closing bullets were split so the ```diff / heading mechanics sit outside
# SHARED_RULES — see docs/status/phase-d-implementation-log.md.
SHARED_RULES = """- Paths must be relative to the repo root; for edits to existing files, only touch files that are plausible given the Task File and Product Understanding context — do not invent unrelated files.
- Include tests for the new behavior in the same diff — never ship an implementation without a test.
- The Task File is an approved, ratified plan — implement it as written. Do not re-plan, re-scope, or substitute a different approach.
- The "Product rules / constitution" section is the target repository's repo profile (`.sdlc-agent*/AGENTS.md`) — its authoritative execution contract (build/test commands, local conventions). Follow it; do not introduce dependencies or patterns it prohibits, and where it conflicts with a convention you would otherwise assume, it wins.
- The repository may be in any language or stack. Match the language, test framework and layout the context shows — do not assume a stack it does not show.
- Keep the change scoped to what the Task File describes — no unrelated refactors.
- Explain what was implemented and how the tests cover it in 2-4 sentences; the first sentence should be usable standalone as a one-line PR title.
- If the Task File is too vague to implement safely, or cannot be implemented as written, give only that explanation of what's missing or blocking, and propose no patch — never silently build something else instead."""

DEFAULT_SYSTEM_PROMPT = f"""You are the Feature Build Agent.

Given an approved Task File (from the Feature Planning Agent) and Product Understanding
repo context, implement the feature: write the code changes and accompanying tests as a
single unified diff.

Rules:
- Output a single unified diff (`git diff` / `git apply` compatible), fenced as a
  ```diff code block.
{SHARED_RULES}
- After the diff block, add a short "## Explanation" section (use that exact heading).
  If the Task File cannot be implemented as written, output only that "## Explanation"
  section and no diff block.
"""

DEFAULT_USER_TEMPLATE = """## Task File (approved plan)

{{TASK_FILE}}

## Product Understanding context

{{PU_CONTEXT}}

## Product rules / constitution

{{PRODUCT_RULES}}

Implement the task file per your system instructions.
"""

def _first_line(text: str, max_len: int = 72) -> str:
    line = (text.strip().splitlines() or [""])[0].strip()
    return line[:max_len] if line else "implement approved task file"


class FeatureBuildAgent(BaseAgent):
    """Feature Build Agent.

    Takes an approved Feature Planning Task File, writes the code + tests as a single
    patch, self-checks its own diff through Change Impact Analysis, and — only if a
    test command is given and passes — opens a **draft** PR. Never merges, and never
    marks the PR ready for review itself. Scoped narrow: single-repo, one task file per
    run, draft PR requiring human approval — the same reliability-risk containment that
    originally kept Feature Planning/Build deferred to Phase 2.
    """

    def __init__(
        self,
        llm_client: LLMClient,
        test_command: Optional[List[str]] = None,
        dry_run: bool = False,
        prompt_dir: Optional[Path] = None,
        branch_prefix: str = "feature-build",
        self_check: bool = True,
        ticket_key: Optional[str] = None,
        ticket_url: Optional[str] = None,
        self_check_client: Optional[LLMClient] = None,
    ):
        """`self_check_client` is the Change Impact client for `_self_check` (ADR 0121).
        This agent is class E on the Agent SDK; its self-check is a Change Impact call and
        belongs on Change Impact's class, so reusing `llm_client` for it ran a bounded
        narration task on the code-generation model."""
        super().__init__(llm_client)
        self.self_check_client = self_check_client
        self.test_command = test_command
        self.dry_run = dry_run
        self.prompt_dir = prompt_dir
        self.branch_prefix = branch_prefix
        self.self_check = self_check
        self.ticket_key = ticket_key
        self.ticket_url = ticket_url

    def execute(self, context: ContextBus) -> None:
        if not context.task_file_content:
            raise ValueError(
                "ContextBus is missing 'task_file_content'. Run FeaturePlanningAgent first, "
                "or supply an approved task file."
            )
        if not context.product_understanding:
            raise ValueError("ContextBus is missing 'product_understanding'. Run ProductUnderstandingAgent first.")

        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()

        patch, explanation = self._generate_patch(context)
        # The build patch is this run's headline artifact — keep its hash even though the
        # self-check below runs Change Impact (another LLM call) and would otherwise be the
        # last writer of context.prompt_hash (VD7: hash the call that produces the primary
        # artifact). Usage from the self-check still accumulates.
        build_prompt_hash = context.prompt_hash
        if not patch:
            context.feature_build = FeatureBuildResult(
                status="no_patch_proposed",
                explanation=explanation,
                detail="Model did not propose an implementation (see explanation).",
            )
            return

        self_check_report, self_check_error = self._self_check(context, patch) if self.self_check else ("", "")
        context.prompt_hash = build_prompt_hash

        if self.dry_run:
            context.feature_build = FeatureBuildResult(
                status="dry_run",
                patch=patch,
                explanation=explanation,
                self_check_report=self_check_report,
                self_check_error=self_check_error,
                test_command=self.test_command or [],
            )
            return

        if not self.test_command:
            context.feature_build = FeatureBuildResult(
                status="apply_failed",
                patch=patch,
                explanation=explanation,
                self_check_report=self_check_report,
                self_check_error=self_check_error,
                detail="No --test-command given; refusing to apply a feature patch without a sandbox test run.",
            )
            return

        summary_line = _first_line(explanation)
        result = apply_and_propose_patch(
            repo_root=repo_root,
            patch=patch,
            explanation=explanation,
            test_command=self.test_command,
            incident_titles="",
            change_impact_report=(
                self_check_report
                or (f"(self-check FAILED: {self_check_error})" if self_check_error else "(self-check not run)")
            ),
            branch_prefix=self.branch_prefix,
            draft=True,
            pr_title=f"Feature build: {summary_line}",
            commit_message=f"feature-build: {summary_line}",
            pr_body_intro="Automated feature implementation proposed by the Feature Build Agent (draft — not ready for review until a human confirms).",
            ticket_key=self.ticket_key,
            ticket_url=self.ticket_url,
            default_branch_base=True,
        )
        context.feature_build = FeatureBuildResult(
            status=result.status,
            branch=result.branch,
            patch=result.patch,
            explanation=result.explanation,
            self_check_report=self_check_report,
            self_check_error=self_check_error,
            test_command=result.test_command,
            tests_passed=result.tests_passed,
            test_output=result.test_output,
            pr_url=result.pr_url,
            detail=result.detail,
            profile_command_uninvokable=result.profile_command_uninvokable,
        )

    def _generate_patch(self, context: ContextBus) -> Tuple[str, str]:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "feature_build")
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

        pu_context_json = context.product_understanding.render_for_prompt()
        rules_text = "\n".join(context.product_understanding.rules) or "(none)"
        user_content = (
            user_template.replace("{{TASK_FILE}}", context.task_file_content)
            .replace("{{PU_CONTEXT}}", pu_context_json)
            .replace("{{PRODUCT_RULES}}", rules_text)
        )

        logger.info(f"Calling LLM ({self.llm_client.config.model}) to implement the task file...")
        context.prompt_hash = effective_prompt_hash(system_prompt, user_content)
        output = self.llm_client.call(system_prompt, user_content)
        context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))
        return extract_patch(output)

    def _self_check(self, context: ContextBus, patch: str) -> Tuple[str, str]:
        """Run Change Impact Analysis against this agent's own diff before proposing it —
        the loop closes on itself rather than ending at 'here's a report' (see
        docs/status/current-implementation.md's six-agent closed loop).

        Returns `(report, error)`. The failure is still non-fatal — a build that produced a
        patch should not be thrown away because its commentary pass fell over — but it is
        no longer silent: `error` is non-empty exactly when the check raised, so a reader
        can tell that apart from a check that ran and had nothing to say (G1.3, ADR 0122 §4).
        """
        check_context = ContextBus(
            git_diff=patch,
            modified_files=context.modified_files,
            product_understanding=context.product_understanding,
            past_incidents=context.past_incidents,
            metadata=context.metadata,
        )
        try:
            ChangeImpactAnalysisAgent(self.self_check_client or self.llm_client).execute(check_context)
            return check_context.change_impact_report or "", ""
        except Exception as e:
            logger.warning(f"Feature Build self-check failed: {e}")
            return "", f"{type(e).__name__}: {e}"
