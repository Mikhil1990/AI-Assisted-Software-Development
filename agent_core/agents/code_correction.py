import logging
import re
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from agent_core.agents.base import BaseAgent, effective_prompt_hash, extract_patch
from agent_core.cli_config import resolve_sandbox_config
from agent_core.context.context_bus import CodeCorrectionResult, ContextBus
from agent_core.git_context import run_command
from agent_core.models.client import LLMClient
from agent_core.sandbox import run_test_command

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106). Rendered verbatim
# into claude_plugin/skills/code-correction/SKILL.md between GENERATED markers by
# scripts/render_agent_rules.py, so the native skill path reasons from this exact text.
# What stays OUT of this block (ADR 0106 §4): the output mechanics — the fenced ```diff
# block and the "## Explanation" heading that agent_core/agents/base.py::extract_patch
# parses. Those are transport; the native path writes a patch file and an explanation file
# instead. DEFAULT_SYSTEM_PROMPT is not byte-identical to its pre-ADR-0106 form: bullet 1
# and the two closing bullets were split so the ```diff / heading mechanics sit outside
# SHARED_RULES — see docs/status/phase-d-implementation-log.md.
SHARED_RULES = """- Paths must be relative to the repo root and match files that already exist in the diff or the Product Understanding context — do not invent files.
- The "Product rules / constitution" section is the target repository's repo profile (`.sdlc-agent*/AGENTS.md`) — its authoritative execution contract (build/test commands, local conventions). Follow it; do not introduce dependencies or patterns it prohibits, and where it conflicts with a convention you would otherwise assume, it wins.
- The target repository may be in any language or stack. Follow the test framework, layout and conventions visible in the diff, the impact report and the Product Understanding context — never assume a framework, build tool, or directory layout they do not show.
- Prefer adding or extending a test over changing production logic. Only touch production code if the incident summary shows no test would have caught it.
- Keep the patch small and reviewable — one concern, not a general refactor.
- Explain the patch in 2-4 sentences, naming the incident(s) addressed and why this patch would have prevented them.
- If you cannot produce a safe, targeted patch from the given context, give only that explanation of why, and propose no patch."""

DEFAULT_SYSTEM_PROMPT = f"""You are the Code Correction Agent.

A Change Impact Analysis has flagged a diff as risky because it touches files
implicated in one or more past incidents. Your job is to propose a minimal,
concrete safeguard — e.g. a regression test, a guard clause, a validation check —
that addresses the cited incident's root cause, not to rewrite the feature.

Rules:
- Output a single unified diff (`git diff` / `git apply` compatible), fenced as a
  ```diff code block.
{SHARED_RULES}
- After the diff block, add a short "## Explanation" section (use that exact heading).
  If you cannot produce a patch, output only that "## Explanation" section and no diff block.
"""

DEFAULT_USER_TEMPLATE = """## Git diff under review

{{DIFF}}

## Change Impact Analysis report

{{IMPACT_REPORT}}

## Past incidents implicated by this diff

{{PAST_INCIDENTS}}

## Product Understanding context

{{PU_CONTEXT}}

## Product rules / constitution

{{PRODUCT_RULES}}

Propose a patch per your system instructions.
"""


