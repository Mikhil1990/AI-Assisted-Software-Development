import time
import logging
from typing import Any, Dict, Optional, Protocol, runtime_checkable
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
    #: How many of ``input_tokens`` were served from the provider's prompt cache
    #: (ADR 0117). The share of a prompt that caches is the only signal that says whether
    #: the static-prefix-first prompt ordering is paying off, and whether a class's model
    #: is the right one — both were unmeasurable before this field. ``None`` means the
    #: engine does not report it, never "nothing was cached".
    cached_input_tokens: Optional[int] = None


#: What each provider calls "I ran out of room": OpenAI/Fireworks `finish_reason`, and
#: Anthropic's `stop_reason`.
_TRUNCATED_FINISH_REASONS = {"length", "max_tokens"}


class LLMTruncatedReplyError(RuntimeError):
    """The provider says the reply was cut off at `max_tokens` (ADR 0132).

    Raised whether or not some text arrived: a cut-off reply that asked for JSON is broken
    JSON, and a cut-off narrative is a report that stops mid-sentence — either one, stored
    as if complete, is worse than a loud failure. Measured 2026-09-14 on the hosted
    `baseline_deriver` (section 12): the reply stopped mid-`realized_by`, the parser fell
    back to "raw text is the prose", and the broken JSON would have been stored as the
    section.
    """


class LLMEmptyContentError(LLMTruncatedReplyError):
    """A cut-off reply with no usable content at all (ADR 0122).

    A reasoning model that spends its whole completion budget on `reasoning_content`
    hands back an empty `content` string, which every consumer of an agent narrative
    reads as "nothing to report". Measured on `change_impact` at `max_tokens: 4000` —
    3/3 runs, 4,000 completion tokens, all of them reasoning, zero characters of content.
    """


def _guard_truncated_empty(
    content: Optional[str],
    *,
    finish_reason: Optional[str],
    model: str,
    max_tokens: int,
    completion_tokens: Optional[int] = None,
    reasoning_tokens: Optional[int] = None,
) -> str:
    """Turn a truncated reply into a loud failure, and guarantee the `str` the LLMClient
    protocol promises (a reasoning model may send `content: null`).

    Only a reply the provider itself says was cut off at the ceiling raises (ADR 0122 §3,
    widened by ADR 0132 to cover a cut-off reply that still carries text). An empty reply
    that finished normally is left alone — it has not been observed, and raising on it
    would make every consumer fail on a model that legitimately had nothing to say.
    """
    text = content or ""
    if finish_reason in _TRUNCATED_FINISH_REASONS:
        error = LLMEmptyContentError if not text.strip() else LLMTruncatedReplyError
        what = "returned no content" if not text.strip() else f"returned a cut-off reply ({len(text)} chars)"
        raise error(
            f"{model} {what}: the reply was cut off at max_tokens="
            f"{max_tokens} ({completion_tokens} completion tokens, {reasoning_tokens} of "
            "them reasoning). Raise this agent's max_tokens ceiling — it is insurance, "
            "not spend (ADR 0119 §2, ADR 0122, ADR 0132)."
        )
    return text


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
    model: str = Field(default="accounts/fireworks/models/glm-5p3-flash", description="Model identifier")
    max_tokens: int = Field(default=4000, description="Maximum tokens to generate")
    temperature: float = Field(default=0.6, description="Sampling temperature")
    top_p: float = Field(default=1.0, description="Top-p sampling parameter")
    top_k: Optional[int] = Field(default=40, description="Top-k sampling parameter")
    reasoning_effort: Optional[str] = Field(default=None, description="Fireworks reasoning_effort — low/medium/high/xhigh/max; None sends nothing (ADR 0156)")
    max_retries: int = Field(default=3, description="Maximum number of retries for API calls")
    retry_delay: float = Field(default=2.0, description="Initial delay between retries in seconds")
    session_affinity_key: Optional[str] = Field(
        default=None,
        description=(
            "Opaque routing key sent as the Fireworks `x-session-affinity` header (ADR 0117). "
            "Requests sharing a value are routed to the same replica, which is what makes "
            "prefix caching fire at all on serverless; resolved from the repo by "
            "cli_config.load_config, never passed per call."
        ),
    )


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

    def _read_timeout(self) -> tuple:
        # (connect, read) seconds. 50 tokens/s is a slow floor for the whole output, thinking
        # included (ADR 0122), so a 32,000-token ceiling waits 640 s and 4,000 waits 90 s (ADR 0249).
        return (10, max(90, self.config.max_tokens / 50))

    def _call_with_retry(self, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> requests.Response:
        """Helper to execute requests with exponential backoff retry logic."""
        retries = 0
        delay = self.config.retry_delay

        while retries <= self.config.max_retries:
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=self._read_timeout())
                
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
                # A read timeout already had its full wait: retry it once, not max_retries times.
                if retries > self.config.max_retries or (
                    isinstance(e, requests.exceptions.ReadTimeout) and retries > 1
                ):
                    raise e
                logger.warning(f"Request failed ({str(e)}). Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2

        # If we exhausted retries, make one final call to let it raise or return the error
        return requests.post(url, headers=headers, json=payload, timeout=self._read_timeout())

    def _capture_openai_usage(self, data: Dict[str, Any]) -> None:
        """Read the OpenAI/Fireworks `usage` block off a 200 response into `last_usage`
        (task 02 / VD4). `cost_usd` stays None on this engine — no rate table (ADR 0046
        §1). A missing or partial `usage` block leaves the fields it lacks None; never
        raises — a telemetry gap must not fail a run."""
        u = data.get("usage") or {}
        details = u.get("prompt_tokens_details") or {}
        self.last_usage = LLMUsage(
            cost_usd=None,
            input_tokens=u.get("prompt_tokens"),
            output_tokens=u.get("completion_tokens"),
            cached_input_tokens=details.get("cached_tokens"),
        )

    def _openai_content(self, data: Dict[str, Any]) -> str:
        """Extract the assistant message, raising when it is empty because the reply was
        truncated at the ceiling (ADR 0122). Shared by the Fireworks and OpenAI adapters —
        both speak the same response shape."""
        choice = (data.get("choices") or [{}])[0]
        usage = data.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        return _guard_truncated_empty(
            (choice.get("message") or {}).get("content"),
            finish_reason=choice.get("finish_reason"),
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            completion_tokens=usage.get("completion_tokens"),
            reasoning_tokens=details.get("reasoning_tokens"),
        )

    def _call_fireworks(self, system_prompt: str, user_content: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        # Without this, serverless spreads consecutive requests across replicas and an
        # identical prompt prefix caches 0 tokens every time — measured, not assumed
        # (ADR 0117). It is a routing hint only: no prompt content, no identifier.
        if self.config.session_affinity_key:
            headers["x-session-affinity"] = self.config.session_affinity_key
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
        if self.config.reasoning_effort:
            payload["reasoning_effort"] = self.config.reasoning_effort

        response = self._call_with_retry(self.config.api_url, headers, payload)
        if response.status_code == 200:
            data = response.json()
            self._capture_openai_usage(data)
            return self._openai_content(data)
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
            return self._openai_content(data)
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
                cached_input_tokens=u.get("cache_read_input_tokens"),
            )
            blocks = data.get("content") or [{}]
            return _guard_truncated_empty(
                blocks[0].get("text"),
                finish_reason=data.get("stop_reason"),
                model=self.config.model,
                max_tokens=self.config.max_tokens,
                completion_tokens=u.get("output_tokens"),
                reasoning_tokens=None,
            )
        else:
            raise RuntimeError(f"Anthropic API returned status code {response.status_code}: {response.text}")
