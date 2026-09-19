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
from dataclasses import dataclass, field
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
    "11": "baseline-deriver:product-incidents",
    # No "10": §10 (Quality Requirements) has **no agent producer** (ADR 0136 §2/§4,
    # VD5/VD7). It stays a valid key in `BASELINE_SECTIONS` — the ingest and hand-authoring
    # paths use it — but nothing derives it: it is authored through
    # `POST /api/baseline/sections`, which stamps `authored:<email>` (ADR 0076 §1). It was
    # previously written from one Feature Build run's test evidence, which is the category
    # error ADR 0073 names: evidence attaches to the gate that needs it, it never merges
    # into a section's text.
    "05": "baseline-deriver:product-roster",
}

_PROMPT_ROOT = Path(__file__).parent / "prompts" / "baseline"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")

# Sections drafted as an anchored change list that code applies, instead of whole prose
# (ADR 0169). §12 only: a glossary is a term-keyed table, so every edit is mechanical.
ANCHORED_SECTIONS = ("12",)
# The prompt for the one shape-repair call a malformed §12 change list gets (ADR 0169 §3).
# Loaded through `load_section_prompt`; it is not a section.
REPAIR_PROMPT = "12-repair"


class BaselineDeriverError(RuntimeError):
    pass


def load_section_prompt(section: str) -> tuple[str, str, str]:
    """`(system_prompt, user_template, prompt_version)` for one arc42 section.

    `prompt_version` is read from a `<!-- prompt_version: N -->` marker on the first
    non-blank line of `system.md` — bumping it is a deliberate re-derivation of every
    section that uses that prompt (it feeds the input digest).
    """
    if section not in BASELINE_SECTIONS and section != REPAIR_PROMPT:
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


def _repo_identity(entry: dict, files_key: str) -> tuple:
    """A repository's stable identity inside a baseline input document, as a sort key:
    `(remote_url, scan_root, <its mirrored files>)` (ADR 0143 §1/§3).

    `repo_connection_id` is deliberately not in it, and not in the document either: it is
    a fresh UUID on every delete + re-add (the only supported reset, ADR 0139 VD3), so
    hashing it made an unchanged repository redraft its sections and re-stale its
    signature every time.

    `remote_url` alone is not unique — there is no `UNIQUE(org_id, remote_url)`, and the
    same remote under two `scan_root`s is a legitimate monorepo split. The third
    component only ever breaks a tie between two connections sharing *both*; without it
    that pair would fall back to `list_repo_connections`' `created_at DESC` order and move
    the digest, which is ADR 0135's Review Note 2 bug returning.
    """
    return (
        entry.get("remote_url") or "",
        entry.get("scan_root") or "",
        tuple((f.get("path") or "", f.get("text") or "") for f in (entry.get(files_key) or [])),
    )


