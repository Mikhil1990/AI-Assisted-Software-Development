"""`run_expected_checks` — the read-only verification loop for a Track C proposal
(spec phase-b/22 tasks/02, ADR 0061 §2).

After a human applies a proposal's `commands[]` in the coding tool's terminal, the runtime
runs each `expected_check[]` entry — a **read-only** `get`/`describe`/`list`/`show` — and
compares the observation against `expect`. It **never** concludes `pass` from "no error":
a check with no comparable observation is `unverified`.

Nothing here shells out to `az`/`gcloud`/`aws` or calls a mutating SDK method. Reads go
through an injected `reader` (in production, the R6 `cloud_query` adapters / a bounded
read-only SDK `get`); the default reader observes nothing, so every check is `unverified`
until a real read path is wired (needs a customer read-only credential — none yet).
`tests/agent_core/test_cloud_query_readonly.py` greps this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional

from agent_core.cloud_ops.proposal import ChangeProposal, ExpectedCheck

# reader(argv) -> the observed value as text, or None when nothing comparable was read.
Reader = Callable[[List[str]], Optional[str]]


def _null_reader(argv: List[str]) -> Optional[str]:
    return None


@dataclass(frozen=True)
class CheckOutcome:
    argv: List[str]
    expect: str
    status: str  # "pass" | "fail" | "unverified"
    observed: Optional[str] = None


@dataclass
class CheckResult:
    outcomes: List[CheckOutcome] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True only if every check passed. An `unverified` result is **not** ok —
        absence of a failure is never success (ADR 0061 §2)."""
        return bool(self.outcomes) and all(o.status == "pass" for o in self.outcomes)

    def status_for(self, argv: List[str]) -> Optional[str]:
        for o in self.outcomes:
            if o.argv == list(argv):
                return o.status
        return None

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "checks": [
                {"argv": o.argv, "expect": o.expect, "status": o.status, "observed": o.observed}
                for o in self.outcomes
            ],
        }

    def to_markdown(self) -> str:
        lines = ["## Verification (read-only)", ""]
        if not self.outcomes:
            lines.append("_(the proposal declared no expected_check)_")
            return "\n".join(lines)
        icon = {"pass": "✅", "fail": "❌", "unverified": "❔"}
        for o in self.outcomes:
            observed = f" — observed: {o.observed}" if o.observed is not None else ""
            lines.append(f"- {icon.get(o.status, '?')} `{' '.join(o.argv)}` → {o.status}{observed}")
        lines += ["", f"**Overall:** {'all checks passed' if self.ok else 'not fully verified'}"]
        return "\n".join(lines)


def _evaluate(check: ExpectedCheck, reader: Reader) -> CheckOutcome:
    try:
        observed = reader(list(check.argv))
    except Exception:  # a read that errored is not a passing observation
        observed = None
    if observed is None:
        return CheckOutcome(list(check.argv), check.expect, "unverified", None)
    status = "pass" if check.expect.strip().lower() in observed.lower() else "fail"
    return CheckOutcome(list(check.argv), check.expect, status, observed)


def run_expected_checks(
    proposal: ChangeProposal,
    tenant_env=None,
    reader: Optional[Reader] = None,
) -> CheckResult:
    """Run every `expected_check` entry through `reader` (default: observe nothing → all
    `unverified`). `tenant_env` is accepted for the production read path; the default
    reader ignores it."""
    r = reader or _null_reader
    return CheckResult(outcomes=[_evaluate(c, r) for c in proposal.expected_check])
