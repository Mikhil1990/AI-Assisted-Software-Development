#!/usr/bin/env python3
"""Stop hook — enqueue the per-session `.skills/` audits (`.skills/README.md`'s
"Every time a Claude Code session ends" / "touched source" tiers).

Writes one job file per applicable skill into `.audit/queue/` and returns immediately;
`scripts/audit_worker.py` (run in the background by this same hook, and by cron for the
scheduled tiers) drains the queue. Never blocks the session and never prints — a failure
here must not surface as a broken Stop hook (matches `docs_sync_nudge.py`'s contract).
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
QUEUE_DIR = os.path.join(ROOT, ".audit", "queue")

SOURCE_PREFIXES = (
    "agent_core/", "agent_monitoring/", "cloud_deployment/", "claude_plugin/",
    "vscode_extension/", "scripts/", "tests/",
)

PER_SESSION_SKILLS = ["session-close-audit", "status-and-generated-audit"]
PER_SOURCE_DIFF_SKILLS = ["docs-code-alignment", "code-review-pass"]


def _git(args):
    try:
        return subprocess.run(
            ["git", "-C", ROOT] + args, capture_output=True, text=True, timeout=10
        ).stdout
    except Exception:
        return ""


def main() -> int:
    try:
        os.makedirs(QUEUE_DIR, exist_ok=True)

        head = _git(["rev-parse", "HEAD"]).strip()
        touched = set(_git(["diff", "--name-only", "HEAD~1"]).split())
        touched |= {
            line.split(maxsplit=1)[-1]
            for line in _git(["status", "--porcelain"]).splitlines()
            if line.strip()
        }

        skills = list(PER_SESSION_SKILLS)
        if any(f.startswith(SOURCE_PREFIXES) for f in touched):
            skills += PER_SOURCE_DIFF_SKILLS

        for skill in skills:
            job = {
                "skill": skill,
                "commit": head,
                "scope": "working tree + HEAD~1..HEAD",
                "queued_at": time.time(),
            }
            path = os.path.join(QUEUE_DIR, "%d-%s.json" % (time.time_ns(), skill))
            with open(path, "w") as fh:
                json.dump(job, fh)

        # Drain immediately in the background so per-session reports land without
        # waiting on cron; a dead/slow worker leaves the job files for the next drain.
        # The worker imports agent_core (requests/pydantic), so prefer the project venv
        # over whatever bare `python3` this hook happened to launch under.
        venv_python = os.path.join(ROOT, ".venv", "bin", "python3")
        python = venv_python if os.path.exists(venv_python) else sys.executable
        subprocess.Popen(
            [python, os.path.join(ROOT, "scripts", "audit_worker.py")],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