def _roster_input_document(roster: Optional[dict]) -> dict:
    """The §05 input document: the product roster (blocks, seams + their consumers,
    realizations) projected to exactly the fields §05's prose describes and sorted by
    key, so re-ordering the underlying rows in the database cannot move the input digest
    (unit D8, ADR 0092 §4). A realization names its repository by `(remote_url,
    scan_root)`, resolved at `_load_roster` from the `block_realizations` row's
    `repo_connection_id` — that UUID is re-minted on every delete + re-add and must not
    reach the digest (ADR 0143 §4), and §01/03/12 embed this projection, so it would
    otherwise move five sections rather than one. (ADR 0093 §1 — the platform never
    stores a contract schema, so
    `identifier`/`owner_persona`/`stability`/`relationship` and the consumer list is all
    a seam carries here.) `evidence == "unknown"` on any consumer marks the seam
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
                "remote_url": r.get("remote_url"),
                "scan_root": r.get("scan_root"),
                "block_key": r.get("block_key"),
                "path": r.get("path"),
                "source": r.get("source"),
            }
            for r in (roster.get("realizations") or [])
        ),
        key=lambda r: (
            r["block_key"] or "",
            r["remote_url"] or "",
            r["scan_root"] or "",
            r["path"] or "",
        ),
    )
    return {"section": "05", "blocks": blocks, "seams": seams, "realizations": realizations}


def _product_input_document(
    section: str,
    roster: Optional[dict],
    connections: Optional[list],
    profile_answers: Optional[dict],
    clarifications: Optional[list] = None,
) -> dict:
    """The 01/03/12 input document: the product's **stored** inputs, across every one of
    its repositories (unit G4, ADR 0135 §1). The sibling of `_roster_input_document` —
    same shape, same sorting discipline, same gate.

    Three sources, none of them a working tree: the roster (projected exactly as §05
    projects it — this calls `_roster_input_document` rather than re-deriving it, so the
    two can never drift), each repo connection's **mirrored documentation** (unit D7,
    ADR 0075), and the org's product profile answers (unit D6, ADR 0077).

    Three rules this shape exists to hold:

    - **Everything is sorted by a stable key, and a repository's key is what identifies
      the repository** — `(remote_url, scan_root)` via `_repo_identity`, never
      `repo_connection_id` (ADR 0143). Row order out of the database must not move the
      input digest, and neither may a new primary key for the same repository, or every
      run is a redraft — the bug ADR 0135 fixes, arriving by two more routes (spec
      phase-d/28 Review Note 2, then a delete + re-add).
    - **A connection with no documents is a named entry with an empty `doc_files`, never
      an omitted one** (Review Note 3) — an absent entry reads as "this repository does
      not exist".
    - **A skipped document is named, never silently gone** (ADR 0158 §1). `doc_files` is
      whole files under a character budget; `omitted_doc_paths` is what the budget cut, so
      the drafted section can say what it was allowed to see instead of asserting an
      absence it cannot know.

    `doc_files` was `readme_files` until ADR 0158, and it held only each repository's
    top-level `README*`. That filter is what made a product with 54,803 characters of its
    owner's own documentation mirrored describe itself as having no documentation at all.

    `scan_root` is deliberately **not** emitted (ADR 0158 §5). It filters nothing —
    indexing always covers the whole checkout (`agents/onboarding.py`) — it defaults to
    `"src"` for every connection, and naming it in the document made §03 report "(note the
    scan root `src`)" about a repository with no `src/` directory. It stays in
    `_repo_identity`, where it does real work: `remote_url` alone is not unique.

    The per-repository codebase-map summary (`entities`, endpoints, `file_count`) and
    §03's map-derived `dependencies` are deliberately **not** here: no map is stored
    hosted-side (ADR 0015), so §03 leans on the roster's seams and the mirror instead
    (ADR 0135 §4 / VD5). Recovering them would be a new stored artifact and needs its own
    ADR.

    `clarifications` (unit U3, ADR 0140 §2/§4, VD9) is every **answered** non-fact
    `product_questions` row — a question the AI-led interview asked that had no
    `fact_key` of its own, so its answer lives only here, never in
    `product_profile_answers`. Sorted by question text, same stable-key discipline as
    every other collection this document assembles.
    """
    projected = _roster_input_document(roster)
    repositories = [
        {
            "remote_url": c.get("remote_url"),
            "doc_files": sorted(
                (
                    {"path": f.get("path"), "text": f.get("text") or ""}
                    for f in (c.get("doc_files") or [])
                ),
                key=lambda f: f["path"] or "",
            ),
            "omitted_doc_paths": sorted(c.get("omitted_doc_paths") or []),
        }
        # Sorted on the *loader* entry, which still carries `scan_root`, then projected
        # without it — the emitted document drops it, the identity that orders the
        # document does not (ADR 0158 §5, ADR 0143 unchanged).
        for c in sorted((connections or []), key=lambda c: _repo_identity(c, "doc_files"))
    ]
    clarifications_sorted = sorted(
        (
            {"question": c.get("question"), "answer": c.get("answer")}
            for c in (clarifications or [])
        ),
        key=lambda c: c["question"] or "",
    )
    return {
        "section": section,
        "product_profile": dict(sorted((profile_answers or {}).items())),
        "repositories": repositories,
        "blocks": projected["blocks"],
        "seams": projected["seams"],
        "realizations": projected["realizations"],
        "clarifications": clarifications_sorted,
    }


def _product_incident_document(connections: Optional[list]) -> dict:
    """The §11 input document: every repo connection in the product paired with its
    mirrored `incidents/**` postmortems (ADR 0136 §1). The `_product_input_document`
    sibling — same shape, same sorting discipline, same gate — filled by
    `agent_core.agents.product_import._load_product_incident_inputs`.

    **The whole corpus, never one PR's modified files** (VD2). This is what replaced the
    dossier-scoped `change_impact` + `incident_records` document: that one was computed at
    dossier scope while the gate compared it at product scope, so it could never match once
    a second dossier existed, and every dossier open redrafted §11 and staled the Tech
    Lead's signature (ADR 0136 § Context).

    Two rules this shape exists to hold, both inherited from `_product_input_document`:

    - **Everything is sorted by a stable key**, here and at the loader, so neither row
      order out of the database nor a re-minted `repo_connection_id` can move the input
      digest (spec Review Note 1; ADR 0143 — identity is `(remote_url, scan_root)`).
    - **A connection with no incidents is a named entry with an empty `incident_files`,
      never an omitted one** (Review Note 2). A *product* with no incidents anywhere is the
      separate, legitimate case: the caller skips the derivation entirely rather than
      drafting an empty section (Review Note 3).

    The reliability digest is **not** part of this document (VD3, ADR 0073).
    """
    repositories = sorted(
        (
            {
                "remote_url": c.get("remote_url"),
                "scan_root": c.get("scan_root"),
                "incident_files": sorted(
                    (
                        {"path": f.get("path"), "text": f.get("text") or ""}
                        for f in (c.get("incident_files") or [])
                    ),
                    key=lambda f: f["path"] or "",
                ),
            }
            for c in (connections or [])
        ),
        key=lambda c: _repo_identity(c, "incident_files"),
    )
    return {"section": "11", "connections": repositories}


def assemble_input_document(
    section: str,
    *,
    product_understanding: Optional[dict] = None,
    product_rules_text: Optional[str] = None,
    readme_text: Optional[str] = None,
    codebase_map: Optional[dict] = None,
    roster: Optional[dict] = None,
    connections: Optional[list] = None,
    profile_answers: Optional[dict] = None,
    incident_connections: Optional[list] = None,
    clarifications: Optional[list] = None,
) -> dict:
    """The deterministic per-section input document (ADR 0048 §2). Every field is derived
    from an artifact a built agent already produces; nothing here calls a model.

    Sections 01/03/12 and 05 are both **product**-scoped and both assembled from stored
    rows — `connections`/`profile_answers`/`roster` — never from a clone (ADR 0135 §1);
    `agent_core.agents.product_import._load_product_inputs` is the loader that fills
    them.

    Section 11 is product-scoped too (gap G4b, ADR 0136 §1), assembled from
    `incident_connections` — every repo connection paired with its mirrored `incidents/**`
    corpus, filled by `_load_product_incident_inputs`. Its dossier-scoped
    `change_impact`/`incident_records` document is gone, and so are those kwargs.

    **Every section this function assembles is now product-scoped.** Section 10 is not one
    of them: it has no agent producer at all (ADR 0136 §2) and asking for its input
    document raises — see below."""
    if section not in BASELINE_SECTIONS:
        raise BaselineDeriverError(f"section {section!r} is not agent-derivable")

    if section == "05":
        return _roster_input_document(roster)

    # No codebase-map summary is assembled any more: every section here is
    # product-scoped and reads no clone (ADR 0135 §1/§4, ADR 0136 §1). The
    # `codebase_map`/`readme_text`/`product_rules_text`/`product_understanding` kwargs
    # stay for signature symmetry with `structural_artifacts`, which still reads them.

    if section in ("01", "03", "12"):
        return _product_input_document(section, roster, connections, profile_answers, clarifications)

    if section == "11":
        return _product_incident_document(incident_connections)

    # section == "10" — a bug, and it fails loudly rather than returning a stale shape.
    raise BaselineDeriverError(
        "section '10' has no input document: §10 is no longer agent-derived (ADR 0136 §2) "
        "— it is hand-authored through POST /api/baseline/sections (ADR 0076 §1). Its "
        "Feature Build test evidence attaches to the test_coverage gate instead."
    )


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

    Its 11/10 branches are **unreachable from production code** as of gap G4b (ADR 0136):
    their only caller was `cmd_open_dossier`, and the product-scoped §11 derivation records
    no structural set, the same as 01/03/12's since unit G4. Kept, not deleted — removing
    them is a separate cleanup with its own reach check, not this spec's. Section 05's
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
    `derive` — except an anchored section (ADR 0169), which may add one repair call."""

    def __init__(self, llm_client: LLMClient, repair_client: Optional[LLMClient] = None):
        if llm_client is None:
            raise BaselineDeriverError("BaselineDeriver requires an LLMClient")
        self.llm_client = llm_client
        # The class-C `baseline_ops_repair` client (ADR 0169 §3). `None` skips the repair
        # tier: a malformed change list is then unusable straight away.
        self.repair_client = repair_client

    def derive(
        self, section: str, doc: dict, prior_text: Optional[str] = None
    ) -> "DerivedSection":
        """One LLM call → `DerivedSection(text, realized_by)`.

        The prompt asks for a JSON object `{"prose": ..., "realized_by": [...]}`. On any
        JSON/shape failure the raw response is the prose and `realized_by` is empty — the
        deterministic `structural` edge spine covers that case (spec phase-d/11 VD5,
        ADR 0048 §1 output-contract extension). `realized_by` is returned unfiltered here;
        `derive_and_report_baseline_section` filters it to the input-document candidates.

        A section in `ANCHORED_SECTIONS` goes through `_derive_anchored` instead, which
        reads `prior_text` (the stored section) and never uses that raw-prose fallback.
        """
        if section in ANCHORED_SECTIONS:
            return self._derive_anchored(section, doc, prior_text)
        system, user_template, version = load_section_prompt(section)
        user_content = user_template.replace(
            "{{SECTION}}", section
        ).replace("{{INPUT_DOCUMENT}}", canonical_json(doc))
        raw = self.llm_client.call(system, user_content)
        if not raw or not raw.strip():
            raise BaselineDeriverError(f"empty draft for section {section}")
        derived = _parse_derived(raw, section)
        derived.passes = [_pass_receipt(self.llm_client, f"baseline_draft:{section}", "drafted", version)]
        return derived

    def _derive_anchored(
        self, section: str, doc: dict, prior_text: Optional[str]
    ) -> "DerivedSection":
        """ADR 0169: the model plans a change list against the stored table, and
        `_apply_ops` applies it. `text=None` means the list was unusable even after the
        one repair call, so the caller must write nothing (§4)."""
        system, user_template, version = load_section_prompt(section)
        table_text, rows = _parse_glossary(prior_text or "")
        if prior_text and prior_text.strip() and not rows:
            _log.warning(
                "section %s: stored text has no glossary table — planning as a first draft",
                section,
            )
        user_content = (
            user_template.replace("{{SECTION}}", section)
            .replace("{{PRIOR_SECTION}}", table_text.strip() if rows else "(none — first draft)")
            .replace("{{INPUT_DOCUMENT}}", canonical_json(doc))
        )
        raw = self.llm_client.call(system, user_content)
        if not raw or not raw.strip():
            raise BaselineDeriverError(f"empty draft for section {section}")
        planner = _pass_receipt(self.llm_client, f"baseline_draft:{section}", "applied", version)
        passes = [planner]

        parsed = _validate_ops(raw)
        if parsed is None and self.repair_client is not None:
            parsed = self._repair(section, raw, passes)
            if parsed is not None:
                planner["disposition"] = "repaired"
        if parsed is None:
            planner["disposition"] = "unusable"
            _log.warning(
                "section %s: change list unusable after repair — stored section left unchanged",
                section,
            )
            return DerivedSection(text=None, realized_by=[], passes=passes)

        ops, realized_by = parsed
        text = _apply_ops(prior_text or "", table_text, rows, ops, doc, section)
        return DerivedSection(text=text, realized_by=realized_by, passes=passes)

    def _repair(
        self, section: str, raw: str, passes: list[dict]
    ) -> Optional[tuple[list[dict], list[str]]]:
        """One schema-fix call (ADR 0169 §3). Its ops count only if every one of them is
        grounded in the planner's raw reply — a repair may reshape, never invent."""
        system, user_template, version = load_section_prompt(REPAIR_PROMPT)
        receipt = _pass_receipt(None, f"baseline_ops_repair:{section}", "rejected", version)
        passes.append(receipt)
        try:
            repaired = self.repair_client.call(system, user_template.replace("{{RAW_REPLY}}", raw))
        except Exception as exc:  # noqa: BLE001 - the fallback (write nothing) is safe
            _log.warning("section %s: repair call failed: %s", section, exc)
            return None
        receipt.update(_pass_receipt(self.repair_client, receipt["pass_kind"], "rejected", version))
        parsed = _validate_ops(repaired or "")
        if parsed is None or not _ops_grounded_in(parsed[0], raw):
            return None
        receipt["disposition"] = "repaired"
        return parsed


