#!/usr/bin/env python3
"""Run Change Impact Analysis on git diff using Product Understanding context."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Import pu_context from the same directory
try:
    import pu_context
except ImportError:
    # Fallback if run from another directory
    sys.path.append(str(Path(__file__).parent))
    import pu_context

DEFAULT_SYSTEM_PROMPT = """You are the Change Impact Analysis Agent.

Given a git diff and Product Understanding context (dependency graph + product rules), produce a precise pre-merge impact report in Markdown.

Rules:
- Trace blast radius using provided edges, endpoints, and entities — do not invent files not in context.
- Flag breaking changes to DTOs, domain aggregates, schemas, API contracts, and integration events.
- Assign severity: 🔴 High (breaking API/contract/events/database schemas), 🟡 Medium (behavior change, non-breaking API), 🟢 Low (cosmetic/docs/refactoring).
- Be concise; prefer bullet lists over prose.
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

Produce the Markdown report using the required section headings from your system instructions.
"""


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


def load_config(repo_root: Path) -> Dict[str, Any]:
    """Resolve config from environment or local.json."""
    config = {
        "api_key": os.environ.get("FIREWORKS_API_KEY"),
        "model": os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/qwen3p7-plus"),
        "api_url": os.environ.get("FIREWORKS_API_URL", "https://api.fireworks.ai/inference/v1/chat/completions"),
    }

    # Try loading from local.json if it exists
    # Check current repo root or parent directories
    config_paths = [
        repo_root / "config" / "local.json",
        repo_root / "config.json",
        Path(__file__).parent / "config" / "local.json",
        Path(__file__).parent.parent / "config" / "local.json", # meta-repo path
        Path(__file__).parent.parent / "AI-Assisted-Software-Development" / "config" / "local.json", # meta-repo path relative to sibling clone
    ]

    for path in config_paths:
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    llm_data = data.get("llm", {})
                    if not config["api_key"]:
                        config["api_key"] = llm_data.get("api_key")
                    if llm_data.get("model"):
                        config["model"] = llm_data.get("model")
                    if llm_data.get("api_url"):
                        config["api_url"] = llm_data.get("api_url")
                break
            except Exception:
                pass

    return config


def call_fireworks(config: Dict[str, Any], system_prompt: str, user_content: str) -> str:
    import requests

    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "max_tokens": 4000,
        "temperature": 0.6,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }

    try:
        response = requests.post(config["api_url"], headers=headers, json=payload, timeout=60)
        if response.status_code == 200:
            data = response.json()
            return data["choices"][0]["message"]["content"]
        else:
            return f"Error: Fireworks API returned status code {response.status_code}\nResponse: {response.text}"
    except Exception as e:
        return f"Error connecting to Fireworks API: {str(e)}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    parser.add_argument("--base", default="main", help="Base branch for PR mode")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no LLM call)")
    args = parser.parse_args()

    repo_root = Path(__file__).parent.resolve()

    # 1. Get git diff and modified files
    diff, modified_files = get_git_diff(repo_root, args.base, args.local)
    if not modified_files:
        print("No modified files found. Nothing to analyze.")
        return 0

    # Truncate diff if too large (limit to ~50k chars)
    if len(diff) > 50000:
        diff = diff[:50000] + "\n\n[Diff truncated due to size limit...]\n"

    # 2. Get Product Understanding Context
    context = pu_context.get_pu_context(repo_root, modified_files)

    # 3. Load Prompts
    system_prompt = DEFAULT_SYSTEM_PROMPT
    user_template = DEFAULT_USER_TEMPLATE

    # Try loading custom prompts if they exist in the repo
    sys_prompt_path = repo_root / "agents" / "prompts" / "change-impact-system.md"
    user_prompt_path = repo_root / "agents" / "prompts" / "change-impact-user-template.md"

    if sys_prompt_path.is_file():
        system_prompt = sys_prompt_path.read_text(encoding="utf-8")
    if user_prompt_path.is_file():
        user_template = user_prompt_path.read_text(encoding="utf-8")

    # Format user prompt
    user_content = user_template.replace("{{DIFF}}", diff).replace(
        "{{PU_CONTEXT}}", json.dumps(context, indent=2)
    )

    if args.dry_run:
        print("=== DRY RUN MODE ===")
        print(f"Modified files: {modified_files}")
        print(f"Related files: {context.get('related_files', [])}")
        print(f"Endpoints: {len(context.get('endpoints', []))}")
        print(f"Entities: {len(context.get('entities', []))}")
        print(f"Rules length: {len(context.get('rules', []))} lines")
        print("\n=== SYSTEM PROMPT ===")
        print(system_prompt[:500] + "...")
        print("\n=== USER PROMPT (TRUNCATED) ===")
        print(user_content[:1000] + "...")
        return 0

    # 4. Resolve Config and Call LLM
    config = load_config(repo_root)
    if not config["api_key"]:
        print("Error: FIREWORKS_API_KEY not found in environment or config files.", file=sys.stderr)
        return 1

    print("Calling Fireworks API for Change Impact Analysis...")
    report = call_fireworks(config, system_prompt, user_content)
    print("\n=== CHANGE IMPACT REPORT ===\n")
    print(report)

    # Save report to file
    try:
        (repo_root / "impact-report.md").write_text(report, encoding="utf-8")
        print(f"\nReport successfully saved to {repo_root / 'impact-report.md'}")
    except Exception as e:
        print(f"Warning: Could not save report file: {e}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
