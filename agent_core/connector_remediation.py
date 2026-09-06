"""The connector remediation pass — T1 Guide (unit R15, spec phase-b/33 `tasks/01`,
[ADR 0083](../docs/decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)).

This is **the first LLM call reachable from the hosted platform**. Two structural rules keep
it a bounded precedent rather than an eroding one, and both are enforced here rather than in
a prompt:

- **The implementation lives in `agent_core/`, behind the `LLMClient` protocol**
  (`agent_core/models/client.py`) — never a concrete client. The hosted app
  (`agent_monitoring/api.py`) calls `guide(...)` the way it already calls
  `agent_core.cloud_credentials`; `agent_monitoring/` gains no LLM logic, no provider
  knowledge and no prompt text (ADR 0083 §2, VD2).
- **The pass is input-gated to a closed, enumerated set** — `RemediationInput` has exactly
  the fields of ADR 0083 §2 and nothing else. No database handle, no cloud credential, no
  tool loop, no ability to call the customer's cloud (VD4). `ConnectorRemediationPass`
  takes one argument: an optional `LLMClient`.

What the model may do is narrow (ADR 0083 §3, VD5): produce the customer-facing explanation
and — when the knowledge base has no matching signature — propose a single remediation
command. It does **not** classify (R13 owns that; the class is echoed through untouched —
VD5, Review Note 2), it does not author a security artifact (a template / policy / role
binding — enforced by `_sanitise_command`, VD6 / Review Note 3), and no raw model text is
streamed to the customer: the surface renders the typed `RemediationResult`, and the named
steps come from a deterministic per-class list (VD11).

**Fail open** (ADR 0083 §Consequences, Review Note 6): if the model is unreachable, times
out, or returns something off-contract, the pass still returns R13's class plus the
knowledge-base answer (or, for `unclassified`, the provider's exact text). A connect flow
that cannot proceed because an LLM is down is worse than no remediation at all.

**No egress here.** This task uses the knowledge base and the model's own reading, nothing
more — `tasks/02` owns redacted external lookup and the shared cache. The pass runs only on
a failed connect / validate / first-use read and never on a timer (ADR 0068).

Telemetry lands in the hosted `llm_pass_telemetry` table (migration `0036`) — the first LLM
call outside a `runs` record, so unit P6's run-keyed telemetry does not reach it. The pass
returns a `PassTelemetry` in its outcome; `agent_monitoring/api.py` is the sole writer,
because the pass holds no database handle (VD2 / VD4).

**`tasks/02` adds the redacted egress boundary** (ADR 0083 §4, VD7/VD8). Every external
call this module makes — both the KB-hit phrasing call and the KB-miss lookup — now passes
through `redact_text` / `_redact_document` first, and the sole call to `self.llm_client.call`
is wrapped in `_egress_call`, whose parameter type (`RedactedText`) makes an unredacted
string a runtime `TypeError` rather than a convention (Review Note 4). A KB-miss failure is
additionally checked against `self.cache` (an injected `RemediationCache`, wired the same
way as `llm_client` — never part of `RemediationInput`) before any model call is attempted,
and a successful lookup is written back to it keyed by class + a redacted signature, so a
second org hitting the same failure costs no egress at all (VD8). The concrete cache — a DB
table — lives in `agent_monitoring/`, exactly as `PassTelemetry` does; this module only ever
sees the `RemediationCache` protocol. `CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP=false` is the
per-deployment switch: with it off, no call reaches `self.llm_client` at all (KB-hit
phrasing included), and a KB/cache miss degrades to `unclassified`'s shape — the provider's
exact text, honestly marked unrecognised (ADR 0083 §4.3) — rather than the class-based
fallback text used when the model is merely unreachable.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass, fields as dataclass_fields
from pathlib import Path
from typing import Mapping, Optional, Protocol, Sequence, Tuple, runtime_checkable

from agent_core.models.client import LLMClient

__all__ = [
    "KnowledgeBase",
    "KBEntry",
    "load_knowledge_base",
    "ClassifiedFailure",
    "RemediationInput",
    "RemediationResult",
    "PassTelemetry",
    "RemediationOutcome",
    "ConnectorRemediationPass",
    "guide",
    "named_steps_for",
    "redact_text",
    "RedactedText",
    "CachedRemediation",
    "RemediationCache",
    "external_lookup_enabled",
    "resolve_client",
    "cache_signature_and_redacted_text",
]

_log = logging.getLogger(__name__)

_KB_PATH = Path(__file__).parent / "knowledge" / "connector_remediation_kb.json"
_PROMPT_DIR = Path(__file__).parent / "prompts" / "connector_remediation"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")

#: Seconds to wait on the model before failing open. Onboarding-time, interactive screen —
#: a hang is worse than a knowledge-base answer.
_MODEL_TIMEOUT_SECONDS = float(os.environ.get("CONNECTOR_REMEDIATION_TIMEOUT_SECONDS") or "20")

#: What the customer sees while the pass runs — a deterministic list keyed on R13's class,
#: never authored by the model (ADR 0083 §6, VD11). Phrased as concrete checks, not spinner
#: text.
_STEPS_BY_CLASS: dict[str, Tuple[str, ...]] = {
    "service_disabled": (
        "Reading the error your cloud returned",
        "Checking which API is switched off in your project",
        "Preparing the exact command to enable it",
    ),
    "not_propagated": (
        "Reading the error your cloud returned",
        "Checking whether your cloud's authorization plane has finished updating",
    ),
    "permission_denied": (
        "Reading the error your cloud returned",
        "Checking the identity your cloud evaluated against the access you granted",
    ),
    "principal_not_found": (
        "Reading the error your cloud returned",
        "Checking whether the connect artifact finished creating the identity",
    ),
    "resource_conflict": (
        "Reading the error your cloud returned",
        "Checking which name already exists in your account",
    ),
    "scope_mismatch": (
        "Reading the error your cloud returned",
        "Comparing the access granted against the access requested",
    ),
    "over_privileged": (
        "Reading the configuration your cloud reported",
        "Comparing the roles held against the access requested",
    ),
    "input_invalid": (
        "Reading the error your cloud returned",
        "Cross-checking the values pasted back against each other",
    ),
    "platform_error": (
        "Retrying the check from our side",
    ),
    "unclassified": (
        "Reading the error your cloud returned",
        "Checking it against the failures we recognise",
    ),
}
_DEFAULT_STEPS: Tuple[str, ...] = (
    "Reading the error your cloud returned",
    "Checking it against the failures we recognise",
)

#: The one-sentence fallback when the model is unavailable and the knowledge base has no
#: match — enough to orient the customer without asserting anything specific.
_GENERIC_BY_CLASS: dict[str, str] = {
    "service_disabled": (
        "Your cloud reports that a service this connection needs is switched off in your "
        "project. The detailed diagnosis is unavailable right now — enabling the service "
        "the error names and checking again is the usual fix."
    ),
    "not_propagated": (
        "The connection looks correct but your cloud has not finished applying it. Wait a "
        "moment and check again."
    ),
    "permission_denied": (
        "Your cloud evaluated the identity we presented and refused the read. The connect "
        "artifact may not have run all the way through, or the scope was not granted. "
        "Re-running it and checking again is the usual fix."
    ),
    "principal_not_found": (
        "The identity we federate as does not exist in your cloud yet — the connect "
        "artifact was not run, or was run against a different account."
    ),
    "resource_conflict": (
        "A name our artifact used already exists in your account. This is ours to resolve; "
        "the detailed diagnosis is unavailable right now."
    ),
    "scope_mismatch": (
        "The connection works but does not cover everything that was requested. Re-running "
        "an artifact carrying the wider scope is the usual fix."
    ),
    "input_invalid": (
        "One of the values pasted back is malformed or does not match the others. "
        "Re-copying it from the connect artifact's output is the usual fix."
    ),
    "platform_error": (
        "This check could not complete on our side. This is not your configuration — "
        "checking again in a moment usually clears it."
    ),
    "unclassified": (
        "We do not recognise this error your cloud returned."
    ),
}

# --- The knowledge base -----------------------------------------------------------------


@dataclass(frozen=True)
class KBEntry:
    """One curated failure signature and its remediation (ADR 0083 §4). Data, loaded from
    `knowledge/connector_remediation_kb.json` — editable without touching this module, and
    the store `tasks/03`'s T3 escalation grows."""

    id: str
    failure_class: str
    provider: Optional[str]
    explanation: str
    command: Optional[str]
    retry: bool
    source: str
    operations: Tuple[str, ...] = ()
    provider_codes: Tuple[str, ...] = ()
    text_patterns: Tuple[str, ...] = ()