@dataclass
class DerivedSection:
    # `None` only from an anchored section whose change list was unusable (ADR 0169 §4).
    text: Optional[str]
    realized_by: list[str]
    # Telemetry receipts, one per model call, for `model_pass_telemetry` (ADR 0169 §5).
    # This module has no DB handle; `product_import._derive_one` writes them.
    passes: list[dict] = field(default_factory=list)


def _pass_receipt(client: Any, pass_kind: str, disposition: str, prompt_version: str) -> dict:
    """The `model_pass_telemetry` row shape for one call. Usage is read from the client's
    `last_usage` side channel; anything missing stays `None`, never 0 (ADR 0046 §1)."""
    usage = getattr(client, "last_usage", None)
    return {
        "pass_kind": pass_kind,
        "disposition": disposition,
        "model": getattr(getattr(client, "config", None), "model", None),
        "pass_version": prompt_version,
        "input_tokens": getattr(usage, "input_tokens", None),
        "output_tokens": getattr(usage, "output_tokens", None),
        "cost_usd": getattr(usage, "cost_usd", None),
    }


def _strip_fence(raw: str) -> str:
    candidate = raw.strip()
    if candidate.startswith("```"):
        # tolerate a fenced ```json … ``` block
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    return candidate


def _parse_derived(raw: str, section: str) -> DerivedSection:
    candidate = _strip_fence(raw)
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


