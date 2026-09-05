"""Level 1 — the feature-dispatch join (unit D8, ADR 0094 §1/§2, spec phase-d/17 `tasks/07`).

Deterministic platform logic, **not an agent** and **not level 2**: a pure join over
`product_blocks`, `product_seams`, `seam_consumers` and `block_realizations` for one
`product_id`, given a feature description. No `LLMClient`, no scoring, no clone, and —
the property that makes level 1 cheap and auditable — **it never reads a repository's
code index or a file path** (spec Review Notes 8 and 9). The brain orchestrates level 2;
it never performs it.

Contract:
- **Over-inclusive by design** (ADR 0094 §1). When the description maps ambiguously,
  return MORE blocks, not fewer — level 2 re-decides locally against each repo's own
  index. Every level-1 output carries ``over_inclusive: true``. An exact-but-wrong
  answer is the failure mode; an imprecise-but-complete one is the design.
- **`unknown` consumers degrade the answer** (ADR 0093 §5): a touched seam with an
  ``evidence='unknown'`` consumer carries ``unknown consumers — human check`` and never
  renders as "no consumers". The single implementation of that rule is
  ``db.list_seams_with_consumers``; this module carries its verdict through unchanged,
  into the hand-off as well.
- The gate this feeds (``POST /api/dossiers/{id}/level-1``) is **always opened** — there
  is no confidence branch, no auto-approve, no "simple feature" shortcut (ADR 0094 §2,
  spec Review Note 8). A human sits in every one.
"""

from __future__ import annotations

import re
from typing import List, Optional

from agent_monitoring import db

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MIN_TOKEN_LEN = 3
UNKNOWN_CONSUMERS_MESSAGE = "unknown consumers — human check"


def _tokens(text: str) -> set:
    return {t for t in _TOKEN_RE.findall((text or "").lower()) if len(t) >= _MIN_TOKEN_LEN}


def _block_matches(block: dict, tokens: set) -> bool:
    haystack = " ".join(
        str(block.get(k) or "") for k in ("block_key", "name", "purpose", "kind")
    ).lower()
    return any(tok in haystack for tok in tokens)


def _block_public(b: dict) -> dict:
    return {
        "block_key": b["block_key"],
        "name": b.get("name"),
        "purpose": b.get("purpose"),
        "kind": b.get("kind"),
        "owner_persona": b.get("owner_persona"),
        "describing_section": b.get("describing_section"),
    }


def _seam_public(s: dict) -> dict:
    return {
        "seam_key": s["seam_key"],
        "provider_block_key": s.get("provider_block_key"),
        "contract_kind": s.get("contract_kind"),
        "identifier": s.get("identifier"),
        "owner_persona": s.get("owner_persona"),
        "stability": s.get("stability"),
        "relationship": s.get("relationship"),
        "describing_section": s.get("describing_section"),
        # carried straight through from db.list_seams_with_consumers — the single
        # implementation of the unknown-consumer rule (ADR 0093 §5). Never recomputed.
        "consumers": [
            {"consumer_block_key": c["consumer_block_key"], "evidence": c["evidence"]}
            for c in s.get("consumers", [])
        ],
        "consumers_state": s.get("consumers_state"),
        "consumers_message": s.get("consumers_message"),
    }


def _realization_public(r: dict) -> dict:
    return {
        "repo_connection_id": r["repo_connection_id"],
        "block_key": r["block_key"],
        "path": r.get("path"),
        "source": r.get("source"),
    }


def _section_accountable_persona(arc42_section: str) -> Optional[str]:
    # Lazy import — the canonical map lives in api/_helpers.py (ADR 0092 §5); importing it
    # at module scope would pull the whole API helper module in whenever level_1 loads.
    from agent_monitoring.api._helpers import SECTION_ACCOUNTABLE_PERSONA

    return SECTION_ACCOUNTABLE_PERSONA.get(arc42_section)


