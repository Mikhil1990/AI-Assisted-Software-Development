"""Documentation mirror text normalization + content hashing (unit D7, ADR 0075).

Deliberately **not** `baseline_sections.py::normalize_section_text` and its
`section_content_hash`: those strip a leading agent-run banner, which is correct for
text an agent drafted and wrong for a customer's own file, which must round-trip
byte-verbatim. The only transform here is line-ending normalization, so the stored
`text` and the hash it is keyed on both stay honest about what the customer's repo
actually holds (ADR 0075 Decision 1).

Importable by both DB backends and the API — deliberately in `agent_monitoring/`, not a
backend module (mirrors `baseline_sections.py`'s placement).
"""

from __future__ import annotations

import hashlib


def normalize_mirror_text(text: str) -> str:
    """Deterministic normal form of a mirrored documentation file: `\\r\\n`/`\\r` become
    `\\n`, and nothing else — no stripping, no trailing-newline enforcement. A file with
    no trailing newline in the customer's repo has none in the normalized form either."""
    if text is None:
        raise ValueError("mirror text must not be None")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def mirror_content_hash(text: str) -> str:
    """``"sha256:" + sha256(normalize_mirror_text(text)).hexdigest()`` — the identity a
    version bump is keyed on."""
    digest = hashlib.sha256(normalize_mirror_text(text).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
