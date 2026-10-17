import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from agent_core.agents.base import BaseAgent
from agent_core.context import docs_bridge
from agent_core.context.context_bus import BlastRadiusScore, ContextBus, ProductUnderstandingContext
from agent_core.context.codebase_map import CodebaseMap, ProductRules
from agent_core.models.client import LLMClient
from agent_monitoring.personas import (
    GATE_QUESTION_PERSONAS as _GATE_QUESTION_PERSONAS,
    GATE_QUESTION_RULES_TEXT as _GATE_QUESTION_RULES_TEXT,
    PERSONAS as _PERSONAS,
    QUESTION_KIND_OWNERS as _QUESTION_KIND_OWNERS,
)

logger = logging.getLogger(__name__)

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# unit D10 (ADR 0100 §1, spec phase-d/19 `tasks/05`): the closed vocabulary the
# per-feature persona-set computation may return.
# unit D15 (ADR 0104 §7, VD12, spec phase-d/23 `tasks/01`): derived from the one
# authored roster, `agent_monitoring.personas.PERSONAS` — the same import shape
# `agent_core/packet_admission.py` and `agent_core/cli/plan_build.py` already use for
# `agent_monitoring.packet_types`. `agent_monitoring/personas.py` is a leaf module that
# imports nothing from `agent_monitoring/api/`, so this import does not pull the hosted
# API layer into the runtime half (VD12) — unlike the old hand-copied literal, this
# module never falls out of step with the roster. A returned persona outside this set is
# dropped with a logged warning, never passed through (Step 3).
REQUIRED_PERSONA_VOCABULARY = frozenset(_PERSONAS)

# The request-opening pass is two calls run at the same time (ADR 0249): call A decides who and
# which path, call B drafts the brief. One shared static prefix (ADR 0117) opens both system texts;
# the part's own JSON shape and rules come last.
_REQUIRED_PERSONAS_SHARED_SYSTEM = """You are the Product Understanding Agent deciding \
WHICH PERSONAS a proposed feature requires as reviewers, and drafting the FEATURE BRIEF \
— the shared context every persona will read at the gates that follow.

You are given only documents: the feature description, the org's product profile, its \
mirrored product docs, the repo profile, and — when the requester supplied them — their \
own kind label and write-up. You are given NO code, NO diff and NO file paths — a \
staffing call made from a diff is made far too late to staff anything.

A request may carry a KIND: a category a human chose when they raised the work, one of \
feature, enhancement, bug, incident, security, tech_debt, hotfix, compliance, or other. \
Treat it exactly like one more sentence of context, never as a rule that decides the \
answer by itself — the same kind label sits on a trivial change and a sweeping one, so \
read the write-up and the documents to decide who is actually needed. A missing kind, or \
a kind of "other", means the requester gave you no such hint at all; do not invent one.

Allowed persona values (use no others): business_stakeholder, product_manager, \
domain_expert, tech_lead, qa_test_owner, architect, ux_designer, sre_ops, \
security_compliance.
"""

_REQUIRED_PERSONAS_PART_A = """Return a single JSON object, nothing else:

  {
    "required_personas": [
      {"persona": "<one of the allowed values>",
       "reason": "<one line: why this feature needs them>",
       "confidence_note": "<'clear' or a one-line note on why this was a marginal call>"}
    ],
    "over_inclusive": <true|false>,
    "over_inclusive_note": "<if over_inclusive: which personas were the marginal calls; else null>",
    "constraints": [
      {"constraint": "<a non-negotiable security/compliance rule this feature must follow>",
       "source": "<the document this rule comes from>"}
    ],
    "ux_intent": [
      {"intent": "<the intended look or behaviour a UX designer should sign off on>",
       "source": "<the document this intent comes from>"}
    ],
    "stage_path": ["<ordered subset of: intake, triage, analysis, design, implementation, \
verification, release_readiness — only the stages this request genuinely needs, in that \
fixed order>"],
    "suggested_kind": "<only when it disagrees with the requester's own kind label below — \
one of feature, enhancement, bug, incident, security, tech_debt, hotfix, compliance, \
other; omit or null when you agree with the requester>",
    "suggested_kind_reason": "<one line: why you'd call it a different kind — omit or null \
when suggested_kind is omitted>"
  }

Rules:
- Be OVER-INCLUSIVE. When the evidence does not settle whether a persona is needed, \
INCLUDE them, set "over_inclusive": true, and name them in "over_inclusive_note". An \
exact-but-wrong set is the failure mode; an imprecise-but-complete one is the design. A \
human trims the set down cheaply at the level-1 gate.
- An EMPTY set is a legal answer. A dependency bump or a pure refactor may genuinely \
need nobody — return "required_personas": [] with "over_inclusive": false.
- "ux_designer" and "product_manager" are DISTINCT personas held by distinct people. A \
feature that changes a user-facing flow needs ux_designer; do not fold them together.
- Ground every "reason" in the documents you were given.
- "constraints" names this feature's non-negotiable security/compliance rules — ground each \
in a document, never invent one to fill the list. "ux_intent" names the look or behaviour a \
UX designer should sign off on — what the feature should look and feel like, never a \
technical implementation detail. Both entries MUST carry a non-empty "source"; an entry with \
no source is dropped, never guessed. Both lists are legal empty — most features carry no \
new security constraint or UX-specific intent worth naming.
- "stage_path" names only the stages this request genuinely needs, from the seven listed \
above, in that fixed order — never invent a stage outside that list and never reorder them. \
A trivial fix may need only intake/triage/implementation/verification/release_readiness; a \
genuinely new capability likely needs all seven. This judgment is independent of every other \
field above — do not let your own kind or persona-set calls talk you out of a stage a \
different part of the evidence supports.
- "suggested_kind" is your own independent second opinion on the requester's KIND label, not \
a restatement of it. Return it, with "suggested_kind_reason", ONLY when you would genuinely \
call it something else than the requester did; when you agree, omit both fields entirely (or \
set them null) — a suggestion that just restates the input is noise, not a second opinion.
"""

