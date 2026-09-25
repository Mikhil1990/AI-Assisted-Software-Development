"""The bounded shape-review pass for a customer-uploaded packet (unit D10,
[ADR 0099](../docs/decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §5,
spec phase-d/19 `tasks/07`).

When a customer declines to run a step, we publish the packet type's declared shape,
they produce the document themselves and upload it. This pass checks the uploaded
document against that declared shape and returns **exactly one** of
``usable`` / ``thin`` / ``missing_fields`` plus the list of fields that are missing or
thin.

**It informs; it never signs** (ADR 0035, ADR 0099 §5, VD9). A ``usable`` verdict leaves
the packet ``draft``. Nothing in this module — and nothing that calls it — moves a packet
to ``signed``; only ``POST /api/packets/{id}/sign``, a human action, does that. The verdict
is review metadata that feeds `agent_monitoring.yellow` and is shown to the human signer.

**It is the shape of [ADR 0083](../docs/decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md),
not a new agent** (VD10):

- **Input-gated.** `ShapeReviewInput` is a closed, enumerated set — the packet type, the
  declared shape, and the uploaded document. No database handle, no repository access, no
  tool loop, no network reach beyond the one model call. A late guard fails import if the
  field set drifts.
- **One call, bounded.** A single `LLMClient.call`, size-capped input, wrapped in a
  timeout. No retries, no fan-out.
- **Hosted, never in a customer runtime.** `agent_monitoring/api` calls `review_shape(...)`
  the way it already calls `agent_core.connector_remediation.guide(...)`; `agent_monitoring/`
  gains no prompt text and no model knowledge.
- **Workload class C** under [ADR 0069](../docs/decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)
  — structured output on a fail-closed path, temperature 0.0–0.2, grammar mode — because a
  caller parses and branches on the verdict. The agent key `shape_review` is added **to
  class C**; it is not a new class and not a key outside one.

**Failure is safe** (Step 6, Criterion 5). Every failure path — no credentials, a timeout,
an unreachable model, an off-contract reply — raises `ShapeReviewUnavailable`. The upload
route catches it, stores the document with **no** verdict, and the feature then reads
yellow for an *unreviewed upload*. Storing the document never depends on the review
succeeding.
"""

from __future__ import annotations

import concurrent.futures
import json
import logging
import os
import re
from dataclasses import dataclass, fields as dataclass_fields
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

from agent_core.models.client import LLMClient

__all__ = [
    "SHAPE_REVIEW_AGENT_KEY",
    "SHAPE_REVIEW_WORKLOAD_CLASS",
    "SHAPE_REVIEW_MODEL",
    "SHAPE_REVIEW_TEMPERATURE",
    "SHAPE_REVIEW_REASONING_EFFORT",
    "SHAPE_REVIEW_GRAMMAR_MODE",
    "SHAPE_REVIEW_PAYLOAD_KEY",
    "VERDICTS",
    "ShapeReviewInput",
    "ShapeReviewVerdict",
    "ShapeReviewUnavailable",
    "review_shape",
    "shape_review_workload_config",
]

_log = logging.getLogger(__name__)

# --- Workload class C (ADR 0069 §Decision, class-C row) -------------------------------
#
# The class table is the unit of change (ADR 0069 §3.3): `shape_review` joins the existing
# class-C keys (`infrastructure`, `auto_persona_decision`), it does not start a new class.
SHAPE_REVIEW_AGENT_KEY = "shape_review"
SHAPE_REVIEW_WORKLOAD_CLASS = "C"
#: The class-C model, pinned here rather than taken from config: ADR 0116 §Consequences
#: records that deliberately — a fail-closed pass does not follow a per-agent config entry.
SHAPE_REVIEW_MODEL = "accounts/fireworks/models/glm-5p3-flash"
#: ADR 0069 class C: "temperature 0.0–0.2". A verdict a caller branches on cannot inherit
#: the global 0.6.
SHAPE_REVIEW_TEMPERATURE = 0.2
#: ADR 0156's class-C row: `shape_review` is class C → `reasoning_effort: low`, the
#: measured near-zero-reasoning tier. Pinned here (like the model) because the pass has
#: no `llm.agents` config row; left unpinned it ran on GLM-5.3's unnamed unset default —
#: the exact gap that burned skill_compile's whole ceiling on reasoning (prod 2026-09-25).
SHAPE_REVIEW_REASONING_EFFORT = "low"
#: ADR 0069 class C: "grammar mode" — the reply is a fixed JSON object, parsed fail-closed.
SHAPE_REVIEW_GRAMMAR_MODE = True

