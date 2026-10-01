"""The ordered, conflict-stopping first import that populates the product roster
(unit D8, spec phase-d/17 `tasks/04`, ADR 0095 §2, ADR 0093).

Sequences the existing, **unmodified** `RepoOnboarder.run` (`agent_core.agents.
onboarding`) once per repository named in the org's `parts` ontology answer (unit U3,
ADR 0140 §1 — `repositories` before it, migrated forward by `0055`), in
the role-derived order (`agent_core.ontology.import_order.derive_repo_import_order`) —
a **suggestion** the caller may override outright, never validated against. `run()`
already returns the repo's freshly materialized `codebase_map` in its result, so the
per-repo block/seam proposal is derived from that in-memory map right after the call —
no second read of it, no read of any other repo's map (Review Note 9).

**No auto-matching.** A proposed block whose identity (`kind`/`name`/`owner_persona`)
conflicts with an already-stored block of the same key halts the import before writing
anything for that repository and returns generated options plus the full existing block
list (Review Note 4; ADR 0093 rejected alternatives) — never a match heuristic of any kind.

**Stateless across calls.** There is no new table for import state (this task's
migration budget is spent on `tasks/03`): the suggested order, the order actually used,
and any conflict are all computed fresh and returned in the response. Resuming after a
conflict means calling again with `resolutions` filled in for the reported `block_key`s
— nothing about a prior call is remembered server-side.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from agent_core.repo_docs import part_summary
from agent_monitoring import db as monitoring_db

logger = logging.getLogger(__name__)

_ROLE_TO_KIND = {
    "backend": "service",
    "database": "datastore",
    "frontend": "app",
    "deploy": "infra",
    "docs": "docs",
    "tests": "test",
    "config": "config",
    "other": "service",
}

# The sentinel `seam_consumers.consumer_block_key` for a seam whose real consumers this
# level-1-only derivation cannot see (ADR 0093 §5) — never omitted, never zero rows,
# which would silently read as "no consumers" (the headline risk).
UNKNOWN_CONSUMER_KEY = "unknown"

_BLOCK_IDENTITY_FIELDS = ("kind", "name", "owner_persona")
_BLOCK_ALL_FIELDS = (*_BLOCK_IDENTITY_FIELDS, "purpose", "describing_section")
_BLOCK_RESOLUTION_OPTIONS = ("keep_existing", "take_proposed", "merge", "new_block")


def slugify_repo_url(url: str) -> str:
    """A stable, deterministic `block_key` from a repo URL — re-running the import over
    the same URL always proposes the same key, which is what makes idempotence and
    conflict-detection-by-identity possible without matching on anything approximate."""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    path = (parsed.path or url).strip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    slug = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")
    if not slug:
        slug = re.sub(r"[^a-z0-9]+", "-", url.lower()).strip("-") or "repo"
    return slug


def propose_block(url: str, role: str) -> Dict[str, Any]:
    """One block per repository, at "one deployable thing" grain (ADR 0093 §2) — this
    first import does not attempt finer-grained decomposition; a human refines it later
    through the roster's own read/write routes (`tasks/03`)."""
    block_key = slugify_repo_url(url)
    name = block_key.rsplit("-", 1)[-1] or block_key
    return {
        "block_key": block_key,
        "name": name,
        "purpose": f"Realizes the {role} repository at {url}.",
        "kind": _ROLE_TO_KIND.get(role, "service"),
        "owner_persona": None,
        "describing_section": "05",
    }


def propose_seams(block_key: str, codebase_map: Optional[dict]) -> List[Dict[str, Any]]:
    """One seam per HTTP endpoint this repository's own codebase map reports — the only
    evidence available at level 1 without reading a second repository's index (Review
    Note 9). Consumers are never derivable here, so every seam this returns gets an
    `unknown` consumer row, not zero rows (ADR 0093 §5)."""
    seams = []
    for ep in (codebase_map or {}).get("endpoints") or []:
        route = ep.get("route") or ep.get("path") or ""
        if not route:
            continue
        method = (ep.get("method") or "GET").upper()
        seams.append({
            "seam_key": f"{block_key}:{method}:{route}",
            "provider_block_key": block_key,
            "contract_kind": "http",
            "identifier": f"{method} {route}",
            "owner_persona": None,
            "stability": None,
            "relationship": None,
            "describing_section": "05",
        })
    return seams


def propose_part_block(url: str, path: str, role: str, summary: Optional[str] = None) -> Dict[str, Any]:
    """One block per **part** — a repository, or one folder inside it (ADR 0159).

    The `propose_block` sibling, at the grain the owner actually works in. `propose_block`
    is one block per repository (ADR 0093 §2) and is still what the ordered
    `import-product` run writes; this is what `understand-product` derives from the parts
    tree, where a part carries a `path` and "android" and "backend" inside one repository
    are two different things rather than one lump.

    `block_key` is the repository slug plus the path slug, so it is stable across runs the
    way `slugify_repo_url` alone is, and two parts of one repository cannot collide.

    `summary` is the part's folder page's "what it does" line from the repo docs (ADR 0233
    §3); without one, `purpose` is the template sentence.
    """
    repo_slug = slugify_repo_url(url)
    path = (path or "").strip().strip("/")
    if not path:
        return propose_block(url, role)
    path_slug = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "part"
    return {
        "block_key": f"{repo_slug}--{path_slug}",
        "name": path.rsplit("/", 1)[-1] or repo_slug,
        "purpose": summary or f"Realizes the {role} part at `{path}` of the repository at {url}.",
        "kind": _ROLE_TO_KIND.get(role, "service"),
        "owner_persona": None,
        "describing_section": "05",
    }


