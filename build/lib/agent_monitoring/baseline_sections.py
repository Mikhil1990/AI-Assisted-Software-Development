"""Baseline section text normalization + content hashing (unit D1, ADR 0047 §2).

The version-bump rule is a *pure content-hash check and nothing else* — no "is this
material?" branch, LLM or heuristic (spec Review Notes). For that check to be stable the
normalization must be deterministic: the same derived prose in must always produce the
same hash out, or the version churns on every re-derivation and generates noise for
unit D3 later.

Importable by both DB backends and the API — deliberately in `agent_monitoring/`, not a
backend module.
"""

from __future__ import annotations

import hashlib
import re

# Boilerplate some drafting agents prepend to a section body; stripped before hashing so
# a cosmetic banner change is not a content change. Matched at the very start only.
_BOILERPLATE_PREFIXES = (
    re.compile(r"^\s*<!--[^>]*-->\s*"),  # leading HTML comment banner
    re.compile(r"^\s*(?:_|\*){0,2}(?:generated|derived|drafted) by [^\n]*\n", re.IGNORECASE),
)


def normalize_section_text(text: str) -> str:
    """Deterministic normal form of a derived arc42 section body.

    - strip a leading agent-run banner (see `_BOILERPLATE_PREFIXES`)
    - normalize line endings to ``\\n``
    - strip trailing whitespace on every line
    - collapse 3+ blank lines to a single blank line
    - strip leading/trailing whitespace, then append exactly one trailing newline
    """
    if text is None:
        raise ValueError("section text must not be None")

    out = text.replace("\r\n", "\n").replace("\r", "\n")
    for pattern in _BOILERPLATE_PREFIXES:
        out = pattern.sub("", out, count=1)
    out = "\n".join(line.rstrip() for line in out.split("\n"))
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = out.strip()
    return out + "\n"


def section_content_hash(text: str) -> str:
    """``"sha256:" + sha256(normalize_section_text(text)).hexdigest()`` — the identity a
    version bump is keyed on."""
    digest = hashlib.sha256(normalize_section_text(text).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
