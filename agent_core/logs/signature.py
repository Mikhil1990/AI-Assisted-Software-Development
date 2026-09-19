"""Log-signal signatures (spec phase-b/48, ADR 0174 §2): mask what varies, match what does not.

signature = (masked message template, service/logger, exception type, top stack frame), matched
exactly on its sha256 — no similarity score, no LLM (ADR 0006). Ids, timestamps, paths, counts
and quoted values are masked *before* hashing, so `payment failed for order 8841` and `…8842`
are one signal. Pure functions, no I/O: the file parser and every window read call this."""
import hashlib
import re
from typing import Any, Dict, Optional, Tuple

# Order matters: timestamps and GUIDs before bare numbers, quoted strings before paths.
_MASKS = (
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:\s?(?:Z|[+-]\d{2}:?\d{2}))?"), "<ts>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<guid>"),
    (re.compile(r"\"[^\"]*\"|'[^']*'"), "<str>"),
    (re.compile(r"(?:[A-Za-z]:)?(?:[/\\][\w.\-]+){2,}"), "<path>"),
    (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), "<email>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<num>"),
    (re.compile(r"\d+(?:\.\d+)?"), "<num>"),
)
_FRAME_RE = re.compile(r"^\s*(?:at\s+(\S+)|File \"([^\"]+)\", line \d+, in (\S+))")


def mask_message(message: str) -> str:
    text = (message or "").strip()
    for pattern, placeholder in _MASKS:
        text = pattern.sub(placeholder, text)
    return re.sub(r"\s+", " ", text)


def top_frame(stack: Optional[list]) -> Optional[str]:
    """The innermost frame's function/file, without line numbers: a Python traceback's last
    `File …, in fn` line, or a Java/JS-style first `at fn` line."""
    frames = []
    for line in stack or []:
        m = _FRAME_RE.match(line)
        if m:
            frames.append(m.group(1) or f"{m.group(2).replace(chr(92), '/').rsplit('/', 1)[-1]}:{m.group(3)}")
    if not frames:
        return None
    is_python = any("File \"" in line for line in stack or [])
    return frames[-1] if is_python else frames[0]


def signature_of(record: Dict[str, Any]) -> Tuple[str, Dict[str, Optional[str]]]:
    """(sha256 hex, the readable fields) for one digest record."""
    parts = {
        "masked_template": mask_message(str(record.get("message") or "")),
        "service": record.get("service") or None,
        "exception_type": record.get("exception_signature") or None,
        "top_frame": top_frame((record.get("attrs") or {}).get("stack")),
    }
    key = "\x1f".join(str(parts[k] or "") for k in ("masked_template", "service", "exception_type", "top_frame"))
    return hashlib.sha256(key.encode("utf-8")).hexdigest(), parts
