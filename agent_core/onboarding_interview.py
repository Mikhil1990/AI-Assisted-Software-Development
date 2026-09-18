"""The AI-led onboarding interview (unit U3, ADR 0140 §2–§4, spec phase-b/41 tasks/03).

Supersedes the fixed-questionnaire interview unit D6 built (ADR 0071 §2): rather than
marching through every required ontology field in turn, the model reads evidence and
decides for itself what it can already answer (a **proposal**, always `produced_by:
"auto"`, never confirmed — Review Note 2) and what it is still genuinely unsure of (a
**question**, stored and answered later by a person). It may still only ever name a
`fact_key` that exists in the loaded v3 ontology and is `asked=True` there — it can
never invent, rename, or ask about a connect-flow-only field (VD11, Review Note 3).

Mirrors `baseline_deriver.py`'s separation: this module is a thin, network-free helper
(an `LLMClient` in, structured proposals/questions out); the hosted-reporting glue
(storing rows, calling `ingest_profile_answer` for a fact-bearing answer, setting
`last_understood_at`) lives in the caller — today a one-off verification script, and
from `tasks/04` onward `agent_core/cli/onboard.py`.

Three entry points share one loop (`_run_loop`), one per ADR 0140 §2 moment:

  - `run_repo_pass` — after one repository's first read.
  - `run_cross_repo_pass` — once every declared repository has been read.
  - `run_fit_pass` — a new repository added after the product is already understood.

`detect_answers` is unchanged from unit D6: deterministic, no LLM, the first source of
evidence every pass's evidence dict carries under its `"detected"` key.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field as _dc_field
from pathlib import Path
from typing import Any, Optional

from agent_core.ontology import Field, Ontology

_log = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).parent / "prompts" / "onboarding_interview"
_SKILLS_DIR = _PROMPT_DIR / "skills"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")

# VD11: "generous on purpose" — raised from 8 to 40. This is a safety ceiling against a
# misbehaving client, never a target: a real pass loads at most nine skill topics, so it
# terminates in a handful of turns long before this bound matters. Do not tighten.
_MAX_TURNS = 40


class OnboardingInterviewError(RuntimeError):
    pass


def load_interview_prompt() -> tuple[str, str, str]:
    """`(system_prompt, user_template, prompt_version)` — same shape as
    `baseline_deriver.load_section_prompt`."""
    system = (_PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    user = (_PROMPT_DIR / "user_template.md").read_text(encoding="utf-8")
    match = _PROMPT_VERSION_RE.search(system)
    if not match:
        raise OnboardingInterviewError(
            f"{_PROMPT_DIR / 'system.md'} has no '<!-- prompt_version: N -->' marker"
        )
    return system, user, match.group(1)


def detect_answers(clone_dir: Path, codebase_map: Optional[dict] = None) -> dict[str, Any]:
    """Deterministic auto-detection for `detectable` ontology fields — unchanged from
    unit D6 (ADR 0140 §Consequences: "`detect_answers` (deterministic) stays as the
    first source of evidence"). Every result is a **proposal** — the caller stores it
    `produced_by='auto'`, never confirmed. No LLM call, no exception on a missing file —
    a field simply goes undetected. Of these keys, only `primary_language` is a v3
    top-level field today; the rest (`package_manager`, `build_command`, `test_command`,
    `ci_provider`, `pipeline_config_path`) have no v3 home — `parts`' item fields cover
    build/test per-part instead — so `run_repo_pass` silently drops what v3 has no field
    for, the same way it drops any other key `load_ontology` doesn't recognize.

    The `codebase_map` language branch below is inert today: the projector
    (`context/codebase_map_project.py`) emits entities as `{name, file, type, fields}`
    with no `language` key, so `primary_language` only ever reaches here from the
    root-manifest branch — which misses a repository whose manifest is not at the root.
    The branch is kept because it costs nothing and becomes live the moment the
    projection carries a language, but it is why `primary_language` is also mapped to a
    skill topic in `_TOPIC_FACT_KEYS`: the field must be proposable and askable by the
    model, not detection-only."""
    cmap = codebase_map or {}
    out: dict[str, Any] = {}

    languages = sorted({e.get("language") for e in (cmap.get("entities") or []) if e.get("language")})
    if languages:
        out["primary_language"] = languages[0]
    elif (clone_dir / "pyproject.toml").exists():
        out["primary_language"] = "Python"
    elif (clone_dir / "package.json").exists():
        out["primary_language"] = "JavaScript/TypeScript"

    pyproject = clone_dir / "pyproject.toml"
    package_json = clone_dir / "package.json"
    makefile = clone_dir / "Makefile"

    if pyproject.exists():
        out["package_manager"] = "uv" if (clone_dir / "uv.lock").exists() else "pip"
        out.setdefault("test_command", "pytest")
        out.setdefault("build_command", "pip install -e .")
    elif package_json.exists():
        try:
            pkg = json.loads(package_json.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pkg = {}
        if (clone_dir / "package-lock.json").exists():
            out["package_manager"] = "npm"
        elif (clone_dir / "yarn.lock").exists():
            out["package_manager"] = "yarn"
        elif (clone_dir / "pnpm-lock.yaml").exists():
            out["package_manager"] = "pnpm"
        scripts = pkg.get("scripts") or {}
        if "build" in scripts:
            out["build_command"] = "npm run build"
        if "test" in scripts:
            out["test_command"] = "npm test"
    elif makefile.exists():
        text = makefile.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"^test:", text, re.MULTILINE):
            out["test_command"] = "make test"
        if re.search(r"^build:", text, re.MULTILINE):
            out["build_command"] = "make build"

    if (clone_dir / ".github" / "workflows").is_dir():
        out["ci_provider"] = "github_actions"
        out["pipeline_config_path"] = ".github/workflows"
    elif (clone_dir / "azure-pipelines.yml").exists():
        out["ci_provider"] = "azure_devops"
        out["pipeline_config_path"] = "azure-pipelines.yml"
    elif (clone_dir / ".gitlab-ci.yml").exists():
        out["ci_provider"] = "gitlab_ci"
        out["pipeline_config_path"] = ".gitlab-ci.yml"

    return out


@dataclass
class InterviewResult:
    """One pass's output (VD10's strict shape, plus what the pass itself stamped on):
    every question carries `moment` and `prompt_version` — never returned by the model,
    always set by the pass that asked it, the same way `create_product_questions`
    expects to receive them."""

    proposals: list = _dc_field(default_factory=list)
    questions: list = _dc_field(default_factory=list)
    stats: dict = _dc_field(default_factory=dict)


# Which of the nine skill topics (VD10) map to which v3 fact keys. A topic with no
# mapped key is purely investigative — it never satisfies a required field, it exists to
# raise a genuine doubt (ADR 0140 §3) — and is offered only at the moment(s)
# `_FREEFORM_TOPICS_BY_MOMENT` names for it.
_TOPIC_FACT_KEYS: dict[str, tuple[str, ...]] = {
    "repos-and-parts": ("parts", "primary_language"),
    "how-repos-connect": (),
    "delivery": (),
    "cloud": ("cloud_provider",),
    "observability": ("observability_provider", "alerting_channel"),
    "ticketing": ("ticketing_system",),
    "product-context": ("product_name", "product_description"),
    "team-tools": ("slack_workspace", "notification_channel", "confluence_space", "notion_workspace"),
    "data-and-compliance": (),
}

# ADR 0140 §2's three moments, and which fact-less topic is relevant to each.
# "repos-and-parts" and "delivery" are about the repo just read, so they belong to the
# repo and new-repo moments; "how-repos-connect" is explicitly cross-repo territory
# (and the new-repo fit question is also a connection question — "how does this repo fit
# what we already know" — so it applies there too); "data-and-compliance" only ever
# speaks up on real evidence and is offered at every moment for that reason.
_FREEFORM_TOPICS_BY_MOMENT: dict[str, tuple[str, ...]] = {
    "repo": ("repos-and-parts", "delivery", "data-and-compliance"),
    "cross_repo": ("how-repos-connect", "data-and-compliance"),
    "new_repo": ("repos-and-parts", "delivery", "how-repos-connect", "data-and-compliance"),
}

_VALID_MOMENTS = frozenset(_FREEFORM_TOPICS_BY_MOMENT)


def _topics_with_gap(moment: str, remaining: set, covered: set) -> list:
    gaps = []
    for topic, fact_keys in _TOPIC_FACT_KEYS.items():
        if topic in covered:
            continue
        if fact_keys:
            if any(k in remaining for k in fact_keys):
                gaps.append(topic)
        elif topic in _FREEFORM_TOPICS_BY_MOMENT.get(moment, ()):
            gaps.append(topic)
    return sorted(gaps)


def _load_skill_files(topics: list) -> str:
    """Concatenate the named skill files' full text, one per gap topic (Step 5: "loads
    only skill files whose topic has a gap"). A topic with no file on disk is a
    programming error, not a runtime possibility — `_TOPIC_FACT_KEYS`'s keys are exactly
    the nine files VD10 ships."""
    blocks = []
    for topic in topics:
        path = _SKILLS_DIR / f"{topic}.md"
        blocks.append(f"--- {topic} ---\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(blocks)


def _field_block(field: Field) -> dict:
    out = {
        "key": field.key,
        "question": field.question,
        "type": field.type,
        "enum_values": field.enum_values,
    }
    if field.item_fields:
        out["item_fields"] = [
            {"key": i.key, "question": i.question, "type": i.type, "enum_values": i.enum_values}
            for i in field.item_fields
        ]
    return out


def _auto_detect_proposals(ontology: Ontology, detected: Optional[dict], existing_answers: dict) -> list:
    """Fields `detect_answers` found that are (a) real v3 fields, (b) `detectable`, and
    (c) not already answered — reported straight through, no LLM call (mirrors the old
    interview's auto-detect step). A detected key with no v3 home (Review Note on
    `detect_answers` above) is silently skipped, the same as any other unknown key."""
    out = []
    for field_key, value in (detected or {}).items():
        try:
            field = ontology.field(field_key)
        except KeyError:
            continue
        if not field.detectable or field_key in existing_answers:
            continue
        out.append({"fact_key": field_key, "value": value, "evidence": "auto-detected"})
    return out


_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def _extract_json(text: str) -> Optional[dict]:
    """Parse the JSON object out of a model reply — a fenced ```json block if present
    (models routinely wrap "JSON only" replies in a fence despite instructions not to),
    else the first balanced `{...}`. Mirrors `agents/infrastructure.py::_extract_json`
    — the same tolerance every other structured-output prompt in this codebase needs."""
    if not isinstance(text, str):
        return None
    fence = _JSON_FENCE_RE.search(text)
    candidate = fence.group(1) if fence else None
    if candidate is None:
        start = text.find("{")
        end = text.rfind("}")
        candidate = text[start : end + 1] if start != -1 and end != -1 else text
    try:
        parsed = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _parse_response(raw: str) -> tuple:
    parsed = _extract_json(raw)
    if parsed is None:
        return [], []
    proposals = parsed.get("proposals")
    questions = parsed.get("questions")
    return (proposals if isinstance(proposals, list) else []), (questions if isinstance(questions, list) else [])


def _normalize_options(question_text: str, options) -> Optional[list]:
    cleaned = [o.strip() for o in (options or []) if isinstance(o, str) and o.strip()]
    if len(cleaned) < 2:
        _log.warning(
            "onboarding interview: dropping question %r — %d option(s), need at least 2",
            question_text, len(cleaned),
        )
        return None
    if len(cleaned) > 5:
        _log.warning(
            "onboarding interview: truncating question %r from %d options to 5",
            question_text, len(cleaned),
        )
        cleaned = cleaned[:5]
    return cleaned


def _run_loop(
    llm_client,
    ontology: Ontology,
    moment: str,
    evidence: dict,
    *,
    existing_answers: dict,
    asked_questions: Optional[list],
) -> InterviewResult:
    if llm_client is None:
        raise OnboardingInterviewError("an LLMClient is required")
    if moment not in _VALID_MOMENTS:
        raise OnboardingInterviewError(f"unknown interview moment: {moment!r}")

    askable_fields = {f.key: f for f in ontology.all_fields() if f.asked}
    remaining = {k for k in askable_fields if k not in (existing_answers or {})}

    stats = {
        "llm_calls": 0,
        "auto_detected": 0,
        "proposed": 0,
        "asked": 0,
        "rejected_unknown_fact_key": 0,
        "questions_dropped_too_few_options": 0,
        "skill_topics_loaded": 0,
    }

    proposals: list = []
    questions: list = []

    for p in _auto_detect_proposals(ontology, evidence.get("detected"), existing_answers or {}):
        proposals.append(p)
        remaining.discard(p["fact_key"])
        stats["auto_detected"] += 1

    already_asked_texts = {
        q.get("question") for q in (asked_questions or []) if isinstance(q, dict) and q.get("question")
    }
    already_proposed_or_asked_texts = set(already_asked_texts)

    system_prompt, user_template, prompt_version = load_interview_prompt()
    covered_topics: set = set()
    turns_left = _MAX_TURNS

    while turns_left > 0:
        gap_topics = _topics_with_gap(moment, remaining, covered_topics)
        if not gap_topics:
            break
        turns_left -= 1

        remaining_block = json.dumps(
            [_field_block(askable_fields[k]) for k in sorted(remaining) if k in askable_fields],
            indent=2,
        )
        answered_block = json.dumps(
            {**(existing_answers or {}), **{p["fact_key"]: p["value"] for p in proposals}}, indent=2, default=str,
        )
        asked_block = json.dumps(sorted(already_proposed_or_asked_texts), indent=2)
        evidence_block = json.dumps(
            {k: v for k, v in evidence.items() if k != "detected"} | {"detected": evidence.get("detected") or {}},
            indent=2, default=str,
        )
        skill_guidance = _load_skill_files(gap_topics)

        user_content = (
            user_template.replace("{{MOMENT}}", moment)
            .replace("{{REMAINING_REQUIRED}}", remaining_block)
            .replace("{{ANSWERED_SO_FAR}}", answered_block)
            .replace("{{ASKED_SO_FAR}}", asked_block)
            .replace("{{EVIDENCE}}", evidence_block)
            .replace("{{SKILL_GUIDANCE}}", skill_guidance)
        )

        raw = llm_client.call(system_prompt, user_content)
        stats["llm_calls"] += 1
        raw_proposals, raw_questions = _parse_response(raw)

        progressed = False

        for item in raw_proposals:
            if not isinstance(item, dict):
                continue
            fact_key = item.get("fact_key")
            field = askable_fields.get(fact_key)
            if field is None:
                stats["rejected_unknown_fact_key"] += 1
                _log.warning("onboarding interview: rejecting proposal for unknown/unaskable fact_key %r", fact_key)
                continue
            if fact_key not in remaining:
                continue  # already answered/proposed this pass — never re-propose (system prompt already says so)
            value = item.get("value")
            if fact_key == "parts" and isinstance(value, list):
                # ADR 0142 §2/VD4: every proposed part carries its own produced_by, so a
                # per-node confirm has something to flip. The answer row's own
                # produced_by ("auto" until a person confirms one item) is unchanged —
                # the AI still confirms nothing (ADR 0035).
                value = [
                    {**v, "produced_by": "auto"} if isinstance(v, dict) else v
                    for v in value
                ]
            proposals.append({
                "fact_key": fact_key,
                "value": value,
                "evidence": item.get("evidence"),
            })
            remaining.discard(fact_key)
            stats["proposed"] += 1
            progressed = True

        for item in raw_questions:
            if not isinstance(item, dict):
                continue
            question_text = item.get("question")
            if not isinstance(question_text, str) or not question_text.strip():
                continue
            if question_text in already_proposed_or_asked_texts:
                continue
            fact_key = item.get("fact_key")
            if fact_key is not None:
                field = askable_fields.get(fact_key)
                if field is None:
                    stats["rejected_unknown_fact_key"] += 1
                    _log.warning(
                        "onboarding interview: rejecting question with unknown/unaskable fact_key %r", fact_key,
                    )
                    continue
                if fact_key not in remaining:
                    continue  # already answered/proposed this pass
            options = _normalize_options(question_text, item.get("options"))
            if options is None:
                stats["questions_dropped_too_few_options"] += 1
                continue
            source_repo_ids = item.get("source_repo_ids")
            questions.append({
                "moment": moment,
                "question": question_text,
                "options": options,
                "fact_key": fact_key,
                "evidence": item.get("evidence"),
                "source_repo_ids": [r for r in source_repo_ids if isinstance(r, str)] if isinstance(source_repo_ids, list) else [],
                "prompt_version": prompt_version,
            })
            already_proposed_or_asked_texts.add(question_text)
            if fact_key:
                remaining.discard(fact_key)
            stats["asked"] += 1
            progressed = True

        covered_topics |= set(gap_topics)
        stats["skill_topics_loaded"] += len(gap_topics)
        if not progressed and not _topics_with_gap(moment, remaining, covered_topics):
            break

    return InterviewResult(proposals=proposals, questions=questions, stats=stats)


def run_repo_pass(
    llm_client,
    ontology: Ontology,
    repo_evidence: dict,
    *,
    existing_answers: dict,
    asked_questions: Optional[list] = None,
) -> InterviewResult:
    """After one repository's first read (ADR 0140 §2, moment `repo`). `repo_evidence`:
    `{"repo_connection_id", "remote_url", "detected" (`detect_answers` output),
    "docs": [{"path","text"}] (the repository's mirrored documentation under the ADR 0158
    budget — top-level `README*` alone until then, which is why the first pass used to ask
    for facts the mirror already held), "config_file_names": [...], "folders": [{"path",
    "depth"}] (VD13)}`. `existing_answers` is `{field_key: value}` for every fact
    already answered (non-`auto`) on this product's profile — the resumability contract
    unit D6 established, kept here."""
    return _run_loop(
        llm_client, ontology, "repo", repo_evidence,
        existing_answers=existing_answers, asked_questions=asked_questions,
    )


def run_cross_repo_pass(
    llm_client,
    ontology: Ontology,
    product_evidence: dict,
    *,
    existing_answers: dict,
    asked_questions: Optional[list] = None,
) -> InterviewResult:
    """Once every declared repository has been read (ADR 0140 §2, moment `cross_repo`).
    `product_evidence`: `{"repos": [repo_evidence, ...], "blocks": [...], "seams":
    [...], "drafted_sections": {"01"/"03"/"12": text}}` — the product's stored roster
    and (if already drafted) its current description, so the model can ask about real
    gaps rather than re-deriving what is already known."""
    return _run_loop(
        llm_client, ontology, "cross_repo", product_evidence,
        existing_answers=existing_answers, asked_questions=asked_questions,
    )


def run_fit_pass(
    llm_client,
    ontology: Ontology,
    new_repo_evidence: dict,
    product_knowledge: dict,
    *,
    existing_answers: dict,
    asked_questions: Optional[list] = None,
) -> InterviewResult:
    """A repository connected after the product is already understood (ADR 0140 §2,
    moment `new_repo`). `new_repo_evidence` is shaped like `run_repo_pass`'s
    `repo_evidence` — this is the one new repository being read. `product_knowledge` is
    shaped like `run_cross_repo_pass`'s `product_evidence` — the product's **existing**
    knowledge (answers, blocks, seams, drafted sections); ADR 0141 — existing repos are
    never re-read for this pass, only the new one plus what is already known."""
    evidence = {**new_repo_evidence, "product_knowledge": product_knowledge}
    return _run_loop(
        llm_client, ontology, "new_repo", evidence,
        existing_answers=existing_answers, asked_questions=asked_questions,
    )
