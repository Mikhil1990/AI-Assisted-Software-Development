from typing import Any, Dict
from agent_core.models.client import LLMConfig


def get_fireworks_default_config(api_key: str = None) -> LLMConfig:
    return LLMConfig(
        provider="fireworks",
        api_url="https://api.fireworks.ai/inference/v1/chat/completions",
        api_key=api_key,
        model="accounts/fireworks/models/glm-5p3-flash",
        max_tokens=4000,
        temperature=0.6,
        top_p=1.0,
        top_k=40,
    )


def get_openai_default_config(api_key: str = None) -> LLMConfig:
    return LLMConfig(
        provider="openai",
        api_url="https://api.openai.com/v1/chat/completions",
        api_key=api_key,
        model="gpt-4o",
        max_tokens=4000,
        temperature=0.6,
        top_p=1.0,
        top_k=None,
    )


def get_anthropic_default_config(api_key: str = None) -> LLMConfig:
    return LLMConfig(
        provider="anthropic",
        api_url="https://api.anthropic.com/v1/messages",
        api_key=api_key,
        model="claude-3-5-sonnet-20241022",
        max_tokens=4000,
        temperature=0.6,
        top_p=1.0,
        top_k=None,
    )


def create_config_from_dict(data: Dict[str, Any]) -> LLMConfig:
    """Create an LLMConfig from a dictionary (e.g. loaded from config.json)."""
    provider = data.get("provider", "fireworks").lower()
    
    # Base defaults
    if provider == "fireworks":
        config = get_fireworks_default_config()
    elif provider == "openai":
        config = get_openai_default_config()
    elif provider == "anthropic":
        config = get_anthropic_default_config()
    else:
        config = LLMConfig(provider=provider)

    # Override with provided values
    if "api_key" in data and data["api_key"]:
        config.api_key = data["api_key"]
    if "api_url" in data and data["api_url"]:
        config.api_url = data["api_url"]
    if "model" in data and data["model"]:
        config.model = data["model"]
    if "max_tokens" in data:
        config.max_tokens = int(data["max_tokens"])
    if "temperature" in data:
        config.temperature = float(data["temperature"])
    if "top_p" in data:
        config.top_p = float(data["top_p"])
    if "top_k" in data:
        config.top_k = int(data["top_k"]) if data["top_k"] is not None else None
    if "reasoning_effort" in data and data["reasoning_effort"]:
        config.reasoning_effort = data["reasoning_effort"]

    return config
