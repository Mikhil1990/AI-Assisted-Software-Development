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
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from agent_core.models.client import LLMClient

_log = logging.getLogger(__name__)

# The six sections a built agent can source, and the label recorded in
# `baseline_sections.produced_by` for each (ADR 0047 §4 / ADR 0048 §1). "05" is the
# product roster rendered into prose — its input document is the block/seam rows, not a
# codebase-map slice (unit D8, ADR 0092 §4); the orchestration lives in
# `agent_core.agents.product_import.derive_section_05_from_roster`.
BASELINE_SECTIONS = ("01", "03", "12", "11", "10", "05")

PRODUCED_BY = {
    "01": "baseline-deriver:product-understanding",
    "03": "baseline-deriver:product-understanding",
    "12": "baseline-deriver:product-understanding",
    "11": "baseline-deriver:change-impact+incident-learning",
    "10": "baseline-deriver:feature-build",
    "05": "baseline-deriver:product-roster",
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


def _roster_input_document(roster: Optional[dict]) -> dict:
    """The §05 input document: the product roster (blocks, seams + their consumers,
    realizations) projected to exactly the fields §05's prose describes and sorted by
    key, so re-ordering the underlying rows in the database cannot move the input digest
    (unit D8, ADR 0092 §4; ADR 0093 §1 — the platform never stores a contract schema, so
    `identifier`/`owner_persona`/`stability`/`relationship` and the consumer list is all
    a seam carries here). `evidence == "unknown"` on any consumer marks the seam
    `unknown_consumers` — the prompt renders that as "unknown consumers requiring a human
    check", never as "no consumers" (ADR 0093 §5)."""
    roster = roster or {}
    blocks = sorted(
        (
            {
                "block_key": b.get("block_key"),
                "name": b.get("name"),
                "purpose": b.get("purpose"),
                "kind": b.get("kind"),
                "owner_persona": b.get("owner_persona"),
            }
            for b in (roster.get("blocks") or [])
        ),
        key=lambda b: b["block_key"] or "",
    )
    seams = []
    for s in sorted((roster.get("seams") or []), key=lambda s: s.get("seam_key") or ""):
        consumers = sorted(
            (
                {"consumer_block_key": c.get("consumer_block_key"), "evidence": c.get("evidence")}
                for c in (s.get("consumers") or [])
            ),
            key=lambda c: (c["consumer_block_key"] or "", c["evidence"] or ""),
        )
        seams.append(
            {
                "seam_key": s.get("seam_key"),
                "provider_block_key": s.get("provider_block_key"),
                "contract_kind": s.get("contract_kind"),
                "identifier": s.get("identifier"),
                "owner_persona": s.get("owner_persona"),
                "stability": s.get("stability"),
                "relationship": s.get("relationship"),
                "consumers": consumers,
                "unknown_consumers": any(c["evidence"] == "unknown" for c in consumers),
            }
        )
    realizations = sorted(
        (
            {
                "repo_connection_id": r.get("repo_connection_id"),
                "block_key": r.get("block_key"),
                "path": r.get("path"),
                "source": r.get("source"),
            }
            for r in (roster.get("realizations") or [])
        ),
        key=lambda r: (r["block_key"] or "", r["repo_connection_id"] or "", r["path"] or ""),
    )
    return {"section": "05", "blocks": blocks, "seams": seams, "realizations": realizations}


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
    roster: Optional[dict] = None,
) -> dict:
    """The deterministic per-section input document (ADR 0048 §2). Every field is derived
    from an artifact a built agent already produces; nothing here calls a model."""
    if section not in BASELINE_SECTIONS:
        raise BaselineDeriverError(f"section {section!r} is not agent-derivable")

    if section == "05":
        return _roster_input_document(roster)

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


def _cmap_paths(cmap: dict, *, include_dependencies: bool) -> list[str]:
    out: list[str] = []
    for e in cmap.get("entities") or []:
        if e.get("file"):
            out.append(e["file"])
    for ep in cmap.get("endpoints") or []:
        for key in ("handler_file", "file"):
            if ep.get(key):
                out.append(ep[key])
                break
    if include_dependencies:
        for edge in cmap.get("edges") or []:
            if edge.get("to_file"):
                out.append(edge["to_file"])
    return out


