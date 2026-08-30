"""`ChangeProposal` — the propose-only artifact for Track C (spec phase-b/22 unit R7 VD1;
reused by R8/R9).

A proposal is a plan, a list of literal commands **for a human to run** in the coding
tool's terminal, and a list of **read-only** `expected_check` calls the runtime runs
afterward to confirm the change landed. The runtime never runs a `commands[]` entry
([ADR 0057](../../docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md),
[ADR 0061](../../docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §2).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Literal, Optional

# The only first tokens a proposed command may carry (spec phase-b/22 VD1 / tasks/01 step 1).
# `gh` was added by R8 (`phase-b/23` tasks/01) for the GitHub Actions re-run command
# (`gh run rerun <id>`) — still text a human runs, never a call the platform makes.
_CLOUD_CLIS = ("az", "gcloud", "aws", "gh")
RiskLevel = Literal["low", "medium", "high"]


class ProposalValidationError(ValueError):
    """A `ChangeProposal` that violates the propose-only contract — a shell-string command,
    a command whose first token is not a known CLI, or a command with no matching
    `expected_check`."""


@dataclass(frozen=True)
class ProposedCommand:
    """One literal invocation for a **human** to run. `argv` is a list, never a shell
    string, and never interpolates the change intent into a command line."""

    cloud: str
    argv: List[str]
    purpose: str = ""


@dataclass(frozen=True)
class ExpectedCheck:
    """A read-only verification the runtime runs *after* the human applies the change.
    `argv` must be a read-only `get`/`describe`/`list`/`view`/`show` call; `expect` is a
    human-readable description of the passing observation."""

    argv: List[str]
    expect: str


@dataclass(frozen=True)
class ChangeProposal:
    """spec phase-b/22 VD1. Emitted as JSON **and** rendered Markdown."""

    summary: str
    rationale: str
    risk: str  # free text, should contain one of low|medium|high
    risk_level: RiskLevel = "medium"
    commands: List[ProposedCommand] = field(default_factory=list)
    expected_check: List[ExpectedCheck] = field(default_factory=list)
    iac_patch: Optional[str] = None  # a unified diff against a repo template file, or None
    rollback: str = ""
    kind: str = "cloud_change"  # the approvals-row kind (VD6); R8 re-run / R9 author reuse it

    # -- construction from an LLM's JSON --------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict) -> "ChangeProposal":
        return cls(
            summary=str(data.get("summary", "")).strip(),
            rationale=str(data.get("rationale", "")).strip(),
            risk=str(data.get("risk", "")).strip(),
            risk_level=_coerce_risk_level(data.get("risk_level") or data.get("risk", "")),
            commands=[
                ProposedCommand(
                    cloud=str(c.get("cloud", "")),
                    argv=list(c.get("argv", [])),
                    purpose=str(c.get("purpose", "")),
                )
                for c in data.get("commands", [])
            ],
            expected_check=[
                ExpectedCheck(argv=list(e.get("argv", [])), expect=str(e.get("expect", "")))
                for e in data.get("expected_check", [])
            ],
            iac_patch=(data.get("iac_patch") or None),
            rollback=str(data.get("rollback", "")).strip(),
            kind=str(data.get("kind", "cloud_change")),
        )

    # -- the propose-only contract -------------------------------------------------------

    def validate(self) -> "ChangeProposal":
        """Raise `ProposalValidationError` unless every command is a `list[str]` argv whose
        first token is a known CLI, and at least one read-only `expected_check` exists.
        Returns `self` for chaining."""
        if not self.summary:
            raise ProposalValidationError("proposal has no summary")
        if not self.commands and self.iac_patch is None:
            raise ProposalValidationError("proposal has neither commands nor an iac_patch")
        for c in self.commands:
            if isinstance(c.argv, str) or not isinstance(c.argv, list):
                raise ProposalValidationError(
                    f"command argv must be a list of strings, got {type(c.argv).__name__}: {c.argv!r}"
                )
            if not c.argv or not all(isinstance(tok, str) for tok in c.argv):
                raise ProposalValidationError(f"command argv must be non-empty list[str]: {c.argv!r}")
            if c.argv[0] not in _CLOUD_CLIS:
                raise ProposalValidationError(
                    f"command must start with one of {_CLOUD_CLIS}, got {c.argv[0]!r}"
                )
        if self.commands and not self.expected_check:
            raise ProposalValidationError(
                "a proposal with commands must carry at least one read-only expected_check"
            )
        for e in self.expected_check:
            if not isinstance(e.argv, list) or not e.argv:
                raise ProposalValidationError(f"expected_check argv must be non-empty list[str]: {e.argv!r}")
        return self

    # -- serialization -----------------------------------------------------------------

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True)

    def to_markdown(self) -> str:
        lines = [
            f"## Proposed change — {self.summary}",
            "",
            f"**Risk:** {self.risk_level} — {self.risk}" if self.risk else f"**Risk:** {self.risk_level}",
            "",
            "### Rationale",
            "",
            self.rationale or "(none given)",
            "",
            "### Commands — run these in your terminal (the platform will not run them)",
            "",
        ]
        if self.commands:
            for c in self.commands:
                suffix = f"  # {c.purpose}" if c.purpose else ""
                lines.append(f"```\n{' '.join(c.argv)}{suffix}\n```")
        else:
            lines.append("_(none — this change is an IaC patch; review and merge the draft PR)_")
        if self.iac_patch:
            lines += ["", "### IaC patch (draft PR)", "", "```diff", self.iac_patch.rstrip(), "```"]
        lines += ["", "### Rollback", "", self.rollback or "(none given)", ""]
        lines += ["### Verification the platform will run (read-only)", ""]
        for e in self.expected_check:
            lines.append(f"- `{' '.join(e.argv)}` → expect: {e.expect}")
        lines += [
            "",
            "---",
            "",
            "Run the commands above, then `agent-cli infra-verify --proposal <id>`. "
            "The platform never issues the mutating call ([ADR 0057]).",
        ]
        return "\n".join(lines)


def _coerce_risk_level(value: str) -> RiskLevel:
    v = str(value).lower()
    for level in ("high", "medium", "low"):
        if level in v:
            return level  # type: ignore[return-value]
    return "medium"
