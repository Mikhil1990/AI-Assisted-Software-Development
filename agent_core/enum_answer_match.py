"""Match a typed "Other" answer to one of an enum question's options
([ADR 0150](../docs/decisions/0150-a-typed-other-answer-is-matched-to-an-option-by-one-small-llm-call.md)).

One small class-C LLM call, same shape as `packet_shape_review`: closed input (the
question, its options, the typed text), a one-key JSON reply, pinned cheap model. The
caller (`agent_monitoring.api._helpers._normalize_enum_free_text`) owns the fallback —
every failure here raises `EnumMatchUnavailable`.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
from pathlib import Path
from typing import Mapping, Optional, Sequence

from agent_core.models.client import LLMClient

ENUM_MATCH_AGENT_KEY = "enum_answer_match"
#: Pinned in code like `SHAPE_REVIEW_MODEL`: a one-code reply needs the cheapest model.
ENUM_MATCH_MODEL = "accounts/fireworks/models/glm-5p3-flash"
ENUM_MATCH_TEMPERATURE = 0.0
#: A ceiling, not spend — a reasoning model can burn a small budget before any content
#: (ADR 0122). The reply itself is a few tokens.
ENUM_MATCH_MAX_TOKENS = 1500

_MAX_TEXT_CHARS = 500
_MODEL_TIMEOUT_SECONDS = float(os.environ.get("ENUM_ANSWER_MATCH_TIMEOUT_SECONDS") or "15")

_SYSTEM_PROMPT = (
    "You map a person's typed answer to one option of a multiple-choice question. "
    "Pick the option the answer actually names as its answer (if it names a tool and "
    "where it runs, the tool is the answer). If no option fits, pick \"other\". "
    'Reply with only JSON: {"value": "<option code>"}'
)


class EnumMatchUnavailable(RuntimeError):
    """No usable match — no credentials, a timeout, or an off-contract reply."""


def _resolve_client() -> LLMClient:
    try:
        from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
        from agent_core.models.agent_sdk_client import AgentSDKConfig

        repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or Path.cwd())
        cfg = load_config(repo_root, agent=ENUM_MATCH_AGENT_KEY)
        if isinstance(cfg, AgentSDKConfig):
            raise EnumMatchUnavailable("enum answer match needs a Fireworks (class-C) client")
        if not config_has_credentials(cfg):
            raise EnumMatchUnavailable("no LLM credentials for the enum answer match")
        cfg.model = ENUM_MATCH_MODEL
        cfg.temperature = ENUM_MATCH_TEMPERATURE
        cfg.max_tokens = ENUM_MATCH_MAX_TOKENS
        cfg.max_retries = 1
        return build_llm_client(cfg)
    except EnumMatchUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise EnumMatchUnavailable(f"could not resolve an enum-match client: {exc}") from exc


def match_enum_answer(
    question: str,
    options: Sequence[str],
    labels: Optional[Mapping[str, str]],
    text: str,
    *,
    llm_client: Optional[LLMClient] = None,
) -> str:
    """Return the option code `text` means, or `"other"` when none fits. Raises
    `EnumMatchUnavailable` on any failure."""
    listed = [o for o in options if o != "other"]
    user = json.dumps(
        {
            "question": question,
            "options": {o: (labels or {}).get(o, o) for o in listed},
            "answer": str(text)[:_MAX_TEXT_CHARS],
        },
        ensure_ascii=False,
    )
    client = llm_client if llm_client is not None else _resolve_client()
    # Not a `with` block: its exit waits for the call to finish, which defeats the timeout.
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        raw = ex.submit(client.call, _SYSTEM_PROMPT, user).result(timeout=_MODEL_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError as exc:
        raise EnumMatchUnavailable(f"enum-match model timed out after {_MODEL_TIMEOUT_SECONDS}s") from exc
    except Exception as exc:  # noqa: BLE001
        raise EnumMatchUnavailable(f"enum-match model call failed: {exc}") from exc
    finally:
        ex.shutdown(wait=False)

    m = re.search(r"\{.*\}", raw or "", re.DOTALL)
    try:
        value = json.loads(m.group(0)).get("value") if m else None
    except (ValueError, AttributeError) as exc:
        raise EnumMatchUnavailable(f"enum-match reply was not JSON: {raw[:200]!r}") from exc
    if value in listed:
        return value
    if value == "other":
        return "other"
    raise EnumMatchUnavailable(f"enum-match reply off-contract: {value!r}")
