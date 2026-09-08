"""The frozen, deterministic rule that marks a diff **UI-touching** (unit D17, ADR 0109 §5).

A diff is UI-touching if **any** of its changed paths has a UI file suffix or passes
through a conventional UI directory segment. `diff_is_ui_touching()` is the one predicate
`cmd_build` calls; it takes the paths the build already holds about its own diff and is a
pure string check — no network call, no ranking, no size cutoff.

**This list is deliberately over-inclusive, and the asymmetry is the whole design**
(ADR 0109 §5, spec phase-d/26 VD6):

- a false positive costs the UX Designer one click to approve something that did not need
  them;
- a false negative ships a UI change with **no** UX review at all, silently — the exact
  failure `docs/product/hitl-decision-model.md` row 6 exists to prevent.

So there is **no inference of any kind** — nothing derived, nothing weighed, no "unless it
is only a test file". Any narrowing is an ADR, not an edit here. This is the same class of
object as `agent_core.context.codebase_map_project.CODE_SUFFIXES` or
`agent_monitoring.packet_types.PACKET_TYPES` — a human-readable constant, greppable,
changed only by editing it, which is what keeps it outside ADR 0104 §1's prohibition on an
*agent deriving* a field that decides its own oversight.

A per-repo UI-path override is a **named deferral** (ADR 0109 §5 / VD7); its condition is
an org whose UI lives at paths this rule cannot match, or a real false-positive complaint.
"""
from __future__ import annotations

import re
from typing import Iterable, List

# UI file suffixes — a changed file with any of these is UI-touching on its own.
UI_SUFFIXES = (
    ".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".less", ".html",
)

# Conventional UI directory segments — a changed path that passes through any of these is
# UI-touching whatever its file suffix (a `.ts` view file, an `.svg` asset, a template).
# Intentionally broad (`frontend`, `assets`, `static`, `templates`): over-inclusive by
# design — see the module docstring.
UI_DIR_SEGMENTS = (
    "components", "component", "pages", "views", "layouts", "screens", "widgets",
    "styles", "css", "scss", "sass", "theme", "themes",
    "frontend", "webapp", "ui", "templates", "partials", "assets", "static", "public",
)

_DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_PLUS_RE = re.compile(r"^\+\+\+ b/(.+)$")


def changed_paths_in_patch(patch: str) -> List[str]:
    """Every changed file path named in a unified diff — deterministic, I/O-free. Reads
    `diff --git a/… b/…` headers, falling back to `+++ b/…` lines, the same text-parse
    approach `agent_core.cli.plan_build._derive_test_cases_from_patch` (unit D13) uses on
    the same `result.patch` string. Order preserved, duplicates removed."""
    paths: List[str] = []
    for line in (patch or "").splitlines():
        m = _DIFF_GIT_RE.match(line)
        if m:
            paths.append(m.group(2).strip())
            continue
        m = _PLUS_RE.match(line)
        if m and m.group(1).strip() != "/dev/null":
            paths.append(m.group(1).strip())
    return list(dict.fromkeys(p for p in paths if p))


def path_is_ui_touching(path: str) -> bool:
    """True if this one path is UI-touching (unit D17, ADR 0109 §5). Pure — no I/O."""
    p = (path or "").strip().replace("\\", "/").lower()
    if not p:
        return False
    if p.endswith(UI_SUFFIXES):
        return True
    return any(segment in UI_DIR_SEGMENTS for segment in p.split("/"))


def diff_is_ui_touching(changed_paths: Iterable[str]) -> bool:
    """True if **any** changed path is UI-touching (unit D17, ADR 0109 §5). Deterministic,
    order-independent, pure — a string check over a list, nothing more."""
    return any(path_is_ui_touching(p) for p in (changed_paths or ()))
