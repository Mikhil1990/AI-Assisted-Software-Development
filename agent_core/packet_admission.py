"""The one admission check every consuming agent runs before it acts (unit D11,
[ADR 0101](../docs/decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)).

**This module holds exactly one validation function — `require_admitted_packet`.** Every
consumer named in [ADR 0099](../docs/decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3's table (`agent-cli build`, `agent-cli plan`, the `cloud_change` path, …) calls it and
none re-implements it (spec phase-d/20 Review Note 4). A second copy — in the plugin path,
in a consumer, anywhere — fails that review note outright.

The check **fails closed** (ADR 0101 §2). Missing, unsigned, wrong type, wrong org, wrong
addressee, **or the hosted app unreachable** ⇒ `PacketAdmissionError`, the caller exits
non-zero and does nothing. There is **no `--no-packet-check` flag and no offline
override** (VD3); the cost — a hosted outage stops gated builds, gated agents cannot run
offline — is stated and accepted. This is deliberately *not*
[ADR 0044](../docs/decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s
fail-open spool: reporting what happened may fail open, deciding whether to act may not.

A refusal is a **diagnosis** (ADR 0101 §4): `format_refusal` names the required packet
type, the persona who owes it, that persona's assignment, and the three routes through —
sign it, upload it, or declare it `absent` (a legitimate resolution yielding a *yellow*
feature, never a blocked one).

Nothing here reads the yellow computation (Review Note 3). The check refuses on a missing
or invalid *packet*; `producer='absent'` + `status='signed'` is a human's declared
resolution and **passes**, through a visibly separate branch from "no packet" (Review
Note 2).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Callable, Optional

from agent_core.hosted_client import HostedClientError, get_packet as _hosted_get_packet, resolve_api_url
from agent_monitoring.packet_types import get_packet_type_spec

logger = logging.getLogger(__name__)

# The six refusal modes ADR 0101 §2 names. Every failure path maps to exactly one.
REFUSAL_MISSING = "missing"
REFUSAL_UNSIGNED = "unsigned"
REFUSAL_WRONG_TYPE = "wrong_type"
REFUSAL_WRONG_ORG = "wrong_org"
REFUSAL_WRONG_ADDRESSEE = "wrong_addressee"
REFUSAL_UNREACHABLE = "unreachable"

_ALL_REFUSAL_REASONS = (
    REFUSAL_MISSING,
    REFUSAL_UNSIGNED,
    REFUSAL_WRONG_TYPE,
    REFUSAL_WRONG_ORG,
    REFUSAL_WRONG_ADDRESSEE,
    REFUSAL_UNREACHABLE,
)


class PacketAdmissionError(RuntimeError):
    """A consuming agent could not verify its input packet, so it must not run. Carries
    the `reason` (one of the six ADR 0101 §2 modes), the `expected_type` that was owed,
    and — when a packet was found but rejected — its `subject_id`, so `format_refusal`
    can resolve the owing persona's assignment."""

    def __init__(
        self,
        *,
        reason: str,
        expected_type: str,
        detail: str,
        subject_id: Optional[str] = None,
    ) -> None:
        assert reason in _ALL_REFUSAL_REASONS, reason
        super().__init__(detail)
        self.reason = reason
        self.expected_type = expected_type
        self.detail = detail
        self.subject_id = subject_id


@dataclass(frozen=True)
class AdmittedPacket:
    """The outcome of a *passing* check. `declared_absent` is `True` only on the
    `producer='absent'` branch — the human declared the step produced nothing, the agent
    proceeds, and the feature reads yellow (ADR 0099 §4). It is never `True` for an
    ordinary signed packet, and the "no packet" path never reaches here at all."""

    packet: dict
    declared_absent: bool


