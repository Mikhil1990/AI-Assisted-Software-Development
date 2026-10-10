import json
import queue
import threading
import time
import logging
from contextlib import contextmanager
from typing import Any, Callable, Dict, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field
import requests
from urllib3.exceptions import ReadTimeoutError

logger = logging.getLogger(__name__)

#: ADR 0260 §2: how long a streamed Fireworks reply may send nothing before the call is a stall,
#: by `reasoning_effort`. Measured 2026-10-10: both models stream their thinking from the first
#: byte, largest gap 0.28 s. Never above the call's total cap.
_IDLE_SECONDS = {"high": 300, "xhigh": 300, "max": 300, "medium": 180, "low": 90}
_IDLE_DEFAULT_SECONDS = 180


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


@contextmanager
def read_timeout(client: Any, deadline: float, cap: float):
    """ADR 0259 §4: inside the block, `client`'s HTTP calls wait `min(cap, deadline - now)` seconds
    (`deadline` on the `time.monotonic()` clock). Used by the evidence step only. A no-op on any
    client but `UnifiedLLMClient`; the override is always cleared on exit."""
    if not isinstance(client, UnifiedLLMClient):
        yield
        return
    client._read_timeout_override = (deadline, cap)
    try:
        yield
    finally:
        client._read_timeout_override = None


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

    def _total_cap(self) -> float:
        # Seconds one attempt may take in all. 50 tokens/s is a slow floor for the whole output,
        # thinking included (ADR 0122), so a 32,000-token ceiling waits 640 s and 4,000 waits 90 s (ADR 0249).
        override = getattr(self, "_read_timeout_override", None)
        if override is not None:
            # ADR 0259 §4: inside `read_timeout(...)` every attempt, a retry included, waits at most
            # `cap` and never past `deadline`; past it, no request is sent
            deadline, cap = override
            left = deadline - time.monotonic()
            if left <= 0:
                raise requests.exceptions.ReadTimeout("the evidence deadline was reached; not sent")
            return min(cap, left)
        return max(90, self.config.max_tokens / 50)

    def _read_timeout(self) -> tuple:
        # (connect, read) seconds for a non-streamed reply: the read wait is the whole total cap.
        return (10, self._total_cap())

    def _send(self, url: str, headers: Dict[str, str], payload: Dict[str, Any], consume: Optional[Callable], attempt: int) -> Any:
        if consume is None:
            return requests.post(url, headers=headers, json=payload, timeout=self._read_timeout())
        return self._stream_attempt(url, headers, payload, consume, attempt)

    def _call_with_retry(
        self, url: str, headers: Dict[str, str], payload: Dict[str, Any], consume: Optional[Callable] = None
    ) -> Any:
        """Helper to execute requests with exponential backoff retry logic.

        With `consume` (a streamed reply, ADR 0260) a 200 is read inside the attempt, so a stall
        mid-reply is retried like any other timeout, and the return value is `consume`'s result;
        any other status comes back as the `requests.Response`, as without it."""
        retries = 0
        delay = self.config.retry_delay

        while retries <= self.config.max_retries:
            try:
                response = self._send(url, headers, payload, consume, retries + 1)
                if consume is not None and not isinstance(response, requests.Response):
                    return response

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
        return self._send(url, headers, payload, consume, retries + 1)

    def _idle_seconds(self) -> float:
        return _IDLE_SECONDS.get((self.config.reasoning_effort or "").lower(), _IDLE_DEFAULT_SECONDS)

    def _stream_attempt(
        self, url: str, headers: Dict[str, str], payload: Dict[str, Any], consume: Callable, attempt: int
    ) -> Any:
        """One streamed attempt (ADR 0260): wait for headers at most the idle limit, then hand a
        200 to `consume`, which must finish by the total cap. Writes one `llm_call` line for every
        request sent (one refused at an ADR 0259 deadline is never sent, so it has none)."""
        total = self._total_cap()  # raises before sending past an ADR 0259 deadline
        idle = min(self._idle_seconds(), total)
        stats: Dict[str, Any] = {"attempt": attempt, "outcome": "error", "idle_s": idle, "cap_s": total}
        start = time.monotonic()
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=(10, idle), stream=True)
            stats["connect_s"] = time.monotonic() - start
            stats["status"] = response.status_code
            stats["headers"] = {
                k: v for k, v in response.headers.items() if "limit" in k.lower()
            }
            if response.status_code != 200:
                stats["outcome"] = f"http_{response.status_code}"
                return response
            result = consume(response, start, idle, start + total, stats)
            stats["outcome"] = "ok"
            return result
        except requests.exceptions.ReadTimeout:
            stats["outcome"] = stats.get("timeout") or "idle_timeout"
            raise
        except LLMEmptyContentError:
            stats["outcome"] = "empty"
            raise
        except LLMTruncatedReplyError:
            stats["outcome"] = "truncated"
            raise
        finally:
            stats["total_s"] = time.monotonic() - start
            self._log_call(stats)

    def _log_call(self, stats: Dict[str, Any]) -> None:
        """ADR 0260 §6: one `llm_call key=value` line per attempt. Counts and timings only —
        never the prompt, the reply, the key or an authorization header."""
        def fmt(v: Any) -> str:
            if v is None:
                return "-"
            if isinstance(v, float):
                return f"{v:.2f}"
            return str(v).replace(" ", "_")

        fields = {
            "provider": self.config.provider,
            "model": self.config.model,
            "effort": self.config.reasoning_effort,
            "max_tokens": self.config.max_tokens,
        }
        for key in (
            "attempt", "outcome", "status", "idle_s", "cap_s", "connect_s", "first_byte_s", "first_content_s",
            "total_s", "chunks", "reasoning_chars", "content_chars", "prompt_tokens", "completion_tokens",
            "reasoning_tokens", "finish_reason",
        ):
            fields[key] = stats.get(key)
        for name, value in (stats.get("headers") or {}).items():
            fields[f"hdr.{name.lower()}"] = value
        logger.info("llm_call %s", " ".join(f"{k}={fmt(v)}" for k, v in fields.items()))

    def _read_fireworks_stream(
        self, response: requests.Response, start: float, idle: float, cap_at: float, stats: Dict[str, Any]
    ) -> str:
        """Read an OpenAI-style SSE reply to `data: [DONE]` (ADR 0260 §1) and return what the
        non-streamed call returned: the joined `content`, through the same usage capture and
        ADR 0122 guard. A reader thread feeds a queue, so this thread can end the wait at the
        idle limit or the total cap without touching socket internals. Anything short of
        `[DONE]` raises: a partial answer is never returned."""
        lines: "queue.Queue" = queue.Queue()

        def pump() -> None:
            try:
                # chunk_size=None: yield each chunk as it arrives (Fireworks streams chunked,
                # measured 2026-10-10); the default 512 holds small slow chunks back as silence.
                for line in response.iter_lines(chunk_size=None):
                    lines.put(("line", line))
                lines.put(("end", None))
            except Exception as e:  # handed to the waiting thread, which decides
                lines.put(("error", e))

        threading.Thread(target=pump, daemon=True, name="llm-stream").start()
        content = []
        usage: Dict[str, Any] = {}
        finish_reason = None
        stats.update(chunks=0, reasoning_chars=0, content_chars=0)
        try:
            while True:
                left = cap_at - time.monotonic()
                try:
                    if left <= 0:
                        raise queue.Empty
                    kind, item = lines.get(timeout=min(idle, left))
                except queue.Empty:
                    if time.monotonic() >= cap_at:
                        stats["timeout"] = "total_timeout"
                        raise requests.exceptions.ReadTimeout(f"total cap of {cap_at - start:.0f}s reached while streaming")
                    raise requests.exceptions.ReadTimeout(f"no data for {idle:.0f}s (idle limit)")
                if kind == "error":
                    # `requests` reports a stalled body read as ConnectionError(ReadTimeoutError).
                    if isinstance(item, requests.exceptions.ConnectionError) and item.args and isinstance(item.args[0], ReadTimeoutError):
                        raise requests.exceptions.ReadTimeout(f"no data for {idle:.0f}s (idle limit)")
                    raise item
                if kind == "end":
                    raise requests.exceptions.ChunkedEncodingError("the stream ended before [DONE]")
                stats.setdefault("first_byte_s", time.monotonic() - start)
                text = item.decode("utf-8") if isinstance(item, bytes) else item
                if not text.startswith("data:"):
                    continue
                body = text[5:].strip()
                if body == "[DONE]":
                    break
                # A bad line or an error sent mid-stream is a broken stream: a failed attempt,
                # retried like a dropped connection (ADR 0260 §5), never a half answer.
                try:
                    chunk = json.loads(body)
                except ValueError:
                    raise requests.exceptions.ChunkedEncodingError("the stream sent a line that is not JSON")
                if chunk.get("error"):
                    raise requests.exceptions.ChunkedEncodingError(f"Fireworks stream error: {chunk['error']}")
                stats["chunks"] += 1
                if chunk.get("usage"):
                    usage = chunk["usage"]
                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta") or {}
                if delta.get("reasoning_content"):
                    stats["reasoning_chars"] += len(delta["reasoning_content"])
                if delta.get("content"):
                    stats.setdefault("first_content_s", time.monotonic() - start)
                    stats["content_chars"] += len(delta["content"])
                    content.append(delta["content"])
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
        finally:
            # Closed off this thread: the reader thread holds the body's lock until its read
            # returns, and a blocking close would run past the total cap.
            threading.Thread(target=response.close, daemon=True).start()
        stats["finish_reason"] = finish_reason
        stats["prompt_tokens"] = usage.get("prompt_tokens")
        stats["completion_tokens"] = usage.get("completion_tokens")
        stats["reasoning_tokens"] = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        data = {"choices": [{"message": {"content": "".join(content)}, "finish_reason": finish_reason}], "usage": usage}
        self._capture_openai_usage(data)
        return self._openai_content(data)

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
        # ADR 0260 §1: stream, so a stall shows as silence instead of a 640 s wait for the whole reply.
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}

        result = self._call_with_retry(self.config.api_url, headers, payload, consume=self._read_fireworks_stream)
        if isinstance(result, str):
            return result
        raise RuntimeError(f"Fireworks API returned status code {result.status_code}: {result.text}")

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
