"""The one place a request's heading is built (spec phase-b/55, ADR 0183).

`<Kind>: <few words>` — the kind prefix is a deterministic string from the label list below,
never written by the model. Used at intake (fallback), by the `open-dossier` job (LLM words),
by the level-1 kind correction (prefix re-derive) and by every read (never blank).
"""
import re
from typing import Optional

# Mirrors `WORK_KINDS` in agent_monitoring/frontend/src/components/RaiseRequestModal.tsx —
# one list per language, two runtimes; change both together.
WORK_KIND_LABELS = {
    "feature": "Feature",
    "enhancement": "Enhancement",
    "bug": "Bug",
    "incident": "Incident",
    "security": "Security",
    "tech_debt": "Tech debt",
    "hotfix": "Hotfix",
    "compliance": "Compliance",
    "other": "Other",
}

MAX_WORDS = 8
MAX_CHARS = 60

_PREFIX_RE = re.compile(
    r"^\s*(?:" + "|".join(re.escape(v) for v in WORK_KIND_LABELS.values()) + r")\s*:\s*", re.IGNORECASE
)


def kind_label(work_kind: Optional[str]) -> str:
    return WORK_KIND_LABELS.get(work_kind or "", WORK_KIND_LABELS["other"])


def _few_words(text: str) -> str:
    """First ≤ 8 words, ≤ 60 chars, whitespace collapsed; an ellipsis marks a cut."""
    words = (text or "").split()
    cut = len(words) > MAX_WORDS
    out = " ".join(words[:MAX_WORDS])
    if len(out) > MAX_CHARS:
        out = out[:MAX_CHARS].rsplit(" ", 1)[0] or out[:MAX_CHARS]
        cut = True
    return out + ("…" if cut else "")


def fallback_heading(work_kind: Optional[str], request_text: Optional[str]) -> str:
    words = _few_words(request_text or "")
    return f"{kind_label(work_kind)}: {words}" if words else f"{kind_label(work_kind)}: request"


def model_heading(work_kind: Optional[str], model_output: str) -> Optional[str]:
    """Trim/normalise the model's words and put the deterministic prefix on. Any prefix the
    model wrote itself is stripped first, so "Feature: Feature: …" cannot happen."""
    text = (model_output or "").strip().splitlines()[0:1]
    text = text[0].strip().strip("\"'`*# ") if text else ""
    while _PREFIX_RE.match(text):
        text = _PREFIX_RE.sub("", text, count=1)
    text = text.rstrip(".")
    words = _few_words(text)
    return f"{kind_label(work_kind)}: {words}" if words else None


def with_kind_prefix(title: str, work_kind: Optional[str]) -> str:
    """Re-derive the prefix of a stored heading from the (corrected) kind."""
    return f"{kind_label(work_kind)}: {_PREFIX_RE.sub('', title, count=1)}"


def heading_for(dossier: dict) -> str:
    """The stored heading, or the derived fallback for a row that predates 0062. Never blank."""
    title = (dossier.get("title") or "").strip()
    return title or fallback_heading(dossier.get("work_kind"), dossier.get("request_text"))