def sync_roster_from_parts(conn, org_id: str, product_id: str) -> dict:
    """Write the product's blocks and realizations from the confirmed parts tree, DB-side
    and with **no model call** (ADR 0159).

    The gap this closes: onboarding a repository through the Product tab produced no
    machine-readable model of the product at all. The owner's parts selection was stored
    as a `product_profile_answers.parts` row and reached §03 as the phrase "two identified
    parts", while `product_blocks`, `product_seams`, `block_realizations` and
    `seam_consumers` all stayed empty — because the only writer was `import_repo_proposal`,
    behind `import-product`, which re-onboards every repository from scratch.

    Everything needed is already stored: the parts answer names each part's repository and
    path, and `repo_connections` gives the connection to realize it against. Nothing here
    clones, indexes or drafts.

    **Nested labels fold** (spec phase-b/91 VD5, ADR 0244 §4): within one repository a
    part whose path has a labelled proper ancestor writes no block and no realization —
    the outer part's block covers it; it is reported as `folded: [{path, into}]`.

    **Routes become seams** (spec phase-b/91 VD6, ADR 0244 §3, superseding ADR 0159 §3):
    after the blocks, each connection's *verified* `route` links in its repo docs
    (`"<METHOD> <path>"` + the handler file) become one seam each, provided by the block
    of the longest ticked path holding the handler file, with one `unknown` consumer row
    (ADR 0093 §5 — never zero rows). Nothing is ever deleted here; a seam already stored
    with a different provider is left and reported. Reported as `seams_written`,
    `seams_skipped`, `seam_conflicts`.

    **A human's edit wins.** A stored block whose identity (`kind`/`name`/`owner_persona`)
    differs from the proposal is left exactly as it is rather than overwritten or raised
    as a conflict — unlike `import_repo_proposal`, this runs unattended inside an onboard,
    where there is nobody to resolve a halt. Idempotent: an unchanged parts tree writes
    nothing.
    """
    blocks_written = 0
    realizations_written = 0
    by_url = {
        (c.get("remote_url") or ""): c
        for c in monitoring_db.list_repo_connections(conn, org_id)
    }
    answer = _repositories_answer(conn, org_id, product_id)
    labelled: Dict[str, List[str]] = {}
    for item in answer:
        labelled.setdefault(item.get("url") or "", []).append(_part_root(item.get("path")))
    folded: List[dict] = []
    outer_parts: List[tuple] = []  # (connection, path, block_key) of every part that wrote a block

    for item in answer:
        url = item.get("url") or ""
        connection = by_url.get(url)
        if connection is None:
            # A part naming a repository nobody has connected yet: it is a real part of
            # the product, but there is nothing to realize it against. Skipped rather than
            # written as a block with no realization, which would read as a part the
            # platform has looked at.
            continue
        part_path, part_role = item.get("path") or "", item.get("role") or "other"
        outer = _outermost_ancestor(_part_root(part_path), labelled[url])
        if outer is not None:  # VD5: the outer part's block covers it
            folded.append({"path": _part_root(part_path) or ".", "into": outer or "."})
            continue
        described = part_summary(conn, org_id, connection["id"], part_path)
        proposed = propose_part_block(url, part_path, part_role, described[0] if described else None)
        key = proposed["block_key"]
        outer_parts.append((connection, _part_root(part_path), key))
        existing = monitoring_db.get_product_block(conn, org_id, product_id, key)
        if existing is None:
            monitoring_db.upsert_product_block(conn, org_id, product_id, **proposed)
            blocks_written += 1
        elif not _block_conflict(existing, proposed):
            # VD14: a stored `purpose` is ours to replace only when it is the template
            # sentence, the folder page's summary, or the summary before its last rewrite;
            # anything else is a person's edit and stays.
            ours = {propose_part_block(url, part_path, part_role)["purpose"], *(described or ())}
            if existing.get("purpose") and existing["purpose"] not in ours:
                proposed = {**proposed, "purpose": existing["purpose"]}
            if not _block_unchanged(existing, proposed):
                monitoring_db.upsert_product_block(conn, org_id, product_id, **proposed)
                blocks_written += 1

        realization_path = (item.get("path") or "").strip().strip("/") or "."
        already = any(
            r["repo_connection_id"] == connection["id"]
            and r["path"] == realization_path
            and r["source"] == "structural"
            for r in monitoring_db.list_block_realizations(conn, org_id, product_id, block_keys=[key])
        )
        if not already:
            monitoring_db.upsert_block_realization(
                conn, org_id, product_id,
                repo_connection_id=connection["id"], block_key=key,
                path=realization_path, source="structural",
            )
            realizations_written += 1

    seams = _sync_route_seams(conn, org_id, product_id, outer_parts)
    return {"blocks_written": blocks_written, "realizations_written": realizations_written,
            "folded": folded, **seams}


def roster_discard_counts(conn, org_id: str, product_id: str) -> dict:
    """What "Start fresh" would throw away (spec phase-b/91 VD9): `edited_descriptions` — stored blocks
    whose `purpose` is not one of ours (the template sentence or a folder page's summary, VD14) —
    `declared_callers` — `seam_consumers` rows a person confirmed — and `parts` in the parts answer.
    No model, no write."""
    by_url = {(c.get("remote_url") or ""): c for c in monitoring_db.list_repo_connections(conn, org_id)}
    answer = _repositories_answer(conn, org_id, product_id)
    ours: Dict[str, set] = {}
    for item in answer:
        url, part_path, role = item.get("url") or "", item.get("path") or "", item.get("role") or "other"
        proposed = propose_part_block(url, part_path, role)
        keep = ours.setdefault(proposed["block_key"], {proposed["purpose"]})
        connection = by_url.get(url)
        described = part_summary(conn, org_id, connection["id"], part_path) if connection else None
        keep.update(described or ())
    edited = sum(
        1 for b in monitoring_db.list_product_blocks(conn, org_id, product_id)
        if b.get("purpose") and b["purpose"] not in ours.get(b["block_key"], ())
    )
    declared = sum(
        1 for seam in monitoring_db.list_seams_with_consumers(conn, org_id, product_id)
        for c in seam["consumers"] if c["evidence"] == "declared"
    )
    return {"edited_descriptions": edited, "declared_callers": declared, "parts": len(answer)}


def _part_root(path: Optional[str]) -> str:
    """A part's path as a segment string; the whole repository is `""`."""
    p = (path or "").strip().strip("/")
    return "" if p == "." else p


def _outermost_ancestor(path: str, labelled: List[str]) -> Optional[str]:
    """The shortest labelled path that is a proper ancestor of `path` (segment-wise; the repository
    root `""` is an ancestor of everything), else None."""
    ancestors = [q for q in set(labelled) if q != path and (q == "" or path.startswith(q + "/"))]
    return min(ancestors, key=lambda q: (q.count("/") + 1 if q else 0, q)) if ancestors else None


def _sync_route_seams(conn, org_id: str, product_id: str, outer_parts: List[tuple]) -> dict:
    """VD6: one seam per verified `route` link of each connection, provided by the block of the longest
    ticked path holding the link's handler file, each with an `unknown` consumer unless a `declared` or
    `derived` one exists. Upserts only what is new or changed; deletes nothing."""
    written, consumers_written = 0, 0
    skipped: List[str] = []
    conflicts: List[dict] = []
    by_connection: Dict[str, List[tuple]] = {}
    for connection, path, key in outer_parts:
        by_connection.setdefault(connection["id"], []).append((path, key))
    seen = set()
    for connection_id, parts in by_connection.items():
        for link in monitoring_db.list_repo_docs_links(conn, org_id, connection_id):
            if link["target_kind"] != "route" or link["status"] != "verified":
                continue
            name = (link.get("target_name") or "").split(None, 1)
            if len(name) != 2 or not name[0].isalpha():
                skipped.append(f"{link.get('target_name') or link['target_path']} — no method (an older link)")
                continue
            method, route = name[0].upper(), name[1]
            handler = link.get("target_path") or ""
            matching = [(p, k) for p, k in parts if p == "" or handler == p or handler.startswith(p + "/")]
            if not handler or not matching:
                skipped.append(f"{method} {route} — no ticked part holds {handler or 'its handler file'}")
                continue
            provider = max(matching, key=lambda pk: (pk[0].count("/") + 1 if pk[0] else 0))[1]
            seam_key = f"{provider}:{method}:{route}"
            if seam_key in seen:
                continue
            seen.add(seam_key)
            existing = monitoring_db.get_product_seam(conn, org_id, product_id, seam_key)
            if existing is not None and existing["provider_block_key"] != provider:
                conflicts.append({"seam_key": seam_key, "stored_provider": existing["provider_block_key"],
                                  "proposed_provider": provider})
                continue
            if existing is None:
                monitoring_db.upsert_product_seam(
                    conn, org_id, product_id, seam_key=seam_key, provider_block_key=provider,
                    contract_kind="http", identifier=f"{method} {route}", describing_section="05")
                written += 1
            rows = monitoring_db.list_seam_consumers(conn, org_id, product_id, seam_key)
            if not any(r["evidence"] in ("declared", "derived") or r["consumer_block_key"] == UNKNOWN_CONSUMER_KEY for r in rows):
                monitoring_db.upsert_seam_consumer(
                    conn, org_id, product_id, seam_key=seam_key,
                    consumer_block_key=UNKNOWN_CONSUMER_KEY, evidence="unknown")
                consumers_written += 1
    return {"seams_written": written, "seam_consumers_written": consumers_written,
            "seams_skipped": skipped, "seam_conflicts": conflicts}


