"""Docs <-> Code Bridge Index (Phase C, docs/archive/roadmap/implementation-plan.md).

Links Markdown doc sections (headings under constitution/, incidents/, docs/) to the
code files they discuss, so ProductUnderstandingAgent's `synced_docs` field can be
filtered to only the docs actually relevant to the current diff instead of listing every
synced doc unconditionally.

Deviation from the original write-up: the plan assumed calling `codebase-memory-mcp`'s
`search_graph(label="Section")` from a new `agent-cli index-docs` command to enumerate
doc sections "for free" (already indexed, no re-parsing needed). That tool is only
reachable from inside a Claude Code conversation over MCP — it isn't a Python library
`agent_core`'s CLI can import and call at runtime, so a standalone script literally
can't shell out to it. This module reimplements the (small) piece actually needed —
splitting Markdown into heading-delimited sections — directly in Python instead, which
was going to be trivial either way; everything downstream (the bridge table, the
file-mention resolution, the ProductUnderstandingAgent filter) matches the original
design.

Storage: a small, separate SQLite file (not agent_monitoring/db.py's run-history store —
different concern, this is docs/code cross-reference data, not run/approval records),
same "CREATE TABLE IF NOT EXISTS, no migration framework" pattern as
agent_monitoring/db_sqlite.py. Single-tenant, local-first, matching the rest of the
wedge.
"""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

DEFAULT_DB_FILENAME = ".agent-docs-bridge.db"

# Sub-trees the bridge indexes, per the Phase C write-up — the doc sources
# `agent-cli sync-docs` and the postmortem/product-rules agents already read.
DEFAULT_DOC_ROOTS = ("constitution", "incidents", "docs")
# Superseded material lives here and is never a reconcile target (ADR 0066).  Indexing it
# would make the `docs_sync` hook name archived sections as sections to reconcile.
EXCLUDED_DOC_DIRS = ("archive",)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


@dataclass
class DocSection:
    qualified_name: str  # "<relative_doc_path>#<title>" (or "#<title>:L<line>" on a duplicate title)
    doc_path: str  # repo-relative path to the Markdown file
    title: str
    start_line: int
    end_line: int
    body: str


def parse_sections(doc_path: Path, repo_root: Path) -> List[DocSection]:
    """Split a Markdown file into heading-delimited sections. Mirrors what
    codebase-memory-mcp's `Section` graph nodes represent (qualified_name, file_path,
    start_line, end_line) closely enough to serve the same purpose here."""
    try:
        text = doc_path.read_text(encoding="utf-8")
    except Exception:
        return []

    rel_path = str(doc_path.relative_to(repo_root)) if doc_path.is_absolute() else str(doc_path)
    lines = text.splitlines()

    headings: List[tuple] = []  # (line_index_0based, level, title)
    for i, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if match:
            headings.append((i, len(match.group(1)), match.group(2).strip()))

    if not headings:
        return []

    sections: List[DocSection] = []
    seen_titles: Dict[str, int] = {}
    for idx, (start_idx, _level, title) in enumerate(headings):
        end_idx = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        body = "\n".join(lines[start_idx:end_idx]).strip()

        count = seen_titles.get(title, 0)
        seen_titles[title] = count + 1
        qualified_name = f"{rel_path}#{title}" if count == 0 else f"{rel_path}#{title}:L{start_idx + 1}"

        sections.append(
            DocSection(
                qualified_name=qualified_name,
                doc_path=rel_path,
                title=title,
                start_line=start_idx + 1,
                end_line=end_idx,
                body=body,
            )
        )
    return sections


def _frontmatter_files(doc_path: Path) -> List[str]:
    """Postmortems (and any other doc) may declare an explicit `files:` frontmatter
    list — trust that over text-scanning when present, same precedence the original
    write-up specifies."""
    try:
        text = doc_path.read_text(encoding="utf-8")
    except Exception:
        return []
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return []
    import yaml

    try:
        frontmatter = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return []
    if not isinstance(frontmatter, dict):
        return []
    files = frontmatter.get("files")
    return [str(f) for f in files] if isinstance(files, list) else []


