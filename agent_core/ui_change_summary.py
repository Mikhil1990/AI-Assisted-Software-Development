"""What a UI-touching diff changed, in a reviewer's terms (unit D17 Stage A, ADR 0110 §4).

The `ui_review` gate asks the UX Designer "does this look and behave as intended?" and,
until this module, answered it with `patch_data.matched_paths` — a list of repository
paths. That persona is non-technical by definition (docs/product/personas.md): a path list
tells them *that* something changed and gives them no way to see *what*. This derives two
things from the diff `cmd_build` already holds, both pure functions of it:

1. **The screens a change affects** (`summarise_screens`) — "the Approvals screen and
   Settings", instead of six file paths.
2. **The wording that changed** (`extract_text_changes`) — "'Reject' becomes 'Send back'".

Three properties this module exists to protect:

- **It never narrows `ui_touching`.** That module's rule is frozen and deliberately
  over-inclusive because it decides *whether a human reviews at all* (ADR 0109 §5). This
  one decides only *what that human is shown*, which is why it may be imprecise and why it
  lives here rather than as an edit there. It consumes `changed_paths_in_patch` and the
  already-matched paths; it adds no inference to the matching rule and must never be
  wired into `diff_is_ui_touching`.
- **It is deterministic and I/O-free.** No LLM, no scoring, no network, no filesystem —
  the same class of object as `ui_touching`'s own tables. A convention table a human can
  check against a path by hand.
- **It never guesses a pairing.** `extract_text_changes` pairs a removed literal with an
  added one *positionally within one hunk*, and only when the counts match. Unequal counts
  are reported as separate additions and removals rather than fuzzily matched — a wrong
  "X becomes Y" is worse than two honest lists.

Everything here is best-effort by contract (ADR 0110 §3): `summarise_ui_change` catches
its own failures and reports them, because a derivation bug must never block a merge.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from agent_core.ui_touching import changed_paths_in_patch

__all__ = [
    "SCREEN_DIR_SEGMENTS",
    "SHARED_DIR_SEGMENTS",
    "STYLE_DIR_SEGMENTS",
    "STYLE_SUFFIXES",
    "OTHER_SCREEN_LABEL",
    "SHARED_SCREEN_LABEL",
    "STYLE_SCREEN_LABEL",
    "TEST_SCREEN_LABEL",
    "screen_for_path",
    "summarise_screens",
    "extract_text_changes",
    "summarise_ui_change",
]

# A path through one of these names a screen after the file itself: `src/pages/Approvals.tsx`
# is the Approvals screen. Same conventions `ui_touching.UI_DIR_SEGMENTS` recognises, but a
# strict subset of them — these are the ones that mean "a whole screen", not "a piece of one".
SCREEN_DIR_SEGMENTS = ("pages", "views", "screens", "routes")

# A path through one of these is furniture reused across screens, not a screen of its own.
SHARED_DIR_SEGMENTS = ("components", "component", "widgets", "partials", "layouts")

# Styling: affects how things look everywhere rather than any one screen.
STYLE_DIR_SEGMENTS = ("styles", "css", "scss", "sass", "theme", "themes")
STYLE_SUFFIXES = (".css", ".scss", ".less", ".sass")

# A test file matches the frozen rule (it is a `.tsx` under `pages/`) and therefore stays
# in `matched_paths` — nothing here removes it. But presenting `Approvals.test.tsx` as
# "the Approvals test screen" is a lie about what the reviewer would be looking at, so
# tests get their own bucket. Grouping only: no path is dropped (ADR 0110 §2).
TEST_PATH_MARKERS = (".test.", ".spec.", "__tests__", "/tests/", "/test/")

SHARED_SCREEN_LABEL = "Parts shared across several screens"
STYLE_SCREEN_LABEL = "Styling and layout used across the product"
TEST_SCREEN_LABEL = "Tests covering the interface"
OTHER_SCREEN_LABEL = "Other parts of the interface"

# File stems that name a directory's entry point rather than the thing itself — the
# directory above is the meaningful name (`pages/Settings/index.tsx` is Settings).
_INDEX_STEMS = {"index", "main", "app", "route", "page", "view", "screen"}

_SPLIT_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|[-_. ]+")


def _humanise(stem: str) -> str:
    """`CloudGrantCard` / `cloud-grant-card` → `Cloud grant card`. Presentation only."""
    words = [w for w in _SPLIT_CAMEL.split(stem) if w]
    if not words:
        return stem
    # Sentence case, matching the SPA's own `copy.ts::humaniseKey`: "Run detail", never
    # "Run Detail". An all-caps word is an acronym and keeps its case.
    rendered = [words[0][:1].upper() + words[0][1:]]
    rendered += [w if w.isupper() else w.lower() for w in words[1:]]
    return " ".join(rendered)


def screen_for_path(path: str) -> str:
    """The screen a single changed path belongs to (ADR 0110 §4). Pure — no I/O.

    Deterministic and convention-based, in the style of `ui_touching`'s tables. A path that
    matches no convention gets `OTHER_SCREEN_LABEL` rather than an invented name: saying
    "other parts of the interface" is honest, and guessing is not.
    """
    normalised = (path or "").strip().replace("\\", "/")
    if not normalised:
        return OTHER_SCREEN_LABEL
    parts = [p for p in normalised.split("/") if p and p != "."]
    if not parts:
        return OTHER_SCREEN_LABEL
    filename = parts[-1]
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    lowered = [p.lower() for p in parts]
    probe = "/" + normalised.lower()

    if any(marker in probe for marker in TEST_PATH_MARKERS):
        return TEST_SCREEN_LABEL

    # Styling first: a `.css` under `pages/` is still styling, not a screen of its own.
    if filename.lower().endswith(STYLE_SUFFIXES) or any(p in STYLE_DIR_SEGMENTS for p in lowered[:-1]):
        return STYLE_SCREEN_LABEL

    for i, segment in enumerate(lowered[:-1]):
        if segment in SCREEN_DIR_SEGMENTS:
            # Everything below the screen directory names the screen. An entry-point stem
            # defers to the directory holding it (`pages/Settings/index.tsx` → Settings).
            below = parts[i + 1 :]
            if len(below) > 1 and stem.lower() in _INDEX_STEMS:
                return _humanise(below[-2])
            return _humanise(stem)

    if any(p in SHARED_DIR_SEGMENTS for p in lowered[:-1]):
        return SHARED_SCREEN_LABEL

    return OTHER_SCREEN_LABEL


def summarise_screens(ui_paths: List[str]) -> List[Dict[str, object]]:
    """Group already-matched UI paths by the screen each affects (ADR 0110 §4).

    Input is the paths `cmd_build` already computed with the frozen rule — this never
    re-decides which paths are UI-touching. Order of first appearance is preserved so the
    output is stable for the same diff. Every input path appears in exactly one group, so
    the grouping can be checked against `matched_paths` by counting.
    """
    grouped: Dict[str, List[str]] = {}
    for path in ui_paths or []:
        grouped.setdefault(screen_for_path(path), []).append(path)
    generic = (SHARED_SCREEN_LABEL, STYLE_SCREEN_LABEL, TEST_SCREEN_LABEL, OTHER_SCREEN_LABEL)
    ordered = [k for k in grouped if k not in generic] + [k for k in generic if k in grouped]
    return [{"screen": screen, "paths": grouped[screen]} for screen in ordered]


# A quoted literal. Deliberately not a language parser: a diff is text, and the only
# question here is "did some visible wording change", which does not need an AST.
_LITERAL_RE = re.compile(r"""(?P<q>["'`])(?P<body>(?:\\.|(?!(?P=q))[^\\])*)(?P=q)""")

# Anything matching these is code, not wording a person reads on a screen: import
# specifiers, paths, class names, keys, template expressions.
_CODE_SHAPED_RE = re.compile(r"^[\w./@\-]*$")


def _is_user_facing(text: str) -> bool:
    """Whether a string literal plausibly reaches a screen. Conservative on purpose: a
    missed sentence costs a less complete card, a false positive puts `flex-start` in
    front of a designer as though it were product copy."""
    t = text.strip()
    if len(t) < 3 or len(t) > 200:
        return False
    if not re.search(r"[A-Za-z]", t):
        return False
    if any(ch in t for ch in "${}<>()=;|\\"):
        return False
    if not t[:1].isalnum():
        # `:root`, `--font-sans`, `#fafafa` — a selector or token, never a sentence.
        return False
    # A class list ("btn btn-success", "step-icon warn") is lowercase tokens with a
    # hyphen or underscore in them; real lowercase copy ("not started") has neither.
    tokens = t.split()
    if not any(c.isupper() for c in t) and any("-" in w or "_" in w for w in tokens):
        return False
    if _CODE_SHAPED_RE.match(t):
        # `Approve` and `Settings` are code-shaped by this test but are real copy, so a
        # single capitalised word is kept; `flex-start`, `utf-8`, `../format` are not.
        if not (t[:1].isupper() and t.isalpha()):
            return False
    return True


# A literal inside a comment is prose *about* the code, not copy the product renders —
# the first run against a real diff surfaced "never chose" and "no attribute", both lifted
# out of explanatory comments.
_COMMENT_PREFIXES = ("//", "/*", "*", "#", "<!--")


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith(_COMMENT_PREFIXES)


def _literals(line: str) -> List[str]:
    if _is_comment(line):
        return []
    return [
        m.group("body")
        for m in _LITERAL_RE.finditer(line)
        if _is_user_facing(m.group("body"))
    ]


def extract_text_changes(patch: str) -> List[Dict[str, Optional[str]]]:
    """User-facing wording added, removed or replaced, per hunk (ADR 0110 §4). Pure.

    Pairing is **positional within one hunk and only when the counts match** — the k-th
    removed literal with the k-th added one. Unequal counts are reported as separate
    `before`-only and `after`-only entries. Nothing here does fuzzy matching: a confidently
    wrong "'Save' becomes 'Delete'" is worse than two honest lists.
    """
    changes: List[Dict[str, Optional[str]]] = []

    def flush(removed: List[str], added: List[str]) -> None:
        if removed and added and len(removed) == len(added):
            for before, after in zip(removed, added):
                if before != after:
                    changes.append({"before": before, "after": after})
        else:
            changes.extend({"before": r, "after": None} for r in removed)
            changes.extend({"before": None, "after": a} for a in added)

    removed: List[str] = []
    added: List[str] = []
    # Wording is read from markup and code, never from stylesheets: a `.css` hunk's
    # literals are font stacks and selectors ("Inter", "Segoe UI", ":root"), which are not
    # wording a reviewer can act on. The file still appears under "Styling and layout".
    in_style_file = False
    for line in (patch or "").splitlines():
        if line.startswith("diff --git"):
            flush(removed, added)
            removed, added = [], []
            paths = changed_paths_in_patch(line)
            in_style_file = bool(paths) and paths[0].lower().endswith(STYLE_SUFFIXES)
            continue
        if line.startswith("@@"):
            flush(removed, added)
            removed, added = [], []
            continue
        if line.startswith("---") or line.startswith("+++"):
            continue
        if in_style_file:
            continue
        if line.startswith("-"):
            removed.extend(_literals(line[1:]))
        elif line.startswith("+"):
            added.extend(_literals(line[1:]))
    flush(removed, added)

    # De-duplicate while preserving order — the same rename often appears in several hunks.
    seen = set()
    unique: List[Dict[str, Optional[str]]] = []
    for change in changes:
        key = (change["before"], change["after"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(change)
    return unique


# A card is evidence, not a report: past this many entries the list stops being readable
# and the reviewer should be looking at the PR. Presentation bound only — nothing is
# dropped from `matched_paths`, which stays complete.
MAX_TEXT_CHANGES = 25


def summarise_ui_change(patch: str, ui_paths: List[str]) -> Dict[str, object]:
    """Everything the `ui_review` card shows, derived from the diff (ADR 0110 §4).

    **Never raises** (ADR 0110 §3). On any failure it returns `{"capture_failed": True}`
    with the reason, so `cmd_build` opens the gate regardless: a derivation bug must never
    block a merge, and the reviewer is told capture failed rather than shown a silently
    thinner card.

    The result **attaches** to the approval beside `matched_paths` (ADR 0110 §2) and never
    replaces it — the frozen rule's output stays the record of why the gate opened.
    """
    try:
        text_changes = extract_text_changes(patch)
        return {
            "capture_failed": False,
            "screens": summarise_screens(ui_paths),
            "text_changes": text_changes[:MAX_TEXT_CHANGES],
            "text_changes_truncated": len(text_changes) > MAX_TEXT_CHANGES,
            "changed_file_count": len(changed_paths_in_patch(patch)),
        }
    except Exception as exc:  # noqa: BLE001 — fail-open is the contract, ADR 0110 §3
        return {"capture_failed": True, "capture_error": f"{type(exc).__name__}: {exc}"}