def _block_conflict(existing: dict, proposed: dict) -> bool:
    return any(existing.get(f) != proposed.get(f) for f in _BLOCK_IDENTITY_FIELDS)


def _block_unchanged(existing: dict, proposed: dict) -> bool:
    return all(existing.get(f) == proposed.get(f) for f in _BLOCK_ALL_FIELDS)


def _block_conflict_row(existing: dict, proposed: dict, *, error: Optional[str] = None) -> dict:
    row = {
        "kind": "block",
        "block_key": proposed["block_key"],
        "existing": existing,
        "proposed": proposed,
        "options": list(_BLOCK_RESOLUTION_OPTIONS),
    }
    if error:
        row["error"] = error
    return row


class ImportConflict(Exception):
    """Raised to halt the import for one repository before anything is written for it.
    `conflicts` is always non-empty."""

    def __init__(self, conflicts: List[dict]):
        self.conflicts = conflicts
        super().__init__("import halted on a roster conflict")


def import_repo_proposal(
    conn,
    org_id: str,
    product_id: str,
    *,
    repo_connection_id: str,
    url: str,
    role: str,
    codebase_map: Optional[dict],
    resolutions: Optional[Dict[str, dict]] = None,
) -> dict:
    """Derive and write one repository's block/seam/realization proposal against the
    roster tables (`tasks/03`). Writes nothing and raises `ImportConflict` when the
    proposed block's identity conflicts with an already-stored block of the same key
    and no resolution was supplied for it."""
    resolutions = resolutions or {}
    proposed_block = propose_block(url, role)
    proposed_key = proposed_block["block_key"]
    existing_block = monitoring_db.get_product_block(conn, org_id, product_id, proposed_key)

    effective_key = proposed_key
    block_written = False

    if existing_block is None:
        monitoring_db.upsert_product_block(conn, org_id, product_id, **proposed_block)
        block_written = True
    elif _block_conflict(existing_block, proposed_block):
        resolution = resolutions.get(proposed_key)
        if resolution is None:
            raise ImportConflict([_block_conflict_row(existing_block, proposed_block)])
        action = resolution.get("action")
        if action == "take_proposed":
            monitoring_db.upsert_product_block(conn, org_id, product_id, **proposed_block)
            block_written = True
        elif action == "keep_existing":
            pass  # realizations/seams still land on `proposed_key`; the existing row is untouched
        elif action in ("merge", "new_block"):
            target = resolution.get("target_block_key")
            if not target:
                raise ImportConflict([_block_conflict_row(
                    existing_block, proposed_block,
                    error=f"resolution {action!r} requires target_block_key",
                )])
            effective_key = target
            if action == "new_block" and monitoring_db.get_product_block(conn, org_id, product_id, target) is None:
                monitoring_db.upsert_product_block(conn, org_id, product_id, **{**proposed_block, "block_key": target})
                block_written = True
        else:
            raise ImportConflict([_block_conflict_row(
                existing_block, proposed_block, error=f"unrecognized resolution action {action!r}",
            )])
    elif not _block_unchanged(existing_block, proposed_block):
        monitoring_db.upsert_product_block(conn, org_id, product_id, **proposed_block)
        block_written = True

    # Realization: the whole repository as the block's one root path. Idempotent — an
    # unchanged repo re-writes nothing (Evaluation Criteria: zero writes on a re-run).
    realizations = monitoring_db.list_block_realizations(conn, org_id, product_id, block_keys=[effective_key])
    already_realized = any(
        r["repo_connection_id"] == repo_connection_id and r["path"] == "." and r["source"] == "structural"
        for r in realizations
    )
    if not already_realized:
        monitoring_db.upsert_block_realization(
            conn, org_id, product_id,
            repo_connection_id=repo_connection_id, block_key=effective_key, path=".", source="structural",
        )

    seams_written = 0
    for seam in propose_seams(effective_key, codebase_map):
        existing_seam = monitoring_db.get_product_seam(conn, org_id, product_id, seam["seam_key"])
        if existing_seam is not None and existing_seam["provider_block_key"] != seam["provider_block_key"]:
            raise ImportConflict([{
                "kind": "seam",
                "seam_key": seam["seam_key"],
                "existing": existing_seam,
                "proposed": seam,
                "options": ["keep_existing", "take_proposed"],
            }])
        seam_unchanged = existing_seam is not None and all(
            existing_seam.get(f) == v for f, v in seam.items()
        )
        if not seam_unchanged:
            monitoring_db.upsert_product_seam(conn, org_id, product_id, **seam)
            seams_written += 1
        consumers = monitoring_db.list_seam_consumers(conn, org_id, product_id, seam["seam_key"])
        has_unknown_marker = any(
            c["consumer_block_key"] == UNKNOWN_CONSUMER_KEY and c["evidence"] == "unknown" for c in consumers
        )
        if not has_unknown_marker:
            monitoring_db.upsert_seam_consumer(
                conn, org_id, product_id,
                seam_key=seam["seam_key"], consumer_block_key=UNKNOWN_CONSUMER_KEY, evidence="unknown",
            )

    return {
        "block_key": effective_key,
        "block_written": block_written,
        "seams_proposed": len(propose_seams(effective_key, codebase_map)),
        "seams_written": seams_written,
    }


def _find_or_create_repo_connection(conn, org_id: str, url: str) -> dict:
    for connection in monitoring_db.list_repo_connections(conn, org_id):
        if connection["remote_url"] == url:
            return connection
    connection_id = str(uuid.uuid4())
    monitoring_db.create_repo_connection(
        conn, connection_id, org_id,
        provider="generic", remote_url=url, default_branch=None,
        cache_mode="customer_vpc", cache_config=None,
    )
    return monitoring_db.get_repo_connection(conn, org_id, connection_id)


def _default_onboard_repo(conn, org_id: str) -> Callable[[str, str], dict]:
    """The real per-repository step: find-or-create its `repo_connections` row, then run
    the existing, unmodified `RepoOnboarder.run` (Existing System Fit — this module
    sequences it, never replaces it). Returns the connection id and the codebase map
    `run()` already hands back, so the proposal is derived without a second read."""

    def onboard(url: str, role: str) -> dict:
        from agent_core.agents.onboarding import RepoOnboarder

        connection = _find_or_create_repo_connection(conn, org_id, url)
        result = RepoOnboarder().run(repo_url=url, scan_root="src")
        return {"connection_id": connection["id"], "codebase_map": result.get("codebase_map") or {}}

    return onboard