@dataclass(frozen=True)
class KnowledgeBase:
    version: str
    entries: Tuple[KBEntry, ...]


def _coerce_kb(raw: dict) -> KnowledgeBase:
    entries = []
    for e in raw.get("entries", []):
        match = e.get("match") or {}
        entries.append(
            KBEntry(
                id=str(e["id"]),
                failure_class=str(e["failure_class"]),
                provider=(e.get("provider") or None),
                explanation=str(e["explanation"]),
                command=(e.get("command") or None),
                retry=bool(e.get("retry", False)),
                source=str(e.get("source", "")),
                operations=tuple(match.get("operations") or ()),
                provider_codes=tuple(str(c) for c in (match.get("provider_codes") or ())),
                text_patterns=tuple(str(p) for p in (match.get("text_patterns") or ())),
            )
        )
    return KnowledgeBase(version=str(raw.get("kb_version", "unknown")), entries=tuple(entries))


_KB_CACHE: Optional[KnowledgeBase] = None


def load_knowledge_base() -> KnowledgeBase:
    """The curated knowledge base, parsed once per process."""
    global _KB_CACHE
    if _KB_CACHE is None:
        _KB_CACHE = _coerce_kb(json.loads(_KB_PATH.read_text(encoding="utf-8")))
    return _KB_CACHE


# --- The closed input set (ADR 0083 §2, VD4) ------------------------------------------


@dataclass(frozen=True)
class ClassifiedFailure:
    """R13's deterministic classification plus the provider's unedited text. One of the six
    enumerated inputs of ADR 0083 §2. The pass never re-derives `failure_class` (Review
    Note 2)."""

    failure_class: str
    provider: str
    operation: str
    raw_text: str
    provider_code: str = ""
    http_status: Optional[int] = None


@dataclass(frozen=True)
class RemediationInput:
    """The pass's inputs — a closed, enumerated set (ADR 0083 §2, VD4). Widening this fails
    the field-set assertion in the verification script until it is a deliberate change.

    There is **no** database handle, cloud credential, tool registry or free-form context
    here, by construction."""

    classified_failure: ClassifiedFailure
    grant_reference_fields: Mapping[str, str]
    requested_scopes: Tuple[str, ...]
    generated_artifact: Optional[str]
    preflight_declaration: Optional[str]
    knowledge_base: Tuple[KBEntry, ...]


