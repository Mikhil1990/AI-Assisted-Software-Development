"""The PR goal review agent — ADR 0230 §2.

When a request reaches Release readiness, the hosted `pr-goal-review` job
(`agent_core.cli.pr_goal_review.cmd_pr_goal_review`) asks this agent, once per PR link,
whether the pull request does what the request asked: each acceptance criterion gets
*met / partly met / not met / can't tell* with the lines or files that show it, then what it
would change, then "Ready to merge" or "Not ready — fix these first".

Advisory only: it never blocks the close, never merges, approves or pushes (ADR 0230 §6,
ADR 0153 §4). One class-D model call per PR (ADR 0230 §8). A malformed reply raises
`PrGoalReviewError` — the caller records a visible failure marker, never a blank (ADR 0201
posture).
"""

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106), rendered into
# `agent_core/prompts/pr_goal_review/system.md` by `scripts/render_agent_rules.py`.
SHARED_RULES = """- Judge the pull request against the request in the owner's own words and its acceptance criteria — not against your own idea of good code. Style, naming and refactors matter only where they stop a criterion being met.
- Give every acceptance criterion exactly one verdict: `met`, `partly_met`, `not_met` or `cant_tell`. Copy the criterion text as given, in the order given.
- Every verdict names its evidence: the file and the lines (or the absence of them) in the diff that show it. `cant_tell` says what you would need to see to decide — for example a file you were not shown, or behaviour only a device run would prove.
- A criterion the diff does not touch at all is `not_met`, unless the build report or the verification outcome shows it is already true.
- Use the build report and the verification outcome as evidence alongside the diff, never instead of it. A passing test run does not prove a criterion no test exercises.
- `changes` lists what you would change before merging, most important first, each one short and concrete. Leave it empty only when every criterion is met.
- `summary` is two or three plain sentences a non-technical person can read before the details.
- You review; you never write code, never propose a patch, and never tell anyone to merge or not merge — the recommendation is advice to the people who merge in GitHub."""

DEFAULT_SYSTEM_PROMPT = f"""You are the PR goal review agent.

Given what a request asked for (in the owner's words), its feature brief, its acceptance
criteria, one pull request's diff, that pull request's build report and the request's
verification outcome, say whether this pull request does what was asked.

Rules:
{SHARED_RULES}

Reply with a single JSON object, either as a fenced ```json code block or bare, with this
exact shape:
{{
  "criteria": [{{"criterion": "...", "verdict": "met|partly_met|not_met|cant_tell", "evidence": "..."}}],
  "changes": ["..."],
  "summary": "...",
  "recommendation": "ready|not_ready"
}}
"""

DEFAULT_USER_TEMPLATE = """## What was asked — the request in the owner's words

{{REQUEST_TEXT}}

## Feature brief

{{BRIEF}}

## Acceptance criteria {{CRITERIA_SOURCE}}

{{CRITERIA}}

## Pull request {{PR_URL}}

{{NOT_READ}}

{{DIFF}}

## This pull request's newest build report

{{BUILD_REPORT}}

## Verification outcome

{{VERIFICATION}}

Review this pull request per your system instructions.
"""

VERDICTS = ("met", "partly_met", "not_met", "cant_tell")
VERDICT_LABEL = {"met": "Met", "partly_met": "Partly met", "not_met": "Not met", "cant_tell": "Can't tell"}
RECOMMENDATION_LABEL = {"ready": "Ready to merge", "not_ready": "Not ready — fix these first"}

# ADR 0230 §8: whole files, in diff order, until this many characters; every file left out
# is named on the review. One PR per call, so a multi-PR request never sums its diffs.
DIFF_CHAR_CAP = 160_000


class PrGoalReviewError(RuntimeError):
    """An empty, malformed or shape-invalid reply. The caller records a failure marker."""


