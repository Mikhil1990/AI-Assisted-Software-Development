"""The connector failure taxonomy — one deterministic classifier, fed by per-connector
tables (unit R13, spec phase-b/31 `tasks/02`,
[ADR 0081](../docs/decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
§3–§5).

Every failed exchange, read, validate or artifact render a connector performs resolves to
one of ten **connector-generic** classes *before* it reaches any surface. The class — not
the provider's prose — is what the API returns, what the UI keys its message on, and what
ADR 0083's remediation pass dispatches on. The provider's original text is always carried
alongside and is never discarded or paraphrased away.

Three properties this module exists to protect:

- **The taxonomy is generic.** Nothing here names a provider, a cloud, an API or a CLI. The
  ten classes are defined by *what went wrong*, so the cloud, ticketing, documentation and
  observability connector families all adopt the same enum. Per-connector knowledge (which
  of a provider's structured error codes means which class) lives in tables the connector
  registers with `register_provider_failures`, never in this file.
- **Classification is deterministic and unit-testable.** There is no model, no heuristic
  that cannot be reproduced from its inputs, and no network call. `classify` is a pure
  function of a `FailureObservation` plus the registered tables (VD5).
- **`UNCLASSIFIED` stays reachable.** A classifier that always finds a class is a
  classifier that lies. When nothing matches, the caller is told exactly that and shows
  the provider's unedited text.

The single most important function here is `is_evidence_of_least_privilege`. It decides
whether a surface may tell a customer "we cannot read this" — and it is `True` for
`PERMISSION_DENIED` and nothing else. A `SERVICE_DISABLED`-shaped denial is byte-identical
on an over-privileged account and therefore proves nothing (ADR 0081 §5).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Union

__all__ = [
    "FailureClass",
    "ALL_FAILURE_CLASSES",
    "FailureObservation",
    "register_provider_failures",
    "provider_is_registered",
    "classify",
    "is_evidence_of_least_privilege",
    "outcome_failure_class",
]


class FailureClass(str, Enum):
    """The ten connector failure classes of ADR 0081 §3, frozen.

    Adding a member later is an ADR-free change; **changing what an existing member means
    is not**, because remediation behaviour and customer-facing copy both key on it (VD4).

    Each member is described in terms of *what went wrong*, never in terms of any one
    connector's mechanism, so a ticketing or documentation connector can raise the same
    class for the analogous failure.
    """

    #: The grant/connection is correct, but the provider's authorization plane has not yet
    #: converged. The honest next move is to wait and retry, not to change anything.
    NOT_PROPAGATED = "not_propagated"

    #: A capability the *connector mechanism itself* depends on is switched off on the
    #: provider's side. Not a permission problem — it is identical on an over-privileged
    #: account — and the fix is a single enable action the connector can name exactly.
    SERVICE_DISABLED = "service_disabled"

    #: The provider evaluated the identity we present and refused it. The credential or
    #: artifact did not fully take effect, or the scope was never granted. This is the only
    #: class that is evidence of a least-privilege boundary.
    PERMISSION_DENIED = "permission_denied"

    #: The identity we federate or authenticate as does not exist yet on the provider's
    #: side — the artifact was not run at all, or was run against the wrong account.
    PRINCIPAL_NOT_FOUND = "principal_not_found"

    #: A name the connector chose already exists in the customer's account. Ours to
    #: resolve, by disambiguating the name we generate.
    RESOURCE_CONFLICT = "resource_conflict"

    #: The connection works but does not cover the scope that was asked for. The fix is to
    #: re-run a re-rendered artifact carrying the wider scope.
    SCOPE_MISMATCH = "scope_mismatch"

    #: The connection works and grants *more* than was asked for. Always a warning, never a
    #: block — the customer's own access control is the authority on what they grant.
    OVER_PRIVILEGED = "over_privileged"

    #: A value the customer pasted back is malformed or internally inconsistent. Correctable
    #: in place, with no call to the provider.
    INPUT_INVALID = "input_invalid"

    #: The failure originated inside *our* process — a missing optional dependency, an
    #: endpoint we own being unreachable, an unhandled error, a serialization failure.
    #: Never the customer's configuration.
    PLATFORM_ERROR = "platform_error"

    #: Nothing matched. A first-class outcome: the surface shows the provider's exact text,
    #: unedited, and states that we do not recognise it.
    UNCLASSIFIED = "unclassified"


#: The literal ten-member set, for the assertion that guards the taxonomy against silent
#: growth — a new member fails an equality check until it is deliberately acknowledged.
ALL_FAILURE_CLASSES = frozenset(FailureClass)


@dataclass(frozen=True)
class FailureObservation:
    """One structured observation of a connector failure, assembled by a connector-specific
    input adapter and handed to `classify`.

    Every field is optional except `provider` and `operation`, because different failure
    paths surface different amounts of structure — a gRPC error carries a status code, an
    HTTP error a body, a wrapped exception only a message. `classify` prefers whatever
    structure is present and falls back to `message` last.
    """

    #: An opaque connector key — the string a connector passed to
    #: `register_provider_failures`. Never inspected for meaning here; it only selects the
    #: table.
    provider: str
    #: What the connector was doing: `"exchange"`, `"read:<scope>"`, `"template_render"`, …
    #: Free-form; carried through so a caller can vary remediation by operation.
    operation: str
    #: The provider's own structured error code / reason, verbatim and untranslated
    #: (a gRPC status name, an HTTP error `code`, an IAM error `Code`, …).
    provider_code: str = ""
    #: The HTTP status, when the failure came over HTTP. Deliberately *not* used to
    #: classify — the whole point of the taxonomy is that one status maps to several
    #: classes — but carried for surfaces that want to show it.
    http_status: Optional[int] = None
    #: The provider's unedited human-readable text. The fallback signal, and also what a
    #: surface shows verbatim on `UNCLASSIFIED`.
    message: str = ""
    #: `True` when the exception was raised inside our own process before the provider was
    #: ever contacted. Forces `PLATFORM_ERROR`.
    platform_origin: bool = False
    #: `True` when the connector has already determined, from its own structured evidence
    #: (e.g. a list of write-capable roles) or from prose it emitted itself, that the grant
    #: is over-privileged. Forces `OVER_PRIVILEGED`.
    over_privileged: bool = False
    #: Extra provider-supplied key/values (an `ErrorInfo.metadata` map, say), for adapters
    #: that can extract them. Not used by `classify`; available to remediation helpers.
    metadata: Dict[str, str] = field(default_factory=dict)


#: `provider key -> (code_table, text_patterns)`. `code_table` maps a provider's exact
#: structured error code to a `FailureClass`; `text_patterns` is an ordered list of
#: `(compiled_regex, FailureClass)` tried only when no structured code matched. Populated
#: by connectors at import time via `register_provider_failures`; this module ships it
#: empty, exactly as `cloud_credentials._ADAPTERS` ships per-cloud.
_REGISTRY: Dict[str, Tuple[Dict[str, FailureClass], List[Tuple["re.Pattern[str]", FailureClass]]]] = {}


def register_provider_failures(
    provider: str,
    *,
    codes: Dict[str, FailureClass],
    text_patterns: Optional[List[Tuple[str, FailureClass]]] = None,
) -> None:
    """Register one connector's failure tables.

    `codes` is matched first and exactly (case-insensitively) against
    `FailureObservation.provider_code`. `text_patterns` — `(pattern, class)` pairs, each
    pattern a substring-or-regex searched case-insensitively against
    `FailureObservation.message` — is the documented fallback, tried in order, only when no
    code matched. Every text pattern a connector registers should carry a comment at its
    definition site naming the observed provider string it was derived from (ADR 0081 §3,
    `tasks/02` Step 3).

    Re-registering a provider replaces its tables — connectors register once at import.
    """
    compiled = [
        (re.compile(pattern, re.IGNORECASE), cls) for pattern, cls in (text_patterns or [])
    ]
    _REGISTRY[provider] = ({k.lower(): v for k, v in codes.items()}, compiled)


def provider_is_registered(provider: str) -> bool:
    return provider in _REGISTRY


def classify(observation: FailureObservation) -> FailureClass:
    """Map one `FailureObservation` to exactly one `FailureClass`, deterministically.

    Order of resolution:

    1. `platform_origin` → `PLATFORM_ERROR` (a failure on our side is never attributed to
       the customer's configuration, regardless of what any provider code says).
    2. `over_privileged` → `OVER_PRIVILEGED` (the connector already adjudicated this from
       structured evidence; one class, whether the signal was a structured role list or
       prose the connector emitted itself — `tasks/02` Step 5).
    3. An exact, case-insensitive match of `provider_code` in the provider's registered
       code table.
    4. The first registered text pattern that matches `message`.
    5. `UNCLASSIFIED` — and this path is reachable by construction: nothing here
       default-maps to a nearest neighbour.
    """
    if observation.platform_origin:
        return FailureClass.PLATFORM_ERROR
    if observation.over_privileged:
        return FailureClass.OVER_PRIVILEGED

    code_table, text_patterns = _REGISTRY.get(observation.provider, ({}, []))

    code = (observation.provider_code or "").strip().lower()
    if code and code in code_table:
        return code_table[code]

    message = observation.message or ""
    if message:
        for pattern, cls in text_patterns:
            if pattern.search(message):
                return cls

    return FailureClass.UNCLASSIFIED


_ClassLike = Union[FailureClass, FailureObservation, str, None]


def _as_class(value: _ClassLike) -> FailureClass:
    if isinstance(value, FailureObservation):
        return classify(value)
    if isinstance(value, FailureClass):
        return value
    if value is None:
        return FailureClass.UNCLASSIFIED
    try:
        return FailureClass(str(value))
    except ValueError:
        return FailureClass.UNCLASSIFIED


def is_evidence_of_least_privilege(observation: _ClassLike) -> bool:
    """Whether a denial is genuine proof of a least-privilege boundary.

    `True` for `PERMISSION_DENIED` and **nothing else** — not for `SERVICE_DISABLED`, not
    for `NOT_PROPAGATED`, not for `UNCLASSIFIED`.

    Why the asymmetry matters: a `SERVICE_DISABLED` denial (an API switched off in the
    customer's project) returns the *same* HTTP status and a similar-looking body as a real
    permission refusal, and it fails **identically on an over-privileged account** — an
    account holding every role would hit it too. So rendering it as "look, we cannot read
    your logs" would be a false security claim in the customer's own UI (ADR 0081 §5). Only
    a provider that evaluated our identity and said no is evidence, and that is
    `PERMISSION_DENIED` alone.

    Accepts a `FailureClass`, a `FailureObservation` (which it classifies), or the class's
    string value.
    """
    return _as_class(observation) is FailureClass.PERMISSION_DENIED


def outcome_failure_class(
    checks: List[dict], *, over_privileged: bool, active: bool
) -> Optional[str]:
    """The one top-level class for a whole validation outcome.

    - `over_privileged` (the connection works but grants more than asked) → `over_privileged`,
      even when the outcome is otherwise `active` — this is the case that must stay loud.
    - otherwise, an `active` outcome has no failure class → `None`.
    - otherwise, the class of the decisive failing check: the last check that was actually
      run (`checked`), failed (`ok is False`) and carries a `failure_class`.
    - a non-active outcome with no classified failing check → `unclassified` (a failure we
      could not type is still a failure, and must not read as a clean `None`).

    Returns the class's string value, matching the `validation_failure_class` column.
    """
    if over_privileged:
        return FailureClass.OVER_PRIVILEGED.value
    if active:
        return None
    for check in reversed(checks):
        if check.get("checked") and check.get("ok") is False and check.get("failure_class"):
            return str(check["failure_class"])
    return FailureClass.UNCLASSIFIED.value
