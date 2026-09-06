"""Advisory RICE — (Reach × Impact × Confidence) ÷ Effort — for the `feature_scope` gate
(unit D12 tasks/03, ADR 0102 §4/§5, spec phase-d/21).

Same shape as `agent_monitoring/benchmark.py` and `yellow.py`: it only imports the `db`
router module, never a model client, and computes no scoring model of its own — every
derived input is a pure function of signals another agent already produced
([ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).
**No LLM is constructed anywhere in this module.**

Three of the four inputs are agent-derived and human-editable (VD8):

- **Effort** — the count and shape of the dossier's `feature_spec` packet (the task
  breakdown Feature Planning wrote), normalised onto a 1-8 scale.
- **Confidence** — packet provenance for the dossier's current packets: a signed `agent`
  packet raises it, an `absent` packet or a `thin`/`missing_fields` customer upload lowers
  it. This reads the same signals `yellow.py` reads, deliberately without importing
  `yellow` or its verdict — confidence is a number, not a label, and the two must stay
  independently computable.
- **Impact** — partly from the CIA blast radius (`BlastRadiusScore`,
  `agent_core/context/context_bus.py`, read-only — never modified, never written back to).

**Reach has no function here.** It is human-only (VD8, Review Note 9): nothing derives
it, nothing defaults it, and `compute_rice` returns `None` whenever it is absent. There
is no "reasonable default" for Reach — a number nobody could justify is worse than no
number at all.

**No threshold anywhere in this module** (Review Note 7) — nothing here compares `rice`
(or any input) to a constant, sorts, warns, or refuses. It computes a number and hands it
back; what a human does with it is exactly and only their call (ADR 0039).

Every write is an `INSERT` (`db.create_feature_score`) — re-scoring and editing both
produce a new version, never an update (VD6, Review Note 10).
"""

from __future__ import annotations

import re
from typing import Optional

from agent_monitoring import db

# Confidence bounds — a 1-10 scale, "medium" (5) when nothing is known yet.
_CONFIDENCE_BASE = 5
_CONFIDENCE_MIN = 1
_CONFIDENCE_MAX = 10

# Effort bounds — a 1-8 scale (roughly t-shirt sizes XS..XL), 1 (smallest) when no task
# breakdown exists yet.
_EFFORT_MIN = 1
_EFFORT_MAX = 8
_EFFORT_STEPS_PER_POINT = 5  # every 5 planned steps adds one point of effort

# Impact bounds — a 1-10 scale, 1 (smallest) when no Change Impact data exists yet.
_IMPACT_MIN = 1
_IMPACT_MAX = 10

_TERMINAL_PACKET_STATUS = {"superseded", "withdrawn"}

_STEP_LINE = re.compile(r"^\s*(?:[-*]\s+|\d+[.)]\s+)", re.MULTILINE)


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def _current_dossier_packets(conn, org_id: str, dossier_id: str) -> list:
    """The latest non-terminal packet per type for this dossier — same walk
    `yellow._current_packets_by_type` does, written independently here (not imported)
    so Confidence stays computable without depending on yellow's label."""
    current: dict = {}
    for packet in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id):
        if packet["status"] in _TERMINAL_PACKET_STATUS:
            continue
        current[packet["type"]] = packet
    return list(current.values())


