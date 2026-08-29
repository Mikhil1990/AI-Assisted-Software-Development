"""Minimal eval/regression harness for the four-agent wedge (Phase B v1).

Not a full eval framework — no scoring rubric, no CI gate. Replays a fixed set of
saved fixture diffs through Product Understanding -> Incident Learning -> Change
Impact Analysis and diffs the new report against a saved-good expected output, to
catch a prompt edit silently changing behavior.

Fixture case layout (`tests/fixtures/eval_cases/<case_name>/`):
    repo/                              — minimal repo root (files, optional incidents/)
    diff.txt                           — git diff text
    modified_files.txt                 — one modified file path per line
    expected_change_impact_report.md   — saved-good Change Impact report text
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from agent_core.agents.change_impact import DETERMINISTIC_SECTION_MARKER, ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import LLMClient


@dataclass
class EvalCaseResult:
    name: str
    passed: bool
    actual: str
    expected: str
    error: Optional[str] = None


def discover_cases(cases_dir: Path) -> List[Path]:
    if not cases_dir.is_dir():
        return []
    return sorted(p for p in cases_dir.iterdir() if p.is_dir())


def run_case(case_dir: Path, llm_client: LLMClient) -> EvalCaseResult:
    repo_root = case_dir / "repo"
    diff_file = case_dir / "diff.txt"
    modified_files_file = case_dir / "modified_files.txt"
    expected_file = case_dir / "expected_change_impact_report.md"

    missing = [
        p.name
        for p in (repo_root, diff_file, modified_files_file, expected_file)
        if not p.exists()
    ]
    if missing:
        return EvalCaseResult(
            name=case_dir.name,
            passed=False,
            actual="",
            expected="",
            error=f"Case is missing required file(s): {', '.join(missing)}",
        )

    diff = diff_file.read_text(encoding="utf-8")
    modified_files = [
        line.strip() for line in modified_files_file.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    expected = expected_file.read_text(encoding="utf-8").strip()

    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root.resolve())},
    )

    try:
        ProductUnderstandingAgent(llm_client).execute(context)
        IncidentLearningAgent().execute(context)
        ChangeImpactAnalysisAgent(llm_client).execute(context)
    except Exception as exc:
        return EvalCaseResult(name=case_dir.name, passed=False, actual="", expected=expected, error=str(exc))

    # Compare only the LLM-authored narrative, not the deterministic blast-radius section
    # appended after it — that section is computed straight from codebase-map.json (or its
    # absence) and can legitimately vary by fixture environment; it's not what this harness
    # is meant to catch drift in (prompt/LLM behavior is).
    actual_full = (context.change_impact_report or "").strip()
    actual = actual_full.split(DETERMINISTIC_SECTION_MARKER)[0].strip()
    return EvalCaseResult(name=case_dir.name, passed=actual == expected, actual=actual, expected=expected)


def run_eval(cases_dir: Path, llm_client: LLMClient) -> List[EvalCaseResult]:
    return [run_case(case_dir, llm_client) for case_dir in discover_cases(cases_dir)]


def format_results(results: List[EvalCaseResult]) -> str:
    lines = []
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"[{status}] {result.name}")
        if result.error:
            lines.append(f"    error: {result.error}")
        elif not result.passed:
            lines.append(f"    expected: {result.expected!r}")
            lines.append(f"    actual:   {result.actual!r}")
    passed = sum(1 for r in results if r.passed)
    lines.append(f"\n{passed}/{len(results)} cases passed.")
    return "\n".join(lines)
