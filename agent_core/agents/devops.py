"""DevOps agent (spec phase-b/23 unit R8 + phase-b/24 unit R9, ADR 0061 — the seam ADR for
Track C's three agents).

One of Track C's two solution-proposers (ADR 0061 §1): it reads an org's CI pipelines and
recent runs (`agent_core.integrations.pipeline_query`), narrates their state, answers a
`--question` grounded only in that structured read, and — for a failed/stale run — produces
a re-run `ChangeProposal` (R8) or, for a repo with no pipeline, an authored pipeline file as
a draft PR (R9).

Propose-only by construction ([ADR 0057](../../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md),
ADR 0061 §2/§5): every `commands[]` entry is literal text for a **human** to run in their
terminal. This agent never triggers a pipeline run and never rolls anything out; it issues
no mutating call. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List, Optional

import yaml

from agent_core.agents.base import BaseAgent
from agent_core.cloud_ops.proposal import ChangeProposal, ExpectedCheck, ProposedCommand
from agent_core.context.context_bus import ContextBus
from agent_core.integrations.pipeline_query import PipelineRun

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """You are the DevOps Agent.

You are given a structured, read-only view of an organisation's CI pipelines and their
recent runs (GitHub Actions, Azure Pipelines or AWS CodePipeline — the shape is the same).
You do not see the CI system or any API response directly, only the lists below.

Your job is judgement, not action: narrate what pipelines exist and how their recent runs
went, call out failing, flaky or stale pipelines, and — if a question is given — answer it
using only these lists.

Rules:
- Do not invent a pipeline or a run that is not in the lists below.
- You recommend nothing the platform runs. Where a re-run or a fix is warranted, say so in
  words and stop — a re-run is proposed through a separate gated path, never here.
- Be concise; one short bullet per pipeline / notable run.
- Required sections (use these exact headings):
  ## Summary
  ## Pipelines
  ## Recent runs
  ## Answer
  (write "## Answer\\n(no question asked)" when no question is given)
"""

_USER_TEMPLATE = """Narrate the following read-only CI view.

## Pipelines

{PIPELINES}

## Recent runs

{RUNS}

## Question

{QUESTION}

