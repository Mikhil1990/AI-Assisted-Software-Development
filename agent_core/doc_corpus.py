"""Which mirrored documents reach the product description and the onboarding interview.

The documentation mirror (unit D7, [ADR 0075]) stores every `docs/**`, `constitution/**`
and `incidents/**` file plus every top-level document, verbatim. Until ADR 0158 the
01/03/12 derivation read **one** slice of that — top-level `README*` — so a product whose
owner had written a product brief under `docs/` was described from a profile answer and a
missing README, and the interview then asked for facts the mirror already held.

This module is the deterministic selection that replaced the filter. It is pure: no
database, no clone, no I/O. The DB glue lives in
`agent_core.agents.product_import` and the clone-side glue in `agent_core.cli.onboard`,
so both feed the model the same corpus.

Two rules the whole module exists to hold:

- **Whole files, never a truncated one.** A document cut mid-sentence reads to the model
  as a complete one and is worse than an absent one.
- **The same stored state must produce the same selection, byte for byte** — the
  `input_digest` gate (ADR 0048 §2) is what stops every onboard redrafting the product
  description and re-staling every human signature (ADR 0135 § Context). That is why the
  model-ranked order of §`rank_with_model` is *cached against the document tree* by the
  caller rather than recomputed per run: an unchanged tree reuses the stored order
  verbatim, so an unchanged product still costs no model call.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

# The budget, in characters of document text (ADR 0158 §2).
#
# `baseline_deriver` drafts with a model configured at `max_tokens` 8000 for output
# (`config/local.json`, ADR 0119). 200k characters is roughly 50k tokens — about 40% of a
# 128k context window — which leaves the roster, the profile answers, the clarifications,
# the prompt itself and the reasoning trace comfortable room alongside the corpus.
#
# Two numbers rather than one because they answer different questions. The per-repo cap is
# fairness: without it a single 9.9 MB documentation tree takes the whole allowance and a
# small sibling repository's README never gets read. The product cap is safety: a per-repo
# cap alone has no ceiling, and N repositories x the cap overflows the window.
DOC_CORPUS_MAX_CHARS_PER_REPO = 120_000
DOC_CORPUS_MAX_CHARS_PRODUCT = 200_000

# How much of each document the ranking pass sees. Enough for a title and an opening
# paragraph — which is what tells a product brief from a changelog — and no more, because
# the whole point of ranking is to avoid sending the corpus twice.
RANK_SNIPPET_CHARS = 300

# Top-level names that describe the repository itself rather than one corner of it. Only
# a tie-break inside the deterministic fallback order, never a filter (that filter was the
# bug ADR 0158 fixes).
_SELF_DESCRIBING_PREFIXES = ("readme", "agents", "claude", "contributing", "changelog")


def doc_chars(files: Iterable[dict]) -> int:
    """Total characters of document text across `files`."""
    return sum(len(f.get("text") or "") for f in files)


def compute_tree_hash(files: Sequence[dict]) -> str:
    """A stable fingerprint of one connection's document tree, for caching a ranked order.

    Hashes each file's `content_hash` where the mirror already computed one (the
    `doc_mirror_files` column), falling back to a hash of the text for the clone-side
    caller that has no such column. Either way the same tree yields the same key and any
    edit, addition or deletion yields a different one — which is what makes a cached
    ranking safe to reuse without re-reading the corpus.
    """
    digest = hashlib.sha256()
    for path, marker in sorted(
        (
            (f.get("path") or ""),
            (f.get("content_hash") or hashlib.sha256((f.get("text") or "").encode("utf-8")).hexdigest()),
        )
        for f in files
    ):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(marker.encode("utf-8"))
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def _under_any(path: str, part_paths: Sequence[str]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in part_paths if p)


def _tier(path: str, part_paths: Sequence[str]) -> Tuple[int, int, int, str]:
    """The deterministic sort key: `(tier, depth, self-describing?, path)`.

    Tier 0 is anything under a part the owner ticked in the Product tree — their own
    statement of what this product is made of is the best ordering signal we hold, and it
    costs nothing (ADR 0158 §4). Then the repository's self-description at the root, then
    `docs/**` shallowest-first, then everything else.
    """
    depth = path.count("/")
    self_describing = 0 if path.split("/")[-1].lower().startswith(_SELF_DESCRIBING_PREFIXES) else 1
    if _under_any(path, part_paths):
        return (0, depth, self_describing, path)
    if depth == 0:
        return (1, depth, self_describing, path)
    if path.startswith("docs/"):
        return (2, depth, self_describing, path)
    return (3, depth, self_describing, path)


def fallback_order(files: Sequence[dict], part_paths: Sequence[str] = ()) -> List[str]:
    """The order used when nothing has been ranked — and when a ranking call fails.

    Deterministic by construction, so a product whose ranking pass is unavailable still
    derives a stable `input_digest` rather than a new one every run.
    """
    return [f["path"] for f in sorted(files, key=lambda f: _tier(f.get("path") or "", part_paths))]


def normalize_order(
    order: Optional[Sequence[str]],
    files: Sequence[dict],
    part_paths: Sequence[str] = (),
) -> List[str]:
    """`order` made into a total order over exactly the paths `files` holds.

    A ranking is advice about a tree that may since have changed, and a model may return
    a path that was never in the input. Paths that do not exist are dropped; paths the
    ranking never mentioned are appended in `fallback_order`. The result therefore always
    covers every file exactly once, whatever came back.
    """
    known = {f.get("path") or "" for f in files}
    out: List[str] = []
    seen = set()
    for path in order or ():
        if path in known and path not in seen:
            out.append(path)
            seen.add(path)
    out.extend(p for p in fallback_order(files, part_paths) if p not in seen)
    return out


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


_RANK_SYSTEM = """You are ordering a repository's documentation by how much it would help
someone write an accurate description of the product: what it is, who it is for, how it is
built, and what it talks to.

