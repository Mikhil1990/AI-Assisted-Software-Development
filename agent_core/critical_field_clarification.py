"""Extract answers to still-unresolved critical ontology fields from one free-text note
([ADR 0155](../docs/decisions/0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md)).

One small class-C LLM call, same shape as `enum_answer_match`/`packet_shape_review`:
closed input (the still-unresolved critical fields' labels and questions, the typed
note), a one-key JSON reply, pinned cheap model. Deliberately a separate, narrower seam
from `enum_answer_match` (ADR 0150) — it only attributes free text to a field, never to
an enum option; the caller hands any extracted value to the existing
`ingest_profile_answer` path, which already runs it through `enum_answer_match` itself
when the field is an enum. Every failure here raises `ClarificationExtractionUnavailable`
— the caller must never lose the person's typed note to a model outage.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
from pathlib import Path
from typing import Mapping, Optional, Sequence

from agent_core.models.client import LLMClient

CLARIFICATION_AGENT_KEY = "critical_field_clarification"
#: Pinned in code like `ENUM_MATCH_MODEL`: a short JSON reply needs the cheapest model.
CLARIFICATION_MODEL = "accounts/fireworks/models/glm-5p3-flash"
CLARIFICATION_TEMPERATURE = 0.0
#: A ceiling, not spend — a reasoning model can burn a small budget before any content
#: (ADR 0122). The reply itself is a short JSON object.
CLARIFICATION_MAX_TOKENS = 1500

_MAX_TEXT_CHARS = 2000
_MODEL_TIMEOUT_SECONDS = float(os.environ.get("CRITICAL_FIELD_CLARIFICATION_TIMEOUT_SECONDS") or "15")

_SYSTEM_PROMPT = (
    "A person wrote one free-text note that may answer some of a list of still-open "
    "questions. For each question the note actually answers, extract the plain-text "
    "value it gives for that question — do not invent a value for a question the note "
    "does not address, and omit it entirely rather than guess. "
    'Reply with only JSON: {"resolutions": {"<field_key>": "<value>", ...}}'
)


class ClarificationExtractionUnavailable(RuntimeError):
    """No usable extraction — no credentials, a timeout, or an off-contract reply."""


def _resolve_client() -> LLMClient:
    try:
        from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
        from agent_core.models.agent_sdk_client import AgentSDKConfig

        repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or Path.cwd())
        cfg = load_config(repo_root, agent=CLARIFICATION_AGENT_KEY)
        if isinstance(cfg, AgentSDKConfig):
            raise ClarificationExtractionUnavailable(
                "critical field clarification needs a Fireworks (class-C) client"
            )
        if not config_has_credentials(cfg):
            raise ClarificationExtractionUnavailable(
                "no LLM credentials for the critical field clarification"
            )
        cfg.model = CLARIFICATION_MODEL
        cfg.temperature = CLARIFICATION_TEMPERATURE
        cfg.max_tokens = CLARIFICATION_MAX_TOKENS
        cfg.max_retries = 1
        return build_llm_client(cfg)
    except ClarificationExtractionUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ClarificationExtractionUnavailable(
            f"could not resolve a clarification-extraction client: {exc}"
        ) from exc


def extract_field_clarifications(
    fields: Sequence[Mapping[str, str]],
    text: str,
    *,
    llm_client: Optional[LLMClient] = None,
) -> dict:
    """`fields` is `[{"field_key", "label", "question"}, ...]` for the still-unresolved
    critical fields. Returns `{field_key: extracted_value}` for only the fields `text`
    actually addresses (may be empty). Raises `ClarificationExtractionUnavailable` on
    any failure."""
    field_keys = {f["field_key"] for f in fields}
    user = json.dumps(
        {
            "questions": [
                {"field_key": f["field_key"], "label": f["label"], "question": f["question"]}
                for f in fields
            ],
            "note": str(text)[:_MAX_TEXT_CHARS],
        },
        ensure_ascii=False,
    )
    client = llm_client if llm_client is not None else _resolve_client()
    # Not a `with` block: its exit waits for the call to finish, which defeats the timeout.
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        raw = ex.submit(client.call, _SYSTEM_PROMPT, user).result(timeout=_MODEL_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError as exc:
        raise ClarificationExtractionUnavailable(
            f"clarification-extraction model timed out after {_MODEL_TIMEOUT_SECONDS}s"
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise ClarificationExtractionUnavailable(f"clarification-extraction model call failed: {exc}") from exc
    finally:
        ex.shutdown(wait=False)

    m = re.search(r"\{.*\}", raw or "", re.DOTALL)
    try:
        parsed = json.loads(m.group(0)) if m else None
        resolutions = parsed.get("resolutions") if isinstance(parsed, dict) else None
    except (ValueError, AttributeError) as exc:
        raise ClarificationExtractionUnavailable(
            f"clarification-extraction reply was not JSON: {raw[:200]!r}"
        ) from exc
    if not isinstance(resolutions, dict):
        raise ClarificationExtractionUnavailable(f"clarification-extraction reply off-contract: {raw[:200]!r}")

    return {
        key: value
        for key, value in resolutions.items()
        if key in field_keys and isinstance(value, str) and value.strip()
    }