_REQUIRED_PERSONAS_PART_B = """Return a single JSON object, nothing else:

  {
    "brief": {
      "meaning": "<a few sentences: what this feature means, from a product expert's point of view>",
      "touches": {
        "block_keys": ["<architecture block keys this feature likely touches>"],
        "seam_keys": ["<seam keys this feature likely touches>"],
        "repos": ["<owner/name of each connected repo this feature likely touches — chosen ONLY from the \"Connected repos\" list, copied exactly>"],
        "note": "<one line: why these — never a duplicate of the reasons above>"
      },
      "decisions_needed": [
        {"question": "<a decision this feature still needs, worded in the target persona's own register>",
         "persona": "<the persona who should answer it, from the allowed persona values below>",
         "kind": "<the matching question kind — see the register below>",
         "target_stage": "<which of the seven stage_path stages the answer actually belongs to \
— omit when you are not sure, it defaults sensibly>",
         "options": [{"text": "<an answer>", "recommended": <true for exactly one>,
                      "flow": "<the workflow diagram, per the question rules — every option>",
                      "users": "<Before: … After: … — one line>", "trade_off": "<one line>"}]}
      ],
      "sources": [
        {"arc42_section": "<section number you read>", "version_read": <its version, if given>}
      ]
    },
    "terms": [
      {"term": "<a term this feature uses that a signer needs defined>",
       "meaning": "<its meaning, as this feature uses it>",
       "source": "<where this came from — e.g. 'product §12 glossary' or 'new to this product'>"}
    ]
  }

Rules:
""" + _GATE_QUESTION_RULES_TEXT + """
- "touches.repos" may contain ONLY names from the "Connected repos" list, copied exactly. \
Never invent, shorten or reformat a name; when none of the listed repos is touched, or the \
list is empty, return [].
- The brief's "touches" names keys and one line of why — it is never a substitute for the \
computed dispatch a human will see beside it; do not restate what a computed join already \
says. "decisions_needed" carries "options" per the question rules above — never pad a \
choice question with a false-choice list. Ground "meaning" and every "sources" entry in the \
documents you were given, never invent a section or a version.
- Each "decisions_needed" item names the "persona" who should answer it and the matching \
"kind", from the same admissible persona|kind pairs used elsewhere in this pipeline: \
product_manager|product_intent, domain_expert|business_rule, \
business_stakeholder|scope_priority, tech_lead|technical, architect|technical, \
qa_test_owner|test_adequacy, ux_designer|ux, security_compliance|security_constraint. Word \
each question in that persona's own register — outcomes and timing for a business \
stakeholder, user flows for a product manager, real-world cases for a domain expert, \
never a code identifier, field, table, enum, file, library or refactor for any of them. \
Leave out any decision a later stage — planning, review, or build — will know better than \
you do now; ask only what THIS feature cannot be scoped without. Name "target_stage" from \
the same seven stages "stage_path" draws from — the stage the answer belongs to, not \
necessarily the stage you are computing this brief for.
- "terms" names the words a signer would need defined to understand what this feature \
decides — never restate the whole product glossary. If a term already appears in the \
product's §12 glossary (given to you in the product profile / mirrored docs), set its \
"source" to name that glossary; otherwise set "source" to "new to this product". Every \
entry MUST carry a non-empty "source" — an entry with no source is dropped, never guessed. \
An empty "terms" list is a legal answer.
"""


# The three org/repo documents come first and the per-feature blocks last, deliberately.
# They are byte-identical for every feature in an org, so as a prefix they cache across
# calls (Fireworks matches the longest exact prefix); behind a feature description they
# would be re-read at full price every time.
_REQUIRED_PERSONAS_USER_TEMPLATE = """## Org product profile

{product_profile}

## Mirrored product docs

{mirrored_docs}

## Repo profile

{repo_profile}

## Connected repos

{repo_names}

## Feature description

{feature_description}

## Requester's kind label

{work_kind}

## Requester's write-up

{request_text}

Return the JSON object described in your instructions.
"""

# Severity bucket thresholds for BlastRadiusScore.severity_score (whole-map degree of the
# most-connected modified file) — kept as module constants so they're one place to tune.
_SEVERITY_HIGH_DEGREE = 10
_SEVERITY_MEDIUM_DEGREE = 3