Produce the Markdown report using the required section headings from your system instructions.
"""

# The literal re-run invocation per CI system — TEXT for a human, never a call this code
# makes (spec phase-b/23 VD3). GitHub Actions lands in tasks/01; Azure + AWS in tasks/02.
_RERUN_ARGV = {
    "github": lambda run: ["gh", "run", "rerun", str(run.id)],
    "azure": lambda run: ["az", "pipelines", "run", "--id", str(run.pipeline_id or run.id)],
    "aws": lambda run: [
        "aws", "codepipeline", "start-pipeline-execution", "--name", str(run.pipeline_id or run.id)
    ],
}
_RERUN_CHECK_ARGV = {
    "github": lambda run: ["gh", "run", "view", str(run.id)],
    "azure": lambda run: ["az", "pipelines", "runs", "show", "--id", str(run.id)],
    "aws": lambda run: [
        "aws", "codepipeline", "get-pipeline-state", "--name", str(run.pipeline_id or run.id)
    ],
}


def _bullets(rows: List[str]) -> str:
    return "\n".join(rows) or "(none)"


class DevOpsAgent(BaseAgent):
    """Narrates read-only pipeline state and proposes (never triggers) a re-run."""

    def execute(self, context: ContextBus) -> None:
        pipelines = context.pipelines or []
        runs = context.pipeline_runs or []
        user_content = (
            _USER_TEMPLATE.replace(
                "{PIPELINES}",
                _bullets(
                    [
                        f"- `{p.get('name')}` (id `{p.get('id')}`, {p.get('system')}"
                        + (f", `{p.get('source_ref')}`" if p.get("source_ref") else "")
                        + ")"
                        for p in pipelines
                    ]
                ),
            )
            .replace(
                "{RUNS}",
                _bullets(
                    [
                        f"- run `{r.get('id')}` of pipeline `{r.get('pipeline_id')}` — "
                        f"{r.get('status')}"
                        + (f"/{r.get('conclusion')}" if r.get("conclusion") else "")
                        + (f" @ {r.get('head_sha')[:8]}" if r.get("head_sha") else "")
                        for r in runs
                    ]
                ),
            )
            .replace("{QUESTION}", context.pipeline_question or "(none)")
        )
        logger.info("Calling LLM (%s) for DevOps narration...", self.llm_client.config.model)
        context.audit_narrative = self.llm_client.call(DEFAULT_SYSTEM_PROMPT, user_content)

    # -- re-run proposal (spec phase-b/23 VD3) ----------------------------------------

    def propose_rerun(self, run: PipelineRun, system: str) -> ChangeProposal:
        """Build the re-run `ChangeProposal` for a failed/stale `run` (spec phase-b/23
        VD3): the literal re-run invocation as `commands[]` text, one read-only
        `expected_check` that confirms the human's re-run started, and a rollback note.
        Issues no CI call. Deterministic — no LLM."""
        argv_fn = _RERUN_ARGV.get(system)
        check_fn = _RERUN_CHECK_ARGV.get(system)
        if argv_fn is None or check_fn is None:
            raise ValueError(
                f"re-run proposal for {system!r} is not implemented until phase-b/23 tasks/02"
            )
        outcome = run.conclusion or run.status or "unknown"
        return ChangeProposal(
            summary=f"re-run {system} pipeline run {run.id}",
            rationale=(
                f"Run {run.id} of pipeline {run.pipeline_id} ended `{outcome}`. A re-run is "
                "warranted. The platform does not trigger it — a human runs the command below."
            ),
            risk="A re-run consumes CI minutes and re-executes the same commit's pipeline.",
            risk_level="low",
            commands=[
                ProposedCommand(
                    cloud=system,
                    argv=argv_fn(run),
                    purpose="re-run the pipeline (run this in your terminal)",
                )
            ],
            expected_check=[
                ExpectedCheck(
                    argv=check_fn(run),
                    expect="in_progress",
                )
            ],
            rollback=(
                "A run cannot be un-run. If it was started in error, cancel it "
                f"(`gh run cancel {run.id}` for GitHub Actions)."
            ),
            kind="cloud_change",
        )

    # -- pipeline authoring (spec phase-b/24 unit R9) --------------------------------

    def author_pipeline(
        self, repo_root: Path, system: str, section_07: Optional[str] = None
    ) -> ChangeProposal:
        """Author a pipeline definition for a repo that has none (spec phase-b/24 VD1–VD3):
        inspect the repo's **real** build (test command / language / Dockerfile — never a
        template, VD2), generate a valid definition for `system`, and return a
        `ChangeProposal` whose `iac_patch` is the new file and whose `commands[]` is the
        one-time human enable step. Never emits a deploy step the platform runs; there is
        no path here that reaches the CI system (VD3).

        The definition is generated deterministically from detected build signals — the
        LLM, if configured, only refines the human-readable `rationale`. If the build can't
        be determined, the definition is a minimal checkout+test skeleton and `rationale`
        says so."""
        repo_root = Path(repo_root)
        build = _detect_build(repo_root)
        if section_07:
            build["notes"].append("A §07 Deployment View section was supplied as deploy-intent context.")

        path, text = _render_pipeline(system, build, section_07)
        valid = True
        try:
            yaml.safe_load(text)
        except yaml.YAMLError:
            valid = False

        determined = build["test_command"] is not None
        rationale_lines = [
            f"Repo `{repo_root.name}` has no {system} pipeline. Authored `{path}` grounded in "
            "the repo's actual build:",
            f"- language: {build['language'] or 'undetermined'}",
            f"- test command: {build['test_command'] or 'UNDETERMINED — emitted a checkout+test skeleton, not a guess'}",
        ]
        if build["lint_command"]:
            rationale_lines.append(f"- lint: {build['lint_command']}")
        if build["dockerfile"]:
            rationale_lines.append("- a Dockerfile is present (build step included)")
        rationale_lines += [f"- {n}" for n in build["notes"]]
        if not valid:
            rationale_lines.append(
                "⚠️ the generated definition did NOT parse as YAML — it is emitted with an "
                "INVALID banner and needs hand-fixing before use."
            )
        rationale = "\n".join(rationale_lines)

        if self.llm_client is not None and getattr(self.llm_client, "config", None) is not None:
            try:
                refined = self.llm_client.call(
                    _AUTHOR_SYSTEM_PROMPT,
                    _AUTHOR_USER_TEMPLATE.format(
                        SYSTEM=system, PATH=path, BUILD=json.dumps(build, indent=2),
                        SECTION07=section_07 or "(none)", PIPELINE=text,
                    ),
                )
                if refined and refined.strip():
                    rationale = rationale + "\n\n" + refined.strip()
            except Exception as exc:  # narration is optional; the definition is not
                logger.warning("author_pipeline rationale refinement failed: %s", exc)

        banner = "" if valid else "# INVALID YAML — review and hand-fix before enabling\n"
        enable_note, commands = _enable_step(system, path)
        return ChangeProposal(
            summary=f"author a {system} pipeline for {repo_root.name} (`{path}`)",
            rationale=rationale,
            risk="Adding a pipeline file changes nothing until a human enables it; review the "
            "steps before merging.",
            risk_level="low",
            commands=commands,
            expected_check=(
                [ExpectedCheck(argv=commands[0].argv[:1] + ["--help"], expect="")]
                if commands else []
            ),
            iac_patch=banner + text,
            rollback=f"Revert / close the draft PR that adds `{path}`. {enable_note}",
            kind="cloud_change",
        )


# -- build detection + pipeline rendering (deterministic, spec phase-b/24 VD2) ----------

_PY_VERSION = "3.12"


def _detect_build(repo_root: Path) -> dict:
    sig: dict = {
        "language": None, "test_command": None, "lint_command": None,
        "dockerfile": (repo_root / "Dockerfile").is_file(), "notes": [],
    }
    pyproject = repo_root / "pyproject.toml"
    if pyproject.is_file():
        sig["language"] = "python"
        txt = pyproject.read_text(encoding="utf-8", errors="ignore")
        uv = (repo_root / "uv.lock").is_file()
        if "pytest" in txt:
            sig["test_command"] = "uv run pytest" if uv else "pytest"
        if "ruff" in txt:
            sig["lint_command"] = "uv run ruff check ." if uv else "ruff check ."
    pkg = repo_root / "package.json"
    if pkg.is_file():
        sig["language"] = sig["language"] or "node"
        try:
            scripts = (json.loads(pkg.read_text(encoding="utf-8")) or {}).get("scripts", {})
        except ValueError:
            scripts = {}
        test = scripts.get("test", "")
        if test and "no test specified" not in test:
            sig["test_command"] = sig["test_command"] or "npm test"
        if scripts.get("lint"):
            sig["lint_command"] = sig["lint_command"] or "npm run lint"
    if sig["language"] is None:
        sig["notes"].append("No pyproject.toml or package.json found — language undetermined.")
    return sig


def _run_steps(build: dict) -> list:
    """The ordered list of `run` commands the pipeline must execute — grounded in detected
    signals only (VD2). `(name, script)` pairs."""
    steps = []
    if build["language"] == "python":
        steps += [("Install uv", "pipx install uv"),
                  ("Install dependencies", "uv sync --extra dev || uv sync || pip install -e .")]
    elif build["language"] == "node":
        steps += [("Install dependencies", "npm ci")]
    if build["lint_command"]:
        steps.append(("Lint", build["lint_command"]))
    if build["test_command"]:
        steps.append(("Test", build["test_command"]))
    else:
        steps.append(("Test", "echo 'TODO: set the repo test command — none detected' >&2 && exit 1"))
    if build["dockerfile"]:
        steps.append(("Build image", "docker build -t app:ci ."))
    return steps


def _render_pipeline(system: str, build: dict, section_07: Optional[str]):
    run_steps = _run_steps(build)
    if system == "github":
        gh_steps = [{"uses": "actions/checkout@v4"}]
        if build["language"] == "python":
            gh_steps.append({"uses": "actions/setup-python@v5",
                             "with": {"python-version": _PY_VERSION}})
        elif build["language"] == "node":
            gh_steps.append({"uses": "actions/setup-node@v4", "with": {"node-version": "20"}})
        gh_steps += [{"name": n, "run": s} for n, s in run_steps]
        doc = {
            "name": "CI",
            "on": {"push": {"branches": ["main"]}, "pull_request": None},
            "jobs": {"build": {"runs-on": "ubuntu-latest", "steps": gh_steps}},
        }
        return ".github/workflows/ci.yml", yaml.safe_dump(doc, sort_keys=False)
    if system == "azure":
        az_steps = [{"checkout": "self"}] + [{"script": s, "displayName": n} for n, s in run_steps]
        doc = {
            "trigger": {"branches": {"include": ["main"]}},
            "pool": {"vmImage": "ubuntu-latest"},
            "steps": az_steps,
        }
        return "azure-pipelines.yml", yaml.safe_dump(doc, sort_keys=False)
    # aws — buildspec.yml (+ a CodePipeline/CloudFormation note carried in commands/rationale)
    doc = {
        "version": 0.2,
        "phases": {
            "install": {"commands": [s for n, s in run_steps if n.startswith("Install")]
                        or ["echo no-install"]},
            "build": {"commands": [s for n, s in run_steps if not n.startswith("Install")]},
        },
    }
    return "buildspec.yml", yaml.safe_dump(doc, sort_keys=False)


def _enable_step(system: str, path: str):
    if system == "github":
        return ("A GitHub Actions workflow is active once the file is on the default branch — "
                "merge the draft PR.", [])
    if system == "azure":
        return (
            "In Azure DevOps: Pipelines → New pipeline → point it at this repo's "
            f"`{path}`.",
            [ProposedCommand(
                cloud="az",
                argv=["az", "pipelines", "create", "--name", "ci", "--yml-path", path],
                purpose="register the pipeline (run once, in your terminal)",
            )],
        )
    return (
        f"AWS: add a CodeBuild project pointing at `{path}` and wire it into CodePipeline "
        "(console or CloudFormation/CDK).",
        [ProposedCommand(
            cloud="aws",
            argv=["aws", "codebuild", "create-project", "--name", "ci",
                  "--source", f"type=CODEPIPELINE,buildspec={path}"],
            purpose="register the CodeBuild project (run once, in your terminal)",
        )],
    )


_AUTHOR_SYSTEM_PROMPT = """You are the DevOps Agent refining the RATIONALE for an authored
CI pipeline. You are given the repo's detected build signals and the generated pipeline
definition. Write 2-4 sentences: does the definition match how this repo actually builds,
and what should a reviewer check? Do NOT rewrite the pipeline. Do NOT propose a deploy.
Output prose only."""

_AUTHOR_USER_TEMPLATE = """## Target system

{SYSTEM}  →  {PATH}

## Detected build signals

{BUILD}

## §07 Deployment View (if supplied)

{SECTION07}

## The generated pipeline definition

```
{PIPELINE}
```

Write the rationale prose now."""
