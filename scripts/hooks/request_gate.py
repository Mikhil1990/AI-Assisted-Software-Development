#!/usr/bin/env python3
"""Stop hook — no spec closes its decisions until the owner has read back every statement.

ADR 0209 §3/§8. For every spec-plan whose Status is `decisions-closed` or `built` and which
carries a `**Request:** [..](../../../requests/<NN-slug>/request.md)` line, every row of that
request's `statements.md` must have an outcome (`landed …` / `deferred …` / `rejected …` /
`struck`) and a `✓ YYYY-MM-DD` read-back. Otherwise exit 2 with a plain message (Claude Code
feeds stderr back to the session). Specs with no Request line are grandfathered and ignored.

Stdlib only, imports nothing from the repo (like `spec_status_rollup.py`), so an unrelated
import error cannot break it. It blocks (exit 2) at most once per session: after that, and whenever
`stop_hook_active` is set, it still prints but exits 0, so a session is never held in a loop and
the owner is not nagged on every reply while the read-back is pending.
"""
import glob
import json
import os
import re
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
SPECS_GLOB = os.path.join(ROOT, "docs", "constitution", "specs", "*", "*", "spec-plan.md")

GATED = {"decisions-closed", "built"}
STATUS_RE = re.compile(r"^\*\*Status:\*\*\s*(?:\*\*)?`(?P<state>[a-z-]+)`")
REQUEST_RE = re.compile(r"^\*\*Request:\*\*.*?\]\((?P<link>[^)]*request\.md)\)")
OUTCOME_RE = re.compile(r"^(?:(?:landed|deferred|rejected)\s+\S.*|struck)$")
READBACK_RE = re.compile(r"^✓\s*\d{4}-\d{2}-\d{2}$")


def _payload() -> dict:
    try:
        if sys.stdin.isatty():
            return {}
        return json.loads(sys.stdin.read() or "{}")
    except Exception:
        return {}


def _already_blocked(session) -> bool:
    """True if this session was already blocked once; records the block otherwise."""
    if not session:
        return False
    try:
        base = os.path.join(os.path.expanduser("~/.cache/codebase-memory-mcp"), "request-gate")
        os.makedirs(base, exist_ok=True)
        marker = os.path.join(base, "blocked-%s" % session)
        if os.path.exists(marker):
            return True
        open(marker, "w").close()
    except Exception:
        pass
    return False


def _spec_request(path):
    """(state, statements.md path) for a spec-plan, or (state, None) if it links no request."""
    state, link = None, None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if state is None:
                m = STATUS_RE.match(s)
                if m:
                    state = m.group("state")
            if link is None:
                m = REQUEST_RE.match(s)
                if m:
                    link = m.group("link")
            if state and link:
                break
    if not link:
        return state, None
    request = os.path.normpath(os.path.join(os.path.dirname(path), link))
    return state, os.path.join(os.path.dirname(request), "statements.md")


def _open_rows(statements):
    """Row numbers lacking an outcome or a read-back. The verbatim cell may contain `|`, so the
    last two cells are read from the right."""
    bad = []
    with open(statements, encoding="utf-8") as fh:
        for line in fh:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5 or not cells[0].isdigit():
                continue
            missing = []
            if not OUTCOME_RE.match(cells[-2]):
                missing.append("outcome")
            if not READBACK_RE.match(cells[-1]):
                missing.append("read-back")
            if missing:
                bad.append("#%s (%s)" % (cells[0], " + ".join(missing)))
    return bad


def main() -> int:
    payload = _payload()
    problems = []
    for path in sorted(glob.glob(SPECS_GLOB)):
        state, statements = _spec_request(path)
        if statements is None or state not in GATED:
            continue
        spec = os.path.relpath(os.path.dirname(path), ROOT)
        request = os.path.relpath(os.path.dirname(statements), ROOT)
        if not os.path.isfile(statements):
            problems.append("%s (%s) links %s, which has no statements.md" % (spec, state, request))
            continue
        rows = _open_rows(statements)
        if rows:
            problems.append("%s (%s) — %s/statements.md rows not read back: %s"
                            % (spec, state, request, ", ".join(rows)))
    if not problems:
        return 0
    print("Request gate (ADR 0209): a spec is marked closed or built, but the owner has not "
          "confirmed every statement under its request.", file=sys.stderr)
    for p in problems:
        print("  - " + p, file=sys.stderr)
    print("Fix: send the owner the one read-back message (each statement verbatim | where it "
          "landed | the recorded sentence), then fill each row's outcome and `✓ <date>`. "
          "Or move the spec's Status back to not-built.", file=sys.stderr)
    if payload.get("stop_hook_active") or _already_blocked(payload.get("session_id")):
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