def _repositories_answer(conn, org_id: str, product_id: str) -> List[dict]:
    """The `parts` ontology answer's confirmed items, projected to the `{url, path, role,
    build_command, test_command}` shape this module's `url`-keyed matching
    (`suggested_urls`/`by_url`/`resolve_seeded_commands`) has always used — mirrors
    `agent_core.ontology.loader.compute_completeness`'s own rule that a `produced_by ==
    "auto"` row is a detected-but-unconfirmed proposal, not a real answer (Review Note 4
    there): the import must not run against a repo list nobody has confirmed.

    Unit U3 (ADR 0140 §1, spec phase-b/41): `repositories` was replaced by `parts` in
    v3 (`repo_url`/`path`/`role`/`build_command`/`test_command` per item, `path` new).
    Migration `0055` moved every stored `repositories` answer to `parts` and every
    profile to `ontology_version=3`, and the AI-led interview (`tasks/03`) writes only
    `parts` — so `parts` is the one answer key this function reads. `path` is
    carried through rather than dropped (ADR 0159 — it is what gives a block its folder
    grain, and what ranks that part's documents first, ADR 0158 §4); `run_product_import`
    and `resolve_seeded_commands` ignore it and stay repository-keyed. A
    part with no `repo_url` is skipped, the same as a `repositories` item with no `url`
    always was."""
    for row in monitoring_db.get_profile_answers(conn, org_id, product_id):
        if row["field_key"] != "parts" or row.get("produced_by") == "auto":
            continue
        value_json = row.get("value_json")
        if value_json is None:
            continue
        try:
            value = json.loads(value_json)
        except (TypeError, ValueError):
            continue
        if not isinstance(value, list):
            continue
        return [
            {
                "url": item.get("repo_url"),
                "path": (item.get("path") or "").strip().strip("/"),
                "role": item.get("role"),
                "build_command": item.get("build_command"),
                "test_command": item.get("test_command"),
            }
            for item in value
            if isinstance(item, dict) and item.get("repo_url")
        ]
    return []


def _part_paths_by_url(conn, org_id: str, product_id: str) -> Dict[str, List[str]]:
    """`{repo_url: [ticked sub-path, ...]}` from the confirmed `parts` answer.

    The owner's own statement of what their product is made of, used to order that
    repository's documents (ADR 0158 §4): a document under a part they ticked outranks
    one that is not. A part covering the whole repository contributes no path — it
    prefers nothing over anything, which is correct.
    """
    out: Dict[str, List[str]] = {}
    for item in _repositories_answer(conn, org_id, product_id):
        if item.get("path"):
            out.setdefault(item["url"], []).append(item["path"])
    return {url: sorted(set(paths)) for url, paths in out.items()}


def run_product_import(
    conn,
    org_id: str,
    product_id: str,
    *,
    order: Optional[List[str]] = None,
    resolutions: Optional[Dict[str, dict]] = None,
    onboard_repo: Optional[Callable[[str, str], dict]] = None,
) -> dict:
    """The ordered, conflict-stopping first import (unit D8, ADR 0095 §2). `onboard_repo`
    is `(url, role) -> {"connection_id", "codebase_map"}`; the default runs a real
    `RepoOnboarder.run`, tests inject a fake that skips the network entirely.

    Computed fresh on every call — nothing about a prior call is remembered here.
    `order`, when given, is honoured **verbatim**, never validated against the
    suggestion (ADR 0095 §2 — a human may always reorder). A conflict halts before the
    next repository starts; repositories already imported earlier in this same call keep
    their writes."""
    from agent_core.ontology.import_order import derive_repo_import_order

    if monitoring_db.get_product_profile(conn, org_id, product_id) is None:
        raise LookupError(f"product profile {product_id!r} not found for org {org_id!r}")

    repositories = _repositories_answer(conn, org_id, product_id)
    suggested = derive_repo_import_order(repositories)
    suggested_urls = [r.get("url") for r in suggested]
    by_url = {r.get("url"): r for r in repositories}
    used_urls = list(order) if order else list(suggested_urls)

    onboard = onboard_repo or _default_onboard_repo(conn, org_id)

    repo_results: List[dict] = []
    conflicts: List[dict] = []
    for url in used_urls:
        item = by_url.get(url)
        if item is None:
            repo_results.append({"url": url, "status": "skipped_unknown_repository"})
            continue
        role = item.get("role") or "other"
        try:
            onboarded = onboard(url, role)
        except Exception as exc:  # noqa: BLE001 - a clone/index failure halts, never corrupts the roster
            logger.warning("product import: onboarding %s failed: %s", url, exc)
            repo_results.append({"url": url, "role": role, "status": "onboard_failed", "error": str(exc)})
            break
        try:
            result = import_repo_proposal(
                conn, org_id, product_id,
                repo_connection_id=onboarded["connection_id"], url=url, role=role,
                codebase_map=onboarded.get("codebase_map"), resolutions=resolutions,
            )
        except ImportConflict as exc:
            conflicts.extend(exc.conflicts)
            repo_results.append({"url": url, "role": role, "status": "conflict"})
            break
        repo_results.append({"url": url, "role": role, "status": "imported", **result})

    out = {
        "product_id": product_id,
        "suggested_order": suggested_urls,
        "used_order": used_urls,
        "order_matches_suggested": used_urls == suggested_urls,
        "repos": repo_results,
        "conflicts": conflicts,
    }
    if conflicts:
        out["existing_blocks"] = monitoring_db.list_product_blocks(conn, org_id, product_id)
    elif repo_results and all(r["status"] in ("imported", "skipped_unknown_repository") for r in repo_results):
        _maybe_derive_section_05(conn, org_id, product_id)
        # unit G4 / ADR 0135 §2: the product description (01/03/12) is derived **once**,
        # here, after the whole import — not once per repository inside `RepoOnboarder`.
        # Not swallowed the way §05 is: its missing-credential failure is the hard-fail
        # that moved off the clone with it (Review Note 4), and one failure for the
        # product is what ADR 0135's consequences record.
        out["product_sections"] = derive_product_sections_from_inputs(conn, org_id, product_id)
    return out


def _maybe_derive_section_05(conn, org_id: str, product_id: str) -> None:
    """§05 is derived once, after the import completes — never per repository
    (`tasks/04` Step 6). Best-effort: a missing LLM credential or any transport failure
    is logged and swallowed so it never fails an otherwise-clean import."""
    try:
        derive_section_05_from_roster(conn, org_id, product_id)
    except Exception as exc:  # noqa: BLE001 - best-effort, never fails the import
        logger.warning("product import: §05 derivation failed for product %s: %s", product_id, exc)


def _load_roster(conn, org_id: str, product_id: str) -> dict:
    """The block/seam/realization roster in the shape `assemble_input_document("05", …)`
    expects — seams already carry their joined `consumers` list via
    `list_seams_with_consumers` (the single implementation of the unknown-consumer rule,
    `tasks/03`).

    Each realization is resolved from its stored `repo_connection_id` to that connection's
    `(remote_url, scan_root)` (ADR 0143 §4). The UUID stays on the row for the projection's
    other readers, but §05's input document keys on the resolved pair: a delete + re-add
    re-mints the UUID and re-derives the realization, which used to move §05's digest — and
    §01/03/12's, since they embed §05's projection. A realization whose connection no longer
    resolves contributes empty strings rather than raising; the cascade delete should make
    that unreachable, and a dangling row is no reason to refuse to draft.
    """
    repos = {
        c["id"]: c for c in monitoring_db.list_repo_connections(conn, org_id) if c.get("id")
    }
    realizations = []
    for r in monitoring_db.list_block_realizations(conn, org_id, product_id):
        connection = repos.get(r.get("repo_connection_id")) or {}
        realizations.append(
            {
                **r,
                "remote_url": connection.get("remote_url"),
                "scan_root": connection.get("scan_root"),
            }
        )
    return {
        "blocks": monitoring_db.list_product_blocks(conn, org_id, product_id),
        "seams": monitoring_db.list_seams_with_consumers(conn, org_id, product_id),
        "realizations": realizations,
    }