# --- Anchored change list (ADR 0169) ---------------------------------------------------

_OPS = ("keep", "add", "amend", "drop")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")


@dataclass
class _Row:
    index: int  # line index in the table text
    term: str  # the stored term cell, verbatim
    definition: str  # the stored definition cell, verbatim


def _term_key(term: str) -> str:
    return term.replace("**", "").replace("`", "").strip().casefold()


def _cells(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.strip() for c in _UNESCAPED_PIPE.split(body)]


def _parse_glossary(text: str) -> tuple[str, list[_Row]]:
    """`(table_text, rows)` for the first Markdown table in a stored §12. A legacy
    `{"prose": ...}` blob (the storage shape before the JSON contract was parsed) is
    unwrapped first. No table → no rows, and the caller plans a first draft."""
    try:
        obj = json.loads(_strip_fence(text))
        if isinstance(obj, dict) and isinstance(obj.get("prose"), str):
            text = obj["prose"]
    except (ValueError, TypeError):
        pass
    rows: list[_Row] = []
    seen_header = False
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            if seen_header:
                break
            continue
        cells = _cells(line)
        if not seen_header:
            seen_header = True
            continue
        if all(_SEPARATOR_CELL.match(c) for c in cells if c):
            continue
        rows.append(_Row(index=i, term=cells[0], definition=" | ".join(cells[1:])))
    return text, rows