def resolve_file_mentions(section: DocSection, frontmatter_files: List[str], known_files: Set[str]) -> List[str]:
    """Resolve which known repo files a section discusses.

    Precedence: explicit `files:` frontmatter (doc-level, applies to every section in
    that doc) first; otherwise scan the section body for substring mentions of any file
    in `known_files` (codebase-map.json's edges/endpoints/entities file list) — either
    the full relative path or just the basename, so prose like "see OrderService.cs"
    still resolves without requiring the full path to be typed out.
    """
    if frontmatter_files:
        return sorted(set(frontmatter_files) & known_files) or sorted(set(frontmatter_files))

    mentioned = set()
    body_lower = section.body.lower()
    for f in known_files:
        name = Path(f).name
        if f.lower() in body_lower or (name and name.lower() in body_lower):
            mentioned.add(f)
    return sorted(mentioned)


def _known_files_from_map(repo_root: Path) -> Set[str]:
    from agent_core.context.codebase_map import CodebaseMap

    codebase_map = CodebaseMap(repo_root / "codebase-map.json")
    files: Set[str] = set()
    for edge in codebase_map.data.edges:
        files.add(edge.from_file)
        files.add(edge.to_file)
    for ep in codebase_map.data.endpoints:
        if ep.handler_file:
            files.add(ep.handler_file)
    for ent in codebase_map.data.entities:
        if ent.file:
            files.add(ent.file)
    files.discard("")
    return files