def _connection_doc_files(
    conn, org_id: str, repo_connection_id: str, part_paths: Optional[List[str]] = None
) -> tuple:
    """`(files, omitted_paths)` — this connection's mirrored documentation, whole files
    only, under the per-repo budget (ADR 0158 §1/§2), in the fixed order (ADR 0161 §2).

    **Every** mirrored row is a candidate, which is the change ADR 0158 records. Until it,
    this kept only top-level `README*` — so a `CLAUDE.md` (top-level, wrong name) and
    every `docs/*.md` (has a `/`) were dropped, and a product whose owner had written a
    7,736-character product brief under `docs/` was described from a profile answer and
    the sentence "the repository has no README".

    Returns `([], [])` — never a missing entry — for a connection that mirrored nothing
    (spec phase-d/28 Review Note 3: omission reads to the model as "this repository does
    not exist", which is the multi-repo failure that spec exists to fix).
    """
    files = [
        {
            "path": row.get("file_path") or "",
            "text": row.get("text") or "",
        }
        for row in monitoring_db.get_doc_mirror_files(conn, org_id, repo_connection_id)
    ]
    return select_doc_corpus(files, part_paths or [])


def select_doc_corpus(files: List[dict], part_paths: List[str]) -> tuple:
    """The per-repo half of the budget, shared by the DB-side loader and the clone-side
    interview evidence so the two can never feed the model different corpora (ADR 0161 §5
    — with one accepted asymmetry: only the DB-side product-wide pass then applies
    `apply_product_budget`; this per-repo half is all a single-repository caller ever
    needs).

    The order is always `doc_corpus.selection_order` — a pure function of path strings
    and ticked parts, so a repository whose documents fit under budget costs nothing
    beyond a sort, and one that doesn't costs nothing more than trimming the same order.
    """
    from agent_core import doc_corpus

    order = doc_corpus.selection_order(files, part_paths)
    omitted: List[str] = []
    if doc_corpus.doc_chars(files) > doc_corpus.DOC_CORPUS_MAX_CHARS_PER_REPO:
        files, omitted = doc_corpus.select_under_budget(
            files, order, doc_corpus.DOC_CORPUS_MAX_CHARS_PER_REPO
        )
        order = [f["path"] for f in files]
    by_path = {f["path"]: f for f in files}
    return [{"path": p, "text": by_path[p]["text"]} for p in order if p in by_path], omitted


# The `doc_mirror_files.file_path` prefix that counts as a repository's incident
# postmortem corpus for the product-scoped §11 input document (ADR 0136 §1). `incidents`
# is one of `docs_bridge.DEFAULT_DOC_ROOTS`, so D7 already mirrors every repository's
# `incidents/**` verbatim on every onboard — nothing here collects, walks or clones
# (spec Review Note 4: this is emphatically *not* `IncidentLearningAgent`, which reads
# the clone and filters to one PR's modified files).
#
# A path prefix, not a basename test: `discover_doc_mirror_files` stores
# `path.relative_to(clone_dir).as_posix()`, so an incident postmortem is any mirrored row
# under `incidents/`, at any depth.
_INCIDENTS_PREFIX = "incidents/"


def _connection_incident_files(conn, org_id: str, repo_connection_id: str) -> List[Dict[str, Any]]:
    """The `incidents/**` rows the D7 mirror holds for one connection (ADR 0075), sorted
    by path — the `_connection_doc_files` sibling, one level down.

    Deliberately a second small explicit loader rather than a parameterized one shared
    with `_connection_doc_files` (`tasks/01` ⚠️): the scopes differ (everything under
    `incidents/` vs. the whole mirrored corpus under a budget) and the two digests must be
    able to move independently — a changed document must not redraft §11, and a new
    postmortem must not redraft 01/03/12. ADR 0158 widened the 01/03/12 side and
    deliberately left this one exactly as it was: §11 reads its whole incident corpus,
    uncapped and unranked, because a postmortem set is bounded by nature.

    Returns `[]` — never a missing entry — for a connection that mirrored no incidents
    (spec Review Note 2: omission reads to the model as "this repository does not exist").
    """
    out = []
    for row in monitoring_db.get_doc_mirror_files(conn, org_id, repo_connection_id):
        path = row.get("file_path") or ""
        if not path.startswith(_INCIDENTS_PREFIX):
            continue
        out.append({"path": path, "text": row.get("text") or ""})
    return sorted(out, key=lambda f: f["path"])


def _load_product_incident_inputs(conn, org_id: str, product_id: str) -> dict:
    """The product's stored inputs for section 11, in the shape `assemble_input_document`
    expects (ADR 0136 §1) — the `_load_product_inputs` sibling, and nothing else's.

    One product-scoped source, and it is not a working tree: every repo connection in the
    org paired with the `incidents/**` files D7 has mirrored for it — **the whole corpus,
    never filtered to one PR's modified files** (VD2). The roster, the profile answers and
    the documentation 01/03/12 read are deliberately absent: §11 is a standing risk
    and technical-debt list drawn from postmortems, and folding the product description
    into it would make an unrelated documentation change bump §11's version.

    The reliability digest is **not** here and must not be added however product-scoped it
    now looks (VD3, ADR 0073 stands): it attaches to the §11 ratification gate. Two
    independently-cadenced triggers must not both be able to bump one section's version.

    Every collection is sorted by a stable key here, at the loader, so the caller cannot
    forget: `list_repo_connections` orders by `created_at DESC`, which would otherwise move
    the input digest whenever any connection is added or removed — the whole bug arriving
    by another route (spec Review Note 1). The key is `(remote_url, scan_root)` via
    `baseline_deriver._repo_identity`, never `repo_connection_id` (ADR 0143) — the same bug
    arriving by a third route, a delete + re-add.
    """
    # Lazy, like every other `baseline_deriver` use here: the module pulls in the LLM
    # client stack, and this loader runs on paths that never draft.
    from agent_core.baseline_deriver import _repo_identity

    connections = []
    for c in monitoring_db.list_repo_connections(conn, org_id):
        connection_id = c.get("id")
        connections.append(
            {
                "repo_connection_id": connection_id,
                "remote_url": c.get("remote_url"),
                "scan_root": c.get("scan_root"),
                "incident_files": _connection_incident_files(conn, org_id, connection_id),
            }
        )
    connections.sort(key=lambda c: _repo_identity(c, "incident_files"))
    return {"connections": connections}


