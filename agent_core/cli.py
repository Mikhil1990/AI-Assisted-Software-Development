#!/usr/bin/env python3
import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.models.providers import create_config_from_dict
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.code_correction import CodeCorrectionAgent
from agent_core.agents.pr_review import PRReviewAgent
from agent_core.agents.deployment import DeploymentAgent
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_local_repo_path,
)
from agent_core.git_context import format_no_diff_help, resolve_impact_diff
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, truncate_diff

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("agent_core.cli")


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def _write_report(report: str, output_path: Path, repo_root: Path) -> None:
    if not output_path.is_absolute():
        output_path = repo_root / output_path
    output_path.write_text(report, encoding="utf-8")
    print(f"\nReport successfully saved to {output_path}")


def cmd_review(args: argparse.Namespace) -> int:
    """Offline PR Review from a GitHub PR link."""
    pr_ref = parse_pr_url(args.pr_url)
    repo_root = resolve_local_repo_path(pr_ref, Path(args.repo_path) if args.repo_path else None)

    if not repo_root:
        print(
            "Warning: No local clone found for constitution/map. "
            "Run `agent-cli deploy --repo-url ...` first, or pass --repo-path.",
            file=sys.stderr,
        )
        repo_root = Path(args.repo_path or ".").resolve()

    diff, modified_files, pr_metadata = fetch_pr_diff(pr_ref, repo_path=repo_root)
    if not modified_files:
        print("No modified files found in PR. Nothing to review.")
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "pr": pr_metadata},
    )

    config = load_config(repo_root)
    llm_client = build_llm_client(config)

    if args.dry_run:
        print("=== DRY RUN — PR REVIEW ===")
        print(f"PR: {pr_ref.url}")
        print(f"Repo path: {repo_root}")
        print(f"Modified files: {modified_files}")
        pu_agent = ProductUnderstandingAgent(llm_client)
        pu_agent.execute(context)
        print(f"Related files: {context.product_understanding.related_files if context.product_understanding else []}")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running PR Review Agent (offline)...")
    review_agent = PRReviewAgent(llm_client)
    review_agent.execute(context)

    report = context.metadata.get("pr_review_report") or "No PR review report generated."
    print("\n=== PR REVIEW REPORT ===\n")
    print(report)

    try:
        _write_report(report, Path(args.output), repo_root)
    except Exception as e:
        print(f"Warning: Could not save report file: {e}", file=sys.stderr)

    return 0


def cmd_deploy(args: argparse.Namespace) -> int:
    """Deploy/onboard a GitHub repository (fork, map, constitution, CI, victim branch)."""
    agent = DeploymentAgent()
    return agent.run(
        repo_url=args.repo_url,
        clone_dir=args.clone_dir,
        scan_root=args.scan_root,
        dry_run=args.dry_run,
    )


def cmd_impact(args: argparse.Namespace) -> int:
    """Run Change Impact Analysis on a local checkout (CI / legacy mode)."""
    repo_root = Path(args.repo_path).resolve()
    diff, modified_files, diff_meta = resolve_impact_diff(
        repo_root,
        base_branch=args.base,
        local_mode=args.local,
        head_branch=args.head,
        pr_number=args.pr,
    )

    if not modified_files:
        print(format_no_diff_help(diff_meta))
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "diff": diff_meta},
    )

    config = load_config(repo_root)
    llm_client = build_llm_client(config)

    logger.info("Running Product Understanding Agent...")
    pu_agent = ProductUnderstandingAgent(llm_client)
    pu_agent.execute(context)

    logger.info("Running Incident Learning Agent...")
    incident_agent = IncidentLearningAgent()
    incident_agent.execute(context)

    if args.dry_run:
        print("=== DRY RUN — CHANGE IMPACT ===")
        print(f"Diff source: {diff_meta.get('diff_source', 'unknown')}")
        if diff_meta.get("fork_parent"):
            print(f"Fork parent: {diff_meta['fork_parent']}")
        print(f"Modified files: {context.modified_files}")
        if context.past_incidents:
            print(f"Past incidents cited: {[i.title for i in context.past_incidents]}")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Change Impact Analysis Agent...")
    cia_agent = ChangeImpactAnalysisAgent(llm_client)
    cia_agent.execute(context)

    report = context.change_impact_report or "No report generated."
    print("\n=== CHANGE IMPACT REPORT ===\n")
    print(report)

    try:
        _write_report(report, Path(args.output), repo_root)
    except Exception as e:
        print(f"Warning: Could not save report file: {e}", file=sys.stderr)

    return 0


