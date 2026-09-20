"""The callback counter and the close-time drift check (unit D8, ADR 0094 §5/§6/§7, spec
phase-d/17 `tasks/09`). Deterministic platform logic, same shape as `staleness.py` and
`level_1.py`: `from agent_monitoring import db`, no `LLMClient`, no scoring model.

Three responsibilities, none of which stores a score:

- **`write_actual_touches`** — at dossier close, record what the work *really* reached.
  Derived from real signals (the `seam_change` approvals raised against this dossier, and
  the sections the dossier actually ratified) — **never** copied from `predicted`, which
  would make the close-time comparison vacuous (task 09 Step 1).
- **`open_drift_checks`** — when `actual` differs from `predicted` in either direction, one
  `drift_check` approval per **affected section**, assigned to whoever signed that section
  (ADR 0094 §6). Conditional — fires only on a mismatch — so it is not a third mandatory
  touchpoint (ADR 0094 §7).
- **`compute_benchmark`** — `GET /api/products/{id}/benchmark`'s payload, computed at
  request time from `approvals` and `dossier_touches` with no cache and no stored
  aggregate (ADR 0068's no-poller prohibition; ADR 0039 — this governs nothing).
"""

from __future__ import annotations

import json
import logging
from typing import Optional

from agent_monitoring import db, request_heading

logger = logging.getLogger(__name__)

_TOUCH_KEY = lambda t: (t["target_type"], t["target_key"])  # noqa: E731


def _describing_section(conn, org_id: str, product_id: str, target_type: str, target_key: str) -> Optional[str]:
    if target_type == "section":
        return target_key
    if target_type == "block":
        block = db.get_product_block(conn, org_id, product_id, target_key)
        return block.get("describing_section") if block else None
    if target_type == "seam":
        seam = db.get_product_seam(conn, org_id, product_id, target_key)
        return seam.get("describing_section") if seam else None
    return None


# Sections whose `ratified` status is an automatic consequence of the flow rather than a
# signal of what the work touched, so they can never be a real `actual` touch. §03 joined
# this list with ADR 0151 §1 (unit R19): the Product Manager's `feature_spec` gate is gone
# and `_approve_level_1_decision` now flips §03 to `ratified` for EVERY dossier. §03 is a
# dossier section, so it is never a block's or seam's `describing_section` and so never
# lands in `predicted` — counting it here put `("section", "03")` in the symmetric
# difference on every close and opened a `drift_check` on every feature, a third mandatory
# human touchpoint where ADR 0094 §7 allows exactly two.
_NOT_A_TOUCH_SECTIONS = frozenset({"03"})


def write_actual_touches(conn, org_id: str, dossier: dict) -> int:
    """Record `actual` `dossier_touches` at close (task 09 Step 1). Derived from the
    `seam_change` approvals this dossier raised (each names a seam; its provider and
    consumer blocks and its describing section are pulled from the roster) plus every
    section this dossier actually ratified, except `_NOT_A_TOUCH_SECTIONS` — real signals,
    not the `predicted` set.
    Returns the number of rows inserted (idempotent — a second close-adjacent call
    inserts nothing new)."""
    product_id = dossier["product_id"]
    touches: dict = {}

    for approval in db.find_seam_change_approvals(conn, org_id, dossier_id=dossier["id"]):
        payload = json.loads(approval["patch_data"] or "{}")
        seam_key = payload.get("seam_key")
        if not seam_key:
            continue
        touches[("seam", seam_key)] = True
        seam = db.get_product_seam(conn, org_id, product_id, seam_key)
        if not seam:
            continue
        if seam.get("provider_block_key"):
            touches[("block", seam["provider_block_key"])] = True
        for c in db.list_seam_consumers(conn, org_id, product_id, seam_key):
            touches[("block", c["consumer_block_key"])] = True
        section = seam.get("describing_section")
        if section:
            touches[("section", section)] = True

    sections = json.loads(dossier.get("sections_json") or "{}")
    for section, status in sections.items():
        if section in _NOT_A_TOUCH_SECTIONS:
            continue
        if status == "ratified":
            touches[("section", section)] = True

    rows = [{"target_type": t, "target_key": k} for (t, k) in touches]
    return db.add_dossier_touches(conn, org_id, dossier["id"], kind="actual", touches=rows, source="close")


def _section_signer(conn, org_id: str, product_id: str, dossier: dict, arc42_section: str) -> tuple:
    """Who to ask (ADR 0094 §6): whoever signed the section's `section_ratification`
    (`approvals.resolved_by`, newest first); else the dossier's accountable persona from
    `claims_json`; else the org admin (ADR 0045 tier 1b). Returns `(persona, assigned_to)`."""
    from agent_monitoring.api._helpers import SECTION_ACCOUNTABLE_PERSONA

    persona = SECTION_ACCOUNTABLE_PERSONA.get(arc42_section)
    section_row = db.get_baseline_section(conn, org_id, product_id, arc42_section)
    if section_row:
        ratifications = db.list_resolved_section_ratifications(conn, org_id, section_row["id"])
        if ratifications:
            return persona, ratifications[0]["resolved_by"]

    claims = json.loads(dossier.get("claims_json") or "{}")
    if persona and claims.get(persona):
        return persona, claims[persona]

    for member in db.list_org_members(conn, org_id):
        if member.get("role") == "admin":
            return persona, member["user_id"]
    return persona, None