#: The literal field set of `RemediationInput`, for the guard that keeps the input gate
#: closed (ADR 0083 §2 enumerates exactly these six).
REMEDIATION_INPUT_FIELDS = frozenset(
    {
        "classified_failure",
        "grant_reference_fields",
        "requested_scopes",
        "generated_artifact",
        "preflight_declaration",
        "knowledge_base",
    }
)


# --- The bounded output contract (Step 4) ---------------------------------------------


@dataclass(frozen=True)
class RemediationResult:
    """What the surface renders. The model can set **only** `explanation` and (in the
    no-knowledge-base branch) `command`; every other field is deterministic.

    There is deliberately no field for a class the model chose, a security assertion, or a
    rendered artifact — the type is the enforcement, not the prompt (Step 4, VD5/VD6)."""

    #: Echoed from R13's classification, unchanged. Never set from model output.
    failure_class: str
    #: Customer-facing cause, in their terms. A bounded slot the model may fill (VD5).
    explanation: str
    #: The exact one-line fix, or None. From the knowledge base, or a guarded model
    #: proposal, or None.
    command: Optional[str]
    #: Whether checking again (after the fix, or after waiting) is the right next move.
    retry_offered: bool
    #: `knowledge_base` — a curated signature matched · `model_proposal` — the model read
    #: the error and proposed this, shown as a suggestion · `unavailable` — the detailed
    #: diagnosis could not be produced (model down / off-contract, or `unclassified`).
    provenance: str
    #: True only for `unclassified`: `explanation` is then the provider's exact text and the
    #: surface states plainly that we do not recognise it.
    unrecognised: bool
    #: The deterministic per-class step list shown while the pass runs (VD11).
    steps: Tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "failure_class": self.failure_class,
            "explanation": self.explanation,
            "command": self.command,
            "retry_offered": self.retry_offered,
            "provenance": self.provenance,
            "unrecognised": self.unrecognised,
            "steps": list(self.steps),
        }


@dataclass(frozen=True)
class PassTelemetry:
    """Prompt-version and cost receipt for one pass (Review Note 10). Written to the hosted
    `llm_pass_telemetry` table by `agent_monitoring/api.py` — the pass has no DB handle."""

    prompt_version: str
    kb_version: str
    disposition: str  # kb_hit | model_proposal | cache_hit | lookup_disabled | failed_open | unclassified
    failure_class: str
    model: Optional[str] = None
    prompt_hash: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cost_usd: Optional[float] = None

    def as_row(self) -> dict:
        """The persistence shape for `model_pass_telemetry` (migration `0036`). Keys are
        deliberately connector/model-neutral so `agent_monitoring/` stores a telemetry row
        without gaining any model-pass vocabulary (ADR 0083 §2, VD2)."""
        return {
            "disposition": self.disposition,
            "failure_class": self.failure_class,
            "model": self.model,
            "pass_version": self.prompt_version,
            "pass_hash": self.prompt_hash,
            "kb_version": self.kb_version,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": self.cost_usd,
        }


@dataclass(frozen=True)
class RemediationOutcome:
    result: RemediationResult
    telemetry: PassTelemetry


# --- Redaction — the one egress boundary (tasks/02, ADR 0083 §4, VD7) ------------------
#
# A deterministic function with its own tests, applied at the boundary — never a prompt
# instruction telling the model to be careful (Review Note 4). Two passes:
#
#  1. **Known-value substitution.** Every value in `grant_reference_fields` except the
#     denylist below is replaced by a placeholder derived from its own field name (e.g.
#     `gcp_project` -> `[GCP_PROJECT]`). Deny-list, not allow-list, so a reference field
#     added later stays covered without a matching edit here — a GCP project id and an
#     Azure resource-group name have no safe generic shape, so this is the only thing that
#     catches them.
#  2. **Shape-based catch-all**, for identifiers that can appear in free text even when not
#     already known: an AWS/GCP-style long digit run, an AWS ARN, a GCP service-account
#     email, a GUID (Azure tenant/subscription ids), and the 48-hex-character opaque
#     `audience`/`external_id` shape (`agent_core/cloud_issuer.py::mint_opaque_identifier`).
#
# Placeholders are stable **within one call**: the same matched value always redacts to the
# same token for the life of one `_ShapeRedactor` instance (a second distinct value of the
# same kind gets a numbered token), so the redacted text still reads coherently.

#: Reference-field keys that are not per-org identifying and are left as plain text for a
#: coherent explanation (region, the cloud name, the grant's own status). Everything else in
#: `grant_reference_fields` is redacted by default.
_NON_SENSITIVE_REFERENCE_KEYS = frozenset({"cloud", "status", "aws_region"})