You are given a JSON list of documents, each with its `path` and the opening of its text.
Return the same paths, most useful first.

Rank higher: a product brief, an overview, an architecture or design document, a README
that actually describes the product, a specification of what it does.
Rank lower: changelogs, release notes, meeting or session logs, dated diaries, templates,
boilerplate, anything that records history rather than describing the product today.

Return one JSON object and nothing else, no code fence:

{"order": ["path/one", "path/two", ...]}

Every path you return must appear in the input. Do not invent paths, do not omit any, and
do not write commentary."""


def build_rank_request(files: Sequence[dict], part_paths: Sequence[str] = ()) -> str:
    """The user message for `rank_with_model` — paths plus an opening snippet each.

    Pre-sorted by `fallback_order`, so the ticked parts' documents are what the model sees
    first and the request itself is stable for an unchanged tree.
    """
    ordered = normalize_order(None, files, part_paths)
    by_path = {f.get("path") or "": f for f in files}
    payload = [
        {
            "path": path,
            "chars": len(by_path[path].get("text") or ""),
            "opening": (by_path[path].get("text") or "")[:RANK_SNIPPET_CHARS],
        }
        for path in ordered
    ]
    return json.dumps({"documents": payload}, ensure_ascii=False, separators=(",", ":"))


def rank_with_model(
    llm_client,
    files: Sequence[dict],
    part_paths: Sequence[str] = (),
) -> Optional[List[str]]:
    """A ranked path list, or `None` when the pass could not produce one.

    `None` is not an error the caller has to handle specially — it means "use
    `fallback_order`". The ranking is an optimisation over which *part* of an oversized
    corpus is read; a product must still derive without it, and without LLM credentials at
    all, because `_product_evidence` reads the same loader on paths that never draft.
    """
    if llm_client is None or not files:
        return None
    try:
        raw = llm_client.call(_RANK_SYSTEM, build_rank_request(files, part_paths))
    except Exception as exc:  # noqa: BLE001 - ranking is advisory; a failure falls back
        logger.warning("doc corpus: ranking call failed, using the deterministic order: %s", exc)
        return None
    if not raw or not raw.strip():
        logger.warning("doc corpus: ranking call returned nothing, using the deterministic order")
        return None
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    try:
        order = json.loads(candidate).get("order")
    except (ValueError, AttributeError):
        logger.warning("doc corpus: ranking call was not the expected JSON, using the deterministic order")
        return None
    if not isinstance(order, list):
        return None
    return [p for p in order if isinstance(p, str)]
