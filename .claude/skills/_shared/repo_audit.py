#!/usr/bin/env python3
"""Deterministic, read-only checks for the maintenance skills (.claude/skills/README.md).

    python3 .claude/skills/_shared/repo_audit.py links|refs|dupes|surface|mirror|size|all [--full]
    python3 .claude/skills/_shared/repo_audit.py bridge <src-file>...

Prints findings, capped per check unless --full. Exits 1 when a check finds something, so a loop
can gate on it. Stdlib only; needs no graph, no hooks and no installed extras.
"""
import re
import signal
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # `| head` is normal use, not an error

ROOT = Path(__file__).resolve().parents[3]
CAP = 40
SRC_DIRS = ("agent_core", "agent_monitoring", "cloud_deployment", "claude_plugin", "vscode_extension", "scripts")
# Docs that record history or intent: a path they name may legitimately be gone or not yet built.
HISTORY = ("docs/status/", "docs/decisions/", "docs/constitution/specs/", "docs/vision/")
SURFACE_MAP = ROOT / "docs/constitution/product/map/05-surface-map.md"

FENCE = re.compile(r"```.*?```", re.S)
INLINE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"\]\(([^)\s]+)\)")
REF = re.compile(r"`((?:%s)/[\w./-]+?\.(?:py|tsx?|json|toml|md))(?:::(\w+))?`" % "|".join(SRC_DIRS))


def rel(p):
    return p.relative_to(ROOT).as_posix()


def live_docs():
    docs = [p for p in (ROOT / "docs").rglob("*.md") if "archive" not in p.parts]
    docs += [p for p in (ROOT / "CLAUDE.md", ROOT / "README.md") if p.exists()]
    return docs + list((ROOT / ".claude/skills").rglob("*.md"))


def read(p):
    return p.read_text(encoding="utf-8", errors="ignore")


def check_links():
    out = []
    for doc in live_docs():
        text = INLINE.sub("", FENCE.sub("", read(doc)))
        for target in LINK.findall(text):
            path = target.split("#", 1)[0]
            if not path or path.startswith(("http:", "https:", "mailto:")) or re.search(r"[<>{}*?|]", path):
                continue
            if not (doc.parent / path).exists():
                out.append(f"{rel(doc)}: -> {target}")
    return out


def check_refs():
    out = []
    for doc in live_docs():
        if rel(doc).startswith(HISTORY):
            continue
        for path, sym in set(REF.findall(read(doc))):
            src = ROOT / path
            if not src.exists():
                out.append(f"{rel(doc)}: missing file `{path}`")
            elif sym and not re.search(rf"^\s*(?:async\s+def|def|class)\s+{sym}\b|^{sym}\s*[:=]", read(src), re.M):
                out.append(f"{rel(doc)}: `{path}` has no `{sym}`")
    return out


def check_dupes():
    seen = defaultdict(set)
    for doc in live_docs():
        if "implementation-log" in doc.name:
            continue
        for para in re.split(r"\n\s*\n", FENCE.sub("", read(doc))):
            p = " ".join(para.split())
            # Tables, comments and `>` banners are deliberately repeated per file.
            if len(p) >= 200 and not p.startswith(("|", "<!--", ">")):
                seen[p].add(rel(doc))
    return [f"{sorted(files)}: {p[:90]}…" for p, files in seen.items() if len(files) > 1]


def _norm(route):
    return re.sub(r"\{[^}]*\}", "{}", route)


def check_surface():
    doc = _norm(read(SURFACE_MAP))
    out = []
    for f in sorted((ROOT / "agent_core/cli").glob("*.py")):
        for name in re.findall(r"add_parser\(\s*\"([\w-]+)\"", read(f)):
            if not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", doc):
                out.append(f"CLI `{name}` ({rel(f)}) not in map/05")
    for f in sorted((ROOT / "agent_monitoring/api").glob("*.py")):
        for route in re.findall(r"@(?:app|router)\.(?:get|post|put|delete|patch)\(\s*\"([^\"]+)\"", read(f)):
            if _norm(route) not in doc:
                out.append(f"route `{route}` ({rel(f)}) not in map/05")
    return sorted(set(out))


