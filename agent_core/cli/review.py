"""agent-cli review — offline PR review from a GitHub PR link."""
import argparse
import sys
from pathlib import Path

from agent_core.context.context_bus import ContextBus
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.pr_review import PRReviewAgent
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_local_repo_path,
)
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, truncate_diff
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)


def cmd_review(args: argparse.Namespace) -> int:
    """Offline PR Review from a GitHub PR link."""
    pr_ref = parse_pr_url(args.pr_url)
    repo_root = resolve_local_repo_path(pr_ref, Path(args.repo_path) if args.repo_path else None)

    if not repo_root:
        print(
            "Warning: No local clone found for constitution/map. "
            "Run `agent-cli onboard-repo --repo-url ...` first, or pass --repo-path.",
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

    # The only model this config ever drives is the dry-run PU agent (line 52) — the real
    # run re-loads per-agent below. Resolve the PU key so the dry run rides product_understanding's
    # workload class (class A: deepseek-v4p1-flash, reasoning_effort high, ADR 0156/0160), the
    # same config line 75 gives it, instead of the bare process default.
    config = load_config(repo_root, agent="product_understanding")

    if args.dry_run:
        print("=== DRY RUN — PR REVIEW ===")
        print(f"PR: {pr_ref.url}")
        print(f"Repo path: {repo_root}")
        print(f"Modified files: {modified_files}")
        pu_agent = ProductUnderstandingAgent(build_llm_client(config))
        pu_agent.execute(context)
        print(f"Related files: {context.product_understanding.related_files if context.product_understanding else []}")
        return 0

    if not config_has_credentials(config):
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running PR Review Agent (offline)...")
    run_record = start_run_record(
        tenant_id="local",
        repo=pr_ref.full_name,
        pr_number=pr_ref.number,
        action="review",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        # ADR 0121: each sub-agent gets its own workload class. `pr_review` makes no model
        # call of its own, so one inherited client would have run Change Impact on class A's
        # model instead of the A′ one ADR 0116 pinned it to.
        review_agent = PRReviewAgent(
            build_llm_client(load_config(repo_root, agent="pr_review")),
            pu_client=build_llm_client(load_config(repo_root, agent="product_understanding")),
            cia_client=build_llm_client(load_config(repo_root, agent="change_impact")),
        )
        review_agent.execute(context)

        report = context.metadata.get("pr_review_report") or "No PR review report generated."
        print("\n=== PR REVIEW REPORT ===\n")
        print(report)

        try:
            _write_report(report, Path(args.output), repo_root)
        except Exception as e:
            print(f"Warning: Could not save report file: {e}", file=sys.stderr)
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)

    return 0
