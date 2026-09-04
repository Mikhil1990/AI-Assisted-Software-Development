"""T2 re-render and T3 escalation (unit R15, spec phase-b/33 `tasks/03`,
[ADR 0083](../docs/decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
§1, §3, §5).

This module closes the R13 → R14 → R15 chain. It holds exactly two things, both
deliberately narrow:

- **`render_correction`** — T2. Purely deterministic (ADR 0083 §3, VD6): it never touches a
  renderer's internals or a model's output, only the caller's already-bound call to the
  same renderer (`render_aws_cloudformation_template` / `render_gcp_grant_template` /
  `render_azure_grant_template`) that produced the artifact the customer originally ran. No
  model-authored template, policy or role binding ever reaches its return value — there is
  no code path here that could put one there (Review Note 3, Criterion 2).
- **`judge_escalation`** — the one bounded LLM call this module makes, and the only place
  T2's fourth trigger ("a provider-shape change the pass identifies") or T3's trigger is
  decided. Input-gated the same way `connector_remediation.guide()` is (ADR 0083 §2, VD4):
  a closed set of primitives, no database handle, no cloud credential, no tool loop. The
  model may judge *that* our own artifact is stale or wrong (VD5 permits this — it is a
  maintenance judgment, not a security classification); it never re-derives R13's
  `failure_class` (Review Note 2) and never authors a security artifact — `evidence` is
  free text only, and nothing here ever feeds it to a renderer.

**Everything that writes anything — the branch, the commit, the PR, the `pr_review`
approval, the dedup/rate-limit lookups, the knowledge-base cache growth on approval — lives
in `agent_monitoring/api.py`**, exactly the way `_write_guardrail_rule_locked` already opens
a PR from that module and exactly the way the redaction/cache *protocol* lives here while
the concrete DB adapter lives there (tasks/02). That split is not incidental: it is what
keeps the spec's two grep-based criteria clean against this file — there is no git, no
`gh` CLI call, no cloud SDK call anywhere below this line.

**Fail open** (ADR 0083 §Consequences, Review Note 6): if the model is unreachable, times
out, or returns something off-contract, `judge_escalation` returns `EscalationJudgment(
"none", "")` — no re-render beyond T2's three deterministic classes, no escalation. A
connect flow, and a maintenance judgment, must never hang or block onboarding because an
LLM provider is down.
"""

from __future__ import annotations

import concurrent.futures
import difflib
import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence, Tuple

from agent_core.connector_remediation import ClassifiedFailure, external_lookup_enabled, redact_text
from agent_core.models.client import LLMClient

__all__ = [
    "RENDER_TRIGGER_CLASSES",
    "T2Result",
    "render_correction",
    "EscalationJudgment",
    "judge_escalation",
]

_log = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).parent / "prompts" / "connector_escalation"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")

#: Onboarding-time, interactive screen — a hang is worse than skipping the judgment
#: (mirrors `connector_remediation._MODEL_TIMEOUT_SECONDS`).
_MODEL_TIMEOUT_SECONDS = float(os.environ.get("CONNECTOR_REMEDIATION_TIMEOUT_SECONDS") or "20")

#: T2 trigger conditions, Step 1: exactly these three classes trigger deterministically.
#: "a provider-shape change the pass identifies" is the fourth trigger and is
#: `judge_escalation`'s `verdict == "rerender"` — nothing else re-renders.
RENDER_TRIGGER_CLASSES = frozenset({"scope_mismatch", "resource_conflict", "input_invalid"})


# --- T2 — deterministic re-render (ADR 0083 §1/§3, VD6) --------------------------------


@dataclass(frozen=True)
class T2Result:
    triggered: bool
    #: Always the renderer's own return value, never model text (Criterion 2).
    corrected_artifact: Optional[str]
    diff: Optional[str]
    #: The fixed, deterministic demotion statement (Step 3) — never model-authored.
    message: Optional[str]


_T2_MESSAGE = (
    "This is a corrected version of the connect artifact. Nothing changes in your cloud "
    "until you re-run it — your connection has been set back to pending in the meantime."
)


def render_correction(
    failure_class: str,
    render_fn: Callable[[], Optional[str]],
    previous_artifact: Optional[str],
    *,
    force: bool = False,
) -> T2Result:
    """Run T2 for one grant. `render_fn` is the caller's zero-argument call already bound
    to the same renderer and the same structured grant values that produced
    `previous_artifact` (`agent_monitoring/api.py::_render_grant_artifact_text`) — this
    function calls it exactly once and returns exactly what it returns; it does not parse,
    template, or otherwise transform the artifact (Criterion 1: byte-identical to a direct
    renderer call).

    `force=True` is how the caller reports `judge_escalation`'s `verdict == "rerender"`
    trigger (Step 1's fourth condition) for a class outside `RENDER_TRIGGER_CLASSES` —
    still gated on the caller having decided to trust that verdict, never on this
    function re-deriving anything from the failure class itself beyond the deterministic
    three."""
    if not force and failure_class not in RENDER_TRIGGER_CLASSES:
        return T2Result(False, None, None, None)
    corrected = render_fn()
    if not corrected:
        return T2Result(False, None, None, None)
    diff_lines = list(
        difflib.unified_diff(
            (previous_artifact or "").splitlines(),
            corrected.splitlines(),
            fromfile="artifact you ran",
            tofile="corrected artifact",
            lineterm="",
        )
    )
    return T2Result(
        triggered=True,
        corrected_artifact=corrected,
        diff="\n".join(diff_lines),
        message=_T2_MESSAGE,
    )