def structural_artifacts(
    section: str,
    *,
    product_understanding: Optional[dict] = None,
    product_rules_text: Optional[str] = None,
    readme_text: Optional[str] = None,
    codebase_map: Optional[dict] = None,
    change_impact: Optional[dict] = None,
    incident_records: Optional[list] = None,
    feature_build_evidence: Optional[dict] = None,
    roster: Optional[dict] = None,
) -> list[str]:
    """The `source='structural'` edge set for one section (spec phase-d/11, VD1/VD5):
    repo-relative file paths pulled from the **same** structures
    `assemble_input_document` reads — never a second walk of `codebase-map.json`, never
    a scan of drafted prose. Deterministic: deduped, sorted, empty strings dropped.

    Takes the same kwargs as `assemble_input_document`. Sections 11/10 carry Change
    Impact / test-run evidence rather than a codebase-map slice, so their structural set
    is small or empty by design — the `llm` layer carries the weight there. Section 05's
    code join lives in `block_realizations` (unit D8, ADR 0093 §4), not in a
    correspondence edge, so its structural set here is the realization paths only."""
    if section not in BASELINE_SECTIONS:
        raise BaselineDeriverError(f"section {section!r} is not agent-derivable")

    if section == "05":
        return sorted(
            {
                str(r.get("path"))
                for r in ((roster or {}).get("realizations") or [])
                if r.get("path")
            }
        )

    cmap = codebase_map or {}
    paths: list[str] = []

    if section in ("01", "03", "12"):
        paths += _cmap_paths(cmap, include_dependencies=(section == "03"))
        pu = product_understanding or {}
        for key in ("files", "key_files", "entrypoints"):
            val = pu.get(key)
            if isinstance(val, list):
                paths += [str(p) for p in val if isinstance(p, str)]
    elif section == "11":
        ci = (change_impact or {}).get("report")
        if isinstance(ci, dict):
            for key in ("impacted_files", "changed_files", "files"):
                val = ci.get(key)
                if isinstance(val, list):
                    paths += [str(p) for p in val if isinstance(p, str)]
        for rec in incident_records or []:
            rec = rec if isinstance(rec, dict) else {}
            val = rec.get("files")
            if isinstance(val, list):
                paths += [str(p) for p in val if isinstance(p, str)]
    else:  # section == "10"
        ev = feature_build_evidence or {}
        for key in ("changed_files", "files", "test_targets"):
            val = ev.get(key)
            if isinstance(val, list):
                paths += [str(p) for p in val if isinstance(p, str)]

    return sorted({p for p in paths if p})


class BaselineDeriver:
    """Turns an input document into arc42 prose for one section. One LLM call per
    `derive`."""

    def __init__(self, llm_client: LLMClient):
        if llm_client is None:
            raise BaselineDeriverError("BaselineDeriver requires an LLMClient")
        self.llm_client = llm_client

    def derive(self, section: str, doc: dict) -> "DerivedSection":
        """One LLM call → `DerivedSection(text, realized_by)`.

        The prompt asks for a JSON object `{"prose": ..., "realized_by": [...]}`. On any
        JSON/shape failure the raw response is the prose and `realized_by` is empty — the
        deterministic `structural` edge spine covers that case (spec phase-d/11 VD5,
        ADR 0048 §1 output-contract extension). `realized_by` is returned unfiltered here;
        `derive_and_report_baseline_section` filters it to the input-document candidates.
        """
        system, user_template, _version = load_section_prompt(section)
        user_content = user_template.replace(
            "{{SECTION}}", section
        ).replace("{{INPUT_DOCUMENT}}", canonical_json(doc))
        raw = self.llm_client.call(system, user_content)
        if not raw or not raw.strip():
            raise BaselineDeriverError(f"empty draft for section {section}")
        return _parse_derived(raw, section)


@dataclass
class DerivedSection:
    text: str
    realized_by: list[str]


def _parse_derived(raw: str, section: str) -> DerivedSection:
    candidate = raw.strip()
    if candidate.startswith("```"):
        # tolerate a fenced ```json … ``` block
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    try:
        obj = json.loads(candidate)
        prose = obj["prose"]
        realized = obj.get("realized_by") or []
        if not isinstance(prose, str) or not prose.strip():
            raise ValueError("prose missing")
        realized_by = [str(p) for p in realized if isinstance(p, str) and p.strip()]
        return DerivedSection(text=prose, realized_by=realized_by)
    except (ValueError, TypeError, KeyError):
        _log.warning(
            "section %s: derive response was not the expected JSON object — "
            "using it as raw prose, realized_by=[]",
            section,
        )
        return DerivedSection(text=raw, realized_by=[])