def require_admitted_packet(
    packet_id: str,
    *,
    expected_type: str,
    org_id: Optional[str] = None,
    repo_connection_id: Optional[str] = None,
    api_url: Optional[str] = None,
    pat: Optional[str] = None,
    _get_packet: Optional[Callable[..., Optional[dict]]] = None,
) -> AdmittedPacket:
    """Fetch `packet_id` from the hosted app and validate it against `expected_type`.

    Raises `PacketAdmissionError` — fail closed — on any of the six modes. Returns an
    `AdmittedPacket` otherwise; `.declared_absent` distinguishes the
    `producer='absent'` resolution from an ordinary signed packet.

    `org_id` / `repo_connection_id`, when given, are checked against the packet's
    `tenant_id` / `repo_connection_ids`. When omitted, the hosted app's own tenancy
    enforcement (the PAT is org-scoped; another org's packet returns `404` ⇒ `missing`)
    is the only org check — callers that know their identity should pass it.
    """
    get_packet_type_spec(expected_type)  # raise early on a caller typo, before any I/O

    api_url = api_url or resolve_api_url()
    pat = pat or os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        # No PAT is a species of "unreachable": the check cannot run, and ADR 0101 §2
        # gives it no offline pass. The API URL always resolves (a default hosted
        # instance, or an explicit override) — the PAT is the one thing that can't be.
        if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") == "1":
            # ADR 0191 §6 (unit R21): a hosted job never lacks a PAT because a human
            # forgot to set one — the platform's own internal credential failed to
            # resolve at dispatch. The packet this job needs is signed and waiting
            # (a hosted job is only ever given a `packet_id` from a hand-off cut at
            # signing, ADR 0103 §5) — the fix is platform-side, never "mint a PAT".
            raise PacketAdmissionError(
                reason=REFUSAL_UNREACHABLE,
                expected_type=expected_type,
                detail=(
                    f"this job needs a signed {expected_type!r} packet ({packet_id!r}), "
                    "which is signed and waiting, but the platform's internal admission "
                    "credential for this org could not be resolved. The route through is "
                    "platform-side: once the credential resolves, re-dispatch this job "
                    "with a fresh POST /api/jobs carrying its original argv (ADR 0191 §6)."
                ),
            )
        raise PacketAdmissionError(
            reason=REFUSAL_UNREACHABLE,
            expected_type=expected_type,
            detail=(
                "AGENT_PLATFORM_PAT is not set, so the packet "
                "admission check cannot reach the hosted app. There is no offline "
                "override (ADR 0101 §2)."
            ),
        )

    fetch = _get_packet or _hosted_get_packet

    # --- the transport branch: Review Note 1, the one that gets missed ---------------
    try:
        packet = fetch(packet_id, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") == "1":
            # ADR 0191 §6: a transport failure here on a hosted job (e.g. a rejected
            # bearer — the credential was resolved but is stale/revoked) gets the same
            # platform-side diagnosis as the no-PAT branch above, never "sign it".
            raise PacketAdmissionError(
                reason=REFUSAL_UNREACHABLE,
                expected_type=expected_type,
                detail=(
                    f"this job needs a signed {expected_type!r} packet ({packet_id!r}), "
                    "which is signed and waiting, but the platform's internal admission "
                    f"credential for this org did not verify against the hosted app: {exc}. "
                    "The route through is platform-side: once the credential resolves, "
                    "re-dispatch this job with a fresh POST /api/jobs carrying its "
                    "original argv (ADR 0191 §6)."
                ),
            ) from exc
        raise PacketAdmissionError(
            reason=REFUSAL_UNREACHABLE,
            expected_type=expected_type,
            detail=(
                f"could not verify packet {packet_id!r} against the hosted app: {exc}. "
                "The admission check fails closed (ADR 0101 §2) — nothing was run."
            ),
        ) from exc

    # --- the "no packet" branch: distinct from `producer='absent'` (Review Note 2) ---
    if packet is None:
        raise PacketAdmissionError(
            reason=REFUSAL_MISSING,
            expected_type=expected_type,
            detail=f"no packet {packet_id!r} exists for this org.",
        )

    subject_id = packet.get("subject_id")

    # --- the human-declared-absent branch: a valid, signed resolution --------------
    # Visibly separate from the `packet is None` branch above: an `absent` packet is a
    # row a human wrote, still subject to the signed / type / org / addressee checks
    # below. Collapsing the two removes the boundary (Review Note 2).
    declared_absent = packet.get("producer") == "absent"

    if packet.get("status") != "signed":
        raise PacketAdmissionError(
            reason=REFUSAL_UNSIGNED,
            expected_type=expected_type,
            detail=(
                f"packet {packet_id!r} is {packet.get('status')!r}, not 'signed' — "
                "only a human signature admits it (ADR 0035)."
            ),
            subject_id=subject_id,
        )

    if packet.get("type") != expected_type:
        raise PacketAdmissionError(
            reason=REFUSAL_WRONG_TYPE,
            expected_type=expected_type,
            detail=(
                f"packet {packet_id!r} is type {packet.get('type')!r}, but this agent "
                f"consumes {expected_type!r}."
            ),
            subject_id=subject_id,
        )

    if org_id is not None and packet.get("tenant_id") != org_id:
        raise PacketAdmissionError(
            reason=REFUSAL_WRONG_ORG,
            expected_type=expected_type,
            detail=(
                f"packet {packet_id!r} belongs to org {packet.get('tenant_id')!r}, not "
                f"this run's org {org_id!r}."
            ),
            subject_id=subject_id,
        )

    if (
        repo_connection_id is not None
        and repo_connection_id not in (packet.get("repo_connection_ids") or [])
    ):
        raise PacketAdmissionError(
            reason=REFUSAL_WRONG_ADDRESSEE,
            expected_type=expected_type,
            detail=(
                f"packet {packet_id!r} is addressed to "
                f"{packet.get('repo_connection_ids') or []}, not this repo connection "
                f"{repo_connection_id!r}."
            ),
            subject_id=subject_id,
        )

    if declared_absent:
        logger.info(
            "packet %s is a human-declared 'absent' for type %s — proceeding; the "
            "feature reads yellow (ADR 0099 §4).",
            packet_id,
            expected_type,
        )
    return AdmittedPacket(packet=packet, declared_absent=declared_absent)


def _resolve_assignment(
    err: PacketAdmissionError,
    *,
    api_url: Optional[str],
    pat: Optional[str],
) -> str:
    """Best-effort: the owing persona's assignee on the dossier this packet is about.
    When there is no dossier context to resolve against (a wholly missing packet), say
    so plainly rather than inventing one — "the assignment state" is a required field of
    the refusal (Review Note 6), and "unresolved, because the packet was not found" is a
    truthful value for it."""
    persona = get_packet_type_spec(err.expected_type).producer_persona_or_agent
    if not err.subject_id:
        return (
            f"assignee: unresolved — the packet was not found, so there is no dossier to "
            f"resolve against. {persona} owns it; the dossier's Required Inputs panel in "
            f"the hosted app names the current assignee."
        )
    if not (api_url and pat):
        if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") == "1":
            # ADR 0191 §6: on a hosted job, "no credentials" is the platform's internal
            # credential failing to resolve, not a human's PAT to go mint — the primary
            # `err.detail` line already carries that diagnosis; this stays consistent
            # with it rather than repeating the developer-facing wording below.
            return (
                f"assignee: not resolved here — the platform's internal admission "
                f"credential for this org did not resolve. {persona} owns it on "
                f"dossier {err.subject_id}; its Required Inputs panel names the current assignee."
            )
        return (
            f"assignee: not resolved here (no hosted credentials). {persona} owns it on "
            f"dossier {err.subject_id}; its Required Inputs panel names the current assignee."
        )
    try:  # pragma: no cover - exercised via format_refusal's own tests when wired
        import json
        import urllib.request

        url = api_url.rstrip("/") + f"/api/dossiers/{err.subject_id}/required-packets"
        request = urllib.request.Request(
            url, method="GET", headers={"Authorization": f"Bearer {pat}"}
        )
        with urllib.request.urlopen(request, timeout=10.0) as response:
            body = json.loads(response.read().decode("utf-8"))
        for entry in body.get("entries", []):
            if entry.get("type") == err.expected_type:
                assignee = entry.get("assignee")
                return (
                    f"assignee: {assignee}" if assignee
                    else f"assignee: unassigned ({persona} slot has no one on this dossier)"
                )
    except Exception:  # noqa: BLE001 - the refusal must still print
        pass
    return (
        f"assignee: could not be resolved; {persona} owns it — see the dossier's "
        f"Required Inputs panel."
    )


def format_refusal(
    err: PacketAdmissionError,
    *,
    api_url: Optional[str] = None,
    pat: Optional[str] = None,
) -> str:
    """The diagnosis a refusal prints (ADR 0101 §4, VD6). Names, always: the required
    packet **type**, the **persona** who owes it, that persona's **assignment state**,
    and the **three routes through**, each with its exact command or URL. A message
    missing any of the four fails spec Review Note 6."""
    api_url = api_url or resolve_api_url()
    pat = pat or os.environ.get("AGENT_PLATFORM_PAT")
    spec = get_packet_type_spec(err.expected_type)
    persona = spec.producer_persona_or_agent
    base = api_url.rstrip("/")
    subject = err.subject_id or "<dossier-id>"

    lines = [
        f"REFUSED: this agent needs a signed '{err.expected_type}' packet and could not admit one.",
        f"  reason: {err.reason} — {err.detail}",
        f"  required packet type: {err.expected_type}",
        f"  owing persona: {persona}",
        f"  {_resolve_assignment(err, api_url=api_url, pat=pat)}",
        "  three ways through:",
        f"    1. sign it   — a human with the {persona} slot signs the packet: "
        f"POST {base}/api/packets/{{packet_id}}/sign  (or the Sign button in the dossier's Required Inputs panel)",
        f"    2. upload it — the customer produced the document themselves: "
        f"POST {base}/api/packets/upload  {{type: '{err.expected_type}', subject_id: '{subject}', document: {{...}}}}",
        f"    3. declare it absent — the customer declined this step; the feature then reads yellow, never blocked: "
        f"POST {base}/api/packets/absent  {{type: '{err.expected_type}', subject_id: '{subject}', reason: '...'}}",
    ]
    return "\n".join(lines)