def derive_effort(conn, org_id: str, dossier_id: str) -> int:
    """The count and shape of the dossier's task breakdown: the number of bulleted or
    numbered lines in its `feature_spec` packet's `spec_markdown`, one effort point per
    `_EFFORT_STEPS_PER_POINT` steps, clamped to `[1, 8]`. No `feature_spec` packet yet
    (or an empty spec) is the smallest effort, `1` — not an error, not a missing value."""
    packets = [
        p for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id, type="feature_spec")
        if p["status"] not in _TERMINAL_PACKET_STATUS
    ]
    if not packets:
        return _EFFORT_MIN
    latest = max(packets, key=lambda p: p["version"])
    spec_markdown = latest["payload_json"].get("spec_markdown") or ""
    step_count = len(_STEP_LINE.findall(spec_markdown))
    if step_count == 0:
        return _EFFORT_MIN
    points = -(-step_count // _EFFORT_STEPS_PER_POINT)  # ceil division, stdlib-free
    return _clamp(points, _EFFORT_MIN, _EFFORT_MAX)


def derive_confidence(conn, org_id: str, dossier_id: str) -> int:
    """Packet provenance, read directly (not through `yellow.compute_yellow`): a signed
    packet raises confidence, an `absent` packet or a `thin`/`missing_fields` customer
    upload lowers it. No packets yet is neutral — `5`, not a guess in either direction."""
    packets = _current_dossier_packets(conn, org_id, dossier_id)
    if not packets:
        return _CONFIDENCE_BASE

    score = _CONFIDENCE_BASE
    for packet in packets:
        if packet["status"] == "signed":
            score += 2
            continue
        if packet["producer"] == "absent":
            score -= 3
        elif packet["producer"] == "customer_upload":
            verdict = (packet.get("payload_json") or {}).get("shape_review", {}).get("verdict")
            if verdict in ("thin", "missing_fields"):
                score -= 2
            elif verdict is None:
                score -= 1
            # verdict == "usable": no adjustment, same as an ordinary unsigned draft
        elif packet["producer"] == "agent":
            score += 1  # a drafted-but-unsigned agent output is still some evidence
    return _clamp(score, _CONFIDENCE_MIN, _CONFIDENCE_MAX)


def derive_impact_from_blast_radius(blast_radius_score: Optional[dict]) -> int:
    """Partly from the CIA blast radius (Review Note 8: read-only, never modified). No
    Change Impact data yet is the smallest impact, `1`."""
    if not blast_radius_score:
        return _IMPACT_MIN
    blast_radius = blast_radius_score.get("blast_radius") or 0
    severity_score = blast_radius_score.get("severity_score") or 0
    return _clamp(1 + (blast_radius // 5) + (severity_score // 10), _IMPACT_MIN, _IMPACT_MAX)


def compute_rice(
    reach: Optional[int], impact: int, confidence: int, effort: int
) -> Optional[float]:
    """`(Reach × Impact × Confidence) ÷ Effort`, or `None` when Reach is empty — a score
    with no Reach has no `rice` value (Review Note 9), full stop."""
    if reach is None or not effort:
        return None
    return round((reach * impact * confidence) / effort, 2)


def rescore(
    conn, org_id: str, dossier_id: str, *, created_by: str, blast_radius_score: Optional[dict] = None
) -> dict:
    """Derive Effort/Confidence/Impact fresh and insert the next version. Reach (and its
    source) carries forward from the latest version unchanged — a fresh derivation pass
    never invents or clears a human's Reach entry. `blast_radius_score`, when given
    (dossier-open time, in-process from the same run's `ContextBus`), also carries
    forward as the stored risk snapshot for later reads; omit it to keep the prior
    snapshot (nothing new to report)."""
    latest = db.get_latest_feature_score(conn, org_id, dossier_id)
    reach = latest["reach"] if latest else None
    reach_source = latest["reach_source"] if latest else None
    risk_snapshot = blast_radius_score if blast_radius_score is not None else (
        latest["risk_snapshot_json"] if latest else None
    )

    effort = derive_effort(conn, org_id, dossier_id)
    confidence = derive_confidence(conn, org_id, dossier_id)
    impact = derive_impact_from_blast_radius(risk_snapshot)

    return db.create_feature_score(
        conn, org_id, dossier_id,
        impact=impact, confidence=confidence, effort=effort,
        impact_source="derived", confidence_source="derived", effort_source="derived",
        created_by=created_by, reach=reach, reach_source=reach_source,
        risk_snapshot=risk_snapshot,
    )


def edit_feature_score(
    conn,
    org_id: str,
    dossier_id: str,
    *,
    created_by: str,
    reach: Optional[int] = None,
    impact: Optional[int] = None,
    confidence: Optional[int] = None,
    effort: Optional[int] = None,
) -> dict:
    """A human edits one or more inputs. Every field not given carries forward from the
    latest version unchanged, with its existing source; every field given is recorded
    with `*_source='human'` — the split is readable from the row alone (Review Note per
    tasks/03 Step 6). Raises `LookupError` if the dossier has no score row yet (`rescore`
    must run at least once first)."""
    latest = db.get_latest_feature_score(conn, org_id, dossier_id)
    if latest is None:
        raise LookupError(f"No feature score for dossier {dossier_id!r} — nothing to edit")

    values = {"reach": latest["reach"], "impact": latest["impact"], "confidence": latest["confidence"], "effort": latest["effort"]}
    sources = {
        "reach": latest["reach_source"], "impact": latest["impact_source"],
        "confidence": latest["confidence_source"], "effort": latest["effort_source"],
    }
    for field, value in (("reach", reach), ("impact", impact), ("confidence", confidence), ("effort", effort)):
        if value is not None:
            values[field] = value
            sources[field] = "human"

    return db.create_feature_score(
        conn, org_id, dossier_id,
        impact=values["impact"], confidence=values["confidence"], effort=values["effort"],
        impact_source=sources["impact"], confidence_source=sources["confidence"], effort_source=sources["effort"],
        created_by=created_by, reach=values["reach"], reach_source=sources["reach"],
        risk_snapshot=latest["risk_snapshot_json"],
    )


def as_response(score: Optional[dict]) -> dict:
    """The two-object shape every API response uses (Review Note 8): `feature_score`
    (the four inputs, their sources, and `rice`) and `risk_score` (the `BlastRadiusScore`
    snapshot `impact` was partly derived from) — always separate keys, never blended."""
    if score is None:
        return {"feature_score": None, "risk_score": None}
    return {
        "feature_score": {
            "dossier_id": score["dossier_id"],
            "version": score["version"],
            "reach": score["reach"],
            "reach_source": score["reach_source"],
            "impact": score["impact"],
            "impact_source": score["impact_source"],
            "confidence": score["confidence"],
            "confidence_source": score["confidence_source"],
            "effort": score["effort"],
            "effort_source": score["effort_source"],
            "rice": score["rice"],
            "created_by": score["created_by"],
            "created_at": score["created_at"],
        },
        "risk_score": score["risk_snapshot_json"],
    }