# --- The one bounded LLM call this module makes -----------------------------------------


@dataclass(frozen=True)
class EscalationJudgment:
    #: "none" | "rerender" | "renderer_bug" — never a `FailureClass` value (Review Note 2).
    verdict: str
    #: Sanitised, bounded prose. Never security-shaped (Review Note 3), never fed to a
    #: renderer. Empty when `verdict == "none"`.
    evidence: str


_NONE_JUDGMENT = EscalationJudgment("none", "")
_VALID_VERDICTS = frozenset({"none", "rerender", "renderer_bug"})

_TEMPLATE_SHAPED = re.compile(
    r"AWSTemplateFormatVersion|\"Resources\"|\"Statement\"|\bEffect\b|resource\s+\"|<\?xml|\{\s*\"",
    re.IGNORECASE,
)


def _load_prompt() -> Tuple[str, str, str]:
    system = (_PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    user = (_PROMPT_DIR / "user.md").read_text(encoding="utf-8")
    m = _PROMPT_VERSION_RE.search(system)
    if not m:
        raise RuntimeError(f"{_PROMPT_DIR / 'system.md'} has no '<!-- prompt_version: N -->' marker")
    return system, user, m.group(1)


def _sanitise_evidence(value) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", text).strip()
    if not text or _TEMPLATE_SHAPED.search(text):
        return ""
    if len(text) > 800:
        text = text[:800].rstrip() + "…"
    return text


def _parse_json(raw: Optional[str]) -> Optional[dict]:
    if not raw or not raw.strip():
        return None
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    try:
        obj = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def judge_escalation(
    llm_client: Optional[LLMClient],
    classified_failure: ClassifiedFailure,
    generated_artifact: Optional[str],
    requested_scopes: Sequence[str],
    grant_reference_fields: Mapping[str, str],
) -> EscalationJudgment:
    """The maintenance judgment (ADR 0083 §3/§5, VD5). Redacted the same way
    `connector_remediation`'s egress boundary is (`redact_text`, VD7) — every string this
    sends externally has passed through it. Gated by the same environment-configured
    switch (`external_lookup_enabled`) as the rest of the pass, so an installation with
    lookup off never escalates from a model judgment either (T2's three fixed-class
    trigger is unaffected — it needs no model). **Never raises** — every failure path
    returns `EscalationJudgment("none", "")` (fail open, Review Note 6)."""
    if llm_client is None or not external_lookup_enabled():
        return _NONE_JUDGMENT
    try:
        system, user_template, _version = _load_prompt()
    except Exception:  # noqa: BLE001
        _log.exception("connector escalation: prompt load failed")
        return _NONE_JUDGMENT

    known = {str(k): str(v) for k, v in (grant_reference_fields or {}).items() if v}
    artifact_excerpt = generated_artifact or ""
    if len(artifact_excerpt) > 2000:
        artifact_excerpt = artifact_excerpt[:2000] + "\n… (truncated)"
    doc = {
        "failure_class": classified_failure.failure_class,
        "provider": classified_failure.provider,
        "operation": classified_failure.operation,
        "provider_error_code": classified_failure.provider_code,
        "provider_error_text": redact_text(classified_failure.raw_text or "", known),
        "requested_scopes": list(requested_scopes or ()),
        "generated_artifact_excerpt": redact_text(artifact_excerpt, known),
    }
    user_content = user_template.replace(
        "{{INPUT_DOCUMENT}}", json.dumps(doc, indent=2, sort_keys=True)
    )

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            raw = ex.submit(llm_client.call, system, user_content).result(
                timeout=_MODEL_TIMEOUT_SECONDS
            )
    except concurrent.futures.TimeoutError:
        _log.warning(
            "connector escalation: model timed out after %ss; no escalation", _MODEL_TIMEOUT_SECONDS
        )
        return _NONE_JUDGMENT
    except Exception:  # noqa: BLE001
        _log.warning("connector escalation: model call failed; no escalation", exc_info=True)
        return _NONE_JUDGMENT

    parsed = _parse_json(raw)
    if not parsed:
        return _NONE_JUDGMENT
    verdict = parsed.get("verdict")
    if verdict not in _VALID_VERDICTS:
        return _NONE_JUDGMENT
    evidence = _sanitise_evidence(parsed.get("evidence"))
    if verdict == "none":
        return _NONE_JUDGMENT
    return EscalationJudgment(verdict, evidence)
