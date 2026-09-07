#!/usr/bin/env python3
"""Enqueue the clock-driven `.skills/` tiers (`.skills/README.md`'s nightly / weekly /
monthly rows — no Claude Code session triggers these). Invoked by cron; `audit_worker.py`
drains the queue it writes to, same as the Stop-hook path.

Usage: audit_scheduled_enqueue.py <nightly|weekly|monthly>
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE_DIR = os.path.join(ROOT, ".audit", "queue")

TIER_SKILLS = {
    "nightly": ["docs-code-alignment"],
    "weekly": ["adr-and-link-integrity"],
    "monthly": ["docs-simplification", "code-simplification"],
}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in TIER_SKILLS:
        print("usage: audit_scheduled_enqueue.py <nightly|weekly|monthly>", file=sys.stderr)
        return 2

    os.makedirs(QUEUE_DIR, exist_ok=True)
    head = subprocess.run(
        ["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()

    for skill in TIER_SKILLS[sys.argv[1]]:
        job = {"skill": skill, "commit": head, "scope": "full repo sweep (%s)" % sys.argv[1],
               "queued_at": time.time()}
        path = os.path.join(QUEUE_DIR, "%d-%s.json" % (time.time_ns(), skill))
        with open(path, "w") as fh:
            json.dump(job, fh)

    venv_python = os.path.join(ROOT, ".venv", "bin", "python3")
    python = venv_python if os.path.exists(venv_python) else sys.executable
    subprocess.run([python, os.path.join(ROOT, "scripts", "audit_worker.py")], cwd=ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
