"""Baseline section drafting — the input-gated LLM pass (unit D1, ADR 0048).

No loop agent emits arc42 prose (`ProductUnderstandingAgent` produces a structured
context, Change Impact one free-form narrative, ...). This module turns those agents'
*outputs* into per-section arc42 prose:

  1. `assemble_input_document(section, ...)` — a deterministic dict, built from whatever
     structured artifacts that section draws on.
  2. `compute_input_digest(section, doc, prompt_version)` — the identity of "what this
     draft was produced from". The runtime skips the LLM call on a stored-digest match
     (`GET /api/baseline/sections/digest`), and the backend no-ops the upsert on one, so
     an unchanged re-derivation costs no LLM call and bumps no version (ADR 0047 §2's
     "queue that only fills" is what this avoids).
  3. `BaselineDeriver(llm_client).derive(section, doc)` — the LLM pass itself.

Deliberately a thin helper: it takes an `LLMClient` (per-agent config seam,
`load_config(repo_root, agent="baseline_deriver")`), it is **not** a registered agent,
has no capability card, and is not a `ContextBus` loop stage (ADR 0048 §3).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Optional

from agent_core.models.client import LLMClient

# The five sections a built agent can source, and the label recorded in
# `baseline_sections.produced_by` for each (ADR 0047 §4 / ADR 0048 §1).
BASELINE_SECTIONS = ("01", "03", "12", "11", "10")

PRODUCED_BY = {
    "01": "baseline-deriver:product-understanding",
    "03": "baseline-deriver:product-understanding",
    "12": "baseline-deriver:product-understanding",
    "11": "baseline-deriver:change-impact+incident-learning",
    "10": "baseline-deriver:feature-build",
}

_PROMPT_ROOT = Path(__file__).parent / "prompts" / "baseline"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")


class BaselineDeriverError(RuntimeError):
    pass


def load_section_prompt(section: str) -> tuple[str, str, str]:
    """`(system_prompt, user_template, prompt_version)` for one arc42 section.

    `prompt_version` is read from a `<!-- prompt_version: N -->` marker on the first
    non-blank line of `system.md` — bumping it is a deliberate re-derivation of every
    section that uses that prompt (it feeds the input digest).
    """
    if section not in BASELINE_SECTIONS:
        raise BaselineDeriverError(f"no baseline prompt for section {section!r}")
    sec_dir = _PROMPT_ROOT / section
    system = (sec_dir / "system.md").read_text(encoding="utf-8")
    user = (sec_dir / "user.md").read_text(encoding="utf-8")
    match = _PROMPT_VERSION_RE.search(system)
    if not match:
        raise BaselineDeriverError(
            f"{sec_dir / 'system.md'} has no '<!-- prompt_version: N -->' marker"
        )
    return system, user, match.group(1)


def _clean(value: Any) -> Any:
    """Recursively sort dict keys and drop obviously non-deterministic fields so the
    canonical form is stable across runs on an unchanged repo (ADR 0048 §2 trap)."""
    _VOLATILE = {"generated_at", "generatedAt", "timestamp", "mtime", "scanned_at", "created_at", "updated_at"}
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in sorted(value.items()) if k not in _VOLATILE}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def canonical_json(doc: dict) -> str:
    return json.dumps(_clean(doc), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_input_digest(section: str, doc: dict, prompt_version: str) -> str:
    payload = canonical_json(doc) + "\n" + str(prompt_version)
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def assemble_input_document(
    section: str,
    *,
    product_understanding: Optional[dict] = None,
    product_rules_text: Optional[str] = None,
    readme_text: Optional[str] = None,
    codebase_map: Optional[dict] = None,
    change_impact: Optional[dict] = None,
    incident_records: Optional[list] = None,
    feature_build_evidence: Optional[dict] = None,
) -> dict:
    """The deterministic per-section input document (ADR 0048 §2). Every field is derived
    from an artifact a built agent already produces; nothing here calls a model."""
    if section not in BASELINE_SECTIONS:
        raise BaselineDeriverError(f"section {section!r} is not agent-derivable")

    cmap = codebase_map or {}
    cmap_summary = {
        "root": cmap.get("root"),
        "entities": sorted(
            f"{e.get('name')} ({e.get('file')})" for e in (cmap.get("entities") or [])
        ),
        "endpoints": sorted(
            f"{ep.get('method', 'GET')} {ep.get('path')}" for ep in (cmap.get("endpoints") or [])
        ),
        "file_count": len(cmap.get("files") or []),
    }

    if section in ("01", "03", "12"):
        doc: dict = {
            "section": section,
            "product_rules": product_rules_text or "",
            "readme": readme_text or "",
            "codebase_map": cmap_summary,
        }
        if section == "03":
            doc["dependencies"] = sorted(
                {edge.get("to") for edge in (cmap.get("edges") or []) if edge.get("to")}
            )
        if product_understanding:
            doc["product_understanding"] = product_understanding
        return doc

    if section == "11":
        return {
            "section": "11",
            "change_impact": change_impact or {},
            "incidents": [
                dict(r) if not isinstance(r, dict) else r for r in (incident_records or [])
            ],
        }

    # section == "10"
    return {
        "section": "10",
        "feature_build_evidence": feature_build_evidence or {},
    }


class BaselineDeriver:
    """Turns an input document into arc42 prose for one section. One LLM call per
    `derive`."""

    def __init__(self, llm_client: LLMClient):
        if llm_client is None:
            raise BaselineDeriverError("BaselineDeriver requires an LLMClient")
        self.llm_client = llm_client

    def derive(self, section: str, doc: dict) -> str:
        system, user_template, _version = load_section_prompt(section)
        user_content = user_template.replace(
            "{{SECTION}}", section
        ).replace("{{INPUT_DOCUMENT}}", canonical_json(doc))
        text = self.llm_client.call(system, user_content)
        if not text or not text.strip():
            raise BaselineDeriverError(f"empty draft for section {section}")
        return text