def _load_product_inputs(conn, org_id: str, product_id: str) -> dict:
    """The product's stored inputs for sections 01/03/12, in the shape
    `assemble_input_document` expects (ADR 0135 §1) — the `_load_roster` sibling.

    Four product-scoped sources, none of them a working tree (ADR 0135 §1/§2): the
    roster (`_load_roster`), every repo connection in the org with its **mirrored
    documentation** under the ADR 0158 budget (widened from top-level `README*` alone —
    see `_connection_doc_files`), the org's product profile answers, and (unit U3, ADR 0140 §2/§4)
    every answered non-fact `product_questions` row — the AI-led interview's
    "Clarifications". Nothing here reads a clone, and nothing here reads a codebase
    map — the map is deliberately not stored hosted-side (ADR 0015; migration
    `0026_org_runtime_config`), which is the constraint ADR 0135 §4 accepts rather than
    works around.

    Every collection is sorted by a stable key here, at the loader, so the caller cannot
    forget: `list_repo_connections` orders by `created_at DESC`, which would otherwise
    move the input digest whenever a connection is added or removed (Review Note 2). A
    repository's key is `(remote_url, scan_root)` — `baseline_deriver._repo_identity`,
    the same one the document uses — never `repo_connection_id`, which is re-minted on
    every delete + re-add (ADR 0143). The UUID stays in the returned shape for
    `cli.onboard.run_understanding`, which reads this loader's output rather than the
    input document; it simply never reaches the digest.
    """
    # Lazy, like every other `baseline_deriver` use here: the module pulls in the LLM
    # client stack, and this loader runs on paths that never draft.
    from agent_core.baseline_deriver import _repo_identity

    from agent_core import doc_corpus

    part_paths = _part_paths_by_url(conn, org_id, product_id)
    connections = []
    for c in monitoring_db.list_repo_connections(conn, org_id):
        connection_id = c.get("id")
        files, omitted = _connection_doc_files(
            conn, org_id, connection_id, part_paths.get(c.get("remote_url") or "", [])
        )
        connections.append(
            {
                "repo_connection_id": connection_id,
                "remote_url": c.get("remote_url"),
                "scan_root": c.get("scan_root"),
                "doc_files": files,
                "omitted_doc_paths": omitted,
            }
        )

    # The product-wide half of the budget (ADR 0158 §2). Round-robin by rank position, so
    # one repository's forty-third design note can never push out another repository's
    # README — which is exactly what a straight concatenation under one cap would do.
    trimmed = doc_corpus.apply_product_budget(
        [(c["repo_connection_id"], c["doc_files"]) for c in connections]
    )
    for c in connections:
        kept, dropped = trimmed[c["repo_connection_id"]]
        c["doc_files"] = kept
        c["omitted_doc_paths"] = sorted(set(c["omitted_doc_paths"]) | set(dropped))

    connections.sort(key=lambda c: _repo_identity(c, "doc_files"))

    profile = monitoring_db.get_product_profile(conn, org_id, product_id)
    from agent_core.ontology import load_ontology

    ontology = load_ontology(version=profile["ontology_version"]) if profile else load_ontology()
    valid_keys = {f.key for f in ontology.all_fields()}

    answers = {}
    for a in monitoring_db.get_profile_answers(conn, org_id, product_id):
        key = a.get("field_key")
        # ADR 0137 §4 (kept, ADR 0140 §1): a question a later ontology version drops —
        # `persona_owners` chief among them — stops reaching drafting the same way any
        # other dropped key does, with no special case per field. The row stays in the
        # database; it is simply not in this profile's own version's field set.
        if not key or key not in valid_keys:
            continue
        raw = a.get("value_json")
        try:
            answers[key] = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            answers[key] = raw

    clarifications = [
        {"question": q["question"], "answer": q.get("answer_option") or q.get("answer_text")}
        for q in monitoring_db.list_product_questions(conn, org_id, product_id, status="answered")
        if not q.get("fact_key")
    ]

    return {
        "roster": _load_roster(conn, org_id, product_id),
        "connections": connections,
        "profile_answers": answers,
        "clarifications": clarifications,
    }


def _baseline_deriver_llm_client():
    """The `LLMClient` §05 drafting uses — the same per-agent config seam onboarding's
    01/03/12 derivation loads (`load_config(…, agent="baseline_deriver")`). Raises with a
    clear message when no credential is configured; `_maybe_derive_section_05` treats that
    as best-effort, `derive_section_05_from_roster`'s other callers may not."""
    from pathlib import Path

    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    config = load_config(Path.cwd(), agent="baseline_deriver")
    if not config_has_credentials(config):
        raise RuntimeError(
            "no LLM API key in environment or config — §05 derivation needs a model "
            "(ADR 0048 §4)"
        )
    return build_llm_client(config)


def _record_pass_telemetry(conn, org_id: str, section: str, passes: list) -> None:
    """One `model_pass_telemetry` row per model call a derivation made (ADR 0169 §5) —
    fail-open: telemetry never breaks a derivation."""
    for receipt in passes:
        try:
            monitoring_db.record_model_pass_telemetry(conn, tenant_id=org_id, **receipt)
        except Exception as exc:  # noqa: BLE001 - telemetry never breaks a derivation
            logger.warning("§%s pass telemetry not recorded: %s", section, exc)
            try:
                conn.rollback()  # Postgres: an aborted insert would poison the upsert after it
            except Exception:  # noqa: BLE001
                pass


def derive_section_05_from_roster(
    conn,
    org_id: str,
    product_id: str,
    *,
    llm_client=None,
) -> dict:
    """Draft arc42 §05 from the product roster through the **unmodified** ADR 0048 input
    gate (unit D8, ADR 0092 §4), DB-direct.

    1. assemble the roster input document (`assemble_input_document("05", roster=…)`)
    2. compute its `input_digest` (`compute_input_digest`, `"05"`'s `prompt_version`)
    3. if the stored `baseline_sections` row for `("05", product_id)` already carries that
       digest → **skip**: no LLM call, no write, `version` untouched
    4. otherwise draft with `BaselineDeriver(llm_client)` and `upsert_baseline_section`
       (product-scoped since `tasks/01`), then run D3's **unmodified**
       `recompute_section_staleness` exactly as `api_ingest_baseline_section` does — a
       moved block bumps `"05"`'s version and stales whoever signed it, with no second
       staleness path (ADR 0092 §3).

    Callers: the ordered import (`_maybe_derive_section_05`, at the end) and — from
    `tasks/08` — the `seam_change` resolve path. Both run hosted-worker-side with a live
    connection, which is passed in; this never opens its own.
    """
    from agent_core.baseline_deriver import (
        BaselineDeriver,
        PRODUCED_BY,
        assemble_input_document,
        compute_input_digest,
        load_section_prompt,
    )

    roster = _load_roster(conn, org_id, product_id)
    doc = assemble_input_document("05", roster=roster)
    _sys, _user, prompt_version = load_section_prompt("05")
    digest = compute_input_digest("05", doc, prompt_version)

    existing = monitoring_db.get_baseline_section(conn, org_id, product_id, "05")
    if existing is not None and existing.get("input_digest") == digest:
        return {"arc42_section": "05", "input_digest": digest, "skipped": True}

    # Planned against the stored §05 and applied by code, like every section (ADR 0170).
    deriver = BaselineDeriver(
        llm_client or _baseline_deriver_llm_client(),
        repair_client=_baseline_ops_repair_client(),
    )
    derived = deriver.derive("05", doc, prior_text=existing["text"] if existing else None)
    _record_pass_telemetry(conn, org_id, "05", derived.passes)
    if derived.text is None:
        # ADR 0169 §4: nothing is written — not even the digest, so the next run retries.
        return {
            "arc42_section": "05",
            "input_digest": digest,
            "skipped": True,
            "reason": "draft_unusable",
        }
    prior_version = existing["version"] if existing else 0
    row = monitoring_db.upsert_baseline_section(
        conn,
        org_id,
        id=str(uuid.uuid4()),
        product_id=product_id,
        arc42_section="05",
        text=derived.text,
        produced_by=PRODUCED_BY["05"],
        input_digest=digest,
    )
    if row["version"] > prior_version:
        try:
            from agent_monitoring.staleness import recompute_section_staleness

            # `recompute_section_staleness` is unmodified (ADR 0092 §3): its
            # `repo_connection_id` keyword is the scoping key passed straight to
            # `get_baseline_section`, which is `product_id`-keyed since `tasks/01`.
            recompute_section_staleness(
                conn,
                org_id,
                repo_connection_id=product_id,
                arc42_section="05",
                current_version=row["version"],
            )
        except Exception as exc:  # noqa: BLE001 - surfaced-not-enforced, never fatal
            logger.warning("§05 staleness recompute skipped for product %s: %s", product_id, exc)
    return {
        "arc42_section": "05",
        "input_digest": digest,
        "version": row["version"],
        "skipped": False,
    }


