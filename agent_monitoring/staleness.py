"""Staleness propagation — a ratification goes stale when its section moves (unit D3).

Deterministic platform logic, **not an agent** (spec phase-d/12 VD7, ADR 0035 amendment):
it reads `approvals` rows + `baseline_sections.version` and writes flags. No `LLMClient`,
no clone, no model. The trigger is the `version` delta and nothing else (VD1/VD8) —
`recompute_section_staleness` is called from `api_ingest_baseline_section` **only** when a
re-derivation actually bumped the section's `version`.

Contract (ADR 0039 — surfaced, not enforced):
- `stale` is monotonic `0 → 1`. Nothing here (or anywhere) sets it back.
- A staled ratification is **flagged**, never reopened — the resolved row is the
  persona's historical record (ADR 0035).
- Exactly **one** fresh `section_ratification` gate per (section, persona, version) —
  the recompute is idempotent (it runs on every version-bumping ingest).
"""

from __future__ import annotations

import json
import logging

from agent_monitoring import db

log = logging.getLogger(__name__)


def _snapshot_version(appr: dict) -> int | None:
    """The section `version` a resolved ratification was signed against. Prefer the
    denormalized `section_snapshot_version` (unit D3); fall back to `target_version` in
    `patch_data` for a ratification approved before the snapshot column existed."""
    v = appr.get("section_snapshot_version")
    if v is not None:
        return v
    try:
        return json.loads(appr.get("patch_data") or "{}").get("target_version")
    except (ValueError, TypeError):
        return None


def _substitute_flag(appr: dict) -> dict | None:
    """Carry `assignee_is_substitute` onto the fresh gate — it copies `assigned_to`, so the
    stand-in answer is the same. A gate opened before the flag existed carries none."""
    try:
        flag = json.loads(appr.get("patch_data") or "{}").get("assignee_is_substitute")
    except (ValueError, TypeError):
        return None
    return None if flag is None else {"assignee_is_substitute": flag}


def reliability_digest_patch_data(conn, org_id: str, arc42_section: str) -> dict:
    """unit U30 (ADR 0214 §4, spec phase-b/73 `tasks/08`): §11's latest repo-scoped
    `kind="reliability"` digest, as `patch_data` fields — the same shape the hand-opened
    path (`_app.py::api_open_section_ratification`) has always attached, extracted here so
    a staleness-reopened §11 sign-off carries it too (Review Note: today only
    `_substitute_flag` is copied on reopen; the digest was silently dropped). `{}` for
    every section but 11, and for 11 with no digest yet — merged into the caller's own
    `extra_patch_data`, never overwriting it."""
    if arc42_section != "11":
        return {}
    report = db.get_latest_audit_report(conn, kind="reliability", tenant_id=org_id)
    if not report:
        return {}
    return {"audit_report_id": report["report_id"], "audit_report_narrative": report.get("narrative")}


def recompute_section_staleness(
    conn,
    org_id: str,
    *,
    repo_connection_id: str,
    arc42_section: str,
    current_version: int,
) -> None:
    """Flag every resolved `section_ratification` for this section signed against a
    version older than `current_version`, and open one fresh gate per staled persona."""
    section = db.get_baseline_section(conn, org_id, repo_connection_id, arc42_section)
    if not section:
        return
    for appr in db.list_resolved_section_ratifications(conn, org_id, section["id"]):
        if appr.get("stale"):
            continue
        snap_v = _snapshot_version(appr)
        if snap_v is None or snap_v >= current_version:
            continue
        db.mark_ratification_stale(conn, appr["id"], against_version=current_version)
        if (
            db.find_open_section_ratification(
                conn, org_id, section["id"], appr.get("persona"), current_version
            )
            is None
        ):
            # unit U30 (ADR 0214 §4): a staleness-reopened §11 sign-off carries the same
            # reliability digest a hand-opened one does — the substitute flag and the
            # digest are two independent fields on the same dict, neither displacing the
            # other.
            extra_patch_data = dict(
                _substitute_flag(appr) or {},
                **reliability_digest_patch_data(conn, org_id, arc42_section),
            )
            db.create_section_ratification_approval(
                conn,
                org_id,
                baseline_section_id=section["id"],
                arc42_section=arc42_section,
                target_version=current_version,
                persona=appr.get("persona"),
                assigned_to=appr.get("assigned_to"),
                supersedes=appr["id"],
                extra_patch_data=extra_patch_data or None,
            )
