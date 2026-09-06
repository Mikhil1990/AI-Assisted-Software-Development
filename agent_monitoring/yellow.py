"""Yellow: a derived label, computed from packet provenance and shape-review
verdicts, stored nowhere and enforcing nothing (unit D10, ADR 0099 §4,
[ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
spec phase-d/19 `tasks/04`).

Same shape as `agent_monitoring/benchmark.py`: `from agent_monitoring import db`, no
`LLMClient`, no scoring model, **no cache and no stored flag**. It reads; it never
writes. No caller may branch on the result to refuse work — it is rendered and it is
carried in API responses, and that is the whole of its job (ADR 0039). A code path
that returns non-zero, raises, or short-circuits on the strength of a yellow result
is the violation this module is written to prevent.

`compute_yellow` walks the current packets for a subject at read time. Propagation is
by walking, not by stamping: a downstream artifact is yellow when any subject in its
`inputs` set is yellow — the caller passes that set, and the walk re-runs on every
read, so nothing has to be un-stamped when a condition clears.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from agent_monitoring import db

# A packet that has been replaced or pulled is not part of the current picture.
_TERMINAL_STATUS = {"superseded", "withdrawn"}

# The three conditions of ADR 0099 §4. As of `tasks/07` the shape reviewer is wired, so
# `shape_review_thin_or_missing` now fires for real: a `customer_upload` packet carries a
# verdict under `payload_json["shape_review"]`. `unreviewed_upload` is a fourth, narrower
# reason — a `customer_upload` packet whose bounded review could not be produced (it raised
# or timed out): still yellow, still just a label, but named precisely for the human signer
# rather than folded into the generic `unsigned`.
CONDITION_ABSENT = "absent"
CONDITION_UNSIGNED = "unsigned"
CONDITION_SHAPE_REVIEW = "shape_review_thin_or_missing"
CONDITION_UNREVIEWED_UPLOAD = "unreviewed_upload"


@dataclass(frozen=True)
class YellowReason:
    packet_type: str
    persona: Optional[str]
    condition: str

    def as_dict(self) -> dict:
        return {
            "packet_type": self.packet_type,
            "persona": self.persona,
            "condition": self.condition,
        }


@dataclass(frozen=True)
class YellowResult:
    yellow: bool
    reasons: Tuple[YellowReason, ...]

    def as_dict(self) -> dict:
        return {"yellow": self.yellow, "reasons": [r.as_dict() for r in self.reasons]}


def _persona_for(packet_type: str) -> Optional[str]:
    from agent_monitoring import packet_types

    spec = packet_types.PACKET_TYPES.get(packet_type)
    return spec.producer_persona_or_agent if spec else None


def _current_packets_by_type(conn, org_id: str, subject_type: str, subject_id: str) -> dict:
    """The latest non-terminal packet per type for one subject. `db.list_packets`
    returns rows ordered by `(subject_id, type, version)`, so the last row seen for a
    type is its highest live version."""
    current: dict = {}
    for packet in db.list_packets(
        conn, org_id, subject_type=subject_type, subject_id=subject_id
    ):
        if packet["status"] in _TERMINAL_STATUS:
            continue
        current[packet["type"]] = packet
    return current


def _direct_reasons(conn, org_id: str, subject_type: str, subject_id: str) -> list:
    reasons: list = []
    current = _current_packets_by_type(conn, org_id, subject_type, subject_id)
    for packet_type, packet in sorted(current.items()):
        persona = _persona_for(packet_type)
        if packet["producer"] == "absent":
            reasons.append(YellowReason(packet_type, persona, CONDITION_ABSENT))
        elif packet["status"] == "signed":
            # A human signature clears yellow, whatever the shape review said (ADR 0099
            # §4: "It clears when the condition clears — the packet arrives, or is
            # signed, …"). The verdict is still shown to that human before they sign.
            continue
        elif packet["producer"] == "customer_upload":
            # Unsigned customer upload: judged on its shape-review verdict. A thin /
            # missing verdict is `shape_review_thin_or_missing`; a verdict that could not
            # be produced (the bounded pass raised or timed out) is `unreviewed_upload`;
            # a `usable` verdict is just the ordinary `unsigned`.
            verdict = (packet.get("payload_json") or {}).get("shape_review", {}).get("verdict")
            if verdict in ("thin", "missing_fields"):
                reasons.append(YellowReason(packet_type, persona, CONDITION_SHAPE_REVIEW))
            elif verdict is None:
                reasons.append(YellowReason(packet_type, persona, CONDITION_UNREVIEWED_UPLOAD))
            else:
                reasons.append(YellowReason(packet_type, persona, CONDITION_UNSIGNED))
        else:
            reasons.append(YellowReason(packet_type, persona, CONDITION_UNSIGNED))
    return reasons


def compute_yellow(
    conn,
    org_id: str,
    subject: Tuple[str, str],
    *,
    inputs: Iterable[Tuple[str, str]] = (),
) -> YellowResult:
    """Is `subject` (a `(subject_type, subject_id)` pair) yellow, and why?

    Yellow when any current packet in the subject's set is `absent`, is unsigned, or is
    a `customer_upload` whose shape review returned `thin`/`missing_fields` (ADR 0099
    §4). Propagates: for every pair in `inputs`, that subject's own reasons are folded
    in — walked here, never read from a stored flag.

    Pure read. It issues only `SELECT`s; it never writes, and no caller may gate on the
    result (ADR 0039)."""
    subject_type, subject_id = subject
    reasons = _direct_reasons(conn, org_id, subject_type, subject_id)
    for input_subject in inputs:
        reasons.extend(compute_yellow(conn, org_id, input_subject).reasons)
    return YellowResult(bool(reasons), tuple(reasons))
