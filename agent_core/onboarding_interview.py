"""The onboarding interview — LLM-run elicitation within the fixed ontology (unit D6,
ADR 0071 §2). Mirrors `baseline_deriver.py`'s separation: this module is a thin,
network-free helper (an `LLMClient` in, structured answers out); the hosted-reporting
glue (`POST /api/profile/answers`, the fail-open spool) lives in `agent_core/cli/onboard.py`,
the same split `derive_and_report_baseline_section` uses for baseline sections.

Two independent pieces:

  1. `detect_answers` — deterministic, no LLM. Proposes values for `detectable` ontology
     fields from the repo checkout and the codebase map.
  2. `OnboardingInterview.run` — the LLM turn loop over the ontology's remaining required
     fields. The model owns phrasing/ordering/follow-ups; it **never** decides the
     schema (VD1) — every returned `field_key` is validated against the loaded ontology
     before `report_answer` is called, and a resumed run makes no LLM call at all once
     nothing remains to ask (ADR 0048's input-gating idea, reused here).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Optional

from agent_core.ontology import Ontology, UNKNOWN_ANSWER

_log = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).parent / "prompts" / "onboarding_interview"
_PROMPT_VERSION_RE = re.compile(r"<!--\s*prompt_version:\s*([^\s>]+)\s*-->")

# Onboarding's own step budget — enough turns to cover a full v1 ontology (15 required
# fields today) without risking an unbounded loop against a misbehaving client.
_MAX_TURNS = 8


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
    """Deterministic auto-detection for `detectable` ontology fields (Step 1). Every
    result is a **proposal** — the caller stores it `produced_by='auto'`, never
    confirmed. No LLM call, no exception on a missing file — a field simply goes
    undetected."""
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


def _all_field_keys(ontology: Ontology) -> set[str]:
    return {f.key for f in ontology.all_fields()}


class OnboardingInterview:
    """Drives the LLM turn loop over the ontology's remaining required fields. Network-
    free — `report_answer` is the caller's persistence hook (direct DB call in tests, the
    hosted ingest + spool in `agent_core.cli.onboard`)."""

    def __init__(self, llm_client, ontology: Ontology):
        if llm_client is None:
            raise OnboardingInterviewError("OnboardingInterview requires an LLMClient")
        self.llm_client = llm_client
        self.ontology = ontology

    def run(
        self,
        *,
        existing_answers: dict[str, Any],
        detected: dict[str, Any],
        report_answer: Callable[[str, Any, str], None],
    ) -> dict:
        """`existing_answers` is `{field_key: <anything>}` — any key present means the
        field has already been asked (this session or a prior one) and is skipped, the
        resumability contract (Review Note 8). `detected` is `detect_answers`' output.

        Returns instrumentation: `questions_asked`, `llm_calls`, `auto_detected`,
        `answered`, `unknown`, `rejected_unknown_field` (spec §Risks — required output).
        """
        valid_keys = _all_field_keys(self.ontology)
        stats = {
            "questions_asked": 0,
            "llm_calls": 0,
            "auto_detected": 0,
            "answered": 0,
            "unknown": 0,
            "rejected_unknown_field": 0,
        }

        proposed: dict[str, Any] = {}
        for field_key, value in detected.items():
            if field_key not in valid_keys or field_key in existing_answers:
                continue
            field = self.ontology.field(field_key)
            if not field.detectable:
                continue
            report_answer(field_key, value, "auto")
            proposed[field_key] = value
            stats["auto_detected"] += 1

        remaining = {
            f.key
            for f in self.ontology.required_fields()
            if f.key not in existing_answers and f.key not in proposed
        }
        # A proposed value still needs confirming (Review Note 4), so it stays in play
        # for the interview loop even though it already has a stored `auto` row.
        remaining |= set(proposed)

        system, user_template, _prompt_version = load_interview_prompt()
        answered_so_far: dict[str, Any] = {}

        turns_left = _MAX_TURNS
        while remaining and turns_left > 0:
            turns_left -= 1
            fields_this_turn = [self.ontology.field(k) for k in sorted(remaining)]
            remaining_block = json.dumps(
                [
                    {
                        "key": f.key,
                        "question": f.question,
                        "type": f.type,
                        "enum_values": f.enum_values,
                    }
                    for f in fields_this_turn
                ],
                indent=2,
            )
            proposed_block = json.dumps(
                {k: v for k, v in proposed.items() if k in remaining}, indent=2
            )
            answered_block = json.dumps(answered_so_far, indent=2)
            user_content = (
                user_template.replace("{{REMAINING_REQUIRED}}", remaining_block)
                .replace("{{PROPOSED}}", proposed_block)
                .replace("{{ANSWERED_SO_FAR}}", answered_block)
            )

            raw = self.llm_client.call(system, user_content)
            stats["llm_calls"] += 1
            try:
                parsed = json.loads(raw)
                items = parsed.get("answers") or []
            except (ValueError, AttributeError, TypeError):
                items = []

            progressed = False
            for item in items:
                if not isinstance(item, dict):
                    continue
                field_key = item.get("field_key")
                if field_key not in valid_keys:
                    stats["rejected_unknown_field"] += 1
                    _log.warning("onboarding interview: rejecting unknown field_key %r", field_key)
                    continue
                if field_key not in remaining:
                    continue
                is_unknown = bool(item.get("unknown"))
                if is_unknown:
                    report_answer(field_key, UNKNOWN_ANSWER, "interview")
                    answered_so_far[field_key] = "(unknown)"
                    stats["unknown"] += 1
                else:
                    value = item.get("value")
                    report_answer(field_key, value, "interview")
                    answered_so_far[field_key] = value
                    stats["answered"] += 1
                stats["questions_asked"] += 1
                remaining.discard(field_key)
                progressed = True

            if not progressed:
                break

        return stats