# The three arc42 sections that are product-scoped *descriptions* and are therefore
# derived from the product's stored inputs (unit G4, ADR 0135 §1). Sections 11 and 10
# carry dossier-run evidence and are deliberately **not** here — same structural
# mismatch, different cause and different fix, recorded as gap G4b (ADR 0135 §5).
PRODUCT_DESCRIPTION_SECTIONS = ("01", "03", "12")


def _product_baseline_llm_client():
    """The `LLMClient` the 01/03/12 derivation drafts with — and the **hard-fail** that
    moved here out of onboarding's deleted per-clone baseline step when the
    derivation left the clone with it (ADR 0135 §2 consequences, spec phase-d/28 Review
    Note 4).

    Deliberately not `_baseline_deriver_llm_client`, which is §05's: that one exists to be
    swallowed by `_maybe_derive_section_05`, and reusing it here would read as though this
    failure were best-effort too. It is not. A green run with a silently empty product
    description is the worse state (phase-d/10 Verified Decision D11), and the credential
    requirement is what ADR 0135 moved rather than removed — it is now a single failure
    for the product instead of one per repository.
    """
    from pathlib import Path

    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    config = load_config(Path.cwd(), agent="baseline_deriver")
    if not config_has_credentials(config):
        raise RuntimeError(
            "LLM API key not found in environment or config files — deriving the "
            "product's baseline sections (arc42 01/03/12 and 11) requires a model "
            "(ADR 0048 §4)"
        )
    return build_llm_client(config)


def _baseline_ops_repair_client():
    """The class-C `baseline_ops_repair` client (ADR 0169 §3), or `None` when no
    credential resolves for it — the repair tier is then skipped, never fatal."""
    from pathlib import Path

    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    try:
        config = load_config(Path.cwd(), agent="baseline_ops_repair")
        return build_llm_client(config) if config_has_credentials(config) else None
    except Exception as exc:  # noqa: BLE001 - an optional tier; its absence is logged
        logger.warning("baseline repair client unavailable, repair tier skipped: %s", exc)
        return None


_FIELD_LINE = r"^\s*(?:\*\*)?%s(?:\*\*)?\s*:(?:\*\*)?\s*(.*\S)\s*$"
_DECISION_CAP = 300


def _decision_entry(title_fallback: str, text: str, record: str) -> str:
    """One §09 entry (spec phase-b/86 VD1): the record's title, status, date, one-line
    decision and a link to where it lives. Read from the text by rule — nothing is inferred."""
    lines = (text or "").splitlines()
    title = next((l[2:].strip() for l in lines if l.startswith("# ") and l[2:].strip()), "") or title_fallback

    def field(name: str) -> str:
        for l in lines:
            m = re.match(_FIELD_LINE % name, l, re.I)
            if m:
                return m.group(1).strip()
        return "not stated"

    decision = "not stated"
    if record.startswith("decisions/request-"):  # our repo-ADR page: its own `- Decided:` rows
        decided = [" ".join(m.group(1).split()) for l in lines if (m := re.match(r"^- Decided: (.*\S)\s*$", l))]
        if decided:
            decision = "; ".join(decided)[:_DECISION_CAP]
    else:
        for i, l in enumerate(lines):
            if l.lstrip().startswith("#") and "decision" in l.lower():
                for nxt in lines[i + 1:]:
                    if nxt.strip() and not nxt.lstrip().startswith("#"):
                        decision = " ".join(nxt.split())[:_DECISION_CAP]
                        break
                break
    return (f"## {title}\n- Status: {field('status')}\n- Date: {field('date')}\n"
            f"- Decision: {decision}\n- Record: {record}")


def derive_section_09(conn, org_id: str, product_id: str) -> dict:
    """Write §09 from the records that exist, by code — no model, no prompt (ADR 0154 §1,
    ADR 0237 §2, spec phase-b/86 VD1). Two sources: the customer's own decision records in the
    doc mirror (`repo_docs._decision_records`, imported, one rule) and our repo-ADR pages
    (`repo_docs_pages` keys `decisions/request-*`). No record anywhere → no row is written and
    none is deleted. The input digest is the rendered text's, so an unchanged list costs no version."""
    import hashlib

    from agent_core.repo_docs import _decision_records

    ordered = sorted(
        monitoring_db.list_repo_connections(conn, org_id),
        key=lambda c: (c.get("remote_url") or "", c.get("scan_root") or "", c["id"]),
    )
    customer, ours = [], []
    for c in ordered:
        files = {f["file_path"]: f for f in monitoring_db.get_doc_mirror_files(conn, org_id, c["id"])}
        for path in _decision_records(list(files)):
            customer.append(_decision_entry(path.rsplit("/", 1)[-1], files[path].get("text") or "", path))
        for page in monitoring_db.list_repo_docs_pages(conn, org_id, c["id"]):
            if page["page_key"].startswith("decisions/request-"):
                body = monitoring_db.get_repo_docs_page(conn, org_id, c["id"], page["page_key"])["body_md"]
                ours.append(_decision_entry(page["page_key"], body or "", page["page_key"]))
    entries = customer + ours
    if not entries:
        return {"arc42_section": "09", "written": False, "reason": "no decision records"}
    text = "\n\n".join(entries) + "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    prior = monitoring_db.get_baseline_section(conn, org_id, product_id, "09")
    row = monitoring_db.upsert_baseline_section(
        conn, org_id, id=str(uuid.uuid4()), product_id=product_id, arc42_section="09",
        text=text, produced_by="decision_records", input_digest=digest,
    )
    if row["version"] > (prior["version"] if prior else 0):
        try:
            from agent_monitoring.staleness import recompute_section_staleness

            recompute_section_staleness(
                conn, org_id, repo_connection_id=product_id, arc42_section="09",
                current_version=row["version"],
            )
        except Exception as exc:  # noqa: BLE001 - surfaced-not-enforced, never fatal (as `_derive_one`)
            logger.warning("§09 staleness recompute skipped for product %s: %s", product_id, exc)
    return {"arc42_section": "09", "written": True, "version": row["version"], "records": len(entries)}