def _validate_ops(raw: str) -> Optional[tuple[list[dict], list[str]]]:
    """Structural check only — the shape the applier needs. `None` means malformed and
    earns the repair call; a well-formed op the applier rejects is not malformed."""
    try:
        obj = json.loads(_strip_fence(raw))
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("ops"), list):
        return None
    ops = []
    for op in obj["ops"]:
        if not isinstance(op, dict) or op.get("op") not in _OPS:
            return None
        term = op.get("term")
        if not isinstance(term, str) or not term.strip():
            return None
        for key in ("definition", "evidence"):
            if op.get(key) is not None and not isinstance(op[key], str):
                return None
        if op["op"] in ("add", "amend") and not (op.get("definition") or "").strip():
            return None
        ops.append(op)
    realized = obj.get("realized_by") or []
    realized_by = (
        [str(p) for p in realized if isinstance(p, str) and p.strip()]
        if isinstance(realized, list)
        else []
    )
    return ops, realized_by


def _ops_grounded_in(ops: list[dict], raw: str) -> bool:
    """Every string of every repaired op appears in the planner's raw reply (whitespace
    normalised, or in its JSON-escaped form) — the repair may not invent an op."""
    haystack = " ".join(raw.split())

    def found(value: str) -> bool:
        plain = " ".join(value.split())
        return plain in haystack or " ".join(json.dumps(value)[1:-1].split()) in haystack

    return all(
        found(op[key])
        for op in ops
        for key in ("term", "definition", "evidence")
        if isinstance(op.get(key), str) and op[key].strip()
    )