_SHAPE_PATTERNS: Tuple[Tuple[str, "re.Pattern"], ...] = (
    # ARN first: it embeds the 12-digit account id, which must not be left for the
    # numeric-id pattern below to partially re-match.
    ("AWS_ARN", re.compile(r"arn:aws[a-zA-Z0-9-]*:[a-zA-Z0-9-]+:[a-zA-Z0-9-]*:\d{12}:[^\s\"'<>,)]+")),
    # GUIDs before the numeric-id pattern too — a hex segment inside one could otherwise be
    # mistaken for a bare digit run.
    ("GUID", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")),
    ("GCP_SERVICE_ACCOUNT_EMAIL", re.compile(r"\b[a-zA-Z0-9][a-zA-Z0-9.\-_]*@[a-zA-Z0-9.\-_]+\.iam\.gserviceaccount\.com\b")),
    # A bare AWS account id or GCP project number — both are long, isolated digit runs.
    ("NUMERIC_ID", re.compile(r"(?<!\d)\d{9,14}(?!\d)")),
    # `mint_opaque_identifier` (agent_core/cloud_issuer.py) — 24 CSPRNG bytes as hex, no
    # prefix. This is the shape of a grant's `audience` or `external_id`.
    ("OPAQUE_ID", re.compile(r"\b[0-9a-f]{48}\b")),
)


class _ShapeRedactor:
    """Applies `_SHAPE_PATTERNS` in order over one call's worth of text, giving the same
    matched value the same placeholder everywhere it recurs."""

    def __init__(self) -> None:
        self._placeholder_for_value: dict[str, str] = {}
        self._next_index: dict[str, int] = {}

    def _placeholder(self, kind: str, value: str) -> str:
        cached = self._placeholder_for_value.get(value)
        if cached is not None:
            return cached
        n = self._next_index.get(kind, 0) + 1
        self._next_index[kind] = n
        token = f"[{kind}]" if n == 1 else f"[{kind}_{n}]"
        self._placeholder_for_value[value] = token
        return token

    def redact(self, text: str) -> str:
        out = text
        for kind, pattern in _SHAPE_PATTERNS:
            out = pattern.sub(lambda m, k=kind: self._placeholder(k, m.group(0)), out)
        return out


def _redact_string(text: str, known: Mapping[str, str], redactor: "_ShapeRedactor") -> str:
    if not text:
        return text
    out = text
    for value, placeholder in known.items():
        if value:
            out = out.replace(value, placeholder)
    return redactor.redact(out)


def _value_placeholder_map(known_values: Mapping[str, str]) -> dict:
    """`{field_name: raw_value}` -> `{raw_value: "[FIELD_NAME]"}` — the shape `_redact_string`
    / `_redact_document` consume (a value to find, and what to replace it with)."""
    return {
        str(value): f"[{key.upper()}]"
        for key, value in (known_values or {}).items()
        if value and len(str(value)) >= 4
    }


def redact_text(text: str, known_values: Optional[Mapping[str, str]] = None) -> str:
    """The deterministic redaction function at the egress boundary (VD7). `known_values` is
    a `{field_name: raw_value}` mapping (typically a grant's non-secret reference fields) —
    each is substituted for `[FIELD_NAME]` before the shape-based patterns run. Called
    directly by the cache signature and by `_redact_document`; also the function the
    verification script exercises against real identifier shapes (spec Criterion 1/2)."""
    return _redact_string(text or "", _value_placeholder_map(known_values or {}), _ShapeRedactor())


def _sensitive_reference_fields(grant_reference_fields: Mapping[str, str]) -> dict:
    """The subset of a grant's reference fields treated as per-org identifying — everything
    except the small deny-list (region, cloud name, status). `{field_name: raw_value}`,
    ready to hand to `redact_text` or (via `_value_placeholder_map`) to `_redact_document`."""
    return {
        key: value
        for key, value in grant_reference_fields.items()
        if key not in _NON_SENSITIVE_REFERENCE_KEYS and value
    }


def _redact_document(doc, known: Mapping[str, str]):
    """Walk a JSON-shaped document, redacting every string leaf with one shared
    `_ShapeRedactor` so the same identifier gets the same placeholder wherever it recurs
    across the whole document (Step 2: one function, applied uniformly)."""
    redactor = _ShapeRedactor()

    def walk(node):
        if isinstance(node, str):
            return _redact_string(node, known, redactor)
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(doc)


@dataclass(frozen=True)
class RedactedText:
    """The only type `_egress_call` accepts (Criterion 3). Constructing one is an explicit
    conversion — there is no path from a raw string to this type except through
    `redact_text` / `_redact_document`, and `_egress_call` raises `TypeError` on anything
    else, so an unredacted string reaching the model is a runtime error, not a lint."""

    text: str


# --- The org-wide shared cache (tasks/02, ADR 0083 §4, VD8) ---------------------------


@dataclass(frozen=True)
class CachedRemediation:
    """One shared-cache entry — safe to serve to any org (VD8, Criterion 6) because it is
    built only from a redacted egress call's own output, never from a grant's raw reference
    fields. `redacted_query` is the same already-redacted text the signature was computed
    from, kept only so a wrong entry can be found and deleted (Step 4, Criterion 9)."""

    explanation: str
    command: Optional[str]
    retry: bool
    redacted_query: str = ""
    learned_from: str = ""


@runtime_checkable
class RemediationCache(Protocol):
    """Org-wide, keyed by failure class + a redacted signature (VD8) — never per-org. Wired
    into `ConnectorRemediationPass` / `guide()` the same way `llm_client` is: an injected
    dependency, never part of `RemediationInput`'s closed field set (VD4 governs what the
    *model* sees, not how the class is wired). The concrete implementation is a DB table in
    `agent_monitoring/`; this pass holds no database handle of its own (VD2)."""

    def get(self, failure_class: str, signature: str) -> Optional[CachedRemediation]: ...

    def set(self, failure_class: str, signature: str, entry: CachedRemediation) -> None: ...


def _cache_signature(failure_class: str, provider: str, redacted_raw_text: str) -> str:
    """A stable fingerprint built **only** from already-redacted text plus the class and
    provider — never from a grant's reference fields — so two different orgs' failures of
    the same shape collide onto one cache entry (VD8) and the signature itself carries no
    identifier."""
    basis = f"{failure_class}|{(provider or '').lower()}|{redacted_raw_text}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:40]


def cache_signature_and_redacted_text(
    failure_class: str,
    provider: str,
    raw_text: str,
    grant_reference_fields: Optional[Mapping[str, str]] = None,
) -> Tuple[str, str]:
    """The exact `(signature, redacted_text)` pair `ConnectorRemediationPass.run`'s cache
    lookup computes internally — exposed so a T3 escalation (`tasks/03`,
    `agent_monitoring/api.py`) can write a cache entry that a later T1 cache lookup for the
    same failure will actually find. Calls the same two private helpers the internal path
    uses, so it can never compute a different signature for the same inputs."""
    redacted = redact_text(raw_text or "", _sensitive_reference_fields(grant_reference_fields or {}))
    return _cache_signature(failure_class, provider, redacted), redacted


def external_lookup_enabled() -> bool:
    """The per-deployment switch (Step 5). Read fresh on every call rather than cached at
    import time, so flipping it takes effect in a warm process and a verification script can
    exercise both states in one run. Off does not degrade the connect flow (Criterion 8) —
    the knowledge base and the cache still answer; only a call to `self.llm_client` is
    gated."""
    raw = os.environ.get("CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


# --- The pass ------------------------------------------------------------------------


def named_steps_for(failure_class: str) -> Tuple[str, ...]:
    return _STEPS_BY_CLASS.get(failure_class, _DEFAULT_STEPS)


def load_prompt(prompt_dir: Path) -> Tuple[str, str, str]:
    """Read a connector prompt pair and its `<!-- prompt_version: N -->` marker.
    Shared with `connector_escalation` through the existing module edge (map/02)."""
    system = (prompt_dir / "system.md").read_text(encoding="utf-8")
    user = (prompt_dir / "user.md").read_text(encoding="utf-8")
    m = _PROMPT_VERSION_RE.search(system)
    if not m:
        raise RuntimeError(f"{prompt_dir / 'system.md'} has no '<!-- prompt_version: N -->' marker")
    return system, user, m.group(1)


def _load_prompt() -> Tuple[str, str, str]:
    return load_prompt(_PROMPT_DIR)


_TEMPLATE_SHAPED = re.compile(
    r"AWSTemplateFormatVersion|\"Resources\"|\"Statement\"|\bEffect\b|resource\s+\"|<\?xml|\{\s*\"",
    re.IGNORECASE,
)


def _sanitise_command(value: Optional[str]) -> Optional[str]:
    """A remediation command is one shell line. Anything that looks like a template, a
    policy document or a multi-line script is dropped to None — a model must never emit a
    security artifact into a customer's account, not even by way of a 'command' field
    (VD6, Review Note 3)."""
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if text.count("\n") > 1 or len(text) > 400:
        return None
    if _TEMPLATE_SHAPED.search(text):
        return None
    return text


def _sanitise_explanation(value: str, *, fallback: str) -> str:
    text = (value or "").strip()
    # Strip a fenced block the model may have wrapped it in.
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", text).strip()
    if not text:
        return fallback
    if len(text) > 1500:
        text = text[:1500].rstrip() + "…"
    return text


class ConnectorRemediationPass:
    """One pass. Constructed with an optional `LLMClient`, an optional `RemediationCache`,
    and **nothing else** (VD4) — the verification script asserts the signature. `cache` is
    wired exactly like `llm_client`: an injected dependency, not part of `RemediationInput`."""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        cache: Optional[RemediationCache] = None,
    ):
        self.llm_client = llm_client
        self.cache = cache
        self._model_name: Optional[str] = None
        if llm_client is not None:
            self._model_name = getattr(getattr(llm_client, "config", None), "model", None)

    # -- knowledge-base matching (deterministic) --

    def _match_kb(self, inp: RemediationInput) -> Optional[KBEntry]:
        fc = inp.classified_failure.failure_class
        provider = (inp.classified_failure.provider or "").lower()
        operation = (inp.classified_failure.operation or "").lower()
        code = (inp.classified_failure.provider_code or "").lower()
        text = inp.classified_failure.raw_text or ""

        best: Optional[Tuple[int, KBEntry]] = None
        for entry in inp.knowledge_base:
            if entry.failure_class != fc:
                continue
            if entry.provider and entry.provider.lower() != provider:
                continue
            score = 0
            constrained = bool(entry.operations or entry.provider_codes or entry.text_patterns)
            if entry.operations and any(op.lower() in operation for op in entry.operations):
                score += 2
            if entry.provider_codes and any(c.lower() == code for c in entry.provider_codes if code):
                score += 3
            if entry.text_patterns:
                for pat in entry.text_patterns:
                    try:
                        if re.search(pat, text, re.IGNORECASE):
                            score += 2
                            break
                    except re.error:
                        if pat.lower() in text.lower():
                            score += 2
                            break
            # A constrained entry needs at least one soft signal; an unconstrained entry
            # (just class + provider) is accepted on that alone.
            if constrained and score == 0:
                continue
            if best is None or score > best[0]:
                best = (score, entry)
        return best[1] if best else None

    # -- deterministic command resolution --

    def _substitutions(self, inp: RemediationInput) -> dict:
        ref = {k: str(v) for k, v in inp.grant_reference_fields.items()}
        subs = {
            "project": ref.get("gcp_project") or "YOUR_PROJECT_ID",
            # A placeholder, not a guessed name (ADR 0084 §1): stack names are per-grant,
            # so the only grants reaching this fallback are pre-`external_id` ones whose
            # deployed stack carries whatever the customer called it. `vyomgrid-cloud-grant`
            # stood here until 2026-09-05 and was doubly wrong — the base is
            # `vyomgrid-federated-read` and it is suffixed — so the emitted `delete-stack`
            # named a stack that does not exist. Matches `YOUR_PROJECT_ID` above.
            "stack": ref.get("aws_stack_name") or "YOUR_STACK_NAME",
            "region": ref.get("aws_region") or "us-east-1",
        }
        subs["gcp_enable_command"] = self._gcp_enable_command(inp, subs["project"])
        return subs

    def _gcp_enable_command(self, inp: RemediationInput, project: str) -> str:
        """The exact `gcloud services enable …` line for a GCP `service_disabled` failure —
        reuses the R13 helper so the guide's command is byte-identical to the one R13
        already stored on the failing check (`tasks/02` Step 4)."""
        try:
            from agent_core.cloud_credentials import gcp_service_disabled_remediation

            return gcp_service_disabled_remediation(
                inp.classified_failure.operation or "read",
                inp.classified_failure.raw_text,
                project,
                inp.requested_scopes,
            )
        except Exception:  # noqa: BLE001 — the helper is best-effort here; fall back below
            return f'gcloud services enable iamcredentials.googleapis.com --project="{project}"'

    def _fill(self, template: Optional[str], subs: dict) -> Optional[str]:
        if not template:
            return None
        out = template
        for key, value in subs.items():
            out = out.replace("{" + key + "}", value)
        return _sanitise_command(out)

    # -- the model call (bounded slots only, timed, fail-open, redacted) --

    def _egress_call(self, system: str, payload: RedactedText) -> str:
        """The pass's **one** call site to an external model (Criterion 3). `payload` must
        already be `RedactedText` — the only way to construct one is through `redact_text` /
        `_redact_document` — so an unredacted string reaching here raises, rather than
        silently egressing (VD7, Review Note 4)."""
        if not isinstance(payload, RedactedText):
            raise TypeError(
                "connector remediation egress requires RedactedText, got "
                f"{type(payload).__name__}"
            )
        return self.llm_client.call(system, payload.text)

    def _call_model(self, inp: RemediationInput, kb_entry: Optional[KBEntry]):
        """Returns `(parsed_dict | None, PassTelemetry-ish tuple)`. Never raises — every
        failure path returns `None` and the caller fails open. Gated by the per-deployment
        switch (`external_lookup_enabled`) as well as by whether a client is configured, so
        **no** call — KB-hit phrasing included — reaches `self.llm_client` with the switch
        off (Criterion 8)."""
        if self.llm_client is None or not external_lookup_enabled():
            return None, (None, None, None, None)
        try:
            system, user_template, version = _load_prompt()
        except Exception:  # noqa: BLE001
            _log.exception("connector remediation: prompt load failed")
            return None, (None, None, None, None)

        doc = self._input_document(inp, kb_entry)
        known = _value_placeholder_map(_sensitive_reference_fields(inp.grant_reference_fields))
        redacted_doc = _redact_document(doc, known)
        user_content = user_template.replace(
            "{{INPUT_DOCUMENT}}", json.dumps(redacted_doc, indent=2, sort_keys=True)
        )

        prompt_hash = None
        try:
            from agent_core.agents.base import effective_prompt_hash

            prompt_hash = effective_prompt_hash(system, user_content)
        except Exception:  # noqa: BLE001
            pass

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                raw = ex.submit(
                    self._egress_call, system, RedactedText(user_content)
                ).result(timeout=_MODEL_TIMEOUT_SECONDS)
        except concurrent.futures.TimeoutError:
            _log.warning("connector remediation: model timed out after %ss; failing open", _MODEL_TIMEOUT_SECONDS)
            return None, (prompt_hash, None, None, None)
        except Exception:  # noqa: BLE001
            _log.warning("connector remediation: model call failed; failing open", exc_info=True)
            return None, (prompt_hash, None, None, None)

        usage = getattr(self.llm_client, "last_usage", None)
        in_tok = getattr(usage, "input_tokens", None)
        out_tok = getattr(usage, "output_tokens", None)
        cost = getattr(usage, "cost_usd", None)
        parsed = _parse_model_json(raw)
        return parsed, (prompt_hash, in_tok, out_tok, cost)

    def _input_document(self, inp: RemediationInput, kb_entry: Optional[KBEntry]) -> dict:
        artifact = inp.generated_artifact
        if artifact and len(artifact) > 2000:
            artifact = artifact[:2000] + "\n… (truncated)"
        known_fix = None
        if kb_entry is not None:
            known_fix = {"explanation": kb_entry.explanation, "command": kb_entry.command}
        return {
            "failure_class": inp.classified_failure.failure_class,
            "provider": inp.classified_failure.provider,
            "operation": inp.classified_failure.operation,
            "provider_error_code": inp.classified_failure.provider_code,
            "provider_error_text": inp.classified_failure.raw_text,
            "requested_scopes": list(inp.requested_scopes),
            "connection_reference": dict(inp.grant_reference_fields),
            "preflight_can_create_identity": inp.preflight_declaration,
            "generated_artifact_excerpt": artifact,
            "known_fix": known_fix,
        }

    # -- the entry point --

    def run(self, inp: RemediationInput) -> RemediationOutcome:
        fc = inp.classified_failure.failure_class or "unclassified"
        steps = named_steps_for(fc)
        _, _, prompt_version = _safe_prompt_version()
        kb_version = load_knowledge_base().version

        def _telemetry(disposition: str, model_bits=(None, None, None, None)) -> PassTelemetry:
            prompt_hash, in_tok, out_tok, cost = model_bits
            return PassTelemetry(
                prompt_version=prompt_version,
                kb_version=kb_version,
                disposition=disposition,
                failure_class=fc,
                model=self._model_name if disposition == "model_proposal" or in_tok is not None else None,
                prompt_hash=prompt_hash,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=cost,
            )

        # `unclassified` — the provider's exact text, byte-equal, and we say we do not
        # recognise it. No model call (Step 3 / Criterion 11).
        if fc == "unclassified":
            result = RemediationResult(
                failure_class=fc,
                explanation=inp.classified_failure.raw_text,
                command=None,
                retry_offered=False,
                provenance="unavailable",
                unrecognised=True,
                steps=steps,
            )
            return RemediationOutcome(result, _telemetry("unclassified"))

        kb_entry = self._match_kb(inp)
        subs = self._substitutions(inp)

        if kb_entry is not None:
            explanation = kb_entry.explanation
            command = self._resolve_kb_command(fc, kb_entry, subs)
            retry = kb_entry.retry
            # The model's role is narrowed to phrasing (Step 3). If it answers, take its
            # explanation only; the command stays the knowledge base's. If it does not,
            # the knowledge-base text stands.
            parsed, model_bits = self._call_model(inp, kb_entry)
            if parsed and isinstance(parsed.get("explanation"), str):
                explanation = _sanitise_explanation(parsed["explanation"], fallback=kb_entry.explanation)
            result = RemediationResult(
                failure_class=fc,
                explanation=explanation,
                command=command,
                retry_offered=retry,
                provenance="knowledge_base",
                unrecognised=False,
                steps=steps,
            )
            return RemediationOutcome(result, _telemetry("kb_hit", model_bits))

        # No knowledge-base signature — the lookup (tasks/02, ADR 0083 §4). Cache first
        # (never gated by the switch — a local read, not egress; VD8), then the model.
        redacted_raw = redact_text(
            inp.classified_failure.raw_text or "",
            _sensitive_reference_fields(inp.grant_reference_fields),
        )
        signature = _cache_signature(fc, inp.classified_failure.provider, redacted_raw)

        if self.cache is not None:
            cached = self.cache.get(fc, signature)
            if cached is not None:
                result = RemediationResult(
                    failure_class=fc,
                    explanation=cached.explanation,
                    command=_sanitise_command(cached.command),
                    retry_offered=cached.retry,
                    provenance="model_proposal",
                    unrecognised=False,
                    steps=steps,
                )
                return RemediationOutcome(result, _telemetry("cache_hit"))

        if not external_lookup_enabled():
            # The switch is off (Step 5): no external call under any input. This is
            # distinct from the model being merely unreachable below — a deliberate,
            # permanent configuration degrades honestly to `unclassified`'s shape rather
            # than a per-class guess (ADR 0083 §4.3, Criterion 7).
            result = RemediationResult(
                failure_class=fc,
                explanation=inp.classified_failure.raw_text,
                command=None,
                retry_offered=False,
                provenance="unavailable",
                unrecognised=True,
                steps=steps,
            )
            return RemediationOutcome(result, _telemetry("lookup_disabled"))

        # The model reads the (redacted) error and proposes a step, marked as a proposal
        # (Step 3). A usable answer is written back to the shared cache so the next org
        # to hit this same signature costs no egress (VD8).
        parsed, model_bits = self._call_model(inp, None)
        if parsed and isinstance(parsed.get("explanation"), str) and parsed["explanation"].strip():
            explanation = _sanitise_explanation(parsed["explanation"], fallback=_GENERIC_BY_CLASS.get(fc, ""))
            command = _sanitise_command(parsed.get("proposed_command"))
            retry = bool(parsed.get("retry", fc == "not_propagated"))
            if self.cache is not None:
                self.cache.set(
                    fc,
                    signature,
                    CachedRemediation(
                        explanation=explanation,
                        command=command,
                        retry=retry,
                        redacted_query=redacted_raw,
                        learned_from=f"connector_remediation:{self._model_name or 'model'}",
                    ),
                )
            result = RemediationResult(
                failure_class=fc,
                explanation=explanation,
                command=command,
                retry_offered=retry,
                provenance="model_proposal",
                unrecognised=False,
                steps=steps,
            )
            return RemediationOutcome(result, _telemetry("model_proposal", model_bits))

        # Fail open: no knowledge base, no cache, no usable model answer — the model is
        # unreachable or off-contract (Step 6, Review Note 6), not the switch above.
        result = RemediationResult(
            failure_class=fc,
            explanation=_GENERIC_BY_CLASS.get(fc, "We could not produce a detailed diagnosis for this failure."),
            command=None,
            retry_offered=(fc == "not_propagated"),
            provenance="unavailable",
            unrecognised=False,
            steps=steps,
        )
        return RemediationOutcome(result, _telemetry("failed_open", model_bits))

    def _resolve_kb_command(self, fc: str, entry: KBEntry, subs: dict) -> Optional[str]:
        # GCP `service_disabled` always derives its command from R13's helper so the guide
        # and the stored evidence agree (Step 3 / Criterion 8).
        if fc == "service_disabled" and (entry.provider or "").lower() == "gcp":
            return _sanitise_command(subs.get("gcp_enable_command"))
        return self._fill(entry.command, subs)


def _safe_prompt_version() -> Tuple[str, str, str]:
    try:
        return _load_prompt()
    except Exception:  # noqa: BLE001
        return "", "", "unknown"


def _parse_model_json(raw: Optional[str]) -> Optional[dict]:
    if not raw or not raw.strip():
        return None
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    try:
        obj = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    return obj


# --- The single hosted entry point --------------------------------------------------

_CLIENT_CACHE_SET = False
_CLIENT_CACHE: Optional[LLMClient] = None


def _build_client() -> Optional[LLMClient]:
    """Resolve an `LLMClient` from config alone — the same seam every agent uses
    (`agent_core/cli_config.py`). Returns `None` when nothing can make a call; the pass
    then answers from the knowledge base only.

    Hosted note: the `claude` CLI is not on the App Service image, so an Agent-SDK config
    with no `ANTHROPIC_API_KEY` is treated as no client rather than a call that will fail
    slowly. Set `AGENT_LLM_PROVIDER=fireworks` (+ `FIREWORKS_API_KEY`) to enable the pass in
    a deployment."""
    global _CLIENT_CACHE_SET, _CLIENT_CACHE
    if _CLIENT_CACHE_SET:
        return _CLIENT_CACHE
    _CLIENT_CACHE_SET = True
    try:
        from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
        from agent_core.models.agent_sdk_client import AgentSDKConfig

        cfg = load_config(Path.cwd(), agent="connector_remediation")
        if isinstance(cfg, AgentSDKConfig) and not os.environ.get("ANTHROPIC_API_KEY"):
            _CLIENT_CACHE = None
        elif not config_has_credentials(cfg):
            _CLIENT_CACHE = None
        else:
            _CLIENT_CACHE = build_llm_client(cfg)
    except Exception:  # noqa: BLE001
        _log.warning("connector remediation: no LLM client available; knowledge-base only", exc_info=True)
        _CLIENT_CACHE = None
    return _CLIENT_CACHE


def resolve_client() -> Optional[LLMClient]:
    """The same process-wide client `guide()` uses, exposed for `connector_escalation.py`'s
    `judge_escalation` (unit R15 `tasks/03`) so both bounded calls share one resolution
    path and one cache — never a second, independently-configured client seam."""
    return _build_client()


def guide(
    *,
    failure_class: Optional[str],
    provider: str,
    operation: str = "",
    provider_raw_text: str = "",
    provider_code: str = "",
    http_status: Optional[int] = None,
    grant_reference_fields: Optional[Mapping[str, str]] = None,
    requested_scopes: Sequence[str] = (),
    generated_artifact: Optional[str] = None,
    preflight_declaration: Optional[str] = None,
    llm_client: Optional[LLMClient] = None,
    cache: Optional[RemediationCache] = None,
) -> RemediationOutcome:
    """Run T1 Guide for one classified connector failure. **Never raises** — the ultimate
    fail-open (ADR 0083 §Consequences).

    `agent_monitoring/api.py` calls this the way it calls `cloud_credentials.validate_*` and
    persists `outcome.telemetry`; the pass itself touches no database and no cloud. `cache`
    is the org-wide shared cache (`tasks/02`, VD8) — `agent_monitoring/api.py` injects a DB-
    backed one; omitted, the pass answers from the knowledge base and the model alone."""
    inp = RemediationInput(
        classified_failure=ClassifiedFailure(
            failure_class=(failure_class or "unclassified"),
            provider=(provider or ""),
            operation=(operation or ""),
            raw_text=(provider_raw_text or ""),
            provider_code=(provider_code or ""),
            http_status=http_status,
        ),
        grant_reference_fields=dict(grant_reference_fields or {}),
        requested_scopes=tuple(requested_scopes or ()),
        generated_artifact=generated_artifact,
        preflight_declaration=preflight_declaration,
        knowledge_base=load_knowledge_base().entries,
    )
    client = llm_client if llm_client is not None else _build_client()
    try:
        return ConnectorRemediationPass(client, cache).run(inp)
    except Exception:  # noqa: BLE001 — a connector flow must not break because the pass did
        _log.exception("connector remediation pass raised; failing open to R13 class + KB")
        return _fail_open_outcome(inp)


def _fail_open_outcome(inp: RemediationInput) -> RemediationOutcome:
    fc = inp.classified_failure.failure_class or "unclassified"
    kb_version = load_knowledge_base().version
    try:
        _, _, prompt_version = _load_prompt()
    except Exception:  # noqa: BLE001
        prompt_version = "unknown"
    if fc == "unclassified":
        explanation, unrecognised = inp.classified_failure.raw_text, True
    else:
        explanation, unrecognised = _GENERIC_BY_CLASS.get(fc, "The detailed diagnosis is unavailable."), False
    result = RemediationResult(
        failure_class=fc,
        explanation=explanation,
        command=None,
        retry_offered=(fc == "not_propagated"),
        provenance="unavailable",
        unrecognised=unrecognised,
        steps=named_steps_for(fc),
    )
    return RemediationOutcome(
        result,
        PassTelemetry(
            prompt_version=prompt_version,
            kb_version=kb_version,
            disposition="failed_open",
            failure_class=fc,
        ),
    )


# A late guard: if `RemediationInput` grows a field, the input gate is no longer the closed
# set ADR 0083 §2 specifies — fail import rather than ship a wider surface silently.
_actual_fields = {f.name for f in dataclass_fields(RemediationInput)}
if _actual_fields != set(REMEDIATION_INPUT_FIELDS):
    raise RuntimeError(
        "RemediationInput fields drifted from ADR 0083 §2's closed set: "
        f"{sorted(_actual_fields)} != {sorted(REMEDIATION_INPUT_FIELDS)}"
    )
