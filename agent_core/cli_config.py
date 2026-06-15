import json
import os
import subprocess
from pathlib import Path
from typing import List, Tuple

from agent_core.models.client import LLMConfig
from agent_core.models.providers import create_config_from_dict


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def get_git_diff(repo_root: Path, base_branch: str, local_mode: bool) -> Tuple[str, List[str]]:
    """Get the git diff and list of modified files from a local checkout."""
    if local_mode:
        code, out, err = run_command(["git", "diff", "HEAD"], repo_root)
        if code == 0 and out.strip():
            diff = out
        else:
            code, out, err = run_command(["git", "diff", "HEAD~1"], repo_root)
            diff = out if code == 0 else ""
    else:
        code, out, err = run_command(["git", "diff", f"origin/{base_branch}"], repo_root)
        if code != 0 or not out.strip():
            code, out, err = run_command(["git", "diff", base_branch], repo_root)
        diff = out if code == 0 else ""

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
    """Resolve LLM config from environment or config files."""
    config_dict = {
        "provider": os.environ.get("FIREWORKS_PROVIDER", "fireworks"),
        "api_key": os.environ.get("FIREWORKS_API_KEY"),
        "model": os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/qwen3p7-plus"),
        "api_url": os.environ.get("FIREWORKS_API_URL", "https://api.fireworks.ai/inference/v1/chat/completions"),
    }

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
            except Exception:
                pass

    return create_config_from_dict(config_dict)


def truncate_diff(diff: str, limit: int = 50000) -> str:
    if len(diff) > limit:
        return diff[:limit] + "\n\n[Diff truncated due to size limit...]\n"
    return diff
