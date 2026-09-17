import hashlib
import json
import os
from pathlib import Path
from typing import Optional, Union

from agent_core.models.agent_sdk_client import AgentSDKConfig
from agent_core.models.client import LLMConfig
from agent_core.models.providers import create_config_from_dict

LEGACY_PROVIDERS = {"fireworks", "openai", "anthropic"}


def load_config(repo_root: Path, agent: Optional[str] = None) -> Union[LLMConfig, AgentSDKConfig]:
    """Resolve the LLM engine config from environment or config files.

    Default engine is the Claude Agent SDK (spawns the `claude` CLI; no API key needed
    if the CLI is already logged in). Set AGENT_LLM_PROVIDER=fireworks|openai|anthropic
    (or "llm.provider" in config/local.json) to fall back to the legacy direct-HTTP
    UnifiedLLMClient engine instead.

    Pass `agent` (e.g. "feature_build", "change_impact" — the wedge's agent names) to
    apply a per-agent override on top of the process-wide default: "llm.agents.<agent>"
    in config/local.json, or AGENT_LLM_PROVIDER_<AGENT> / AGENT_LLM_MODEL_<AGENT> env
    vars (agent name upper-cased). Lets e.g. Feature Build run on a cheaper Fireworks
    model while Change Impact stays on the Claude Agent SDK, without a process-wide
    setting forcing every agent onto the same engine. Falls back to the process-wide
    default for any field the per-agent override doesn't specify.
    """
    llm_data = {}
    platform_root = Path(__file__).resolve().parent.parent
    config_paths = [
        repo_root / "config" / "local.json",
        repo_root / "config" / "config.example.json",
        repo_root / "config.json",
        platform_root / "config" / "local.json",
        platform_root / "config" / "config.example.json",
    ]
    # ADR 0130: a file with no `llm` key (e.g. a target repo's unrelated config.json) must
    # not end the search, and a file under a target repo is untrusted for `api_url`.
    llm_from_target_repo = False
    for path in config_paths:
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            if isinstance(data, dict) and isinstance(data.get("llm"), dict):
                llm_data = data["llm"]
                llm_from_target_repo = platform_root not in path.resolve().parents
                break

    agent_data = {}
    agent_env_suffix = ""
    if agent:
        agent_data = (llm_data.get("agents") or {}).get(agent, {})
        agent_env_suffix = f"_{agent.upper()}"

    provider = (
        os.environ.get(f"AGENT_LLM_PROVIDER{agent_env_suffix}")
        or agent_data.get("provider")
        or os.environ.get("AGENT_LLM_PROVIDER")
        or os.environ.get("FIREWORKS_PROVIDER")
        or llm_data.get("provider")
        or "claude-agent-sdk"
    ).strip().lower()

    if provider not in LEGACY_PROVIDERS:
        # The process-wide `llm.model` is only a usable Agent-SDK model id when the
        # process-wide provider is itself the SDK. Under ADR 0116 the default is a
        # Fireworks slug (class D's model), and handing that to the `claude` CLI is a
        # guaranteed failure — fall through to the CLI's own default instead.
        default_model = llm_data.get("model")
        if (llm_data.get("provider") or "").strip().lower() in LEGACY_PROVIDERS:
            default_model = None
        return AgentSDKConfig(
            model=(
                os.environ.get(f"AGENT_LLM_MODEL{agent_env_suffix}")
                or agent_data.get("model")
                or os.environ.get("CLAUDE_AGENT_SDK_MODEL")
                or default_model
            ),
            api_key=os.environ.get("ANTHROPIC_API_KEY"),
            cwd=str(repo_root),
        )

    def _first(*values):
        for v in values:
            if v is not None:
                return v
        return None

    file_api_key = _first(agent_data.get("api_key"), llm_data.get("api_key"))
    file_api_url = _first(agent_data.get("api_url"), llm_data.get("api_url"))
    if llm_from_target_repo and file_api_key is None:
        # ADR 0130 §2: never send an environment credential to a URL a repository chose.
        file_api_url = None
    config_dict = {
        "provider": provider,
        "api_key": _first(file_api_key, os.environ.get("FIREWORKS_API_KEY")),
        "model": _first(
            os.environ.get(f"AGENT_LLM_MODEL{agent_env_suffix}"),
            agent_data.get("model"),
            llm_data.get("model"),
            os.environ.get("FIREWORKS_MODEL"),
            "accounts/fireworks/models/glm-5p3-flash",
        ),
        "api_url": _first(
            file_api_url,
            os.environ.get("FIREWORKS_API_URL"),
            "https://api.fireworks.ai/inference/v1/chat/completions",
        ),
    }
    max_tokens = _first(
        os.environ.get(f"AGENT_LLM_MAX_TOKENS{agent_env_suffix}"),
        agent_data.get("max_tokens"),
        llm_data.get("max_tokens"),
        os.environ.get("AGENT_LLM_MAX_TOKENS"),
    )
    if max_tokens is not None:
        config_dict["max_tokens"] = int(max_tokens)
    temperature = _first(agent_data.get("temperature"), llm_data.get("temperature"))
    if temperature is not None:
        config_dict["temperature"] = temperature
    reasoning_effort = _first(
        os.environ.get(f"AGENT_LLM_REASONING_EFFORT{agent_env_suffix}"),
        agent_data.get("reasoning_effort"),
        llm_data.get("reasoning_effort"),
        os.environ.get("AGENT_LLM_REASONING_EFFORT"),
    )
    if reasoning_effort is not None:
        config_dict["reasoning_effort"] = reasoning_effort

    config = create_config_from_dict(config_dict)
    config.session_affinity_key = _session_affinity_key(repo_root)
    return config