#: The reserved key the verdict is stored under on the packet's payload — review metadata,
#: not document content (Step 2). `agent_monitoring.yellow` reads exactly this path.
SHAPE_REVIEW_PAYLOAD_KEY = "shape_review"

VERDICTS = ("usable", "thin", "missing_fields")

#: The hard input cap for the one model call — a declared shape plus a document. Larger
#: than any of the six declared shapes and a generous document; a document past this is a
#: `413` at the route long before it reaches here.
_MAX_INPUT_CHARS = 60_000

_MODEL_TIMEOUT_SECONDS = float(os.environ.get("PACKET_SHAPE_REVIEW_TIMEOUT_SECONDS") or "20")


class ShapeReviewUnavailable(RuntimeError):
    """The bounded pass could not produce a verdict — no credentials, a timeout, an
    unreachable model, or an off-contract reply. The caller stores the document with no
    verdict and the feature reads yellow for an unreviewed upload (Step 6)."""


@dataclass(frozen=True)
class ShapeReviewInput:
    """The closed, enumerated input set (ADR 0083 §2's shape). Nothing else — no `conn`,
    no repo path, no org id. A late guard fails import if this drifts."""

    packet_type: str
    #: The type's declared shape — `packet_types.PacketTypeSpec.as_dict()`: at least
    #: `required_fields` and `optional_fields`.
    declared_shape: Mapping[str, Any]
    #: The uploaded document, already parsed to a dict.
    document: Mapping[str, Any]


_INPUT_FIELDS = frozenset({"packet_type", "declared_shape", "document"})


@dataclass(frozen=True)
class ShapeReviewVerdict:
    """Exactly one of `usable｜thin｜missing_fields`, plus the field list (Step 2)."""

    verdict: str
    #: The fields that are missing (for `missing_fields`) or present-but-thin (for `thin`).
    #: Empty for `usable`.
    fields: Tuple[str, ...]

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "fields": list(self.fields)}


def shape_review_workload_config() -> dict:
    """The pass's resolved workload class, for the verification that it is class C
    (Criterion 6) — asserted against ADR 0069's class-C row, never self-reported by a
    model."""
    return {
        "agent_key": SHAPE_REVIEW_AGENT_KEY,
        "workload_class": SHAPE_REVIEW_WORKLOAD_CLASS,
        "model": SHAPE_REVIEW_MODEL,
        "temperature": SHAPE_REVIEW_TEMPERATURE,
        "reasoning_effort": SHAPE_REVIEW_REASONING_EFFORT,
        "grammar_mode": SHAPE_REVIEW_GRAMMAR_MODE,
    }


_SYSTEM_PROMPT = (
    "You review a document a customer uploaded against a required shape. "
    "Every required field is present and non-empty — your only job is to judge whether "
    "any present field is too thin to be usable by the consuming agent (a placeholder, a "
    "single word where a description is needed, 'TODO', 'n/a'). "
    "Reply with a single JSON object and nothing else: "
    '{"verdict": "usable" | "thin", "thin_fields": ["field", ...]}. '
    'Use "thin" only when you can name the specific weak fields; otherwise "usable".'
)

_USER_TEMPLATE = (
    "Packet type: {packet_type}\n\n"
    "Required fields: {required}\n"
    "Optional fields: {optional}\n\n"
    "Uploaded document (JSON):\n{document}\n"
)


def _required_fields(declared_shape: Mapping[str, Any]) -> Tuple[str, ...]:
    return tuple(declared_shape.get("required_fields") or ())


def _missing_required(document: Mapping[str, Any], required: Tuple[str, ...]) -> Tuple[str, ...]:
    """A required field is missing when its key is absent or its value is empty /
    whitespace / an empty container — a deterministic check, no model involved."""
    missing = []
    for field in required:
        if field not in document:
            missing.append(field)
            continue
        value = document[field]
        if value is None:
            missing.append(field)
        elif isinstance(value, str) and not value.strip():
            missing.append(field)
        elif isinstance(value, (list, dict, tuple)) and len(value) == 0:
            missing.append(field)
    return tuple(missing)