def _doc_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in [str(k), *_doc_strings(v)]]
    if isinstance(value, list):
        return [s for v in value for s in _doc_strings(v)]
    return []


def _cell(value: str) -> str:
    # The planner's string, byte for byte, except what would break the table row.
    return _UNESCAPED_PIPE.sub(r"\\|", value.replace("\r", " ").replace("\n", " ").strip())


def _apply_ops(
    prior_text: str,
    table_text: str,
    rows: list[_Row],
    ops: list[dict],
    doc: dict,
    section: str,
) -> str:
    """Apply a change list to the stored table — plain code, no model (ADR 0169 §2).

    Stored rows keep their order and their bytes unless an op changes them; adds go at
    the end in list order. **If no op takes effect, `prior_text` is returned unchanged**,
    so the content-hash upsert bumps no version and stales no signature."""
    corpus = "\n".join(_doc_strings(doc))
    by_key = {_term_key(r.term): r for r in rows}
    amended: dict[str, str] = {}
    dropped: set[str] = set()
    added: dict[str, tuple[str, str]] = {}
    rejected: list[str] = []

    for op in ops:
        kind, term = op["op"], op["term"].strip()
        key = _term_key(term)
        definition = (op.get("definition") or "").strip()
        if kind == "keep":
            continue
        if kind in ("add", "amend"):
            missing = [s for s in re.findall(r"`([^`]+)`", term + " " + definition) if s not in corpus]
            if missing:
                rejected.append(f"{kind} {term!r}: identifier(s) not in the input {missing}")
                continue
            if kind == "add" and key in added:
                added[key] = (added[key][0], definition)
            elif key in by_key:
                if _cell(definition) != by_key[key].definition:
                    amended[key] = definition
                dropped.discard(key)
            elif kind == "add":
                added[key] = (term, definition)
            elif key in added:
                added[key] = (added[key][0], definition)
            else:
                rejected.append(f"amend {term!r}: no such stored term")
            continue
        # drop
        if not (op.get("evidence") or "").strip():
            rejected.append(f"drop {term!r}: no evidence given")
        elif key in by_key:
            dropped.add(key)
            amended.pop(key, None)
        elif key in added:
            del added[key]
        else:
            rejected.append(f"drop {term!r}: no such stored term")

    for reason in rejected:
        _log.warning("section %s: change-list op rejected — %s", section, reason)
    if not (amended or dropped or added):
        return prior_text

    if not rows:
        lines = ["| Term | Definition |", "|---|---|"]
        insert_at = len(lines)
    else:
        lines = table_text.split("\n")
        insert_at = rows[-1].index + 1
    new_rows = [f"| {_cell(t)} | {_cell(d)} |" for t, d in added.values()]
    lines[insert_at:insert_at] = new_rows
    for row in rows:
        key = _term_key(row.term)
        if key in amended:
            lines[row.index] = f"| {row.term} | {_cell(amended[key])} |"
    drop_indices = {row.index for row in rows if _term_key(row.term) in dropped}
    return "\n".join(line for i, line in enumerate(lines) if i not in drop_indices)