def cap_diff(diff_text: str, limit: int = DIFF_CHAR_CAP) -> Tuple[str, List[str]]:
    """`(diff_to_read, not_read_paths)` — whole `diff --git` chunks in order until `limit`
    characters; each later file's path is returned so the review can say it was not read.
    Never cuts a file in half (a half-read file reads as a wrong one)."""
    chunks = [c for c in re.split(r"(?m)^(?=diff --git )", diff_text or "") if c]
    kept: List[str] = []
    not_read: List[str] = []
    size = 0
    for chunk in chunks:
        if size + len(chunk) <= limit and not not_read:
            kept.append(chunk)
            size += len(chunk)
            continue
        header = re.match(r"diff --git a/(\S+) b/(\S+)", chunk)
        not_read.append(header.group(2) if header else "(unnamed part of the diff)")
    return "".join(kept), not_read


def _extract_json(text: str) -> dict:
    """A fenced ```json block if present, else the first balanced ``{...}`` — the same
    shape `qa_engineering._extract_json` uses."""
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text or "", re.DOTALL)
    candidate = fence.group(1) if fence else None
    if candidate is None:
        start = (text or "").find("{")
        end = (text or "").rfind("}")
        candidate = text[start : end + 1] if start != -1 and end != -1 else (text or "")
    return json.loads(candidate)


def _as_text(value: Any, empty: str) -> str:
    if not value:
        return empty
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, indent=2, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return str(value)


class PrGoalReviewAgent:
    """Not a `BaseAgent` (like `QeAgent`): it runs inline inside the hosted job, not as a
    pipeline step. `review(...)` is the one public call; it depends only on the `LLMClient`
    protocol (ADR 0005)."""

    def __init__(self, llm_client, prompt_dir: Optional[Path] = None):
        if llm_client is None:
            raise PrGoalReviewError("PrGoalReviewAgent requires an LLMClient")
        self.llm_client = llm_client
        self.prompt_dir = prompt_dir

    def _prompts(self) -> Tuple[str, str]:
        system_prompt, user_template = DEFAULT_SYSTEM_PROMPT, DEFAULT_USER_TEMPLATE
        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "pr_goal_review")
        for name in ("system.md", "user_template.md"):
            f = prompt_path / name
            if f.is_file():
                try:
                    text = f.read_text(encoding="utf-8")
                except OSError as e:
                    logger.warning("Failed to read PR goal review prompt %s: %s", f, e)
                    continue
                if name == "system.md":
                    system_prompt = text
                else:
                    user_template = text
        return system_prompt, user_template

    def review(
        self,
        *,
        request_text: str,
        brief: Any,
        criteria: List[str],
        criteria_draft: bool,
        pr_url: str,
        diff: str,
        not_read: List[str],
        build_report: str,
        verification: Any,
    ) -> Dict[str, Any]:
        """One LLM call. Returns `{criteria, changes, summary, recommendation}`.

        With acceptance criteria, `recommendation` is derived, not taken from the model:
        "ready" only when every criterion is `met` — so the advice can never contradict its
        own verdicts. With none, the model's recommendation stands. Raises
        `PrGoalReviewError` on an empty or unusable reply, a missing or unknown verdict, a
        verdict with no evidence, or an empty summary."""
        system_prompt, user_template = self._prompts()
        criteria_text = "\n".join(f"{i}. {c}" for i, c in enumerate(criteria, 1)) or (
            "(no acceptance criteria were written for this request — judge against the request itself)"
        )
        not_read_text = (
            "Files in this pull request NOT shown to you (too large to include): "
            + ", ".join(not_read)
            + ". Say `cant_tell` where a verdict depends on them."
            if not_read else ""
        )
        user_content = (
            user_template.replace("{{REQUEST_TEXT}}", request_text or "(the request text was not recorded)")
            .replace("{{BRIEF}}", _as_text(brief, "(no feature brief recorded yet)"))
            .replace("{{CRITERIA_SOURCE}}", "(DRAFT — not yet signed)" if criteria_draft else "")
            .replace("{{CRITERIA}}", criteria_text)
            .replace("{{PR_URL}}", pr_url)
            .replace("{{NOT_READ}}", not_read_text)
            .replace("{{DIFF}}", diff or "(empty diff)")
            .replace("{{BUILD_REPORT}}", build_report or "(no build report found for this pull request)")
            .replace("{{VERIFICATION}}", _as_text(verification, "(no verification outcome recorded)"))
        )

        output = self.llm_client.call(system_prompt, user_content)
        if not output or not output.strip():
            raise PrGoalReviewError("the model returned an empty reply")
        try:
            data = _extract_json(output)
        except (ValueError, TypeError) as e:
            raise PrGoalReviewError(f"the model's reply was not valid JSON: {e}") from e

        verdicts = []
        for entry in data.get("criteria") or []:
            if not isinstance(entry, dict):
                raise PrGoalReviewError("the model returned a malformed criterion entry")
            verdict = (entry.get("verdict") or "").strip()
            evidence = (entry.get("evidence") or "").strip()
            criterion = (entry.get("criterion") or "").strip()
            if verdict not in VERDICTS:
                raise PrGoalReviewError(f"unknown verdict {verdict!r} for criterion {criterion!r}")
            if not evidence or not criterion:
                raise PrGoalReviewError(f"criterion {criterion!r} has no evidence")
            verdicts.append({"criterion": criterion, "verdict": verdict, "evidence": evidence})
        if criteria and len(verdicts) != len(criteria):
            raise PrGoalReviewError(
                f"the model judged {len(verdicts)} of the {len(criteria)} acceptance criteria"
            )
        summary = (data.get("summary") or "").strip()
        if not summary:
            raise PrGoalReviewError("the model's review had no summary")
        changes = [str(c).strip() for c in (data.get("changes") or []) if str(c).strip()]
        if verdicts:
            recommendation = "ready" if all(v["verdict"] == "met" for v in verdicts) else "not_ready"
        else:
            recommendation = "ready" if data.get("recommendation") == "ready" else "not_ready"
        return {
            "criteria": verdicts,
            "changes": changes,
            "summary": summary,
            "recommendation": recommendation,
            "_usage": getattr(self.llm_client, "last_usage", None),
        }


