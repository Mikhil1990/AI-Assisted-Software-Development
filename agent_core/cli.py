#!/usr/bin/env python3
import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.models.client import UnifiedLLMClient, LLMConfig
from agent_core.models.providers import create_config_from_dict
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent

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


def get_git_diff(repo_root: Path, base_branch: str, local_mode: bool) -> Tuple[str, List[str]]:
    """Get the git diff and list of modified files."""
    if local_mode:
        # Check for uncommitted changes first
        code, out, err = run_command(["git", "diff", "HEAD"], repo_root)
        if code == 0 and out.strip():
            diff = out
        else:
            # Fallback to last commit
            code, out, err = run_command(["git", "diff", "HEAD~1"], repo_root)
            diff = out if code == 0 else ""
    else:
        # PR mode: diff against base branch
        # Try origin/base first, fallback to base
        code, out, err = run_command(["git", "diff", f"origin/{base_branch}"], repo_root)
        if code != 0 or not out.strip():
            code, out, err = run_command(["git", "diff", base_branch], repo_root)
        diff = out if code == 0 else ""

    # Get list of modified files
    if local_mode:
        code, out, err = run_command(["git", "diff", "--name-only", "HEAD"], repo_root)
        if code != 0 or not out.strip():
            code, out, err = run_command(["git", "--no-pager", "diff", "--name-only", "HEAD~1"], repo_root)
    else:
        code, out, err = run_command(["git", "diff", "--name-only", f"origin/{base_branch}"], repo_root)
        if code != 0 or not out.strip():
            code, out, err = run_command(["git", "diff", "--name-only", base_branch], repo_root)

    modified_files = [line.strip() for line in out.splitlines() if line.strip()]
    return diff, modified_files


def load_config(repo_root: Path) -> LLMConfig:
    """Resolve config from environment or local.json / config.json."""
    config_dict = {
        "provider": os.environ.get("FIREWORKS_PROVIDER", "fireworks"),
        "api_key": os.environ.get("FIREWORKS_API_KEY"),
        "model": os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/qwen3p7-plus"),
        "api_url": os.environ.get("FIREWORKS_API_URL", "https://api.fireworks.ai/inference/v1/chat/completions"),
    }

    # Try loading from local.json or config.json if they exist
    config_paths = [
        repo_root / "config" / "local.json",
        repo_root / "config" / "config.example.json",
        repo_root / "config.json",
        Path(__file__).parent.parent / "config" / "local.json",
        Path(__file__).parent.parent / "config" / "config.example.json",
    ]

    for path in config_paths:
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    llm_data = data.get("llm", {})
                    if llm_data:
                        if not config_dict["api_key"]:
                            config_dict["api_key"] = llm_data.get("api_key")
                        if llm_data.get("model"):
                            config_dict["model"] = llm_data.get("model")
                        if llm_data.get("api_url"):
                            config_dict["api_url"] = llm_data.get("api_url")
                        if llm_data.get("provider"):
                            config_dict["provider"] = llm_data.get("provider")
                        if "max_tokens" in llm_data:
                            config_dict["max_tokens"] = llm_data.get("max_tokens")
                        if "temperature" in llm_data:
                            config_dict["temperature"] = llm_data.get("temperature")
                break
            except Exception as e:
                logger.debug(f"Failed to load config from {path}: {e}")

    return create_config_from_dict(config_dict)


def main() -> int:
    parser = argparse.ArgumentParser(description="Central Agent Platform CLI")
    parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    parser.add_argument("--base", default="main", help="Base branch for PR mode")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no LLM call)")
    parser.add_argument("--repo-path", default=".", help="Path to target repository")
    parser.add_argument("--output", default="impact-report.md", help="Output report file path")
    args = parser.parse_args()

    repo_root = Path(args.repo_path).resolve()

    # 1. Get git diff and modified files
    diff, modified_files = get_git_diff(repo_root, args.base, args.local)
    if not modified_files:
        print("No modified files found. Nothing to analyze.")
        return 0

    # Truncate diff if too large (limit to ~50k chars)
    if len(diff) > 50000:
        diff = diff[:50000] + "\n\n[Diff truncated due to size limit...]\n"

    # 2. Initialize Context Bus
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root)}
    )

    # 3. Initialize LLM Client
    config = load_config(repo_root)
    llm_client = UnifiedLLMClient(config)

    # 4. Run Product Understanding Agent
    logger.info("Running Product Understanding Agent...")
    pu_agent = ProductUnderstandingAgent(llm_client)
    pu_agent.execute(context)

    if args.dry_run:
        print("=== DRY RUN MODE ===")
        print(f"Modified files: {context.modified_files}")
        print(f"Related files: {context.product_understanding.related_files if context.product_understanding else []}")
        print(f"Endpoints: {len(context.product_understanding.endpoints) if context.product_understanding else 0}")
        print(f"Entities: {len(context.product_understanding.entities) if context.product_understanding else 0}")
        print(f"Rules length: {len(context.product_understanding.rules) if context.product_understanding else 0} lines")
        return 0

    # 5. Run Change Impact Analysis Agent
    if not config.api_key:
        print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
        return 1

    logger.info("Running Change Impact Analysis Agent...")
    cia_agent = ChangeImpactAnalysisAgent(llm_client)
    cia_agent.execute(context)

    # 6. Output report
    report = context.change_impact_report or "No report generated."
    print("\n=== CHANGE IMPACT REPORT ===\n")
    print(report)

    # Save report to file
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = repo_root / output_path

    try:
        output_path.write_text(report, encoding="utf-8")
        print(f"\nReport successfully saved to {output_path}")
    except Exception as e:
        print(f"Warning: Could not save report file: {e}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