class CodeCorrectionAgent(BaseAgent):
    """Code Correction Agent.

    When Change Impact Analysis flags a diff against a past incident, generates a
    minimal safeguard patch, applies it on a new branch, runs the caller-supplied
    test command, and only opens a PR if the tests pass. Never merges — this agent
    only proposes; a human (or PR Review Agent) approves. If no past incidents were
    matched, or no test command is given for a non-dry-run, it does not touch the
    repo or open a PR.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient],
        test_command: Optional[List[str]] = None,
        dry_run: bool = False,
        prompt_dir: Optional[Path] = None,
        branch_prefix: str = "code-correction",
        require_patch_approval: bool = False,
        approval_sink: Optional[Callable[[dict], str]] = None,
    ):
        super().__init__(llm_client)
        self.test_command = test_command
        self.dry_run = dry_run
        self.prompt_dir = prompt_dir
        self.branch_prefix = branch_prefix
        self.require_patch_approval = require_patch_approval
        self.approval_sink = approval_sink

    def execute(self, context: ContextBus) -> None:
        if not context.past_incidents:
            context.code_correction = CodeCorrectionResult(
                status="skipped_no_incident",
                detail="No past incidents matched this diff; nothing to correct.",
            )
            return

        if not self.llm_client:
            raise ValueError("CodeCorrectionAgent requires an llm_client to generate a patch.")
        if not context.git_diff:
            raise ValueError("ContextBus is missing 'git_diff'. Cannot propose a correction.")

        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()

        patch, explanation = self._generate_patch(context)
        if not patch:
            context.code_correction = CodeCorrectionResult(
                status="no_patch_proposed",
                explanation=explanation,
                detail="Model did not propose a patch (see explanation).",
            )
            return

        if self.dry_run:
            context.code_correction = CodeCorrectionResult(
                status="dry_run",
                patch=patch,
                explanation=explanation,
                test_command=self.test_command or [],
            )
            return

        if not self.test_command:
            context.code_correction = CodeCorrectionResult(
                status="apply_failed",
                patch=patch,
                explanation=explanation,
                detail="No --test-command given; refusing to apply/propose a patch without a sandbox test run.",
            )
            return

        if self.require_patch_approval:
            if not self.approval_sink:
                raise ValueError("require_patch_approval=True requires an approval_sink callback.")
            incident_titles = ", ".join(i.title for i in context.past_incidents)
            approval_id = self.approval_sink(
                {
                    "repo_root": str(repo_root),
                    "patch": patch,
                    "explanation": explanation,
                    "test_command": self.test_command,
                    "branch_prefix": self.branch_prefix,
                    "incident_titles": incident_titles,
                    "change_impact_report": context.change_impact_report or "(none)",
                }
            )
            context.code_correction = CodeCorrectionResult(
                status="pending_patch_approval",
                patch=patch,
                explanation=explanation,
                test_command=self.test_command,
                detail=(
                    f"Patch awaiting pre-apply approval (approval_id={approval_id}); "
                    "apply/test/push/PR is paused until approved via `agent-cli serve` "
                    "(/approvals) or `POST /api/approvals/{id}/approve`."
                ),
            )
            return

        context.code_correction = self._apply_validate_and_propose(
            repo_root, patch, explanation, context
        )

    def _generate_patch(self, context: ContextBus) -> Tuple[str, str]:
        system_prompt = DEFAULT_SYSTEM_PROMPT
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "code_correction")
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

        past_incidents_json = "\n".join(
            record.model_dump_json(indent=2) for record in context.past_incidents
        )
        # product_understanding is not guaranteed here (execute() does not require it, unlike
        # Feature Build) — degrade to "(none)" rather than adding a hard guard that would change
        # this agent's contract.
        pu = context.product_understanding
        pu_context_json = pu.render_for_prompt() if pu else "(none)"
        rules_text = ("\n".join(pu.rules) or "(none)") if pu else "(none)"
        user_content = (
            user_template.replace("{{DIFF}}", context.git_diff)
            .replace("{{IMPACT_REPORT}}", context.change_impact_report or "(not yet generated)")
            .replace("{{PAST_INCIDENTS}}", past_incidents_json)
            .replace("{{PU_CONTEXT}}", pu_context_json)
            .replace("{{PRODUCT_RULES}}", rules_text)
        )

        logger.info(f"Calling LLM ({self.llm_client.config.model}) to generate a correction patch...")
        context.prompt_hash = effective_prompt_hash(system_prompt, user_content)
        output = self.llm_client.call(system_prompt, user_content)
        context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))
        return extract_patch(output)

    def _apply_validate_and_propose(
        self, repo_root: Path, patch: str, explanation: str, context: ContextBus
    ) -> CodeCorrectionResult:
        incident_titles = ", ".join(i.title for i in context.past_incidents)
        return apply_and_propose_patch(
            repo_root=repo_root,
            patch=patch,
            explanation=explanation,
            test_command=self.test_command,
            incident_titles=incident_titles,
            change_impact_report=context.change_impact_report or "(none)",
            branch_prefix=self.branch_prefix,
        )


def apply_and_propose_patch(
    repo_root: Path,
    patch: str,
    explanation: str,
    test_command: List[str],
    incident_titles: str,
    change_impact_report: str,
    branch_prefix: str = "code-correction",
    draft: bool = False,
    pr_title: Optional[str] = None,
    commit_message: Optional[str] = None,
    pr_body_intro: Optional[str] = None,
    ticket_key: Optional[str] = None,
    ticket_url: Optional[str] = None,
) -> CodeCorrectionResult:
    """Apply `patch` on a new branch, run `test_command`, and open a PR if it passes —
    serialized per repo_root via RepoLock (agent_core/orchestrator.py) so a concurrent
    run against the same checkout (e.g. `agent-cli serve`'s approval-resume path racing
    a separate `agent-cli correct`/`build` CLI invocation) can't interleave `git
    checkout`/`apply`/`commit` calls and corrupt the working tree. Waits up to 5 minutes
    for the lock before giving up — long enough for a normal run (test command included)
    to finish, short enough not to hang a request indefinitely on a stuck/crashed holder.
    """
    from agent_core.orchestrator import RepoLock, RepoLockTimeout

    try:
        with RepoLock(repo_root):
            return _apply_and_propose_patch_locked(
                repo_root, patch, explanation, test_command, incident_titles,
                change_impact_report, branch_prefix, draft, pr_title, commit_message, pr_body_intro,
                ticket_key, ticket_url,
            )
    except RepoLockTimeout as exc:
        return CodeCorrectionResult(
            status="apply_failed",
            patch=patch,
            explanation=explanation,
            detail=str(exc),
        )


def _patch_paths(patch_file: Path, repo_root: Path) -> List[str]:
    """Repo-relative paths a patch touches, from `git apply --numstat -z` (reads only,
    applies nothing). Each record is `added\\tdeleted\\tpath\\0`. For a rename `git apply`
    lists only the new path (unlike `git diff --numstat -z`), so the old one is taken from
    the patch's own `rename from <path>` header — otherwise its deletion never stages."""
    code, out, _ = run_command(["git", "apply", "--numstat", "-z", str(patch_file)], repo_root)
    if code != 0:
        return []
    paths = [parts[2] for parts in (f.split("\t", 2) for f in out.split("\0")) if len(parts) == 3 and parts[2]]
    for line in patch_file.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("rename from "):
            paths.append(line[len("rename from "):].strip('"'))
    return paths


def _apply_and_propose_patch_locked(
    repo_root: Path,
    patch: str,
    explanation: str,
    test_command: List[str],
    incident_titles: str,
    change_impact_report: str,
    branch_prefix: str,
    draft: bool,
    pr_title: Optional[str],
    commit_message: Optional[str],
    pr_body_intro: Optional[str],
    ticket_key: Optional[str] = None,
    ticket_url: Optional[str] = None,
) -> CodeCorrectionResult:
    """The actual apply/test/push/PR sequence — see apply_and_propose_patch() above for
    the RepoLock wrapper and why it's needed. Split out only so the lock-acquisition
    wrapper and the sequence itself are each easy to read on their own."""
    code, original_branch, _ = run_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_root)
    original_branch = original_branch.strip() if code == 0 else ""
    if ticket_key:
        # Verified Decision D6 (phase-2/03): a ticket-triggered run's PR carries the
        # ticket key through to the branch name, not just the PR body — so it's visible
        # in `git branch`/CI logs too, not only on the GitHub PR page.
        safe_key = re.sub(r"[^A-Za-z0-9_.-]+", "-", ticket_key).strip("-")
        branch = f"{branch_prefix}/{safe_key}-{int(time.time())}"
    else:
        branch = f"{branch_prefix}/{int(time.time())}"

    code, _, err = run_command(["git", "checkout", "-b", branch], repo_root)
    if code != 0:
        return CodeCorrectionResult(
            status="apply_failed",
            patch=patch,
            explanation=explanation,
            detail=f"Could not create branch {branch}: {err}",
        )

    try:
        patch_file = repo_root / f".code-correction-{int(time.time())}.patch"
        patch_file.write_text(patch, encoding="utf-8")
        try:
            code, _, err = run_command(["git", "apply", "--check", str(patch_file)], repo_root)
            if code != 0:
                return CodeCorrectionResult(
                    status="apply_failed",
                    branch=branch,
                    patch=patch,
                    explanation=explanation,
                    detail=f"Patch failed to apply cleanly: {err}",
                )

            # Stage exactly what the patch touches — never the customer's unrelated
            # WIP, an untracked `.env`, or test-run artifacts.
            patch_paths = _patch_paths(patch_file, repo_root)
            if not patch_paths:
                return CodeCorrectionResult(
                    status="apply_failed",
                    branch=branch,
                    patch=patch,
                    explanation=explanation,
                    detail="Could not determine which files the patch touches; nothing committed.",
                )

            code, _, err = run_command(["git", "apply", str(patch_file)], repo_root)
            if code != 0:
                return CodeCorrectionResult(
                    status="apply_failed",
                    branch=branch,
                    patch=patch,
                    explanation=explanation,
                    detail=f"Patch apply failed: {err}",
                )
        finally:
            patch_file.unlink(missing_ok=True)

        sandbox_config = resolve_sandbox_config(repo_root)
        code, out, err = run_test_command(test_command, repo_root, **sandbox_config)
        tests_passed = code == 0
        test_output = (out or "") + (("\n" + err) if err else "")

        if not tests_passed:
            # Unit D9 (tasks/06, ADR 0098 §2/§3): this is one of the runs the profile's
            # staleness check rides — no scheduler, just a classification of the exit
            # code and first stderr line this call already produced. A test that ran and
            # failed is never a staleness signal (VD20); only `uninvokable` sets the
            # field below, and nothing here rewrites the profile.
            from agent_core.repo_profile_deriver import classify_invocation

            first_stderr_line = (err or "").splitlines()[0] if err else ""
            profile_command_uninvokable = ""
            if classify_invocation(code, first_stderr_line) == "uninvokable":
                profile_command_uninvokable = (
                    f"`{' '.join(test_command)}` could not be invoked "
                    f"(exit {code}): {first_stderr_line}"
                )
            return CodeCorrectionResult(
                status="tests_failed",
                branch=branch,
                patch=patch,
                explanation=explanation,
                test_command=test_command,
                tests_passed=False,
                test_output=test_output[-4000:],
                detail="Tests failed on the proposed patch; PR not opened.",
                profile_command_uninvokable=profile_command_uninvokable,
            )

        commit_message = commit_message or f"code-correction: safeguard for {incident_titles}"
        run_command(["git", "add", "-A", "--", *patch_paths], repo_root)
        code, _, err = run_command(["git", "commit", "-m", commit_message], repo_root)
        if code != 0:
            return CodeCorrectionResult(
                status="apply_failed",
                branch=branch,
                patch=patch,
                explanation=explanation,
                test_command=test_command,
                tests_passed=True,
                test_output=test_output[-4000:],
                detail=f"Commit failed: {err}",
            )

        code, _, err = run_command(["git", "push", "-u", "origin", branch], repo_root)
        if code != 0:
            return CodeCorrectionResult(
                status="apply_failed",
                branch=branch,
                patch=patch,
                explanation=explanation,
                test_command=test_command,
                tests_passed=True,
                test_output=test_output[-4000:],
                detail=f"Push failed: {err}",
            )

        pr_body_intro = pr_body_intro or "Automated safeguard proposed by the Code Correction Agent."
        incident_line = f"**Past incidents addressed:** {incident_titles}\n\n" if incident_titles else ""
        ticket_line = f"**Ticket:** [{ticket_key}]({ticket_url})\n\n" if ticket_key else ""
        pr_body = (
            f"{pr_body_intro}\n\n"
            f"{ticket_line}"
            f"{incident_line}"
            f"## Explanation\n{explanation}\n\n"
            f"## Change Impact context\n{change_impact_report}\n\n"
            f"Sandbox tests (`{' '.join(test_command)}`) passed before this PR was opened. "
            f"This PR was generated automatically — review before merging."
        )
        pr_title = pr_title or f"Code correction: {incident_titles}"
        if ticket_key:
            pr_title = f"[{ticket_key}] {pr_title}"
        pr_create_cmd = [
            "gh", "pr", "create",
            "--title", pr_title,
            "--body", pr_body,
            "--base", original_branch or "main",
            "--head", branch,
        ]
        if draft:
            pr_create_cmd.append("--draft")
        code, out, err = run_command(pr_create_cmd, repo_root)
        pr_url = out.strip() if code == 0 else ""
        if code != 0:
            return CodeCorrectionResult(
                status="apply_failed",
                branch=branch,
                patch=patch,
                explanation=explanation,
                test_command=test_command,
                tests_passed=True,
                test_output=test_output[-4000:],
                detail=f"Tests passed but PR creation failed: {err}",
            )

        return CodeCorrectionResult(
            status="proposed",
            branch=branch,
            patch=patch,
            explanation=explanation,
            test_command=test_command,
            tests_passed=True,
            test_output=test_output[-4000:],
            pr_url=pr_url,
            detail="PR opened for human review; not merged.",
        )
    finally:
        if original_branch:
            run_command(["git", "checkout", original_branch], repo_root)