def compute_level_1_dispatch(
    conn, org_id: str, product_id: str, feature_description: str
) -> dict:
    """The level-1 join — a pure function over the roster, bounded by block count.

    Returns the touched blocks, the touched seams (with the connections that realize
    them and each seam's contract + consumer state), the touched arc42 sections with
    their accountable persona, and the repo connections that must execute. Reads **no**
    codebase map and **no** repo file path.
    """
    blocks = db.list_product_blocks(conn, org_id, product_id)
    seams = db.list_seams_with_consumers(conn, org_id, product_id)
    realizations = db.list_block_realizations(conn, org_id, product_id)

    tokens = _tokens(feature_description)
    matched = {b["block_key"] for b in blocks if tokens and _block_matches(b, tokens)}

    if not matched:
        touched_keys = {b["block_key"] for b in blocks}
        note = (
            "the feature description matched no block by keyword — returning the full "
            "roster; level 2 filters it against each repo's own code index"
        )
    else:
        # Seam closure: pull in every block that provides or consumes a seam that a
        # matched block touches. Over-inclusive on purpose (ADR 0094 §1) — a seam's
        # other end is a repo level 2 may still need to hear about.
        touched_keys = set(matched)
        for s in seams:
            ends = {s.get("provider_block_key")} | {
                c["consumer_block_key"] for c in s.get("consumers", [])
            }
            if ends & matched:
                touched_keys |= {e for e in ends if e}
        note = (
            "matched by keyword, then expanded along seams to the blocks on the other "
            "end of every seam a matched block touches; level 2 re-decides locally"
        )

    touched_blocks = [b for b in blocks if b["block_key"] in touched_keys]
    touched_seams = [
        s
        for s in seams
        if s.get("provider_block_key") in touched_keys
        or any(c["consumer_block_key"] in touched_keys for c in s.get("consumers", []))
    ]
    touched_realizations = [r for r in realizations if r["block_key"] in touched_keys]

    section_keys = sorted(
        {b["describing_section"] for b in touched_blocks if b.get("describing_section")}
        | {s["describing_section"] for s in touched_seams if s.get("describing_section")}
    )
    sections = [
        {"arc42_section": k, "accountable_persona": _section_accountable_persona(k)}
        for k in section_keys
    ]
    repos = sorted({r["repo_connection_id"] for r in touched_realizations})
    unknown_consumer_seams = sorted(
        s["seam_key"] for s in touched_seams if s.get("consumers_state") == "unknown"
    )

    return {
        "product_id": product_id,
        "feature_description": feature_description,
        # Level 1 is over-inclusive by construction — this is a constant property of the
        # output, not a computed confidence (ADR 0094 §1, spec Review Note 8).
        "over_inclusive": True,
        "note": note,
        "blocks": [_block_public(b) for b in touched_blocks],
        "seams": [_seam_public(s) for s in touched_seams],
        "realizations": [_realization_public(r) for r in touched_realizations],
        "sections": sections,
        "repos": repos,
        "unknown_consumer_seams": unknown_consumer_seams,
    }


def dispatch_touches(dispatch: dict) -> List[dict]:
    """The `dossier_touches` rows a resolved level-1 gate writes — one per touched
    block, seam and section, in the `{target_type, target_key}` shape
    `db.add_dossier_touches` takes. Stamped `predicted` by the caller (ADR 0094 §2)."""
    out: List[dict] = []
    for b in dispatch.get("blocks", []):
        out.append({"target_type": "block", "target_key": b["block_key"]})
    for s in dispatch.get("seams", []):
        out.append({"target_type": "seam", "target_key": s["seam_key"]})
    for sec in dispatch.get("sections", []):
        out.append({"target_type": "section", "target_key": sec["arc42_section"]})
    return out


def build_repo_handoff(
    dispatch: dict, *, dossier_id: str, repo_connection_id: str, section_05_version: int
) -> dict:
    """The per-repo hand-off document (ADR 0094 §3) — cut **once** at level-1 approval
    and stored verbatim, never regenerated on read. Carries this repo's slice of the
    dispatch, the seam contracts it must honour with their owners and consumer states,
    and the `baseline_sections` version of `"05"` it was cut from.

    A seam with unknown consumers is included in **every** affected repo's hand-off and
    keeps its ``unknown consumers — human check`` marker (spec Review Note 3) — the fact
    is carried through, never flattened to "no consumers"."""
    repo_realizations = [
        r for r in dispatch.get("realizations", []) if r["repo_connection_id"] == repo_connection_id
    ]
    repo_block_keys = {r["block_key"] for r in repo_realizations}

    slice_blocks = []
    for b in dispatch.get("blocks", []):
        if b["block_key"] not in repo_block_keys:
            continue
        slice_blocks.append(
            {
                **b,
                "paths": sorted(
                    r["path"] for r in repo_realizations if r["block_key"] == b["block_key"] and r.get("path")
                ),
            }
        )

    seam_contracts = [
        s
        for s in dispatch.get("seams", [])
        if s.get("provider_block_key") in repo_block_keys
        or any(c["consumer_block_key"] in repo_block_keys for c in s.get("consumers", []))
        or s.get("consumers_state") == "unknown"
    ]

    return {
        "dossier_id": dossier_id,
        "repo_connection_id": repo_connection_id,
        "feature_description": dispatch.get("feature_description"),
        "over_inclusive": True,
        "note": dispatch.get("note"),
        "section_05_version": section_05_version,
        "slice": {"blocks": slice_blocks},
        "seam_contracts": seam_contracts,
        "unknown_consumer_seams": sorted(
            s["seam_key"] for s in seam_contracts if s.get("consumers_state") == "unknown"
        ),
    }
