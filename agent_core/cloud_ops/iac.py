"""IaC-declaration detection for Track C proposals (spec phase-b/22 VD3).

`find_declaring_template(repo_root, resource_hint)` returns the template file that declares
a resource, or `None`. Bicep discovery reuses `agent_core.infra_audit.discover_bicep_files`;
Terraform detection is a **shallow name grep** over `*.tf` (a full HCL parser is out of
scope — a false negative just means "commands only", which is safe).

Declared ⇒ the proposal gets an `iac_patch` + (with `--open-pr`) a **draft** PR.
Not declared ⇒ `iac_patch` is `None`, `commands[]` only.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from agent_core.infra_audit import discover_bicep_files


def _hint_tokens(resource_hint: str) -> List[str]:
    """Split a free-text hint ("a Storage account 'applogs'") into match tokens, longest
    first — a quoted name is the strongest signal."""
    quoted = re.findall(r"['\"]([^'\"]+)['\"]", resource_hint)
    bare = re.findall(r"[A-Za-z0-9_-]{3,}", resource_hint)
    seen: List[str] = []
    for tok in quoted + bare:
        if tok not in seen:
            seen.append(tok)
    return seen


def find_declaring_template(repo_root: Path, resource_hint: str) -> Optional[Path]:
    """The first template file (Bicep, then Terraform) that mentions any token of
    `resource_hint`, or `None`. Deterministic ordering (sorted paths)."""
    tokens = _hint_tokens(resource_hint)
    if not tokens:
        return None

    candidates: List[Path] = list(discover_bicep_files(repo_root))
    candidates += sorted(repo_root.rglob("*.tf"))

    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        # Prefer a quoted-name hit; fall back to any token.
        for tok in tokens:
            if re.search(rf"\b{re.escape(tok)}\b", text):
                return path
    return None


def is_declared(repo_root: Path, resource_hint: str) -> bool:
    return find_declaring_template(repo_root, resource_hint) is not None