def derive_product_sections_from_inputs(
    conn,
    org_id: str,
    product_id: str,
    *,
    llm_client=None,
    repair_client=None,
) -> dict:
    """Draft arc42 §01, §03, §12 **and §11** from the product's **stored** inputs,
    DB-direct (unit G4, ADR 0135 §1/§2/§3; unit G4b, ADR 0136 §1) — the
    `derive_section_05_from_roster` sibling, in its shape, reusing every function it
    reuses **unmodified** (VD4).

    Two input documents, one derivation path. 01/03/12 read the product description's
    inputs (`_load_product_inputs`: roster + mirrored READMEs + profile answers); §11
    reads the product's incident corpus (`_load_product_incident_inputs`: every repo
    connection paired with its mirrored `incidents/**`), loaded separately and only when
    it is needed. Both then go through the same `_derive_one` tail — one LLM client
    resolved once, one skip/upsert/staleness rule. There is deliberately **no second
    entry point** for §11 (ADR 0136 VD1/VD4).

    §11 was, until gap G4b, derived once per dossier open from that PR's Change Impact
    report and the incidents matched to its modified files, while the gate compared it
    against a product-scoped digest — so two dossiers in one repository were enough for it
    never to match, and every open redrafted §11 and staled the Tech Lead's signature
    (ADR 0136 § Context). §10's dossier derivation is deleted outright in the same change
    and gets no replacement here (ADR 0136 §2, VD5): it is hand-authored through
    `POST /api/baseline/sections` (ADR 0076 §1). **Do not add a §10 branch below.**

    Per section, exactly §05's four steps:

    1. assemble the product input document (`assemble_input_document(section,
       roster=…, connections=…, profile_answers=…)` for 01/03/12, filled by
       `_load_product_inputs`; `assemble_input_document("11", incident_connections=…)`
       for §11, filled by `_load_product_incident_inputs`)
    2. compute its `input_digest` (`compute_input_digest`, that section's `prompt_version`)
    3. if the stored `baseline_sections` row for `(section, product_id)` already carries
       that digest → **skip**: no LLM call, no write, `version` untouched. This is the
       whole point of the unit: before ADR 0135 the digest was stored at product scope and
       computed at repository scope, so it could never match once a second repository
       existed, and every onboard or re-index redrafted all three sections and staled every
       signature (spec Review Note 1).
    4. otherwise draft with `BaselineDeriver` and `upsert_baseline_section`, then run D3's
       **unmodified** `recompute_section_staleness` when `version` actually moved.

    **One path, always, including a single-repository org** (VD3): a lone repository's
    product goes through exactly this function, with a one-block roster and a one-README
    mirror. There is no per-clone path kept "for the simple case".

    §11 has one extra skip the description sections do not: a product whose every
    connection mirrored **no** `incidents/**` file derives no §11 row at all — reported as
    `reason="empty_corpus"`, distinct from `reason="digest_matched"` (ADR 0136
    § Consequences, spec Review Note 3). A truthful absence beats a drafted "no known
    risks".

    The LLM client is resolved **once, up front** — so a missing credential raises before
    any section is looked at, exactly as the removed onboarding derivation did rather than
    part-way through. Callers: `run_product_import` (the ordered import) and
    `cli/onboard.py::cmd_onboard_repo` (a lone onboard and a re-index, which are the same
    `onboard-repo` invocation). Both run hosted-worker-side with a live connection, which
    is passed in; this never opens its own.
    """
    from agent_core.baseline_deriver import (
        BaselineDeriver,
        PRODUCED_BY,
        assemble_input_document,
        compute_input_digest,
        load_section_prompt,
    )

    inputs = _load_product_inputs(conn, org_id, product_id)
    deriver = BaselineDeriver(
        llm_client or _product_baseline_llm_client(),
        repair_client=repair_client or _baseline_ops_repair_client(),
    )

    def _derive_one(section: str, doc: dict) -> dict:
        """Steps 2-4 for one section — the shared tail (ADR 0136 §1: §11 reuses these
        four steps *unmodified*, which means literally the same code, not a copy of it)."""
        _sys, _user, prompt_version = load_section_prompt(section)
        digest = compute_input_digest(section, doc, prompt_version)

        existing = monitoring_db.get_baseline_section(conn, org_id, product_id, section)
        if existing is not None and existing.get("input_digest") == digest:
            return {
                "arc42_section": section,
                "input_digest": digest,
                "skipped": True,
                "reason": "digest_matched",
            }

        # Every section plans a change list against the stored text (ADR 0169, ADR 0170).
        # The stored text is an applier input only — the digest above is still computed from `doc` alone.
        derived = deriver.derive(section, doc, prior_text=existing["text"] if existing else None)
        _record_pass_telemetry(conn, org_id, section, derived.passes)
        if derived.text is None:
            # ADR 0169 §4: nothing is written — not even the digest, so the next run retries.
            return {
                "arc42_section": section,
                "input_digest": digest,
                "skipped": True,
                "reason": "draft_unusable",
            }
        prior_version = existing["version"] if existing else 0
        row = monitoring_db.upsert_baseline_section(
            conn,
            org_id,
            id=str(uuid.uuid4()),
            product_id=product_id,
            arc42_section=section,
            text=derived.text,
            produced_by=PRODUCED_BY[section],
            input_digest=digest,
        )
        if row["version"] > prior_version:
            try:
                from agent_monitoring.staleness import recompute_section_staleness

                # Unmodified (VD4), and called exactly as `derive_section_05_from_roster`
                # calls it: `repo_connection_id` is the scoping key passed straight to
                # `get_baseline_section`, which is `product_id`-keyed.
                recompute_section_staleness(
                    conn,
                    org_id,
                    repo_connection_id=product_id,
                    arc42_section=section,
                    current_version=row["version"],
                )
            except Exception as exc:  # noqa: BLE001 - surfaced-not-enforced, never fatal
                logger.warning(
                    "§%s staleness recompute skipped for product %s: %s", section, product_id, exc
                )
        return {
            "arc42_section": section,
            "input_digest": digest,
            "version": row["version"],
            "skipped": False,
        }

    sections = [
        _derive_one(
            section,
            assemble_input_document(
                section,
                roster=inputs["roster"],
                connections=inputs["connections"],
                profile_answers=inputs["profile_answers"],
                clarifications=inputs["clarifications"],
            ),
        )
        for section in PRODUCT_DESCRIPTION_SECTIONS
    ]

    # §11 — the risk and technical-debt section (gap G4b, ADR 0136 §1). A clearly named
    # second block rather than a fourth entry in `PRODUCT_DESCRIPTION_SECTIONS`, because
    # its input document is a different one (`_load_product_incident_inputs`, loaded here
    # and only here, not with 01/03/12's inputs above) and it has a skip condition they do
    # not have. It is **not** a second entry point (VD1/VD4): same function, same one
    # up-front LLM client, same `_derive_one` tail.
    incident_connections = _load_product_incident_inputs(conn, org_id, product_id)["connections"]
    if not any(c["incident_files"] for c in incident_connections):
        # Review Note 3 / ADR 0136 § Consequences: a product with no incident postmortems
        # in any repository derives **no §11 row** — a truthful absence, which the Product
        # location already renders as not-yet-drafted. No draft, no row, no model call, no
        # exception, and deliberately reported with a reason distinct from a digest match:
        # "we have nothing to say yet" and "nothing changed" are different facts, and the
        # implementation log has to be able to tell them apart.
        sections.append(
            {
                "arc42_section": "11",
                "skipped": True,
                "reason": "empty_corpus",
            }
        )
    else:
        sections.append(
            _derive_one("11", assemble_input_document("11", incident_connections=incident_connections))
        )

    # §09 — by code, from the records that exist (spec phase-b/86 VD2); after §11 so 01/03/12/11 are as before.
    return {"product_id": product_id, "sections": sections, "09": derive_section_09(conn, org_id, product_id)}
