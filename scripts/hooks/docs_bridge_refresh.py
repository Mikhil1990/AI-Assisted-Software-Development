#!/usr/bin/env python3
"""Stop hook — rebuild the Docs<->Code Bridge Index when the docs moved.

`docs_sync_nudge.py` is only as good as the index it reads. This rebuilds
`.agent-docs-bridge.db` (via `agent-cli index-docs`) whenever a Markdown file under
the indexed doc roots is newer than the index itself.

Cheap (~1s over ~90 docs) and detached, so it never delays the turn.
Silent and non-blocking: always exits 0, prints nothing.
"""
import json
import os
import subprocess
import sys

DOC_ROOTS = ("docs", "constitution", "incidents")
BRIDGE_DB = ".agent-docs-bridge.db"


def project_dir(payload):
    d = os.environ.get("CLAUDE_PROJECT_DIR")
    if d and os.path.isdir(d):
        return d
    cwd = payload.get("cwd") or os.getcwd()
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or cwd
    except Exception:
        return cwd


def docs_newer_than(root, floor):
    for sub in DOC_ROOTS:
        base = os.path.join(root, sub)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if name.endswith(".md"):
                    try:
                        if os.path.getmtime(os.path.join(dirpath, name)) > floor:
                            return True
                    except OSError:
                        pass
    return False


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    root = project_dir(payload)
    db = os.path.join(root, BRIDGE_DB)
    if not os.path.isdir(os.path.join(root, "docs")):
        return
    floor = os.path.getmtime(db) if os.path.isfile(db) else 0.0
    if floor and not docs_newer_than(root, floor):
        return

    log = open(os.path.join(os.path.expanduser("~/.cache/codebase-memory-mcp"),
                            "docs-bridge.log"), "a")
    subprocess.Popen(["uv", "run", "agent-cli", "index-docs", "--repo-path", root],
                     cwd=root, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                     start_new_session=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