def resolve_db_path(repo_root: Path, db_path: Optional[Path] = None) -> Path:
    return db_path or (repo_root / DEFAULT_DB_FILENAME)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS doc_sections (
            qualified_name TEXT PRIMARY KEY,
            doc_path TEXT NOT NULL,
            title TEXT NOT NULL,
            start_line INTEGER,
            end_line INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS doc_section_files (
            qualified_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            PRIMARY KEY (qualified_name, file_path)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_doc_section_files_file ON doc_section_files(file_path)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_doc_sections_doc_path ON doc_sections(doc_path)")
    conn.commit()


def get_connection(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    init_db(conn)
    return conn


def build_index(repo_root: Path, doc_roots: tuple = DEFAULT_DOC_ROOTS, db_path: Optional[Path] = None) -> Dict[str, int]:
    """Walk `doc_roots` for Markdown files, parse sections, resolve file mentions
    against codebase-map.json, and (re)write the bridge table. Idempotent — re-running
    replaces prior entries for each doc encountered this run rather than accumulating
    stale rows, since a doc's headings/content may have changed since the last index."""
    known_files = _known_files_from_map(repo_root)
    resolved_db_path = resolve_db_path(repo_root, db_path)
    conn = get_connection(resolved_db_path)

    docs_indexed = 0
    sections_indexed = 0
    mentions_indexed = 0
    try:
        for root_name in doc_roots:
            root_dir = repo_root / root_name
            if not root_dir.is_dir():
                continue
            for doc_path in sorted(root_dir.rglob("*.md")):
                if any(part in EXCLUDED_DOC_DIRS for part in doc_path.relative_to(root_dir).parts):
                    continue
                sections = parse_sections(doc_path, repo_root)
                if not sections:
                    continue
                docs_indexed += 1
                rel_doc_path = sections[0].doc_path
                frontmatter_files = _frontmatter_files(doc_path)

                conn.execute("DELETE FROM doc_section_files WHERE qualified_name IN (SELECT qualified_name FROM doc_sections WHERE doc_path = ?)", (rel_doc_path,))
                conn.execute("DELETE FROM doc_sections WHERE doc_path = ?", (rel_doc_path,))

                for section in sections:
                    conn.execute(
                        "INSERT INTO doc_sections (qualified_name, doc_path, title, start_line, end_line) VALUES (?, ?, ?, ?, ?)",
                        (section.qualified_name, section.doc_path, section.title, section.start_line, section.end_line),
                    )
                    sections_indexed += 1
                    for file_path in resolve_file_mentions(section, frontmatter_files, known_files):
                        conn.execute(
                            "INSERT OR IGNORE INTO doc_section_files (qualified_name, file_path) VALUES (?, ?)",
                            (section.qualified_name, file_path),
                        )
                        mentions_indexed += 1
        # Prune docs that no longer exist at the path they were indexed under.  Rows are
        # only ever replaced per-doc above, so a moved or deleted file would otherwise
        # linger forever and the `docs_sync` hook would keep naming it as a section to
        # reconcile - which is exactly what happened when superseded material moved to
        # docs/archive/ (ADR 0066).
        pruned = 0
        for (doc_path,) in conn.execute("SELECT DISTINCT doc_path FROM doc_sections").fetchall():
            if (repo_root / doc_path).exists():
                continue
            conn.execute(
                "DELETE FROM doc_section_files WHERE qualified_name IN "
                "(SELECT qualified_name FROM doc_sections WHERE doc_path = ?)",
                (doc_path,),
            )
            conn.execute("DELETE FROM doc_sections WHERE doc_path = ?", (doc_path,))
            pruned += 1
        conn.commit()
    finally:
        conn.close()

    return {
        "docs_indexed": docs_indexed,
        "sections_indexed": sections_indexed,
        "mentions_indexed": mentions_indexed,
        "docs_pruned": pruned,
    }


def docs_relevant_to_files(repo_root: Path, files: Set[str], db_path: Optional[Path] = None) -> Optional[Set[str]]:
    """Return the set of repo-relative doc paths (under doc_roots) that the bridge index
    links to any of `files`, or None if the bridge index doesn't exist yet (caller should
    fall back to unfiltered behavior rather than treating "not indexed" as "no docs are
    relevant")."""
    resolved_db_path = resolve_db_path(repo_root, db_path)
    if not resolved_db_path.is_file():
        return None

    conn = sqlite3.connect(str(resolved_db_path))
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM doc_sections")
        if cur.fetchone()[0] == 0:
            return None

        if not files:
            return set()
        placeholders = ",".join("?" for _ in files)
        cur.execute(
            f"""
            SELECT DISTINCT ds.doc_path
            FROM doc_section_files dsf
            JOIN doc_sections ds ON ds.qualified_name = dsf.qualified_name
            WHERE dsf.file_path IN ({placeholders})
            """,
            list(files),
        )
        return {row[0] for row in cur.fetchall()}
    finally:
        conn.close()


SESSION_DIGESTS_ROOT = "session-digests"


def digest_expired(expires_at: Optional[str], now: Optional[str] = None) -> bool:
    """True when a session digest's `expires_at` has passed (Phase D spec 09 D6, ADR 0049).
    Timestamps in this store mix naive and UTC-aware ISO strings (SQLite stores what it's
    given; Postgres round-trips tz-aware), so both sides compare as naive UTC wall-clock
    values — a session written by either backend expires consistently. An unparseable or
    absent value never expires."""
    from datetime import datetime, timezone

    def _naive_utc(dt: datetime) -> datetime:
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt

    if not expires_at:
        return False
    try:
        expires = _naive_utc(datetime.fromisoformat(expires_at))
    except ValueError:
        return False
    return expires <= _naive_utc(datetime.fromisoformat(now) if now else datetime.now(timezone.utc))


def materialize_session_digests(
    repo_root: Path, sessions: List[Dict], now: Optional[str] = None, *, prune: bool = True,
) -> int:
    """Project session digests (Phase D spec 09) from their platform-side source of
    record onto disk, under `<repo_root>/session-digests/`, so `build_index()` can walk
    them like any other doc root — D2 (Verified Decisions, spec 09): platform-side
    storage, a *second doc root*, not a commit into the customer's repo tree.

    `sessions` is the caller-fetched list of session rows with a non-null
    `digest_markdown` (e.g. `agent_monitoring.db.list_org_sessions_with_digests`) — this
    function stays storage-agnostic and does not import `agent_monitoring` itself
    (`docs_bridge.py` is a `capabilities`-layer module; only `agent_core/cli/` (and `agent_monitoring/api/`) may
    import `agent_monitoring.db`, per `docs/constitution/product/map/02-module-graph.md`).

    A session whose `expires_at` has passed (D6: expire after N months) is skipped, and
    any existing file for it is removed — enforcing expiry here, at materialization time,
    rather than deleting the row (the row is the durable record; the file is a
    projection). Returns the number of files written.

    Idempotent: re-running replaces the digest file for every session encountered and
    removes stale ones for sessions no longer eligible, matching `build_index()`'s own
    idempotency contract just above. `prune=False` writes without removing any other file —
    for a caller writing into a developer's own checkout, whose other digests are not ours."""
    digests_dir = repo_root / SESSION_DIGESTS_ROOT
    digests_dir.mkdir(parents=True, exist_ok=True)

    written_ids = set()
    written = 0
    for session in sessions:
        if digest_expired(session.get("expires_at"), now):
            continue
        digest_markdown = session.get("digest_markdown")
        if not digest_markdown:
            continue
        session_id = session["id"]
        (digests_dir / f"{session_id}.md").write_text(digest_markdown, encoding="utf-8")
        written_ids.add(session_id)
        written += 1

    if prune and digests_dir.is_dir():
        for existing in digests_dir.glob("*.md"):
            if existing.stem not in written_ids:
                existing.unlink()

    return written