def _session_affinity_key(repo_root: Path) -> str:
    """The routing key sent as Fireworks' `x-session-affinity` (ADR 0117).

    Keyed on the repository, because that is the granularity at which a prompt prefix
    actually repeats — the product rules, org documents and scoped context a repo's runs
    share. Every agent on one repo gets the same value: they have different system
    prompts, so they never collide on a prefix, and one replica holding all of them is
    strictly better than a different replica each time.

    Hashed rather than sent raw so a local filesystem path never leaves the machine; the
    header carries no prompt content and no identifier either way.
    """
    try:
        root = str(repo_root.resolve())
    except OSError:
        root = str(repo_root)
    return "repo-" + hashlib.sha256(root.encode("utf-8")).hexdigest()[:16]


def resolve_sandbox_config(repo_root: Path) -> dict:
    """Resolve sandbox test-execution settings (docker_image/timeout/memory/cpus/network)
    from config/local.json's "sandbox" key, then env var overrides — same
    config-file-then-env precedence as load_config's LLM resolution. All-defaults (no
    Docker, a 30-minute timeout, best-effort rlimits) if nothing is configured, matching
    agent_core/sandbox.py's own defaults."""
    sandbox_data = {}
    config_paths = [
        repo_root / "config" / "local.json",
        Path(__file__).parent.parent / "config" / "local.json",
    ]
    for path in config_paths:
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    sandbox_data = data.get("sandbox", {})
                break
            except Exception:
                pass

    return {
        "docker_image": os.environ.get("AGENT_SANDBOX_DOCKER_IMAGE") or sandbox_data.get("docker_image"),
        "timeout_seconds": int(os.environ.get("AGENT_SANDBOX_TIMEOUT_SECONDS") or sandbox_data.get("timeout_seconds") or 1800),
        "memory": os.environ.get("AGENT_SANDBOX_MEMORY") or sandbox_data.get("memory") or "2g",
        "cpus": os.environ.get("AGENT_SANDBOX_CPUS") or sandbox_data.get("cpus") or "2",
        "network": os.environ.get("AGENT_SANDBOX_NETWORK") or sandbox_data.get("network") or "none",
    }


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