def open_drift_checks(conn, org_id: str, dossier: dict) -> list:
    """One `drift_check` approval per **affected section** where `actual` differs from
    `predicted` — in either direction (task 09 Step 2). Idempotent: skips a section that
    already has a pending or resolved `drift_check` for this dossier."""
    product_id = dossier["product_id"]
    predicted = {_TOUCH_KEY(t) for t in db.list_dossier_touches(conn, org_id, dossier["id"], kind="predicted")}
    actual = {_TOUCH_KEY(t) for t in db.list_dossier_touches(conn, org_id, dossier["id"], kind="actual")}
    diff = predicted ^ actual
    if not diff:
        return []

    affected_sections = set()
    for target_type, target_key in diff:
        section = _describing_section(conn, org_id, product_id, target_type, target_key)
        if section:
            affected_sections.add(section)

    already = {
        json.loads(a["patch_data"] or "{}").get("arc42_section")
        for a in db.find_drift_checks(conn, org_id, dossier_id=dossier["id"])
    }

    opened = []
    for section in sorted(affected_sections - already):
        persona, assigned_to = _section_signer(conn, org_id, product_id, dossier, section)
        approval_id = db.create_drift_check_approval(
            conn,
            org_id,
            dossier_id=dossier["id"],
            arc42_section=section,
            predicted=[{"target_type": t, "target_key": k} for (t, k) in sorted(predicted)],
            actual=[{"target_type": t, "target_key": k} for (t, k) in sorted(actual)],
            persona=persona,
            assigned_to=assigned_to,
        )
        opened.append(approval_id)
    return opened


def _classification(approval: dict) -> str:
    if approval["status"] == "pending":
        return "pending"
    payload = json.loads(approval["patch_data"] or "{}")
    return payload.get("classification") or "pending"


def compute_benchmark(conn, org_id: str, product_id: str) -> dict:
    """`GET /api/products/{id}/benchmark` (task 09 Step 5). Computed fresh on every call —
    no cache, no stored aggregate, and nothing here decides anything (ADR 0094 §5/§7,
    ADR 0039 — a measurement, never a governor)."""
    dossiers = db.list_dossiers_for_product(conn, org_id, product_id, status="closed")

    per_feature = []
    total_callbacks = 0
    total_unknown_consumer_callbacks = 0
    for dossier in dossiers:
        seam_changes = db.find_seam_change_approvals(conn, org_id, dossier_id=dossier["id"])
        unknown_caused = [
            a for a in seam_changes
            if json.loads(a["patch_data"] or "{}").get("unknown_consumer_caused")
        ]
        total_callbacks += len(seam_changes)
        total_unknown_consumer_callbacks += len(unknown_caused)

        predicted = db.list_dossier_touches(conn, org_id, dossier["id"], kind="predicted")
        actual = db.list_dossier_touches(conn, org_id, dossier["id"], kind="actual")
        predicted_keys = {_TOUCH_KEY(t) for t in predicted}
        actual_keys = {_TOUCH_KEY(t) for t in actual}
        matched = predicted_keys & actual_keys
        unpredicted = actual_keys - predicted_keys  # actual reached something not predicted
        unreached = predicted_keys - actual_keys  # predicted but never actually reached

        drift_checks = db.find_drift_checks(conn, org_id, dossier_id=dossier["id"])
        classifications = [_classification(a) for a in drift_checks]
        if not classifications:
            human_read = "fine" if not (unpredicted or unreached) else "pending"
        elif "something_wrong" in classifications:
            human_read = "something_wrong"
        elif "pending" in classifications:
            human_read = "pending"
        else:
            human_read = "fine"

        callbacks_for_feature = len(seam_changes)
        drift_present = bool(unpredicted or unreached)
        if callbacks_for_feature == 0 and not drift_present:
            joint_reading = "success — low callbacks and predicted matched actual"
        elif callbacks_for_feature == 0 and drift_present:
            joint_reading = "silent drift — zero callbacks but predicted did not match actual"
        elif drift_present:
            joint_reading = "callbacks and drift — both signals need attention"
        else:
            joint_reading = "callbacks logged; predicted matched actual"

        # spec phase-b/56 (ADR 0184 §4): the closed request as Product → Features names it —
        # heading, kind, closed date and the session's digest; additive, same read.
        session = db.get_session_by_dossier_id(conn, org_id, dossier["id"])
        per_feature.append({
            "dossier_id": dossier["id"],
            "heading": request_heading.heading_for(dossier),
            "work_kind": dossier.get("work_kind"),
            "closed_at": dossier.get("closed_at"),
            "digest_markdown": (session or {}).get("digest_markdown"),
            "callbacks": callbacks_for_feature,
            "unknown_consumer_callbacks": len(unknown_caused),
            "matched": len(matched),
            "unpredicted": len(unpredicted),
            "unreached": len(unreached),
            "human_classification": human_read,
            "joint_reading": joint_reading,
        })

    return {
        "product_id": product_id,
        "computed_at_request_time": True,
        "window": "closed dossiers for this product",
        "callbacks": total_callbacks,
        "unknown_consumer_callbacks": total_unknown_consumer_callbacks,
        "per_feature": per_feature,
        "note": (
            "low callbacks with predicted ≈ actual is success; low callbacks with "
            "predicted ≠ actual is silent drift (ADR 0094 §5) — read callbacks and "
            "drift together, never as one collapsed score"
        ),
    }
