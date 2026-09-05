"""The ordered, conflict-stopping first import that populates the product roster
(unit D8, spec phase-d/17 `tasks/04`, ADR 0095 §2, ADR 0093).

Sequences the existing, **unmodified** `RepoOnboarder.run` (`agent_core.agents.
onboarding`) once per repository named in the org's `repositories` ontology answer, in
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

from agent_monitoring import db as monitoring_db

logger = logging.getLogger(__name__)

_ROLE_TO_KIND = {
    "backend": "service",
    "database": "datastore",
    "frontend": "app",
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
        cache_mode="customer_vpc", cache_config=None, execution_mode="local",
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
    """The `repositories` ontology answer's confirmed items — mirrors
    `agent_core.ontology.loader.compute_completeness`'s own rule that a `produced_by ==
    "auto"` row is a detected-but-unconfirmed proposal, not a real answer (Review Note 4
    there): the import must not run against a repo list nobody has confirmed."""
    for row in monitoring_db.get_profile_answers(conn, org_id, product_id):
        if row["field_key"] != "repositories" or row.get("produced_by") == "auto":
            continue
        value_json = row.get("value_json")
        if value_json is None:
            continue
        try:
            value = json.loads(value_json)
        except (TypeError, ValueError):
            continue
        if isinstance(value, list):
            return value
    return []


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
    `tasks/03`)."""
    return {
        "blocks": monitoring_db.list_product_blocks(conn, org_id, product_id),
        "seams": monitoring_db.list_seams_with_consumers(conn, org_id, product_id),
        "realizations": monitoring_db.list_block_realizations(conn, org_id, product_id),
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

    derived = BaselineDeriver(llm_client or _baseline_deriver_llm_client()).derive("05", doc)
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
