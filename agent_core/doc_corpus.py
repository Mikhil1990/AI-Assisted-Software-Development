"""Which mirrored documents reach the product description and the onboarding interview.

The documentation mirror (unit D7, [ADR 0075]) stores every `docs/**`, `constitution/**`
and `incidents/**` file plus every top-level document, verbatim. Until ADR 0158 the
01/03/12 derivation read **one** slice of that — top-level `README*` — so a product whose
owner had written a product brief under `docs/` was described from a profile answer and a
missing README, and the interview then asked for facts the mirror already held.

This module is the deterministic selection that replaced the filter. It is pure: no
database, no clone, no LLM client, no I/O. The DB glue lives in
`agent_core.agents.product_import` and the clone-side glue in `agent_core.cli.onboard`,
so both feed the model the same corpus.

Three rules the whole module exists to hold:

- **Whole files, never a truncated one.** A document cut mid-sentence reads to the model
  as a complete one and is worse than an absent one.
- **The same stored state must produce the same selection, byte for byte** — the
  `input_digest` gate (ADR 0048 §2) is what stops every onboard redrafting the product
  description and re-staling every human signature (ADR 0135 § Context). ADR 0158 first
  met this with a model-ranked order cached against the document tree; ADR 0161 retired
  the ranking and the cache with it, because `selection_order` below is a pure function of
  path strings and ticked parts — it needs nothing cached to stay stable.
- **`incidents/**` never reaches this corpus.** That prefix is §11's own loader
  (`_connection_incident_files`), whose digest must move independently (ADR 0136 §1).
  `selection_order` excludes it once, here, so neither caller has to filter separately.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Sequence, Tuple

logger = logging.getLogger(__name__)

# The budget, in characters of document text (ADR 0158 §2).
#
# **Not a context-window limit.** GLM-5.3-flash takes 1,040k tokens of context (Fireworks
# model page), so 200k characters (~50k tokens) is about 5% of it. The caps are a choice
# about focus, latency and per-run cost: all of this is re-sent for each of 01/03/12 on
# every redraft, and a product described from its best 50k tokens of documentation reads
# better than one described from 2.3 million. ADR 0158 first said "40% of a 128k window";
# that window figure was wrong and is corrected there. Raise the numbers on evidence that
# the cut is dropping documents that matter — nothing structural stops it.
#
# Two numbers rather than one because they answer different questions. The per-repo cap is
# fairness: without it a single 9.9 MB documentation tree takes the whole allowance and a
# small sibling repository's README never gets read. The product cap bounds the total: a
# per-repo cap alone grows without limit as repositories are added.
DOC_CORPUS_MAX_CHARS_PER_REPO = 120_000
DOC_CORPUS_MAX_CHARS_PRODUCT = 200_000

# Root-level names that describe the repository itself rather than one corner of it — the
# tier-1 priority order (ADR 0161 §2). README always sorts first; a repository with both
# `AGENTS.md` and `CONTRIBUTING.md` sorts `AGENTS.md` first because it comes first here.
_TIER1_PREFIXES = ("readme", "agents", "claude", "contributing", "changelog")

# Sibling definition: `product_import._INCIDENTS_PREFIX`. Duplicated rather than imported
# so this module stays a pure leaf with no dependency on `product_import`.
_INCIDENTS_PREFIX = "incidents/"


def doc_chars(files: Iterable[dict]) -> int:
    """Total characters of document text across `files`."""
    return sum(len(f.get("text") or "") for f in files)


def _under_any(path: str, part_paths: Sequence[str]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in part_paths if p)


def _tier(path: str, part_paths: Sequence[str]) -> Tuple[int, int, int, str]:
    """The deterministic sort key: `(tier, depth, tier1-priority, path)` (ADR 0161 §2).

    Tier 0 is anything under a part the owner ticked in the Product tree — their own
    statement of what this product is made of is the best ordering signal we hold, and it
    costs nothing (ADR 0158 §4). Tier 1 is *only* root-level files matching one of
    `_TIER1_PREFIXES`, in that priority order. Tier 2 is `docs/**`, shallowest first. Tier
    3 is everything else, including every other root-level file.
    """
    depth = path.count("/")
    if depth == 0:
        name = path.lower()
        for priority, prefix in enumerate(_TIER1_PREFIXES):
            if name.startswith(prefix):
                return (1, priority, 0, path)
    if _under_any(path, part_paths):
        return (0, depth, 0, path)
    if path.startswith("docs/"):
        return (2, depth, 0, path)
    return (3, depth, 0, path)


def selection_order(files: Sequence[dict], part_paths: Sequence[str] = ()) -> List[str]:
    """The one, deterministic document order (ADR 0161).

    Excludes `incidents/**` — that corpus belongs to §11 alone. Deterministic by
    construction, so the same stored state always yields the same `input_digest`.
    """
    candidates = [f for f in files if not (f.get("path") or "").startswith(_INCIDENTS_PREFIX)]
    return [f["path"] for f in sorted(candidates, key=lambda f: _tier(f.get("path") or "", part_paths))]


def select_under_budget(
    files: Sequence[dict],
    order: Sequence[str],
    budget: int,
) -> Tuple[List[dict], List[str]]:
    """`(kept, omitted_paths)` — whole files taken in `order` until the next would not fit.

    Deliberately *not* "stop at the first file that does not fit": a single oversized
    document early in the order would otherwise discard the whole tail behind it. A file
    that does not fit is skipped and the next one is tried, so the budget is filled.
    `kept` comes back in `order`, not in path order — the caller sorts for emission, but
    the product-wide pass needs rank position.
    """
    by_path = {f.get("path") or "": f for f in files}
    kept: List[dict] = []
    omitted: List[str] = []
    used = 0
    for path in order:
        entry = by_path.get(path)
        if entry is None:
            continue
        size = len(entry.get("text") or "")
        if used + size > budget:
            omitted.append(path)
            continue
        kept.append(entry)
        used += size
    return kept, omitted


def apply_product_budget(
    per_connection: Sequence[Tuple[Any, List[dict]]],
    budget: int = DOC_CORPUS_MAX_CHARS_PRODUCT,
) -> Dict[Any, Tuple[List[dict], List[str]]]:
    """Trim the union of every connection's already-per-repo-capped selection to `budget`.

    Round-robin by rank position — every repository's first-ranked document, then every
    repository's second, and so on. A five-repository product therefore cannot have its
    fifth repository's README pushed out by its first repository's forty-third design
    note, which is exactly what a straight concatenation would do.

    Returns `{key: (kept, newly_omitted_paths)}`, both keyed by the caller's own handle.
    """
    kept: Dict[Any, List[dict]] = {key: [] for key, _ in per_connection}
    dropped: Dict[Any, List[str]] = {key: [] for key, _ in per_connection}
    used = 0
    depth = 0
    longest = max((len(files) for _, files in per_connection), default=0)
    while depth < longest:
        for key, files in per_connection:
            if depth >= len(files):
                continue
            entry = files[depth]
            size = len(entry.get("text") or "")
            if used + size > budget:
                dropped[key].append(entry.get("path") or "")
                continue
            kept[key].append(entry)
            used += size
        depth += 1
    return {key: (kept[key], dropped[key]) for key, _ in per_connection}