COMMENT_HEADER = "pr-goal-review"  # its own sticky marker, distinct from ADR 0064's


def render_comment(review: Dict[str, Any], *, reviewed_at: str, request_title: str,
                   criteria_draft: bool, not_read: List[str]) -> str:
    """The one PR comment (ADR 0230 §4): plain Markdown, stamped with the review time.
    Advice only — it says merging is the reader's call, in GitHub."""
    lines = [
        f"### VyomGrid review against the request — {RECOMMENDATION_LABEL[review['recommendation']]}",
        "",
        f"_Request: {request_title}. Reviewed {reviewed_at} (UTC)._",
        "",
        review["summary"],
        "",
    ]
    if review["criteria"]:
        heading = "Acceptance criteria (draft — not yet signed)" if criteria_draft else "Acceptance criteria"
        lines += [f"**{heading}**", "", "| Criterion | Verdict | Evidence |", "|---|---|---|"]
        for c in review["criteria"]:
            cell = lambda t: t.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {cell(c['criterion'])} | {VERDICT_LABEL[c['verdict']]} | {cell(c['evidence'])} |")
        lines.append("")
    if review["changes"]:
        lines += ["**What I'd change**", ""] + [f"- {c}" for c in review["changes"]] + [""]
    if not_read:
        lines += ["**Not read (too large to include):** " + ", ".join(f"`{p}`" for p in not_read), ""]
    lines.append(
        "_This is advice. VyomGrid never merges, approves or blocks a pull request — "
        "merge (or improve it) here in GitHub._"
    )
    return "\n".join(lines)
