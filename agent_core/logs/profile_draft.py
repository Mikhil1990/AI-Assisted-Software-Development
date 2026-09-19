"""Draft a product's log profile (spec phase-b/48 VD6, ADR 0174 §5).

One bounded, low-effort LLM pass over evidence the platform already holds. The output is a
**draft**: this module stores nothing — the route returns it to the browser and only a
person's confirm writes the `wiki_pages` row. A truncated reply raises in the client
(ADR 0122), so a partial draft can never reach the caller."""
import json
import re
from typing import Any, Dict

LOG_PROFILE_AGENT_KEY = "log_profile"
_JSON_KEYS = ("ts", "level", "message", "correlation_id", "service")
_LEVELS = ("error", "warning", "info", "debug")

_SYSTEM_PROMPT = (
    "You draft a log profile for one software product from its documentation. Reply with only JSON: "
    '{"watch_terms": [{"pattern": "<regex>", "why": "<one line>"}], "line_start_regex": "<regex with '
    'named groups ts, level, service, message, or empty>", "json_keys": {"<ts|level|message|'
    'correlation_id|service>": ["<field names>"]}, "severity_map": {"<word>": "<error|warning|info|debug>"}}. '
    "watch_terms are error codes or phrases that mean something matters in THIS product (max 12); use only "
    "names that appear in the documents. Leave line_start_regex empty and omit json_keys/severity_map unless "
    "the documents state a non-standard log format."
)


def validate_profile(raw: Any) -> Dict[str, Any]:
    """Normalise a draft or a person's edit into the stored body shape; raises ValueError
    on anything logdigest could not use (bad regex, wrong types)."""
    if not isinstance(raw, dict):
        raise ValueError("log profile must be a JSON object")
    watch = []
    for item in raw.get("watch_terms") or []:
        pattern = str((item or {}).get("pattern") or "").strip()
        if not pattern:
            continue
        re.compile(pattern)
        watch.append({"pattern": pattern, "why": str(item.get("why") or "").strip()})
    line_start = str(raw.get("line_start_regex") or "").strip()
    if line_start:
        re.compile(line_start)
    json_keys = {
        k: [str(n) for n in v] for k, v in (raw.get("json_keys") or {}).items()
        if k in _JSON_KEYS and isinstance(v, list)
    }
    severity_map = {str(k): v for k, v in (raw.get("severity_map") or {}).items() if v in _LEVELS}
    return {"watch_terms": watch, "line_start_regex": line_start, "json_keys": json_keys, "severity_map": severity_map}


def draft_profile(client, evidence: str) -> Dict[str, Any]:
    """Return a validated draft. `client.call` raises `LLMTruncatedReplyError` on a cut-off reply."""
    raw = client.call(_SYSTEM_PROMPT, evidence)
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if not match:
        raise ValueError("the log-profile draft was not JSON")
    return validate_profile(json.loads(match.group(0)))