def _resolve_client() -> LLMClient:
    """Resolve a class-C `LLMClient` from config alone — the same seam every agent uses
    (`agent_core/cli_config.py`), then pin the class-C model, temperature and
    reasoning_effort (ADR 0069, ADR 0156).
    Raises `ShapeReviewUnavailable` when nothing can make a call."""
    try:
        from agent_core.cli_config import (
            build_llm_client,
            config_has_credentials,
            load_config,
        )
        from agent_core.models.agent_sdk_client import AgentSDKConfig

        repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or Path.cwd())
        cfg = load_config(repo_root, agent=SHAPE_REVIEW_AGENT_KEY)
        # Class C is a Fireworks structured-output workload; the Agent-SDK engine (code
        # generation) is the wrong class and the `claude` CLI is not on the hosted image.
        if isinstance(cfg, AgentSDKConfig):
            raise ShapeReviewUnavailable(
                "shape review needs a Fireworks (class-C) client; set "
                "AGENT_LLM_PROVIDER=fireworks (+ FIREWORKS_API_KEY)"
            )
        if not config_has_credentials(cfg):
            raise ShapeReviewUnavailable("no LLM credentials for the shape-review pass")
        setattr(cfg, "model", SHAPE_REVIEW_MODEL)
        setattr(cfg, "temperature", SHAPE_REVIEW_TEMPERATURE)
        setattr(cfg, "reasoning_effort", SHAPE_REVIEW_REASONING_EFFORT)
        return build_llm_client(cfg)
    except ShapeReviewUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ShapeReviewUnavailable(f"could not resolve a shape-review client: {exc}") from exc


def _parse_reply(raw: Optional[str], present_fields: Tuple[str, ...]) -> ShapeReviewVerdict:
    if not raw or not raw.strip():
        raise ShapeReviewUnavailable("shape-review model returned an empty reply")
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    m = re.search(r"\{.*\}", candidate, re.DOTALL)
    if not m:
        raise ShapeReviewUnavailable(f"shape-review reply was not JSON: {raw[:200]!r}")
    try:
        obj = json.loads(m.group(0))
    except (ValueError, TypeError) as exc:
        raise ShapeReviewUnavailable(f"shape-review reply was not parseable JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise ShapeReviewUnavailable("shape-review reply was not a JSON object")
    verdict = obj.get("verdict")
    if verdict not in ("usable", "thin"):
        raise ShapeReviewUnavailable(f"shape-review verdict off-contract: {verdict!r}")
    if verdict == "usable":
        return ShapeReviewVerdict("usable", ())
    thin = tuple(
        str(f) for f in (obj.get("thin_fields") or []) if str(f) in present_fields
    )
    if not thin:
        # "thin" with no nameable field is not actionable — treat as usable (fail-closed
        # towards *not* raising a vague flag).
        return ShapeReviewVerdict("usable", ())
    return ShapeReviewVerdict("thin", thin)


def review_shape(inp: ShapeReviewInput, *, llm_client: Optional[LLMClient] = None) -> ShapeReviewVerdict:
    """Review one uploaded document against its type's declared shape.

    Returns a `ShapeReviewVerdict` (`usable｜thin｜missing_fields` + field list). Raises
    `ShapeReviewUnavailable` on **any** failure — the caller then stores the document with
    no verdict (Step 6). This function never signs a packet and never writes anything."""
    required = _required_fields(inp.declared_shape)
    missing = _missing_required(inp.document, required)
    if missing:
        # Deterministic — no model call needed, and the most robust signal there is.
        return ShapeReviewVerdict("missing_fields", missing)

    present_required = tuple(f for f in required if f not in missing)

    try:
        document_json = json.dumps(inp.document, sort_keys=True)[: _MAX_INPUT_CHARS - 2000]
    except (TypeError, ValueError) as exc:
        raise ShapeReviewUnavailable(f"uploaded document is not JSON-serialisable: {exc}") from exc

    client = llm_client if llm_client is not None else _resolve_client()
    user = _USER_TEMPLATE.format(
        packet_type=inp.packet_type,
        required=", ".join(required) or "(none)",
        optional=", ".join(inp.declared_shape.get("optional_fields") or ()) or "(none)",
        document=document_json,
    )[: _MAX_INPUT_CHARS]

    # Not a `with` block: its exit waits for the call to finish, which defeats the timeout.
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        raw = ex.submit(client.call, _SYSTEM_PROMPT, user).result(
            timeout=_MODEL_TIMEOUT_SECONDS
        )
    except concurrent.futures.TimeoutError as exc:
        raise ShapeReviewUnavailable(
            f"shape-review model timed out after {_MODEL_TIMEOUT_SECONDS}s"
        ) from exc
    except ShapeReviewUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 — every model failure is "no verdict"
        raise ShapeReviewUnavailable(f"shape-review model call failed: {exc}") from exc
    finally:
        ex.shutdown(wait=False)

    return _parse_reply(raw, present_required)


# A late guard: if `ShapeReviewInput` grows a field, the input gate is no longer the
# closed set ADR 0083 §2's shape requires — fail import rather than widen it silently.
_actual = {f.name for f in dataclass_fields(ShapeReviewInput)}
if _actual != set(_INPUT_FIELDS):
    raise RuntimeError(
        f"ShapeReviewInput fields drifted from the closed set: {sorted(_actual)} != "
        f"{sorted(_INPUT_FIELDS)}"
    )