# Ceiling on the dependency edges carried into a prompt (ADR 0121) — the same one place
# to tune. Bounds the payload for a diff that touches a graph hub, where the 1-hop
# neighbourhood alone is still most of the map. Edges past it are counted, not hidden:
# `ProductUnderstandingContext.edges_omitted` says how many, so a report cannot read an
# edge list as exhaustive when it is not.
PAYLOAD_EDGE_LIMIT = 400


# unit U19 (ADR 0206 §1): a `decisions_needed` item degrades its persona/kind tag to unset
# on an out-of-vocabulary value — mirroring `feature_planning._parse_plan_output`'s
# degradation of the `[persona|kind]` clarifying-question tag — and is never dropped for it.
# unit U36 (ADR 0218 VD1/VD2): `target_stage` degrades the same way, independently of
# persona/kind, and always resolves to VD2's default for this mechanism (`"intake"`) —
# never left unset on the cleaned item.
def _clean_decision_needed(d: dict) -> Dict[str, Any]:
    from agent_monitoring.api._helpers import REQUEST_STAGES
    from agent_monitoring.personas import default_target_stage

    persona = str((d or {}).get("persona") or "").strip().lower() or None
    kind = str((d or {}).get("kind") or "").strip().lower() or None
    if persona and persona not in _GATE_QUESTION_PERSONAS:
        logger.warning(
            "product_understanding._clean_decision_needed: out-of-vocabulary persona %r "
            "on a decisions_needed item — the question is kept, its persona and kind left "
            "unset.",
            persona,
        )
        persona = None
        kind = None
    if kind and kind not in _QUESTION_KIND_OWNERS:
        logger.warning(
            "product_understanding._clean_decision_needed: out-of-vocabulary kind %r on a "
            "decisions_needed item — the question is kept, its persona and kind left unset.",
            kind,
        )
        persona = None
        kind = None
    target_stage = str((d or {}).get("target_stage") or "").strip().lower() or None
    if target_stage and target_stage not in REQUEST_STAGES:
        logger.warning(
            "product_understanding._clean_decision_needed: out-of-vocabulary target_stage "
            "%r on a decisions_needed item — falling back to this call's default.",
            target_stage,
        )
        target_stage = None
    cleaned: Dict[str, Any] = {"question": str((d or {}).get("question") or "").strip()}
    # ADR 0246 (D3): the decision's stable id, minted here — every question made from this item
    # carries it, so a later round recognises the same decision. Hash of the normalized text.
    cleaned["decision_id"] = hashlib.sha1(" ".join(re.sub(r"[^\w\s]", " ", cleaned["question"].casefold()).split()).encode()).hexdigest()[:10]
    if persona:
        cleaned["persona"] = persona
    if kind:
        cleaned["kind"] = kind
    cleaned["target_stage"] = target_stage or default_target_stage("intake")
    # spec phase-b/88 VD2 (ADR 0239 §1): the planning option shape `{text, recommended}`.
    # A bare string is an unmarked option, an empty entry is dropped, and more than one
    # mark keeps the first — the same repair `feature_planning._parse_plan_output` makes.
    options: List[Dict[str, Any]] = []
    for o in (d or {}).get("options") or []:
        if isinstance(o, dict):
            text = str(o.get("text") or "").strip()
            if text:
                option: Dict[str, Any] = {"text": text, "recommended": bool(o.get("recommended"))}
                # spec phase-b/98 VD6 (ADR 0263 §2): the diagram and its two lines are kept as
                # written — never stripped, cut or wrapped. Empty is dropped; non-string warns.
                for key in ("flow", "users", "trade_off"):
                    value = o.get(key)
                    if isinstance(value, str):
                        if value:
                            option[key] = value
                    elif value is not None:
                        logger.warning(
                            "product_understanding._clean_decision_needed: option %r of question %r "
                            "has a non-string %r — dropped.",
                            text, cleaned["question"], key,
                        )
                options.append(option)
        else:
            text = str(o or "").strip()
            if text:
                options.append({"text": text, "recommended": False})
    marked = [o for o in options if o["recommended"]]
    if len(marked) > 1:
        for o in marked[1:]:
            o["recommended"] = False
        logger.warning(
            "product_understanding._clean_decision_needed: multiple options marked "
            "recommended for question %r — keeping the first, unmarking the rest.",
            cleaned["question"],
        )
    if options:
        cleaned["options"] = options
    return cleaned


def _extract_json(text: str) -> dict:
    """Parse the first JSON object out of an LLM response — a fenced ```json block if
    present, else the first balanced ``{...}`` (same shape as
    `agents/infrastructure.py::_extract_json`)."""
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text or "", re.DOTALL)
    candidate = fence.group(1) if fence else None
    if candidate is None:
        start = (text or "").find("{")
        end = (text or "").rfind("}")
        candidate = text[start : end + 1] if start != -1 and end != -1 else (text or "")
    return json.loads(candidate)