def cmd_correct(args: argparse.Namespace) -> int:
    """Run the closed loop (Product Understanding -> Incident Learning -> Change Impact ->
    Code Correction) on a local checkout, proposing a safeguard PR when a past incident
    is implicated."""
    repo_root = Path(args.repo_path).resolve()
    diff, modified_files, diff_meta = resolve_impact_diff(
        repo_root,
        base_branch=args.base,
        local_mode=args.local,
        head_branch=args.head,
        pr_number=args.pr,
    )

    if not modified_files:
        print(format_no_diff_help(diff_meta))
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "diff": diff_meta},
    )

    config = load_config(repo_root)
    llm_client = build_llm_client(config)

    logger.info("Running Product Understanding Agent...")
    pu_agent = ProductUnderstandingAgent(llm_client)
    pu_agent.execute(context)

    logger.info("Running Incident Learning Agent...")
    incident_agent = IncidentLearningAgent()
    incident_agent.execute(context)

    if not context.past_incidents:
        print("No past incidents implicated by this diff; nothing to correct.")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Change Impact Analysis Agent...")
    cia_agent = ChangeImpactAnalysisAgent(llm_client)
    cia_agent.execute(context)

    print("\n=== CHANGE IMPACT REPORT ===\n")
    print(context.change_impact_report or "No report generated.")

    logger.info("Running Code Correction Agent...")
    correction_agent = CodeCorrectionAgent(
        llm_client,
        test_command=args.test_command,
        dry_run=args.dry_run,
    )
    correction_agent.execute(context)

    result = context.code_correction
    print("\n=== CODE CORRECTION ===\n")
    if not result:
        print("No result produced.")
        return 1

    print(f"Status: {result.status}")
    if result.detail:
        print(result.detail)
    if result.patch:
        print("\n--- Proposed patch ---\n")
        print(result.patch)
    if result.explanation:
        print("\n--- Explanation ---\n")
        print(result.explanation)
    if result.test_output:
        print("\n--- Test output (tail) ---\n")
        print(result.test_output)
    if result.pr_url:
        print(f"\nPR opened: {result.pr_url}")

    return 0 if result.status in ("dry_run", "proposed", "skipped_no_incident", "no_patch_proposed") else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Central Agent Platform CLI",
        epilog=(
            "Phase 0 entry points:\n"
            "  review  — offline PR review from a PR link\n"
            "  deploy  — onboard a repo from a GitHub URL\n"
            "  impact  — change impact on a local checkout (CI mode)\n"
            "  correct — propose a safeguard PR when a diff hits a past incident"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser("review", help="Offline PR review from a GitHub PR link")
    review_parser.add_argument("--pr-url", required=True, help="GitHub PR URL, e.g. https://github.com/org/repo/pull/42")
    review_parser.add_argument("--repo-path", help="Local clone path (for codebase-map.json and product-rules.md)")
    review_parser.add_argument("--output", default="pr-review-report.md", help="Output report file path")
    review_parser.add_argument("--dry-run", action="store_true", help="Fetch PR and build context only; no LLM call")
    review_parser.set_defaults(func=cmd_review)

    deploy_parser = subparsers.add_parser("deploy", help="Deploy/onboard a repository from a GitHub URL")
    deploy_parser.add_argument("--repo-url", required=True, help="GitHub repository URL, e.g. https://github.com/dotnet/eShop")
    deploy_parser.add_argument("--clone-dir", help="Custom local clone directory")
    deploy_parser.add_argument("--scan-root", default="src", help="Scan root inside the repository")
    deploy_parser.add_argument("--dry-run", action="store_true", help="Print planned steps only")
    deploy_parser.set_defaults(func=cmd_deploy)

    impact_parser = subparsers.add_parser("impact", help="Change impact analysis on a local checkout (CI mode)")
    impact_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    impact_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    impact_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    impact_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    impact_parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no LLM call)")
    impact_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    impact_parser.add_argument("--output", default="impact-report.md", help="Output report file path")
    impact_parser.set_defaults(func=cmd_impact)

    correct_parser = subparsers.add_parser(
        "correct", help="Propose a safeguard PR when a diff is flagged against a past incident"
    )
    correct_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    correct_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    correct_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    correct_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    correct_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    correct_parser.add_argument(
        "--test-command",
        nargs="+",
        help="Sandbox test command to run on the proposed patch before opening a PR "
        "(required to open a PR; without it the patch is generated but not applied)",
    )
    correct_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and print the proposed patch only; no branch/apply/tests/PR",
    )
    correct_parser.set_defaults(func=cmd_correct)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
