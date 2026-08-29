import time
import logging
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field
import requests

logger = logging.getLogger(__name__)


class LLMUsage(BaseModel):
    """Per-call usage receipt, set on a client as ``last_usage`` after each ``call()``
    (phase-b/11 / ADR 0046 §2). A side-channel — ``call()`` still returns a bare string.

    ``None`` on any field means "not captured for this engine", never "$0" / "0 tokens":
    the legacy HTTP engine leaves ``cost_usd`` ``None`` (no rate table — ADR 0046 §1),
    and any provider that omits a ``usage`` block leaves the token fields ``None``.
    """

    cost_usd: Optional[float] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None


@runtime_checkable
class LLMClient(Protocol):
    """Structural type satisfied by both UnifiedLLMClient and ClaudeAgentSDKClient.

    Agents depend on this, not a concrete client class, so the LLM engine (legacy
    provider HTTP calls vs. the Claude Agent SDK) can be swapped via config alone.
    """

    config: Any
    last_usage: Optional[LLMUsage]

    def call(self, system_prompt: str, user_content: str) -> str: ...


class LLMConfig(BaseModel):
    provider: str = Field(default="fireworks", description="LLM provider name (e.g., fireworks, openai, anthropic)")
    api_url: str = Field(default="https://api.fireworks.ai/inference/v1/chat/completions", description="API endpoint URL")
    api_key: Optional[str] = Field(default=None, description="API key for authentication")
    model: str = Field(default="accounts/fireworks/models/qwen3p7-plus", description="Model identifier")
    max_tokens: int = Field(default=4000, description="Maximum tokens to generate")
    temperature: float = Field(default=0.6, description="Sampling temperature")
    top_p: float = Field(default=1.0, description="Top-p sampling parameter")
    top_k: Optional[int] = Field(default=40, description="Top-k sampling parameter")
    max_retries: int = Field(default=3, description="Maximum number of retries for API calls")
    retry_delay: float = Field(default=2.0, description="Initial delay between retries in seconds")


class UnifiedLLMClient:
    """Unified LLM client with retry and rate-limiting logic."""

    def __init__(self, config: LLMConfig):
        self.config = config
        # Set after each call() from the provider's `usage` block (task 02); `cost_usd`
        # stays None on this engine — no rate table (ADR 0046 §1).
        self.last_usage: Optional[LLMUsage] = None

    def call(self, system_prompt: str, user_content: str) -> str:
        """Call the LLM with retry logic."""
        # Reset so a failed call leaves no stale receipt (task 02).
        self.last_usage = None
        if not self.config.api_key:
            raise ValueError(f"API key is missing for provider '{self.config.provider}'")

        # Select provider adapter
        if self.config.provider == "fireworks":
            return self._call_fireworks(system_prompt, user_content)
        elif self.config.provider == "openai":
            return self._call_openai(system_prompt, user_content)
        elif self.config.provider == "anthropic":
            return self._call_anthropic(system_prompt, user_content)
        else:
            # Fallback to standard OpenAI-compatible API
            return self._call_openai(system_prompt, user_content)

    def _call_with_retry(self, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> requests.Response:
        """Helper to execute requests with exponential backoff retry logic."""
        retries = 0
        delay = self.config.retry_delay

        while retries <= self.config.max_retries:
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=90)
                
                # Check for rate limit (429) or server errors (5xx)
                if response.status_code == 429:
                    retries += 1
                    if retries > self.config.max_retries:
                        break
                    logger.warning(f"Rate limited (429). Retrying in {delay}s...")
                    time.sleep(delay)
                    delay *= 2
                    continue
                elif response.status_code >= 500:
                    retries += 1
                    if retries > self.config.max_retries:
                        break
                    logger.warning(f"Server error ({response.status_code}). Retrying in {delay}s...")
                    time.sleep(delay)
                    delay *= 2
                    continue
                
                return response
            except requests.exceptions.RequestException as e:
                retries += 1
                if retries > self.config.max_retries:
                    raise e
                logger.warning(f"Request failed ({str(e)}). Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2

        # If we exhausted retries, make one final call to let it raise or return the error
        return requests.post(url, headers=headers, json=payload, timeout=90)

    def _capture_openai_usage(self, data: Dict[str, Any]) -> None:
        """Read the OpenAI/Fireworks `usage` block off a 200 response into `last_usage`
        (task 02 / VD4). `cost_usd` stays None on this engine — no rate table (ADR 0046
        §1). A missing or partial `usage` block leaves the fields it lacks None; never
        raises — a telemetry gap must not fail a run."""
        u = data.get("usage") or {}
        self.last_usage = LLMUsage(
            cost_usd=None,
            input_tokens=u.get("prompt_tokens"),
            output_tokens=u.get("completion_tokens"),
        )

    def _call_fireworks(self, system_prompt: str, user_content: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if self.config.top_p != 1.0:
            payload["top_p"] = self.config.top_p
        if self.config.top_k is not None:
            payload["top_k"] = self.config.top_k

        response = self._call_with_retry(self.config.api_url, headers, payload)
        if response.status_code == 200:
            data = response.json()
            self._capture_openai_usage(data)
            return data["choices"][0]["message"]["content"]
        else:
            raise RuntimeError(f"Fireworks API returned status code {response.status_code}: {response.text}")

    def _call_openai(self, system_prompt: str, user_content: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        response = self._call_with_retry(self.config.api_url, headers, payload)
        if response.status_code == 200:
            data = response.json()
            self._capture_openai_usage(data)
            return data["choices"][0]["message"]["content"]
        else:
            raise RuntimeError(f"OpenAI API returned status code {response.status_code}: {response.text}")

    def _call_anthropic(self, system_prompt: str, user_content: str) -> str:
        # Anthropic uses a different payload format
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_content},
            ],
        }
        response = self._call_with_retry(self.config.api_url, headers, payload)
        if response.status_code == 200:
            data = response.json()
            u = data.get("usage") or {}
            self.last_usage = LLMUsage(
                cost_usd=None,
                input_tokens=u.get("input_tokens"),
                output_tokens=u.get("output_tokens"),
            )
            return data["content"][0]["text"]
        else:
            raise RuntimeError(f"Anthropic API returned status code {response.status_code}: {response.text}")
