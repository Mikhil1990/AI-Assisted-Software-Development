#!/usr/bin/env python3
"""PostToolUse(Edit|Write) — keep code changes tied to the docs that describe them.

This repo's process is docs -> code -> docs. When a source file is edited, this hook
names the doc sections that describe that file (from the Phase C Docs<->Code Bridge
Index, `agent_core/context/docs_bridge.py`) so the loop can be closed without sweeping
the docs tree to find them, and flags the architectural seams that require an ADR.

Advisory only: it never blocks an edit. Each file is named once per session.
Any failure is silent (exit 0, no output).
"""
import json
import os
import sqlite3
import subprocess
import sys

CODE_EXT = (".py", ".ts", ".tsx", ".js", ".jsx")
BRIDGE_DB = ".agent-docs-bridge.db"

# Files that ARE the architectural seams. Touching one means an ADR is expected
# (docs/decisions/NNNN-*.md) unless the change is purely internal to that module.
SEAMS = {
    "agent_core/models/client.py": "ADR 0005 — LLMClient protocol is the model-agnostic seam",
    "agent_core/cli_config.py": "ADR 0005 — provider choice must stay config-only",
    "agent_monitoring/db.py": "ADR 0007 — storage backend router",
    "agent_monitoring/db_sqlite.py": "ADR 0007 — both backends must mirror signatures",
    "agent_monitoring/db_postgres.py": "ADR 0007 — both backends must mirror signatures",
    "agent_monitoring/history.py": "ADR 0009 — JSONL is the audit source of truth",
    "agent_core/context/codebase_map.py": "ADR 0006 — deterministic scores, never LLM-generated",
    "agent_core/orchestrator.py": "job queue / RepoLock contract",
    "agent_core/context/context_bus.py": "shared pydantic payload — a new required field breaks deserialization of every stored run context",
    "agent_core/cli/native.py": "cmd_context / cmd_plan_context / cmd_apply_patch output shape is parsed by every installed plugin skill",
    "agent_core/sandbox.py": "the only execution boundary around target-repo test commands",
}
SEAM_PREFIXES = {
    "cloud_deployment/agent_serverless/adapters/": "one cloud-agnostic GitHubWebhookHandler — never fork agent logic per cloud",
    "claude_plugin/skills/": "ADR 0008 — plugin skill contract; bump plugin.json version and re-run `claude plugin validate --strict`",
}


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


def seen_path(root, session):
    base = os.path.join(os.path.expanduser("~/.cache/codebase-memory-mcp"), "docs-sync")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "seen-%s.json" % (session or "nosession"))


def sections_for(root, rel):
    """Doc sections the bridge index links to this file: [(doc_path, title, line)]."""
    db = os.path.join(root, BRIDGE_DB)
    if not os.path.isfile(db):
        return None                      # index never built -> caller says so
    try:
        conn = sqlite3.connect(db)
        rows = conn.execute(
            """SELECT ds.doc_path, ds.title, ds.start_line
               FROM doc_section_files dsf
               JOIN doc_sections ds ON ds.qualified_name = dsf.qualified_name
               WHERE dsf.file_path = ? OR dsf.file_path = ?
               ORDER BY ds.doc_path, ds.start_line LIMIT 6""",
            (rel, os.path.basename(rel)),
        ).fetchall()
        conn.close()
        return rows
    except Exception:
        return None


def grep_docs(root, rel):
    """Fallback when the bridge has no row: which docs mention this file by name?"""
    try:
        out = subprocess.run(
            ["grep", "-rl", "--include=*.md", "-e", os.path.basename(rel), "docs"],
            cwd=root, capture_output=True, text=True, timeout=8)
        return [p for p in out.stdout.split() if p][:4]
    except Exception:
        return []


def seam_note(rel):
    if rel in SEAMS:
        return SEAMS[rel]
    for prefix, note in SEAM_PREFIXES.items():
        if rel.startswith(prefix):
            return note
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return
    path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not path.endswith(CODE_EXT):
        return
    root = project_dir(payload)
    try:
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    except Exception:
        return
    if rel.startswith("..") or "/tests/" in "/" + rel or rel.startswith("tests/"):
        return

    stamp = seen_path(root, payload.get("session_id"))
    try:
        seen = set(json.load(open(stamp)))
    except Exception:
        seen = set()
    if rel in seen:
        return                            # already nudged for this file this session
    seen.add(rel)
    try:
        json.dump(sorted(seen), open(stamp, "w"))
    except Exception:
        pass

    lines = []
    rows = sections_for(root, rel)
    if rows:
        lines.append("Docs that describe %s (Docs<->Code Bridge Index):" % rel)
        lines += ["  - %s § %s  (line %s)" % r for r in rows]
        lines.append("Read the slab with `sed -n '<line>,<next>p' <file>` before or after changing "
                     "the code, and update it in the same turn if the behaviour it documents moved.")
    else:
        hits = grep_docs(root, rel)
        if hits:
            lines.append("No bridge-index entry for %s; these docs mention it by name: %s"
                         % (rel, ", ".join(hits)))
        elif rows is None and not os.path.isfile(os.path.join(root, BRIDGE_DB)):
            lines.append("Docs<->Code Bridge Index is missing — run "
                         "`uv run agent-cli index-docs --repo-path .` to enable doc routing.")

    note = seam_note(rel)
    if note:
        lines.append("SEAM: %s. A change to the contract here needs an ADR in docs/decisions/ "
                     "and a dated entry in docs/status/." % note)

    if not lines:
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": "<docs_sync>\n" + "\n".join(lines) + "\n</docs_sync>",
    }}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