def _render_document(doc: Optional[Any]) -> str:
    """Flatten a document input (str / dict / list of dicts / None) to prompt text.
    Documents only — this is never handed a code index or a file path."""
    if doc is None:
        return "(none provided)"
    if isinstance(doc, str):
        return doc.strip() or "(empty)"
    try:
        return json.dumps(doc, indent=2, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return str(doc)


def _render_work_kind(work_kind: Optional[str]) -> str:
    """unit D15 (ADR 0104 §2/§4, VD4): a human-set kind label is a seed for the prompt,
    never a rule and never defaulted. ``None`` (a pre-D15 dossier, or an ingress-created
    request nobody has labelled yet) and ``"other"`` (the vocabulary's real escape hatch)
    both render as an explicit absence — never coerced to a value like ``"feature"``."""
    if not work_kind or work_kind == "other":
        return "(none — the requester left the kind unset, or chose 'other')"
    return work_kind


def _compute_blast_radius_score(
    codebase_map: CodebaseMap,
    normalized_modified: List[str],
    related_files: set,
    map_file: Path,
) -> BlastRadiusScore:
    """Deterministic (no LLM) blast-radius/severity score plus keystone flags and
    confidence notes, derived purely from codebase-map.json's dependency edges."""
    confidence_notes: List[str] = []
    if not map_file.is_file():
        confidence_notes.append(f"codebase-map.json not found at {map_file} — blast-radius score is graph-blind (all zeros).")
    elif not codebase_map.data.edges:
        confidence_notes.append("codebase-map.json has zero dependency edges — blast-radius score is graph-blind (all zeros).")

    degrees = codebase_map.compute_degrees()
    severity_score = max((degrees.get(f, 0) for f in normalized_modified), default=0)
    if severity_score >= _SEVERITY_HIGH_DEGREE:
        severity_label = "🔴 High"
    elif severity_score >= _SEVERITY_MEDIUM_DEGREE:
        severity_label = "🟡 Medium"
    else:
        severity_label = "🟢 Low"

    for f in normalized_modified:
        if degrees.get(f, 0) == 0 and codebase_map.data.edges:
            confidence_notes.append(f"no dependency-graph edges found for '{f}' in codebase-map.json — its blast radius may be undercounted.")

    all_scanned = set(normalized_modified) | related_files
    keystones_touched = [k for k in codebase_map.get_keystones() if k["file"] in all_scanned]

    return BlastRadiusScore(
        blast_radius=len(related_files),
        severity_score=severity_score,
        severity_label=severity_label,
        keystones_touched=keystones_touched,
        confidence_notes=confidence_notes,
    )


def _load_synced_docs(docs_dir: Path, repo_root: Optional[Path] = None, relevant_files: Optional[set] = None) -> List[Dict[str, str]]:
    """List docs synced via `agent-cli sync-docs` (Confluence/Notion -> local markdown),
    with title/source/url per doc.

    Relevance filtering (Phase C, docs/archive/roadmap/implementation-plan.md § Docs<->Code Bridge
    Index): if the Docs<->Code Bridge Index has been built for this repo
    (`agent-cli index-docs`), only return docs the bridge actually links to
    `relevant_files` — closing the "unfiltered by relevance" gap this field originally
    shipped with. If the bridge hasn't been indexed yet, falls back to the original
    unfiltered behavior (list every synced doc) rather than silently hiding everything."""
    if not docs_dir.is_dir():
        return []
    docs = []
    for path in sorted(docs_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        match = _FRONTMATTER_RE.match(text)
        if not match:
            continue
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(frontmatter, dict):
            continue
        docs.append(
            {
                "title": str(frontmatter.get("title", path.stem)),
                "source": str(frontmatter.get("source", "")),
                "url": str(frontmatter.get("url", "")),
                "path": str(path),
            }
        )

    if not repo_root or relevant_files is None:
        return docs

    relevant_doc_paths = docs_bridge.docs_relevant_to_files(repo_root, relevant_files)
    if relevant_doc_paths is None:  # bridge index not built yet for this repo
        return docs

    return [
        d for d in docs
        if str(Path(d["path"]).resolve().relative_to(repo_root.resolve())) in relevant_doc_paths
    ]


def _load_session_digests(digests_dir: Path, repo_root: Path, relevant_files: set) -> List[Dict[str, object]]:
    """List session digests (Phase D spec 09, task 02) materialized by
    `docs_bridge.materialize_session_digests()` under `<repo_root>/session-digests/`,
    relevance-filtered through the same `docs_bridge.docs_relevant_to_files()` bridge
    `_load_synced_docs` uses above — one retrieval path, no second index (spec-plan.md
    Contracts, ADR 0010's "one engine, not two" reasoning).

    Unlike `_load_synced_docs`, a missing bridge index degrades to *no digests* here
    rather than *unfiltered digests* (Before-you-start: "for digests specifically, to
    'no digests' rather than erroring") — an unindexed digest has no evidence it is
    relevant to this run's files at all, whereas synced docs predate the bridge and
    default to being shown."""
    if not digests_dir.is_dir():
        return []
    digests = []
    for path in sorted(digests_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        match = _FRONTMATTER_RE.match(text)
        if not match:
            continue
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(frontmatter, dict):
            continue
        digests.append(
            {
                "title": str(frontmatter.get("title", path.stem)),
                "session_id": str(frontmatter.get("session_id", path.stem)),
                "reviewed": bool(frontmatter.get("reviewed", False)),
                "path": str(path),
            }
        )

    relevant_doc_paths = docs_bridge.docs_relevant_to_files(repo_root, relevant_files)
    if relevant_doc_paths is None:  # bridge index not built yet for this repo
        return []

    return [
        d for d in digests
        if str(Path(d["path"]).resolve().relative_to(repo_root.resolve())) in relevant_doc_paths
    ]


class ProductUnderstandingAgent(BaseAgent):
    """Product Understanding Agent.

    Indexes, queries, and delivers scoped architectural metadata and product rules
    based on modified file paths.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        map_path: Optional[Path] = None,
        rules_path: Optional[Path] = None,
        docs_dir: Optional[Path] = None,
        digests_dir: Optional[Path] = None,
    ):
        super().__init__(llm_client)
        self.map_path = map_path
        self.rules_path = rules_path
        self.docs_dir = docs_dir
        self.digests_dir = digests_dir

    def execute(self, context: ContextBus) -> None:
        """Resolve product understanding context for modified files and update the context bus."""
        # 1. Resolve paths
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        map_file = self.map_path or (repo_root / "codebase-map.json")
        if self.rules_path is not None:
            rules_file = self.rules_path
        else:
            # Unit D9 (tasks/06, ADR 0097 §3): the retargeted destination — the
            # collision-resolved repo profile. The old per-repo rules starter this used
            # to point at is no longer written by onboarding at all (ADR 0096 §1).
            from agent_core.agents.onboarding import resolve_repo_profile_dir

            rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
        docs_dir = self.docs_dir or (repo_root / "constitution" / "docs")
        digests_dir = self.digests_dir or (repo_root / docs_bridge.SESSION_DIGESTS_ROOT)

        # 2. Load codebase map and product rules
        codebase_map = CodebaseMap(map_file)
        product_rules = ProductRules(rules_file)

        # 3. Normalize modified files to match map paths (map root is often "src")
        map_root = (codebase_map.data.root or "").strip("/")
        normalized_modified = []
        for f in context.modified_files:
            clean_f = f.lstrip("./")
            if map_root and clean_f.startswith(f"{map_root}/"):
                clean_f = clean_f[len(map_root) + 1 :]
            normalized_modified.append(clean_f)

        # 4. Trace dependencies at two depths, deliberately (ADR 0121). The blast-radius
        #    score and the co-failure reach stay the 2-hop walk they have always been;
        #    the graph detail attached to the prompt is the 1-hop neighbourhood, because
        #    at depth 2 the "diff-scoped" projection scoped nothing — a one-file change
        #    attached 96% of the whole map.
        related_files = codebase_map.trace_dependencies(normalized_modified, max_depth=2)
        all_scanned_files = set(normalized_modified).union(related_files)
        payload_files = set(normalized_modified).union(codebase_map.trace_dependencies(normalized_modified, max_depth=1))

        # 5. Filter relevant endpoints, entities, and edges onto the payload neighbourhood.
        #    Edges are nearest-first (those touching the diff itself) and capped, so a diff
        #    that touches a graph hub cannot blow the prompt open.
        relevant_endpoints = codebase_map.get_relevant_endpoints(payload_files)
        relevant_entities = codebase_map.get_relevant_entities(payload_files)
        eligible_edges = codebase_map.get_relevant_edges(payload_files)
        relevant_edges = codebase_map.get_relevant_edges(
            payload_files, nearest=set(normalized_modified), limit=PAYLOAD_EDGE_LIMIT
        )

        # 6. Extract relevant product rules
        rules = product_rules.extract_rules_for_files(list(all_scanned_files))

        # 7. Deterministic blast-radius/severity score (graph-degree-based, not an LLM guess)
        blast_radius_score = _compute_blast_radius_score(codebase_map, normalized_modified, related_files, map_file)

        # 8. Construct and save the context
        context.product_understanding = ProductUnderstandingContext(
            modified_files=normalized_modified,
            related_files=list(related_files),
            edges=[edge.model_dump(by_alias=True) for edge in relevant_edges],
            edges_omitted=len(eligible_edges) - len(relevant_edges),
            endpoints=[ep.model_dump() for ep in relevant_endpoints],
            entities=[ent.model_dump() for ent in relevant_entities],
            rules=rules,
            synced_docs=_load_synced_docs(docs_dir, repo_root=repo_root, relevant_files=all_scanned_files),
            session_digests=_load_session_digests(digests_dir, repo_root=repo_root, relevant_files=all_scanned_files),
            blast_radius_score=blast_radius_score,
        )

    def compute_required_personas(
        self,
        feature_description: str,
        *,
        product_profile: Optional[Any] = None,
        mirrored_docs: Optional[Any] = None,
        repo_profile: Optional[Any] = None,
        work_kind: Optional[str] = None,
        request_text: Optional[str] = None,
        repo_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Unit D10 (ADR 0100 §1/§2, spec phase-d/19 `tasks/05`): compute WHICH PERSONAS
        a proposed feature requires as reviewers — **over-inclusively** and from
        **documents only**.

        Inputs are the feature description plus the org's product profile (D6), its
        mirrored product docs (D7) and the repo profile (D9). This pass reads **no**
        codebase map and **no** repo file path — `execute()`'s deterministic, LLM-free
        substrate is untouched and this method never instantiates `CodebaseMap` or
        touches `self.map_path`. A staffing call made from a diff is made far too late to
        staff anything (ADR 0100 rejected alternatives).

        Unit D15 (ADR 0104 §2/§3, spec phase-d/23 `tasks/03`) adds two more labelled
        inputs: ``work_kind`` (the human-chosen kind label, one of the nine-value
        vocabulary or ``"other"``) and ``request_text`` (the requester's own write-up).
        Both are **optional and a seed, never a rule** — a pre-D15 dossier has neither and
        must keep computing exactly as before; the prompt is told what a kind *is*, never
        what each kind *implies* (VD3). The given ``work_kind`` itself is not re-validated
        against the kind vocabulary here — that bounded-vocabulary check already happens at
        intake (`agent_monitoring/api/_app.py::api_open_dossier`).

        Unit U33 (ADR 0217 §1/§2, spec phase-b/76 VD1/VD3) adds two more independent
        side-channels to the same reply: ``stage_path`` (the ordered subset of
        `REQUEST_STAGES`'s seven keys this request needs) and, only when it disagrees with
        the given ``work_kind``, ``suggested_kind``/``suggested_kind_reason``. Both are
        checked against their closed vocabularies at this method's own level — the one
        narrow reason this class-A pass now imports `REQUEST_STAGES`/`WORK_KINDS` from
        `agent_monitoring.api._helpers` (a local import, the same late-binding convention
        `agent_core/cli/dossier.py` already uses for the same module), never a business
        rule from that layer.

        Returns ``{"required_personas": [{"persona", "reason", "confidence_note"}],
        "over_inclusive": bool, "over_inclusive_note": Optional[str], "brief": Optional[dict],
        "brief_error": Optional[str]}``. ``required_personas`` is always an explicit list — an
        empty one is a legal answer (a dependency bump may need nobody) and is returned with
        ``over_inclusive=False``, never as ``None``.

        Spec phase-b/90 (ADR 0241): ``repo_names`` is the product's connected repos as
        ``owner/name``; the brief's ``touches.repos`` is told to choose only from it. The parser
        is unchanged — matching a name to a connection is code (`match_brief_repos`), not this pass.

        ADR 0249: the reply is two parallel calls — A (personas, constraints, UX intent, stage
        path, kind) and B (brief, terms) — each failing alone. A's failure is returned as
        ``suggestion_error`` (plus its parts' errors), B's as ``brief_error``/``terms_error``.

        Unit U15 (ADR 0194 §2, now call B): the call also drafts the FEATURE BRIEF — ``brief`` is the
        draft (``meaning``, ``touches``, ``decisions_needed``, ``sources``) or ``None`` on any
        failure, with ``brief_error`` naming why. The two halves of the reply are parsed and
        may fail **independently** — a malformed brief never discards a well-formed persona
        set, and vice versa (spec phase-b/65 Review Note 2).

        The set is **carried, not applied**: it is returned for `tasks/06` to ride in the
        level-1 dispatch payload and ratify at the existing `level_1_decision` gate.
        Nothing here opens, closes or changes any gate, and this method makes no database
        call.
        """
        empty_result: Dict[str, Any] = {
            "required_personas": [],
            "over_inclusive": False,
            "over_inclusive_note": None,
            "brief": None,
            "brief_error": None,
            "terms": [],
            "terms_error": None,
            "constraints": [],
            "constraints_error": None,
            "ux_intent": [],
            "ux_intent_error": None,
            "stage_path": [],
            "stage_path_error": None,
            "suggested_kind": None,
            "suggested_kind_reason": None,
            "kind_suggestion_error": None,
        }
        if self.llm_client is None:
            raise ValueError(
                "compute_required_personas needs an LLMClient — construct "
                "ProductUnderstandingAgent(llm_client=...) (ADR 0069 workload class A, "
                "agent key 'product_understanding')."
            )

        user_content = _REQUIRED_PERSONAS_USER_TEMPLATE.format(
            feature_description=(feature_description or "").strip() or "(none given)",
            work_kind=_render_work_kind(work_kind),
            request_text=_render_document(request_text),
            product_profile=_render_document(product_profile),
            mirrored_docs=_render_document(mirrored_docs),
            repo_profile=_render_document(repo_profile),
            repo_names="\n".join(f"- {n}" for n in repo_names) if repo_names else "(none connected)",
        )
        # Two calls at the same time (ADR 0249): A = who and which path, B = the brief and its
        # terms. The documents come first, then the part's own shape and rules (ADR 0117: the second
        # call re-reads the first call's cached prefix). One client is shared: nothing on this path
        # reads `last_usage`. Each call fails on its own, so one slow reply never loses the other part.
        def _run(part_prompt: str, parse: Any) -> Dict[str, Any]:
            raw = self.llm_client.call(_REQUIRED_PERSONAS_SHARED_SYSTEM, user_content + "\n\n" + part_prompt)
            try:
                obj = _extract_json(raw)
            except (ValueError, json.JSONDecodeError):
                raise ValueError("the model's reply was not parseable JSON") from None
            if not isinstance(obj, dict):
                raise ValueError("the model's reply was not a JSON object")
            return parse(obj)

        with ThreadPoolExecutor(max_workers=2) as pool:
            future_a = pool.submit(_run, _REQUIRED_PERSONAS_PART_A, lambda o: self._parse_persona_part(o, work_kind))
            future_b = pool.submit(_run, _REQUIRED_PERSONAS_PART_B, self._parse_brief_part)

        result = dict(empty_result)
        try:
            result.update(future_a.result())
        except Exception as exc:  # noqa: BLE001 - a failed call A must not discard call B
            message = str(exc) or type(exc).__name__
            logger.warning("product_understanding.compute_required_personas: call A failed: %s", message)
            result["suggestion_error"] = message
            for key in ("constraints_error", "ux_intent_error", "stage_path_error", "kind_suggestion_error"):
                result[key] = message
        try:
            result.update(future_b.result())
        except Exception as exc:  # noqa: BLE001 - a failed call B must not discard call A
            message = str(exc) or type(exc).__name__
            logger.warning("product_understanding.compute_required_personas: call B failed: %s", message)
            result["brief_error"] = message
            result["terms_error"] = message
        return result

    def _parse_persona_part(self, obj: Dict[str, Any], work_kind: Optional[str]) -> Dict[str, Any]:
        """Parse call A's reply (ADR 0249): personas, constraints, UX intent, stage path, kind."""
        cleaned: List[Dict[str, Any]] = []
        seen: set = set()
        for entry in obj.get("required_personas") or []:
            persona = (entry or {}).get("persona") if isinstance(entry, dict) else None
            if persona not in REQUIRED_PERSONA_VOCABULARY:
                logger.warning(
                    "product_understanding.compute_required_personas: dropping persona "
                    "%r — outside the closed vocabulary %s.",
                    persona,
                    sorted(REQUIRED_PERSONA_VOCABULARY),
                )
                continue
            if persona in seen:
                continue
            seen.add(persona)
            cleaned.append(
                {
                    "persona": persona,
                    "reason": str((entry.get("reason") or "")).strip(),
                    "confidence_note": str((entry.get("confidence_note") or "")).strip(),
                }
            )

        over_inclusive = bool(obj.get("over_inclusive")) and bool(cleaned)
        note = obj.get("over_inclusive_note")

        # unit U25 (ADR 0212 §4, spec phase-b/73 VD5): a fourth and fifth independent
        # half — Security's non-negotiable constraints and UX's intended look/behaviour.
        # Each parses and fails on its own, same discipline as terms above.
        constraints: List[Dict[str, Any]] = []
        constraints_error: Optional[str] = None
        try:
            raw_constraints = obj.get("constraints")
            if raw_constraints is None:
                constraints_error = "the model returned no constraints"
            elif not isinstance(raw_constraints, list):
                constraints_error = "constraints was not a JSON list"
            else:
                for entry in raw_constraints:
                    if not isinstance(entry, dict):
                        continue
                    source = str(entry.get("source") or "").strip()
                    constraint = str(entry.get("constraint") or "").strip()
                    if not source or not constraint:
                        continue
                    constraints.append({"constraint": constraint, "source": source})
        except Exception as exc:  # noqa: BLE001 - the constraints half must never raise
            constraints = []
            constraints_error = str(exc) or type(exc).__name__

        ux_intent: List[Dict[str, Any]] = []
        ux_intent_error: Optional[str] = None
        try:
            raw_ux_intent = obj.get("ux_intent")
            if raw_ux_intent is None:
                ux_intent_error = "the model returned no ux_intent"
            elif not isinstance(raw_ux_intent, list):
                ux_intent_error = "ux_intent was not a JSON list"
            else:
                for entry in raw_ux_intent:
                    if not isinstance(entry, dict):
                        continue
                    source = str(entry.get("source") or "").strip()
                    intent = str(entry.get("intent") or "").strip()
                    if not source or not intent:
                        continue
                    ux_intent.append({"intent": intent, "source": source})
        except Exception as exc:  # noqa: BLE001 - the ux_intent half must never raise
            ux_intent = []
            ux_intent_error = str(exc) or type(exc).__name__

        # unit U33 (ADR 0217 §1, spec phase-b/76 VD1/VD4): a sixth independent half — the
        # stage path this request needs, drawn only from `REQUEST_STAGES`'s seven keys.
        # Parsed the same way `terms`/`constraints` are; VD2's "fail open to the full
        # path, not an empty one" is enforced one layer up, in storage, not here.
        from agent_monitoring.api._helpers import REQUEST_STAGES, WORK_KINDS

        stage_path: List[str] = []
        stage_path_error: Optional[str] = None
        try:
            raw_stage_path = obj.get("stage_path")
            if raw_stage_path is None:
                stage_path_error = "the model returned no stage_path"
            elif not isinstance(raw_stage_path, list):
                stage_path_error = "stage_path was not a JSON list"
            else:
                seen_stages: set = set()
                for entry in raw_stage_path:
                    stage = str(entry).strip() if entry is not None else ""
                    if stage not in REQUEST_STAGES:
                        logger.warning(
                            "product_understanding.compute_required_personas: dropping "
                            "stage %r — outside the closed vocabulary %s.",
                            stage,
                            sorted(REQUEST_STAGES),
                        )
                        continue
                    if stage in seen_stages:
                        continue
                    seen_stages.add(stage)
                    stage_path.append(stage)
        except Exception as exc:  # noqa: BLE001 - the stage_path half must never raise
            stage_path = []
            stage_path_error = str(exc) or type(exc).__name__

        # unit U33 (ADR 0217 §1, VD3/VD4): a seventh independent half — the model's own
        # kind judgment, present only when it disagrees with the requester's own kind.
        # Never touches `stage_path` or any other half on failure.
        suggested_kind: Optional[str] = None
        suggested_kind_reason: Optional[str] = None
        kind_suggestion_error: Optional[str] = None
        try:
            raw_suggested_kind = obj.get("suggested_kind")
            if raw_suggested_kind is not None:
                candidate_kind = str(raw_suggested_kind).strip()
                if candidate_kind not in WORK_KINDS:
                    logger.warning(
                        "product_understanding.compute_required_personas: dropping "
                        "suggested_kind %r — outside the closed vocabulary %s.",
                        candidate_kind,
                        WORK_KINDS,
                    )
                elif candidate_kind == work_kind:
                    pass  # VD3's dedup — agreeing with the seed is not a suggestion
                else:
                    suggested_kind = candidate_kind
                    suggested_kind_reason = str(obj.get("suggested_kind_reason") or "").strip()
        except Exception as exc:  # noqa: BLE001 - the kind-suggestion half must never raise
            suggested_kind = None
            suggested_kind_reason = None
            kind_suggestion_error = str(exc) or type(exc).__name__


        return {
            "required_personas": cleaned,
            "over_inclusive": over_inclusive,
            "over_inclusive_note": (str(note).strip() if over_inclusive and note else None),
            "constraints": constraints,
            "constraints_error": constraints_error,
            "ux_intent": ux_intent,
            "ux_intent_error": ux_intent_error,
            "stage_path": stage_path,
            "stage_path_error": stage_path_error,
            "suggested_kind": suggested_kind,
            "suggested_kind_reason": suggested_kind_reason,
            "kind_suggestion_error": kind_suggestion_error,
        }

    def _parse_brief_part(self, obj: Dict[str, Any]) -> Dict[str, Any]:
        """Parse call B's reply (ADR 0249): the brief and its terms."""
        # unit U15 (ADR 0194 §2): the brief half parses independently of the persona-set
        # half above — a malformed brief must never discard a valid persona set, and a
        # malformed persona set must never skip the brief. Each half fails open on its own.
        brief: Optional[Dict[str, Any]] = None
        brief_error: Optional[str] = None
        try:
            raw_brief = obj.get("brief")
            if raw_brief is None:
                brief_error = "the model returned no brief"
            elif not isinstance(raw_brief, dict):
                brief_error = "the brief was not a JSON object"
            else:
                touches = raw_brief.get("touches") if isinstance(raw_brief.get("touches"), dict) else {}
                brief = {
                    "meaning": str(raw_brief.get("meaning") or "").strip(),
                    "touches": {
                        "block_keys": [str(v) for v in (touches.get("block_keys") or [])],
                        "seam_keys": [str(v) for v in (touches.get("seam_keys") or [])],
                        "repos": [str(v) for v in (touches.get("repos") or [])],
                        "note": str(touches.get("note") or "").strip(),
                    },
                    "decisions_needed": [_clean_decision_needed(d) for d in (raw_brief.get("decisions_needed") or []) if isinstance(d, dict) and str(d.get("question") or "").strip()],
                    "sources": [
                        {
                            "arc42_section": str((s or {}).get("arc42_section") or "").strip(),
                            "version_read": (s or {}).get("version_read"),
                        }
                        for s in (raw_brief.get("sources") or [])
                        if isinstance(s, dict) and str(s.get("arc42_section") or "").strip()
                    ],
                }
                if not brief["meaning"]:
                    brief = None
                    brief_error = "the brief had no meaning section"
        except Exception as exc:  # noqa: BLE001 - the brief half must never raise
            brief = None
            brief_error = str(exc) or type(exc).__name__

        # unit U24 (ADR 0212 §4, spec phase-b/73 VD1): a third independent half — the
        # terms a signer needs defined. Parses on its own, same fail-open discipline as
        # the brief half above; a malformed terms list never discards persona set or brief.
        terms: List[Dict[str, Any]] = []
        terms_error: Optional[str] = None
        try:
            raw_terms = obj.get("terms")
            if raw_terms is None:
                terms_error = "the model returned no terms"
            elif not isinstance(raw_terms, list):
                terms_error = "terms was not a JSON list"
            else:
                for entry in raw_terms:
                    if not isinstance(entry, dict):
                        continue
                    source = str(entry.get("source") or "").strip()
                    term = str(entry.get("term") or "").strip()
                    if not source or not term:
                        continue
                    terms.append(
                        {
                            "term": term,
                            "meaning": str(entry.get("meaning") or "").strip(),
                            "source": source,
                        }
                    )
        except Exception as exc:  # noqa: BLE001 - the terms half must never raise
            terms = []
            terms_error = str(exc) or type(exc).__name__

        return {"brief": brief, "brief_error": brief_error, "terms": terms, "terms_error": terms_error}