def check_mirror():
    def defs(name):
        text = read(ROOT / f"agent_monitoring/{name}.py")
        return set(re.findall(r"^def ([a-z]\w*)\(", text, re.M)), set(re.findall(r"^([A-Z][A-Z0-9_]*)\s*[:=]", text, re.M))

    (sqlite, sqlite_consts), (pg, pg_consts) = defs("db_sqlite"), defs("db_postgres")
    router = re.sub(r"#.*", "", read(ROOT / "agent_monitoring/db.py"))
    exported = {m: set(re.findall(r"\b([A-Za-z_]\w*)\b", body))
                for m, body in re.findall(r"from agent_monitoring\.db_(postgres|sqlite) import \((.*?)\)", router, re.S)}
    # Store functions must match across backends and be re-exported (S5); constants only count as "defined".
    out = [f"`{n}` only in db_sqlite.py" for n in sorted(sqlite - pg)]
    out += [f"`{n}` only in db_postgres.py" for n in sorted(pg - sqlite)]
    for mod, funcs, consts in (("sqlite", sqlite, sqlite_consts), ("postgres", pg, pg_consts)):
        out += [f"`{n}` defined in db_{mod}.py, not re-exported by db.py" for n in sorted(funcs - exported.get(mod, set()))]
        out += [f"`{n}` re-exported from db_{mod}.py but not defined there" for n in sorted(exported.get(mod, set()) - funcs - consts)]
    return out


def show_size(top=15):
    tag = {"CLAUDE.md": "every session"} | {rel(p): "per invocation" for p in (ROOT / ".claude/skills").rglob("SKILL.md")}
    rows = sorted(((p.stat().st_size, rel(p)) for p in live_docs()), reverse=True)
    for size, path in [r for r in rows if r[1] in tag] + [r for r in rows if r[1] not in tag][:top]:
        print(f"{size:>9,} B  ≈{size // 4:>7,} tok  {path}{f'  [{tag[path]}]' if path in tag else ''}")


def show_bridge(files):
    db = ROOT / ".agent-docs-bridge.db"
    if not db.exists():
        print("bridge DB missing: run `python3 scripts/hooks/docs_bridge_refresh.py` (or `uv run agent-cli index-docs --repo-path .`)")
        return 2
    conn = sqlite3.connect(db)
    for f in files:
        rows = conn.execute(
            """SELECT ds.doc_path, ds.title, ds.start_line FROM doc_section_files dsf
               JOIN doc_sections ds ON ds.qualified_name = dsf.qualified_name
               WHERE dsf.file_path = ? OR dsf.file_path = ? ORDER BY ds.doc_path, ds.start_line""",
            (f, Path(f).name)).fetchall()
        print(f"== {f}: {len(rows)} section(s)")
        for doc, title, line in rows:
            print(f"  {doc}:{line}  {title}")
    return 0


CHECKS = {"links": check_links, "refs": check_refs, "dupes": check_dupes, "surface": check_surface, "mirror": check_mirror}


def main(argv):
    full = "--full" in argv
    args = [a for a in argv if a != "--full"]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "bridge":
        return show_bridge(args[1:])
    if args[0] == "size":
        show_size()
        return 0
    names = list(CHECKS) if args == ["all"] else args
    found = 0
    for name in names:
        if name not in CHECKS:
            print(f"unknown check: {name}")
            return 2
        items = CHECKS[name]()
        found += len(items)
        print(f"== {name}: {len(items)} finding(s)")
        for line in items if full else items[:CAP]:
            print(f"  {line}")
        if not full and len(items) > CAP:
            print(f"  … +{len(items) - CAP} more (--full)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
