import json
import os
import subprocess
from pathlib import Path
from typing import List, Tuple, Union

from agent_core.models.agent_sdk_client import AgentSDKConfig
from agent_core.models.client import LLMConfig
from agent_core.models.providers import create_config_from_dict

LEGACY_PROVIDERS = {"fireworks", "openai", "anthropic"}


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


def load_config(repo_root: Path) -> Union[LLMConfig, AgentSDKConfig]:
    """Resolve the LLM engine config from environment or config files.

    Default engine is the Claude Agent SDK (spawns the `claude` CLI; no API key needed
    if the CLI is already logged in). Set AGENT_LLM_PROVIDER=fireworks|openai|anthropic
    (or "llm.provider" in config/local.json) to fall back to the legacy direct-HTTP
    UnifiedLLMClient engine instead.
    """
    llm_data = {}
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
                break
            except Exception:
                pass

    provider = (
        os.environ.get("AGENT_LLM_PROVIDER")
        or os.environ.get("FIREWORKS_PROVIDER")
        or llm_data.get("provider")
        or "claude-agent-sdk"
    ).strip().lower()

    if provider not in LEGACY_PROVIDERS:
        return AgentSDKConfig(
            model=os.environ.get("CLAUDE_AGENT_SDK_MODEL") or llm_data.get("model"),
            api_key=os.environ.get("ANTHROPIC_API_KEY"),
            cwd=str(repo_root),
        )

    config_dict = {
        "provider": provider,
        "api_key": os.environ.get("FIREWORKS_API_KEY"),
        "model": os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/qwen3p7-plus"),
        "api_url": os.environ.get("FIREWORKS_API_URL", "https://api.fireworks.ai/inference/v1/chat/completions"),
    }
    if llm_data:
        if not config_dict["api_key"]:
            config_dict["api_key"] = llm_data.get("api_key")
        if llm_data.get("model"):
            config_dict["model"] = llm_data.get("model")
        if llm_data.get("api_url"):
            config_dict["api_url"] = llm_data.get("api_url")
        if "max_tokens" in llm_data:
            config_dict["max_tokens"] = llm_data.get("max_tokens")
        if "temperature" in llm_data:
            config_dict["temperature"] = llm_data.get("temperature")

    return create_config_from_dict(config_dict)


def build_llm_client(config: Union[LLMConfig, AgentSDKConfig]):
    """Instantiate the LLM client matching the resolved config's engine."""
    from agent_core.models.agent_sdk_client import ClaudeAgentSDKClient
    from agent_core.models.client import UnifiedLLMClient

    if isinstance(config, AgentSDKConfig):
        return ClaudeAgentSDKClient(config)
    return UnifiedLLMClient(config)


def config_has_credentials(config: Union[LLMConfig, AgentSDKConfig]) -> bool:
    """Whether the resolved config can actually make a call.

    The Claude Agent SDK engine doesn't require an API key up front — it relies on the
    `claude` CLI's own auth (`claude login`) unless ANTHROPIC_API_KEY is set — so only
    the legacy HTTP engine is gated on having an api_key.
    """
    if isinstance(config, AgentSDKConfig):
        return True
    return bool(config.api_key)


def truncate_diff(diff: str, limit: int = 50000) -> str:
    if len(diff) > limit:
        return diff[:limit] + "\n\n[Diff truncated due to size limit...]\n"
    return diff
