"""Repo docs — a hosted per-repo document set about the code, every line linked to a file
(ADR 0231, ADR 0232 §2, ADR 0233; spec phase-b/84).

Two halves, kept apart (A8, ADR 0006):
  * the storable-text guard and the read allowlist (`assert_storable`, `is_readable_path`) —
    what may be stored is enforced in code, on every page body, before any write;
  * the pages code can write with no model (`build_code_pages`) and the link check that
    runs on every onboard read (`check_repo_docs_links`).

The pages hold text we write — file paths and the names of routes and classes — never
source, config values or secrets.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent_core.context.codebase_map_project import CODE_SUFFIXES, is_test_path as _is_test_path
from agent_core.git_credentials import repo_full_name_from_url
from agent_monitoring import db as monitoring_db

MIN_COPIED_LINE = 60
MAX_READ_BYTES = 1024 * 1024
FOLDER_PAGE_MAX_DEPTH = 2
CROSS_REPO_PREFIX = "repo-docs:"  # a link to another repo's page: checked by the page's existence
MAX_FOLDER_CALLS = 40
MAX_WORKFLOWS = 10
MAX_FILES_PER_PAGE = 12
MAX_CHARS_PER_FILE = 8000
MAX_CHARS_PER_REPO = 150_000
CONTRACT_SPLIT_LINES = 300

# VD9: the pass's OWN suffix list — `CODE_SUFFIXES` itself is not changed.
READ_SUFFIXES = set(CODE_SUFFIXES) | {
    ".kt", ".kts", ".swift", ".rb", ".php", ".scala", ".c", ".h", ".cpp", ".m", ".sql", ".sh",
}
# VD3: written-docs files — read whole when a folder holds nothing else the pass reads.
DOC_SUFFIXES = {".md", ".mdx", ".txt", ".rst"}
MAX_CALL_CHARS = 60_000  # VD4.5: no call carries more file text than this
BUILD_FILE_NAMES = {"pyproject.toml", "package.json", "dockerfile", "makefile", "go.mod", "cargo.toml"}
BUILD_FILE_PREFIXES = ("build.gradle", "settings.gradle")

# VD4: files the pass never opens.
_NEVER_OPEN_SUFFIXES = (".pem", ".key", ".p12", ".jks", ".keystore", ".properties")

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)([A-Za-z0-9_.-]*(secret|token|passw|api[_-]?key|private[_-]?key|dsn|conn(ection)?[_-]?string)"
    r"\w*\s*[=:]\s*)\S+"
)
SECRET_MASK = "**•••**"


class UnstorableText(ValueError):
    """A page body that may not be stored (ADR 0232 §2)."""


def redact_secrets(text: str) -> str:
    """Replace the value of a secret-shaped assignment with a bold mask, never refusing the page
    (owner ruling 2026-10-02, spec 84 VD4 note). A prose false positive just shows a masked word.
    Env var **names** are identifiers and pass; values never reach the store."""
    return _SECRET_ASSIGNMENT.sub(lambda m: m.group(1) + SECRET_MASK, text)


def assert_storable(text: str, read_files: Dict[str, str]) -> None:
    """Raise `UnstorableText` on a fenced code block or a line of >= 60 characters that appears
    verbatim in a file the pass read. Secret-shaped values are masked by `redact_secrets`, not refused."""
    copied_pool = set()
    for body in read_files.values():
        for line in body.splitlines():
            stripped = line.strip()
            if len(stripped) >= MIN_COPIED_LINE:
                copied_pool.add(stripped)
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            raise UnstorableText("a fenced code block cannot be stored")
        if len(stripped) >= MIN_COPIED_LINE and stripped in copied_pool:
            raise UnstorableText(f"a line copied verbatim from a read file cannot be stored: {stripped[:40]}…")


def is_never_open(path: str) -> bool:
    """True for a file nothing here ever opens (VD4): `.env*`, `*secret*`, keys, keystores, `.properties`."""
    name = PurePosixPath(path).name.lower()
    return name.startswith(".env") or "secret" in name or name.endswith(_NEVER_OPEN_SUFFIXES)


def is_readable_path(path: str) -> bool:
    """True when the pass may open `path` (size is checked by the reader): a code suffix or a
    build file by name, and not on the never-open list."""
    if is_never_open(path):
        return False
    name = PurePosixPath(path).name.lower()
    if name in BUILD_FILE_NAMES or name.startswith(BUILD_FILE_PREFIXES):
        return True
    return PurePosixPath(path).suffix.lower() in READ_SUFFIXES


def is_doc_path(path: str) -> bool:
    """True for a written-docs file (`.md .mdx .txt .rst`) the pass may open (VD3)."""
    return not is_never_open(path) and PurePosixPath(path).suffix.lower() in DOC_SUFFIXES


# --- the link check (VD6) ------------------------------------------------------------


def _git(clone_dir: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=str(clone_dir), check=True, capture_output=True, text=True
    ).stdout


def head_sha(clone_dir: Path) -> str:
    return _git(clone_dir, "rev-parse", "HEAD").strip()


def blob_index(clone_dir: Path) -> Dict[str, str]:
    """`{path: blob_sha}` for every file at HEAD, from one `git ls-tree -r HEAD`."""
    out = _git(clone_dir, "ls-tree", "-r", "-z", "HEAD")
    index: Dict[str, str] = {}
    for entry in out.split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob":
            index[path] = parts[2]
    return index


def check_repo_docs_links(conn, org_id: str, connection_id: str, clone_dir: Path) -> Dict[str, Any]:
    """Compare every stored link's target against the clone's blobs: a link whose file is gone
    or whose blob differs is `stale`; a stale one whose blob matches again is `verified` again.
    Nothing is rewritten and no model runs; stale is shown, never enforced (ADR 0039)."""
    blobs = blob_index(clone_dir)
    links = monitoring_db.list_repo_docs_links(conn, org_id, connection_id)
    updates: List[Tuple[str, str]] = []
    stale_keys = set()
    stale_links = 0
    checked = 0
    for link in links:
        status = link["status"]
        if link["target_path"] and not link["target_path"].startswith(CROSS_REPO_PREFIX):
            checked += 1
            current = blobs.get(link["target_path"])
            if status == "unverified" and not link["blob_sha"]:
                new_status = status  # never resolved: nothing to go stale
            elif current is None or (link["blob_sha"] and current != link["blob_sha"]):
                new_status = "stale"
            elif status == "stale":
                new_status = "verified"
            else:
                new_status = status
            if new_status != status:
                updates.append((link["id"], new_status))
            status = new_status
        if status == "stale":
            stale_keys.add(link["page_key"])
            stale_links += 1
    monitoring_db.set_repo_docs_link_statuses(conn, org_id, connection_id, updates)
    return {"checked": checked, "stale": stale_links, "pages_stale": sorted(stale_keys)}


# --- the pages code can write (VD1, VD7, VD16) ---------------------------------------


class _Page:
    """Builds one page body line by line, recording each link's line number."""

    def __init__(self, key: str, kind: str, title: str, folder_path: Optional[str] = None):
        self.key, self.kind, self.title, self.folder_path = key, kind, title, folder_path
        self.lines: List[str] = []
        self.links: List[dict] = []
        self.origin = "code"
        self.summary: Optional[str] = None
        self.ai_file_links = 0  # links that came from model output (VD11: at least one)
        self.ai_written = False

    def add(self, text: str = "", links: Optional[List[dict]] = None) -> None:
        self.lines.append(text)
        for link in links or []:
            self.links.append({**link, "page_key": self.key, "line_no": len(self.lines)})


def _file_link(path: str) -> dict:
    return {"target_kind": "file", "target_path": path, "target_name": None}


def _folder_of(path: str, depth: int = FOLDER_PAGE_MAX_DEPTH) -> str:
    parts = PurePosixPath(path).parts[:-1]
    return "/".join(parts[:depth]) if parts else ""


def _is_direct(path: str, folder: str) -> bool:
    """True when `path` is a file directly inside `folder`."""
    return path.startswith(folder + "/") and "/" not in path[len(folder) + 1:]


REQUEST_DECISION_PREFIX = "decisions/request-"  # our page per shipped request (U43, VD8)


def request_decision_page_key(dossier_id: str) -> str:
    return REQUEST_DECISION_PREFIX + dossier_id[:8]


def _page_link(connection_id: str, page_key: str, stored_keys) -> dict:
    """A link to a page of this repo's own docs — the cross-repo kind (`repo-docs:<connection>/<key>`),
    which the link check skips and which is `verified` when the page exists or is written with it."""
    return {
        "target_kind": "name", "target_path": f"{CROSS_REPO_PREFIX}{connection_id}/{page_key}",
        "target_name": None, "blob_sha": None,  # no name: U42 matches a claim by target_name
        "status": "verified" if page_key in stored_keys else "unverified",
    }


def _request_index_line(page_key: str, title: str) -> str:
    return f"- `{page_key}` — {title}"


def render_request_decision_page(
    connection_id: str, stored_keys, *, dossier_id: str, request_title: str, serves_url: str,
    decisions: List[dict], alternatives: List[dict], rewritten: List[str],
) -> Dict[str, Any]:
    """The repo-ADR page for one shipped request (U43, ADR 0231 §4, VD8), written by code from
    the signed `feature_spec`'s rows — no model, nothing read from the repo. `{page, links}`."""
    key = request_decision_page_key(dossier_id)
    title = f'Decisions for request "{request_title}"'
    page = _Page(key, "decisions", title)
    page.origin = "close"
    page.add(f"# {title}")
    page.add(f"Serves: {serves_url}")
    page.add()
    page.add("## Alternatives considered for this request")
    for a in alternatives:
        page.add(f"- {a.get('alternative')} — why not: {a.get('why_not')}")
    if not alternatives:
        page.add("- none recorded")
    for d in decisions:
        page.add()
        page.add(f"## {d.get('question')}")
        if d.get("delegated_to_ai"):
            # ADR 0246 (D4): the AI's pick is the decision; the person only delegated it.
            page.add(f"- Decided: {d.get('ai_choice') or 'not stated — the AI recorded no pick'}")
            page.add(f"- Decided by: AI (delegated by {d.get('closed_by_persona') or 'unassigned'})")
        else:
            page.add(f"- Decided: {d.get('answer')}")
            page.add(f"- Decided by: {d.get('closed_by_persona') or 'unassigned'}")
        changed = sorted(rewritten)
        page.add(
            "- Changes: " + (", ".join(f"`{k}`" for k in changed) if changed else "none"),
            [_page_link(connection_id, k, stored_keys) for k in changed],
        )
    body = redact_secrets("\n".join(page.lines).rstrip() + "\n")
    assert_storable(body, {})
    return {
        "page": {"page_key": key, "kind": "decisions", "title": title, "folder_path": None, "summary": None,
                 "body_md": body, "origin": "close", "commit_sha": None},
        "links": [{**l, "page_key": key} for l in page.links],
    }


def decisions_index_with_request_pages(
    conn, org_id: str, connection_id: str, request_pages: List[Tuple[str, str]], stored_keys,
) -> Dict[str, Any]:
    """The `decisions` index with one line per request page after whatever else it lists: the
    stored index minus our old lines plus the current ones, or a new index when none exists.
    Its existing links are kept. `{page, links}`."""
    stored = monitoring_db.get_repo_docs_page(conn, org_id, connection_id, "decisions")
    lines = (stored["body_md"].rstrip("\n").split("\n") if stored else ["# Decisions"])
    keep = [ln for ln in lines if not ln.startswith(f"- `{REQUEST_DECISION_PREFIX}")]
    links = [
        {k: v for k, v in l.items() if k not in ("id", "tenant_id", "repo_connection_id", "checked_at")}
        for l in (stored["links"] if stored else [])
        if not str(l["target_path"]).startswith(f"{CROSS_REPO_PREFIX}{connection_id}/{REQUEST_DECISION_PREFIX}")
    ]
    if not stored:
        keep.append("")
    for key, title in sorted(request_pages):
        keep.append(_request_index_line(key, title))
        links.append({**_page_link(connection_id, key, stored_keys), "page_key": "decisions", "line_no": len(keep)})
    body = redact_secrets("\n".join(keep).rstrip() + "\n")
    assert_storable(body, {})
    return {
        "page": {"page_key": "decisions", "kind": "decisions", "title": "Decisions", "folder_path": None,
                 "summary": stored.get("summary") if stored else None, "body_md": body,
                 "origin": stored["origin"] if stored else "close", "commit_sha": stored.get("commit_sha") if stored else None},
        "links": links,
    }


def _decision_records(mirror_paths: List[str]) -> List[str]:
    """VD16: mirrored paths with an adr/adrs/decisions/decision-records segment, or a
    `NNNN-*.md` / `NNN-*.md` name under `docs/`."""
    found = []
    for path in sorted(mirror_paths):
        p = PurePosixPath(path)
        segments = {s.lower() for s in p.parts[:-1]}
        if segments & {"adr", "adrs", "decisions", "decision-records"}:
            found.append(path)
        elif p.parts and p.parts[0].lower() == "docs" and re.match(r"^\d{3,4}-.*\.md$", p.name, re.I):
            found.append(path)
    return found


def _folder_report(conn, org_id: str, connection: dict) -> List[dict]:
    row = monitoring_db.get_repo_connection(conn, org_id, connection["id"]) or {}
    try:
        state = json.loads(row.get("onboarding_state") or "{}")
    except (TypeError, ValueError):
        state = {}
    return ((state.get("steps") or {}).get("map_built") or {}).get("folders") or []


_SOURCE = re.compile(r"\[([^\[\]\s#()]+)(?:#([^\[\]\s()]+))?\](?!\()")


class _LinkContext:
    """What a stored link is resolved against (VD2), and the files the pass has read."""

    def __init__(self, clone_dir: Path, map_data: dict, read_files: Dict[str, str], conn, org_id: str, connection_id: str):
        self.clone_dir, self.read_files = clone_dir, read_files
        self.conn, self.org_id, self.connection_id = conn, org_id, connection_id
        self.blobs = blob_index(clone_dir)
        self.entities = {(e.get("file"), e.get("name")) for e in map_data.get("entities", [])}
        self._text: Dict[str, str] = {}
        self._full: Dict[str, str] = {}
        self.assert_storable_runs = 0

    def full_text(self, path: str) -> str:
        """A file of a ticked folder, whole (<= 1 MiB; spec 91 VD4.5). Never a never-open file."""
        if path not in self._full:
            text = ""
            if path in self.blobs and not is_never_open(path):
                try:
                    f = self.clone_dir / path
                    if f.stat().st_size <= MAX_READ_BYTES:
                        text = f.read_bytes().decode("utf-8", errors="ignore").replace("\0", "")
                except OSError:
                    pass
            self._full[path] = text
        return self._full[path]

    def text(self, path: str) -> str:
        """A readable blob's text (<= 1 MiB), else empty. Never opens a never-open file."""
        if path not in self._text:
            text = ""
            if path in self.blobs and (is_readable_path(path) or is_doc_path(path)):
                f = self.clone_dir / path
                try:
                    if f.stat().st_size <= MAX_READ_BYTES:
                        text = f.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    pass
            self._text[path] = text
        return self._text[path]

    def resolve(self, link: dict) -> dict:
        kind, path, name = link["target_kind"], link["target_path"], link.get("target_name")
        if kind == "name" and path.startswith(CROSS_REPO_PREFIX):
            other, _, key = path[len(CROSS_REPO_PREFIX):].partition("/")
            ok = monitoring_db.get_repo_docs_page(self.conn, self.org_id, other, key) is not None
            return {**link, "blob_sha": None, "status": "verified" if ok else "unverified"}
        if kind == "name" and (path, name) in self.entities:
            kind = "class"
        if kind == "name":
            ok = bool(name) and name.rsplit(".", 1)[-1] in self.text(path)  # `Class.method` -> the method
        else:
            ok = bool(path) and path in self.blobs
        return {**link, "target_kind": kind, "blob_sha": self.blobs.get(path), "status": "verified" if ok else "unverified"}


def _add_ai_lines(page: "_Page", md: str, ctx: _LinkContext, sources: Optional[List[str]] = None, flag_copies: bool = False) -> None:
    """Add model-written lines, turning each `[path]` / `[path#Name]` into links (a `name`
    link always carries its file too). `flag_copies` (workflow pages) appends "second copy in
    <path>" when a named owner appears in another file the pass read."""
    for line in md.splitlines():
        links: List[dict] = []
        extra = ""
        for m in _SOURCE.finditer(line):
            tok, name = m.group(1), m.group(2)
            if tok.startswith("@") and "/" in tok:
                links.append({"target_kind": "name", "target_path": CROSS_REPO_PREFIX + tok[1:], "target_name": tok.partition("/")[2]})
                continue
            if tok not in ctx.blobs and "/" not in tok and "." not in tok:
                continue
            links.append(_file_link(tok))
            if tok in ctx.blobs:
                page.ai_file_links += 1
            if name:
                links.append({"target_kind": "name", "target_path": tok, "target_name": name})
                if flag_copies:
                    others = [p for p, t in ctx.read_files.items() if p != tok and re.search(rf"\b{re.escape(name)}\b", t)]
                    if others:
                        extra = f" (second copy in {sorted(others)[0]})"
        for src in sources or []:
            if src in ctx.blobs:
                links.append(_file_link(src))
                page.ai_file_links += 1
        page.add(line + extra, links)


def build_code_pages(
    conn, org_id: str, connection: dict, clone_dir: Path, map_data: dict,
    ai: Optional[dict] = None, ctx: Optional["_LinkContext"] = None, only_pages: Optional[set] = None,
) -> Tuple[List[dict], List[dict]]:
    """`(pages, links)`: `overview`, `entry-points`, one `folders/<path>` per folder of depth
    <= 2 in the connection's folder report, and `decisions` when the mirror holds the
    customer's records — written by code alone. With `ai` (the AI pass's parsed replies, see
    `_run_ai_calls`) the "what it does" cells, folder narration, contracts and workflow pages
    are filled in as well. `only_pages` (a partial rewrite) makes the Overview describe the pages
    that will exist after the write — the stored ones it leaves alone included. Every body passes
    `assert_storable`; every link carries its blob and is `verified` when its target resolves
    (VD2), else `unverified`."""
    ai = ai or {}
    ctx = ctx or _LinkContext(clone_dir, map_data, {}, conn, org_id, connection["id"])
    sha = head_sha(clone_dir)
    blobs = blob_index(clone_dir)
    # A map "file" that is not a blob at HEAD (a folder node, a path from an older commit) is
    # not a file a line can link to — it would be `stale` the moment it was written.
    files = sorted({f["path"] for f in map_data.get("files", []) if f["path"] in blobs})
    edges = [e for e in map_data.get("edges", []) if e["from"] in blobs and e["to"] in blobs]
    endpoints = map_data.get("endpoints", [])
    folders = [f["path"] for f in _folder_report(conn, org_id, connection) if f.get("depth", 99) <= FOLDER_PAGE_MAX_DEPTH]
    tick = ai.get("ticked") or {}
    tfolders: Dict[str, Dict[str, int]] = tick.get("folders") or {}
    if tfolders:  # spec 91 VD4.1: a page for every folder under a ticked path that holds a file, at any depth
        roots = tick.get("paths") or []
        folders = sorted(
            {f for f in folders if f not in tfolders and (not _under(f, roots) or f in roots)} | set(tfolders))
    records = _decision_records(
        [r["file_path"] for r in monitoring_db.get_doc_mirror_files(conn, org_id, connection["id"])]
    )
    stored = monitoring_db.list_repo_docs_pages(conn, org_id, connection["id"])
    rewriting = (lambda key: True) if only_pages is None else (lambda key: key in only_pages or key == "overview")
    # what this write leaves alone: nothing on a full write (it deletes what it does not produce)
    kept = [p for p in stored if only_pages is not None and not rewriting(p["page_key"])]
    stale_pages = [p["page_key"] for p in stored if p["status"] == "stale" and not rewriting(p["page_key"])]

    built: List[_Page] = []

    entry = _Page("entry-points", "entry_points", "Entry points")
    entry.add("# Entry points")
    entry.add()
    if endpoints:
        entry.add("| Method | Route | Handler | Folder | What it does |")
        entry.add("|---|---|---|---|---|")
        for ep in sorted(endpoints, key=lambda e: (e["route"], e["method"])):
            handler = ep.get("handler_file") or ""
            cell = f"`{handler}`" if handler else "—"
            folder = f"`{_folder_of(handler)}/`" if _folder_of(handler) else "—"
            route_link = {"target_kind": "route", "target_path": handler, "target_name": f"{ep['method']} {ep['route']}"}
            links = [route_link] + ([_file_link(handler)] if handler else [])
            said = (ai.get("routes") or {}).get(f"{ep['method']} {ep['route']}")
            what = ""
            if said:
                what = said["text"].replace("|", "/")
                src, _, sym = said["source"].partition("#")
                if src:
                    links.append(_file_link(src))
                    if src in ctx.blobs:
                        entry.ai_file_links += 1
                    if sym:
                        links.append({"target_kind": "name", "target_path": src, "target_name": sym})
                    what += f" [{said['source']}]"
                entry.ai_written = True
            entry.add(f"| {ep['method']} | `{ep['route']}` | {cell} | {folder} | {what} |", links)
    else:
        entry.add("No routes were found in the code map.")
    others = ai.get("others") or []
    if others:
        entry.ai_written = True
        entry.add()
        entry.add("## Other entry points")
        for o in others:
            _add_ai_lines(entry, f"- {o['kind']} `{o['name']}` — {o['text']} [{o['file']}#{o['name']}]", ctx)
    entry.origin = "ai" if entry.ai_written else "code"
    built.append(entry)

    for folder in folders:
        prefix = folder + "/"
        page = _Page(f"folders/{folder}", "folder", f"{folder}/", folder)
        page.add(f"# `{folder}/`")
        page.add()
        said = (ai.get("folders") or {}).get(folder)
        if said:
            page.ai_written, page.origin, page.summary = True, "ai", said["summary"]
            _add_ai_lines(page, f"What it does: {said['summary']}", ctx, sources=said["summary_sources"])
        elif folder in (ai.get("over_limit") or ()):
            page.add("What it does: not described (limit reached)")
        elif folder in (tick.get("nothing_read") or ()):
            page.add("What it does: not described (every file here was skipped or over 1 MiB)")
        else:
            page.add("What it does: not described yet")
        page.add()
        page.add("## Files")
        if folder in tfolders:  # VD4: every file, read or skipped or too big — nothing silent
            skipped = (tick.get("skipped") or {}).get(folder) or {}
            for f in sorted(tfolders[folder]):
                if f in skipped:
                    page.add(f"{SKIPPED_PREFIX}{f} — {skipped[f]}", [_file_link(f)])
                elif tfolders[folder][f] > MAX_READ_BYTES:
                    page.add(f"- `{f}` — {OVER_NOTE}", [_file_link(f)])
                else:
                    page.add(f"- `{f}`", [_file_link(f)])
        else:
            direct = sorted(f for f in files if _is_direct(f, folder))
            if not any(_is_direct(f, folder) and is_readable_path(f) for f in blobs):  # VD3: a folder of written docs lists them
                direct = sorted(set(direct) | {f for f in blobs if _is_direct(f, folder) and is_doc_path(f)})
            for f in direct:
                page.add(f"- `{f}`", [_file_link(f)])
        subfolders = [s for s in folders if s.startswith(prefix) and "/" not in s[len(prefix):]]
        if subfolders:
            page.add()
            page.add("## Subfolders")
            for s in subfolders:
                page.add(f"- `{s}/`")
        if said:
            page.add()
            _add_ai_lines(page, said["body_md"], ctx)
            if page.ai_file_links == 0:
                raise RuntimeError(f"the model's page '{page.key}' has no file link (VD11)")
        else:
            page.add()
            page.add("## What each file owns")
            page.add("not described yet")
        depends: Dict[str, List[str]] = {}
        used_by: Dict[str, List[str]] = {}
        for e in edges:
            src, dst = e["from"], e["to"]
            if src.startswith(prefix) and not dst.startswith(prefix):
                depends.setdefault(_folder_of(dst) or ".", []).append(dst)
            elif dst.startswith(prefix) and not src.startswith(prefix):
                used_by.setdefault(_folder_of(src) or ".", []).append(src)
        for heading, groups in (("Depends on", depends), ("Used by", used_by)):
            if not groups:
                continue
            page.add()
            page.add(f"## {heading}")
            for group in sorted(groups):
                targets = sorted(set(groups[group]))[:3]
                label = "the repository root" if group == "." else f"`{group}/`"
                page.add(f"- {label} via " + ", ".join(f"`{t}`" for t in targets), [_file_link(t) for t in targets])
        tests = [f for f in files if f.startswith(prefix) and _is_test_path(f)]
        if tests:
            page.add()
            page.add("## Tests")
            for t in tests:
                page.add(f"- `{t}`", [_file_link(t)])
        built.append(page)

    request_pages = [
        (p["page_key"], p["title"])
        for p in monitoring_db.list_repo_docs_pages(conn, org_id, connection["id"])
        if p["page_key"].startswith(REQUEST_DECISION_PREFIX)
    ]
    if records or request_pages:
        dec = _Page("decisions", "decisions", "Decisions")
        dec.add("# Decisions")
        dec.add()
        said = ai.get("decisions") or {}
        for r in records:
            if r in said:
                dec.ai_written, dec.origin = True, "ai"
                _add_ai_lines(dec, f"- `{r}` — Changes: {said[r]['changes']}", ctx, sources=[r] + said[r]["sources"])
            else:
                dec.add(f"- `{r}`", [_file_link(r)])
        keys = {k for k, _ in request_pages}
        for key, title in sorted(request_pages):  # U43: our pages after the customer's records
            dec.add(_request_index_line(key, title), [_page_link(connection["id"], key, keys)])
        built.append(dec)

    extra = ai.get("extra_pages") or []
    # a stored contracts/workflow page a partial write was not asked for — or asked for but got nothing — stays
    kinds = {e["kind"] for e in extra} | {
        p["kind"] for p in stored if only_pages is not None and p["page_key"] not in {e["key"] for e in extra}}
    over_limit = set(ai.get("over_limit") or ()) | {
        p["folder_path"] for p in kept
        if p["kind"] == "folder" and p.get("folder_path")
        and "not described (limit reached)" in (
            monitoring_db.get_repo_docs_page(conn, org_id, connection["id"], p["page_key"]) or {}).get("body_md", "")
    }
    for e in extra:
        page = _Page(e["key"], e["kind"], e["title"])
        page.ai_written, page.origin = True, "ai"
        if e.get("index"):
            for line in e["body_md"].splitlines():
                page.add(line)
        else:
            _add_ai_lines(page, e["body_md"], ctx, flag_copies=e["kind"] == "workflow")
            if page.ai_file_links == 0:
                raise RuntimeError(f"the model's page '{e['key']}' has no file link (VD11)")
        built.append(page)

    overview = _Page("overview", "overview", "Overview")
    overview.add("# Overview")
    overview.add()
    overview.add("## What each page answers")
    overview.add("- Entry points — which routes the code exposes, and which file handles each.")
    if folders:
        overview.add("- Folders — what each folder holds, what it depends on, what uses it, and its tests.")
    if "contracts" in kinds:
        overview.add("- Contracts — the events, schemas and allowed values its parts agree on.")
    if "workflow" in kinds:
        overview.add("- Workflows — how a request moves across folders.")
    if records or request_pages:
        overview.add("- Decisions — where this repository records its decisions.")
    overview.add()
    overview.add(f"Last read at commit `{sha}`.")
    if stale_pages:
        overview.add()
        overview.add("## Out of date")
        for key in stale_pages:
            overview.add(f"- `{key}`")
    if folders:
        overview.add()
        overview.add("## Folders")
        for folder in folders:
            overview.add(f"{'  ' * folder.count('/')}- `{folder}/`")
    if over_limit:
        overview.add()
        overview.add("## Not described (limit reached)")
        for folder in sorted(over_limit):
            overview.add(f"- `{folder}/`")
    built.insert(0, overview)

    pages: List[dict] = []
    links: List[dict] = []
    for p in built:
        body = redact_secrets("\n".join(p.lines).rstrip() + "\n")
        assert_storable(body, ctx.read_files)
        ctx.assert_storable_runs += 1
        pages.append({
            "page_key": p.key, "kind": p.kind, "title": p.title, "folder_path": p.folder_path,
            "summary": p.summary, "body_md": body, "origin": p.origin, "commit_sha": sha,
        })
        for link in p.links:
            links.append(ctx.resolve(link))
    build_code_pages.last_assert_runs = ctx.assert_storable_runs
    return pages, links


# --- the AI pass (VD9, VD10, VD11) ---------------------------------------------------

_PROMPT_ROOT = Path(__file__).resolve().parent / "prompts" / "repo_docs"
_CONTRACT_HINT = re.compile(r"(model|schema|event|contract|type|dto|enum|sink|setting|config|constant)", re.I)
_ENTRY_HINT = re.compile(r"(main|app|cli|worker|job|listener|consumer|receiver|service|manifest|dockerfile|setting|config)", re.I)


def _prompt(name: str) -> str:
    return (_PROMPT_ROOT / f"{name}.md").read_text(encoding="utf-8")


def _degrees(map_data: dict) -> Dict[str, int]:
    deg: Dict[str, int] = {}
    for e in map_data.get("edges", []):
        for end in (e["from"], e["to"]):
            deg[end] = deg.get(end, 0) + 1
    return deg


def _ranked(paths, deg: Dict[str, int], hint: Optional["re.Pattern"] = None) -> List[str]:
    """Code files first (the pass's own suffix list), hinted names next, then by edge degree."""
    def key(p: str):
        code = PurePosixPath(p).suffix.lower() in READ_SUFFIXES
        return (not code, not (hint and hint.search(PurePosixPath(p).name)), -deg.get(p, 0), p)
    return sorted(paths, key=key)


def select_files(paths, ctx: _LinkContext, budget: List[int], deg: Dict[str, int], hint=None, *, docs: bool = False) -> List[Tuple[str, str]]:
    """<= 12 readable files, each cut to 8,000 characters, drawn from `budget[0]` characters
    left for the whole repo (VD9). Records what it read in `ctx.read_files`. `docs=True`
    (VD3): the files are written docs, each read whole — never cut — up to `MAX_CALL_CHARS`
    of text in all."""
    out: List[Tuple[str, str]] = []
    used = 0
    for path in _ranked([p for p in paths if p in ctx.blobs and (is_doc_path(p) if docs else is_readable_path(p))], deg, hint):
        if len(out) >= MAX_FILES_PER_PAGE or budget[0] <= 0:
            break
        chunk = ctx.read_files.get(path)  # already read this pass: reused, not charged again
        if chunk is None:
            chunk = ctx.text(path) if docs else ctx.text(path)[:MAX_CHARS_PER_FILE][: budget[0]]
            if not chunk or (docs and used + len(chunk) > MAX_CALL_CHARS):
                continue
            budget[0] -= len(chunk)
            ctx.read_files[path] = chunk
        if not docs:
            chunk = chunk[:MAX_CHARS_PER_FILE]  # a file a ticked folder read whole is still cut here
        used += len(chunk)
        out.append((path, chunk))
    return out


def _files_block(files: List[Tuple[str, str]]) -> str:
    return "\n\n".join(f"=== FILE: {p} ===\n{t}" for p, t in files)


def _parse_json(raw: str, label: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*\n|```\s*$", "", (raw or "").strip())
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            raise RuntimeError(f"the model's '{label}' reply was not valid JSON") from None
    if not isinstance(data, dict):
        raise RuntimeError(f"the model's '{label}' reply was not a JSON object")
    return data


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "page"


# --- ticked folders: read in full after the skip check (spec phase-b/91 VD4) ---------------------

READ_RULES = 2  # `onboarding_state.steps.repo_docs.read_rules` once a full write used these rules (VD4.8)
SKIP_BATCH = 400  # files per skip-check call, at most
SKIP_REASON_MAX = 120
SKIPPED_PREFIX = "- Skipped: "
OVER_NOTE = "not read: over 1 MiB"
_GENERATED_HEADINGS = ("## Depends on", "## Used by", "## Tests")


def ticked_paths(conn, org_id: str, remote_url: Optional[str]) -> List[str]:
    """The labelled paths of this connection in the parts answer, sorted (`""` = the whole repo)."""
    from agent_core.agents.product_import import _repositories_answer
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    product = monitoring_db.get_or_create_org_product_profile(
        conn, org_id, name="Product", ontology_version=CURRENT_ONTOLOGY_VERSION)
    found = set()
    for item in _repositories_answer(conn, org_id, product["id"]):
        if (item.get("url") or "") == (remote_url or ""):
            p = (item.get("path") or "").strip().strip("/")
            found.add("" if p == "." else p)
    return sorted(found)


def _under(path: str, roots) -> bool:
    return any(r == "" or path == r or path.startswith(r + "/") for r in roots)


def _ticked_listing(ctx: "_LinkContext", ticked: List[str]) -> Dict[str, Dict[str, int]]:
    """`{folder: {path: size}}` — every file under a ticked path minus the never-open list, grouped by
    the folder that directly holds it (VD4.1/VD4.2). Files at the repo root have no page (no root page
    exists in this scheme)."""
    out: Dict[str, Dict[str, int]] = {}
    if not ticked:
        return out
    for path in sorted(ctx.blobs):
        if is_never_open(path) or not _under(path, ticked):
            continue
        folder = PurePosixPath(path).parent.as_posix()
        if folder == ".":
            continue
        try:
            size = (ctx.clone_dir / path).stat().st_size
        except OSError:
            continue
        out.setdefault(folder, {})[path] = size
    return out


def _head(ctx: "_LinkContext", path: str) -> str:
    """The first 20 lines (each cut to 200 characters) the skip check sees; a file with a NUL byte up
    front is shown as binary."""
    try:
        with open(ctx.clone_dir / path, "rb") as fh:
            raw = fh.read(16384)
    except OSError:
        return "(unreadable)"
    if b"\0" in raw[:8192]:
        return "(binary: contains NUL bytes)"
    lines = raw.decode("utf-8", errors="ignore").splitlines()[:20]
    return "\n".join(line[:200] for line in lines)


def _stored_marks(conn, org_id: str, connection_id: str, prior: dict) -> Dict[str, Any]:
    """What the last full write under these rules recorded (VD4.4): `{"skipped": {path: (blob, reason)},
    "read": {path: blob}, "over": {path: blob}, "pages": {folder: {path, ...}}, "said": {folder: {...}}}`.
    Empty unless that write used `READ_RULES`, and only for paths it had ticked."""
    empty: Dict[str, Any] = {"skipped": {}, "read": {}, "over": {}, "pages": {}, "said": {}}
    if prior.get("read_rules") != READ_RULES:
        return empty
    was_ticked = prior.get("ticked_paths") or []
    bodies: Dict[str, dict] = {}
    for p in monitoring_db.list_repo_docs_pages(conn, org_id, connection_id):
        if p["kind"] == "folder" and p.get("folder_path") and _under(p["folder_path"], was_ticked):
            bodies[p["page_key"]] = monitoring_db.get_repo_docs_page(conn, org_id, connection_id, p["page_key"]) or {}
    by_line: Dict[Tuple[str, int], List[dict]] = {}
    for link in monitoring_db.list_repo_docs_links(conn, org_id, connection_id):
        if link["page_key"] in bodies and link["target_kind"] == "file" and link.get("blob_sha"):
            by_line.setdefault((link["page_key"], link["line_no"]), []).append(link)
    out = empty
    for key, page in bodies.items():
        lines = (page.get("body_md") or "").splitlines()
        folder = page["folder_path"]
        marked = set()
        for (k, no), links in by_line.items():
            if k != key or not 0 < no <= len(lines):
                continue
            line = lines[no - 1]
            for link in links:
                path, sha = link["target_path"], link["blob_sha"]
                if line.startswith(f"{SKIPPED_PREFIX}{path} — "):
                    out["skipped"][path] = (sha, line[len(f"{SKIPPED_PREFIX}{path} — "):])
                elif line == f"- `{path}`":
                    out["read"][path] = sha
                elif line == f"- `{path}` — {OVER_NOTE}":
                    out["over"][path] = sha
                else:
                    continue
                if _is_direct(path, folder):
                    marked.add(path)
        out["pages"][folder] = marked
        said = _stored_said(page, lines)
        if said:
            out["said"][folder] = said
    return out


def _stored_said(page: dict, lines: List[str]) -> Optional[dict]:
    """The model's part of a stored folder page — its summary and body — read back out of the layout
    `build_code_pages` writes (header, "What it does", `## Files`, optional `## Subfolders`, the model's
    body, then the generated `## Depends on` / `## Used by` / `## Tests`). None when it cannot be read."""
    if not page.get("summary") or "## Files" not in lines:
        return None
    i = lines.index("## Files") + 1
    while i < len(lines) and lines[i]:
        i += 1
    if i + 1 < len(lines) and lines[i + 1] == "## Subfolders":
        i += 2
        while i < len(lines) and lines[i]:
            i += 1
    start = i + 1
    end = next((k for k in range(start, len(lines)) if lines[k] in _GENERATED_HEADINGS and (k == start or not lines[k - 1])), len(lines))
    body = "\n".join(lines[start:end]).strip()
    if not body:
        return None
    sources = [l["target_path"] for l in page.get("links", []) if l.get("line_no") == 3 and l["target_kind"] == "file"]
    return {"summary": page["summary"], "summary_sources": list(dict.fromkeys(sources)), "body_md": body}


def _clean_reason(reason: Any, ctx: "_LinkContext") -> str:
    text = redact_secrets(" ".join(str(reason).split())[:SKIP_REASON_MAX])
    try:
        assert_storable(f"{SKIPPED_PREFIX}x — {text}", ctx.read_files)
    except UnstorableText:
        return "judged not useful to read"
    return text


def _skip_check(call: Callable, ctx: "_LinkContext", offered: List[str], repo: str, room: int) -> Tuple[Dict[str, str], List[str]]:
    """VD4.3: `({path: reason}, failures)`. A skip counts only for a path that was offered, with a
    non-empty reason; any failure of a batch (a raised call, a cut-off, an empty or unparseable reply,
    no `skip` list) skips nothing from it — every file in it is read."""
    skips: Dict[str, str] = {}
    failures: List[str] = []
    batch: List[str] = []
    block = ""

    def run() -> None:
        nonlocal batch, block
        if not batch:
            return
        try:
            reply = call("skip-check", "skip_check", {"REPO": repo, "FILES": block})
            items = reply.get("skip")
            if not isinstance(items, list):
                raise RuntimeError("the reply had no 'skip' list")
        except Exception as exc:  # noqa: BLE001 - default is READ (VD4.3)
            failures.append(f"{type(exc).__name__}: {exc}"[:200])
            batch, block = [], ""
            return
        offered_now = set(batch)
        for item in items:
            if isinstance(item, dict) and item.get("path") in offered_now and str(item.get("reason") or "").strip():
                skips.setdefault(item["path"], _clean_reason(item["reason"], ctx))
        batch, block = [], ""

    for path in offered:
        entry = f"=== {path} ({(ctx.clone_dir / path).stat().st_size} bytes) ===\n{_head(ctx, path)}"[:1500]
        if batch and (len(batch) >= SKIP_BATCH or len(block) + len(entry) + 2 > room):
            run()
        batch.append(path)
        block = f"{block}\n\n{entry}" if block else entry
    run()
    return skips, failures


def _chunks(text: str, room: int) -> List[str]:
    """`text` cut into pieces of at most `room` characters, at a line end when one is near the limit;
    the pieces joined are exactly `text` (VD4.5 — nothing dropped)."""
    out = []
    while len(text) > room:
        cut = text.rfind("\n", room // 2, room)
        cut = cut + 1 if cut > 0 else room
        out.append(text[:cut])
        text = text[cut:]
    out.append(text)
    return out


def _pack(files: List[Tuple[str, str]], room: int) -> List[str]:
    """The FILES block of each call for one folder: files in path order, packed into calls of at most
    `room` characters; a file that cannot fit one call is sent as consecutive "part i of n" slices (VD4.5)."""
    blocks: List[str] = []
    cur = ""
    for path, text in files:
        unit = f"=== FILE: {path} ===\n{text}"
        if len(unit) <= room:
            if cur and len(cur) + 2 + len(unit) > room:
                blocks.append(cur)
                cur = ""
            cur = f"{cur}\n\n{unit}" if cur else unit
            continue
        if cur:
            blocks.append(cur)
            cur = ""
        head_room = room - len(f"=== FILE: {path} (part 9999 of 9999) ===\n")
        pieces = _chunks(text, head_room)
        for n, piece in enumerate(pieces, 1):
            blocks.append(f"=== FILE: {path} (part {n} of {len(pieces)}) ===\n{piece}")
    if cur:
        blocks.append(cur)
    return blocks


def _merge_bodies(bodies: List[str]) -> str:
    """The model's per-call bodies as one: sections of the same heading joined in order."""
    order: List[str] = []
    sections: Dict[str, List[str]] = {}
    for body in bodies:
        heading = ""
        for line in body.splitlines():
            if line.startswith("## "):
                heading = line
                if heading not in sections:
                    order.append(heading)
                    sections[heading] = []
            elif line.strip() and heading:
                sections[heading].append(line)
    out: List[str] = []
    for heading in order:
        lines = [l for l in sections[heading] if l.strip().lower() != "not found in code"] or ["not found in code"]
        out += [heading, *dict.fromkeys(lines), ""]
    return "\n".join(out).strip()


def _read_ticked_folders(conn, org_id, connection, ctx, ai, call, system, want, offer_all, prior) -> None:
    """VD4: every file of a wanted ticked folder is read whole after a skip check on the new or changed
    ones. Fills `ai["folders"]` (the model's part of each page) and `ai["ticked"]["skipped"]`."""
    tick = ai["ticked"]
    listing: Dict[str, Dict[str, int]] = tick["folders"]
    stored = _stored_marks(conn, org_id, connection["id"], {} if offer_all else prior)
    wanted = [f for f in sorted(listing) if want(f"folders/{f}")]
    marks = stored["read"] | {p: v for p, (v, _r) in stored["skipped"].items()} | stored["over"]

    def current(path: str) -> bool:  # unchanged since the last full write under these rules
        return path in marks and marks[path] == ctx.blobs.get(path)

    keep_skipped = {f: {p: stored["skipped"][p][1] for p in listing[f] if p in stored["skipped"] and current(p)} for f in wanted}
    offered = [p for f in wanted for p in listing[f]
               if listing[f][p] <= MAX_READ_BYTES and not current(p)]
    template_overhead = len(system) + len(_prompt("skip_check"))
    skips, failures = ({}, [])
    if offered:
        skips, failures = _skip_check(
            call, ctx, offered, repo_full_name_from_url(connection.get("remote_url")) or connection["id"],
            MAX_CALL_CHARS - template_overhead - len(connection.get("remote_url") or "") - 200)
    tick["failures"] = failures
    for f in wanted:
        tick["skipped"][f] = {**keep_skipped[f], **{p: r for p, r in skips.items() if p in listing[f]}}

    # VD4 (2026-10-02): a folder's "what it does" covers its subtree, so children are written first
    subs: Dict[str, List[str]] = {}
    for d in listing:
        up = d.rsplit("/", 1)[0] if "/" in d else ""
        while up and up not in listing:
            up = up.rsplit("/", 1)[0] if "/" in up else ""
        if up:
            subs.setdefault(up, []).append(d)
    for folder in sorted(wanted, key=lambda f: (-f.count("/"), f)):
        files = listing[folder]
        unchanged = (
            not any(not current(p) for p in files)
            and stored["pages"].get(folder) == set(files)
            and folder in stored["said"]
        )
        if unchanged:  # nothing in it changed: the page keeps what it said (RN4)
            ai["folders"][folder] = stored["said"][folder]
            continue
        readable = [p for p in files if files[p] <= MAX_READ_BYTES and p not in tick["skipped"][folder]]
        if not readable:  # every file skipped or over 1 MiB: nothing to send
            tick.setdefault("nothing_read", set()).add(folder)
            continue
        texts = []
        for p in readable:
            text = ctx.full_text(p)
            ctx.read_files[p] = text
            texts.append((p, text))
        room = MAX_CALL_CHARS - len(system) - len(_prompt("folder")) - len(folder) - 100
        blocks = _pack(texts, room)
        replies = []
        for n, block in enumerate(blocks, 1):
            label = f"folder:{folder}" if len(blocks) == 1 else f"folder:{folder}:part {n} of {len(blocks)}"
            replies.append(call(label, "folder", {"FOLDER": folder, "FILES": block}))
        for r in replies:
            if not " ".join(str(r.get("summary") or "").split()):
                raise RuntimeError(f"the model returned no summary for folder '{folder}'")
        kids = [(s, (ai["folders"].get(s) or stored["said"].get(s) or {}).get("summary")) for s in sorted(subs.get(folder, []))]
        kids = [(s, " ".join(str(v).split())) for s, v in kids if v]
        if len(replies) == 1 and not kids:
            r = replies[0]
            said = {"summary": " ".join(str(r["summary"]).split()),
                    "summary_sources": [x for x in r.get("summary_sources") or [] if isinstance(x, str)],
                    "body_md": str(r.get("body_md") or "").strip()}
        else:
            notes = "\n".join(
                [f"- {' '.join(str(r['summary']).split())} " + " ".join(f"[{x}]" for x in r.get("summary_sources") or [] if isinstance(x, str))
                 for r in replies] + [f"- the subfolder `{s}/`: {v}" for s, v in kids])
            top = call(f"folder-summary:{folder}", "folder_summary", {"FOLDER": folder, "NOTES": notes})
            summary = " ".join(str(top.get("summary") or "").split())
            if not summary:
                raise RuntimeError(f"the model returned no summary for folder '{folder}'")
            said = {"summary": summary,
                    "summary_sources": [x for x in top.get("summary_sources") or [] if isinstance(x, str)],
                    "body_md": (str(replies[0].get("body_md") or "").strip() if len(replies) == 1
                                else _merge_bodies([str(r.get("body_md") or "") for r in replies]))}
        ai["folders"][folder] = said
        tick["folders_read"] += 1


def _run_ai_calls(conn, org_id: str, connection: dict, map_data: dict, ctx: _LinkContext,
                  want: Callable[[str], bool], *, offer_all: bool = False,
                  prior: Optional[dict] = None) -> Tuple[dict, List[dict]]:
    """The model calls of one pass; returns `(ai, usages)` for `build_code_pages`. Raises on any
    failure — nothing has been written yet (VD11)."""
    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    config = load_config(Path(__file__).resolve().parent.parent, agent="repo_docs")
    if not config_has_credentials(config):
        raise RuntimeError("no credentials: LLM API key not found in environment or config files")
    client = build_llm_client(config)
    system = _prompt("system")
    usages: List[dict] = []

    def call(label: str, template: str, subs: Dict[str, str]) -> dict:
        user = _prompt(template)
        for k, v in subs.items():
            user = user.replace("{{" + k + "}}", v)
        raw = client.call(system, user)
        u = getattr(client, "last_usage", None)
        usages.append({"call": label, "input_tokens": getattr(u, "input_tokens", None),
                       "output_tokens": getattr(u, "output_tokens", None)})
        return _parse_json(raw, label)

    deg = _degrees(map_data)
    budget = [MAX_CHARS_PER_REPO]
    paths = sorted(ctx.blobs)
    ai: dict = {"folders": {}, "over_limit": set(), "routes": {}, "others": [], "extra_pages": [], "decisions": {}}
    # spec 91 VD4: the folders under this connection's ticked paths are read in full (below)
    ticked = ticked_paths(conn, org_id, connection.get("remote_url"))
    listing = _ticked_listing(ctx, ticked)
    ai["ticked"] = {"paths": ticked, "folders": listing, "skipped": {}, "failures": [], "folders_read": 0}

    # entry points
    endpoints = map_data.get("endpoints", [])
    others_found: List[str] = []
    if want("entry-points"):
        handlers = [e["handler_file"] for e in endpoints if e.get("handler_file")]
        rest = _ranked([p for p in paths if p not in handlers], deg, _ENTRY_HINT)
        ranked_entry = list(dict.fromkeys(handlers + rest))[:60]
        files = select_files(ranked_entry, ctx, budget, {p: 10**6 - i for i, p in enumerate(ranked_entry)})
        if files:
            routes = "\n".join(f"{e['method']} {e['route']} {e.get('handler_file') or ''}".strip() for e in endpoints) or "(none)"
            reply = call("entry-points", "entry_points", {"ROUTES": routes, "FILES": _files_block(files)})
            valid = {f"{e['method']} {e['route']}" for e in endpoints}
            for r in reply.get("routes") or []:
                if isinstance(r, dict) and r.get("key") in valid and r.get("text"):
                    ai["routes"][r["key"]] = {"text": " ".join(str(r["text"]).split()), "source": str(r.get("source") or "")}
            for o in reply.get("others") or []:
                if isinstance(o, dict) and o.get("name") and o.get("file") and o.get("text"):
                    ai["others"].append({"kind": str(o.get("kind") or "entry"), "name": str(o["name"]).rsplit("#", 1)[-1],
                                         "text": " ".join(str(o["text"]).split()), "file": str(o["file"]).split("#")[0]})
                    others_found.append(f"{o.get('kind')} {o['name']} ({str(o['file']).split('#')[0]})")

    # contracts
    if want("contracts"):
        entity_files = {e.get("file") for e in map_data.get("entities", []) if e.get("file")}
        cand = [p for p in paths if p in entity_files or _CONTRACT_HINT.search(PurePosixPath(p).name)]
        files = select_files(cand, ctx, budget, deg, _CONTRACT_HINT)
        if files:
            other = []
            for c in monitoring_db.list_repo_connections(conn, org_id):
                if c["id"] == connection["id"]:
                    continue
                for pg in monitoring_db.list_repo_docs_pages(conn, org_id, c["id"]):
                    if pg["page_key"].startswith("contracts"):
                        # X3 / ADR 0070: the repo's `owner/name`, never its raw URL.
                        other.append(f"@{c['id']}/{pg['page_key']} — {repo_full_name_from_url(c.get('remote_url')) or ''}")
            reply = call("contracts", "contracts", {"FILES": _files_block(files), "OTHER_CONTRACTS": "\n".join(other) or "(none)"})
            body = str(reply.get("body_md") or "").strip()
            if body:
                lines = body.splitlines()
                if len(lines) <= CONTRACT_SPLIT_LINES:
                    ai["extra_pages"].append({"key": "contracts", "kind": "contracts", "title": "Contracts", "body_md": body})
                else:
                    sections, cur = [], []
                    for line in lines:
                        if line.startswith("## ") and cur:
                            sections.append(cur)
                            cur = []
                        cur.append(line)
                    sections.append(cur)
                    index = ["# Contracts", ""]
                    for sec in sections:
                        title = sec[0].lstrip("# ").strip() or "Contracts"
                        key = f"contracts/{_slug(title)}"
                        ai["extra_pages"].append({"key": key, "kind": "contracts", "title": title, "body_md": "\n".join(sec)})
                        index.append(f"- {title} — page `{key}`")
                    ai["extra_pages"].append({"key": "contracts", "kind": "contracts", "title": "Contracts",
                                              "body_md": "\n".join(index), "index": True})

    # folder pages: top level first, then most code files; past the cap keep the skeleton
    report = [f for f in _folder_report(conn, org_id, connection) if f.get("depth", 99) <= FOLDER_PAGE_MAX_DEPTH]
    # a folder under a ticked path is read in full (VD4); a ticked path with no file of its own keeps
    # the old description from its descendants, so a part never loses its summary
    plain = [f for f in report if f["path"] not in listing and (not _under(f["path"], ticked) or f["path"] in ticked)]

    def code_count(folder: str) -> int:
        return sum(1 for p in paths if p.startswith(folder + "/") and PurePosixPath(p).suffix.lower() in READ_SUFFIXES)

    ordered = sorted((f["path"] for f in plain), key=lambda f: (f.count("/"), -code_count(f), f))
    for n, folder in enumerate(ordered):
        if not want(f"folders/{folder}"):
            continue
        if n >= MAX_FOLDER_CALLS or budget[0] <= 0:
            ai["over_limit"].add(folder)
            continue
        files = select_files([p for p in paths if p.startswith(folder + "/")], ctx, budget, deg)
        if not files:  # VD3: a folder of written docs is described from them, not skipped
            files = select_files([p for p in paths if _is_direct(p, folder)], ctx, budget, deg, docs=True)
        if not files:
            continue
        reply = call(f"folder:{folder}", "folder", {"FOLDER": folder, "FILES": _files_block(files)})
        summary = " ".join(str(reply.get("summary") or "").split())
        if not summary:
            raise RuntimeError(f"the model returned no summary for folder '{folder}'")
        ai["folders"][folder] = {
            "summary": summary,
            "summary_sources": [x for x in reply.get("summary_sources") or [] if isinstance(x, str)],
            "body_md": str(reply.get("body_md") or "").strip(),
        }

    if listing:
        _read_ticked_folders(conn, org_id, connection, ctx, ai, call, system, want, offer_all, prior or {})

    # workflows
    folder_paths = [f["path"] for f in report]
    # M3: the list call runs only when a workflow page is wanted, so a bad reply never fails
    # a rewrite that asked for no workflow page.
    if want("workflows") and folder_paths and (endpoints or others_found or len(folder_paths) > 1):
        depends: Dict[str, set] = {}
        for e in map_data.get("edges", []):
            a, b = _folder_of(e["from"]), _folder_of(e["to"])
            if a in folder_paths and b in folder_paths and a != b:
                depends.setdefault(a, set()).add(b)
        entry_text = "\n".join([f"{e['method']} {e['route']}" for e in endpoints] + others_found) or "(none)"
        folders_text = "\n".join(f"{f} -> {', '.join(sorted(depends.get(f, ()))) or '(nothing)'}" for f in folder_paths)
        listed = call("workflow-list", "workflow_list", {"ENTRY_POINTS": entry_text, "FOLDERS": folders_text}).get("workflows") or []
        made = 0
        for w in listed:
            if made >= MAX_WORKFLOWS or not isinstance(w, dict):
                break
            slug, fs = _slug(w.get("slug") or w.get("title") or ""), [f for f in w.get("folders") or [] if f in folder_paths]
            if len(fs) < 2 or not want(f"workflows/{slug}"):
                continue
            cand: List[str] = []
            for f in fs:
                cand += _ranked([p for p in paths if p.startswith(f + "/") and is_readable_path(p)], deg)[:4]
            files = select_files(cand, ctx, budget, deg)
            if not files:
                continue
            title = str(w.get("title") or slug)
            reply = call(f"workflow:{slug}", "workflow", {"TITLE": title, "FILES": _files_block(files)})
            body = str(reply.get("body_md") or "").strip()
            if body:
                ai["extra_pages"].append({"key": f"workflows/{slug}", "kind": "workflow", "title": title, "body_md": body})
                made += 1

    # decision records
    if want("decisions"):
        records = _decision_records([r["file_path"] for r in monitoring_db.get_doc_mirror_files(conn, org_id, connection["id"])])[:30]
        if records:
            texts = {r["file_path"]: r["text"] for r in monitoring_db.get_doc_mirror_files(conn, org_id, connection["id"])}
            block, used = [], 0
            for r in records:
                chunk = texts.get(r, "")[:3000]
                if used + len(chunk) > max(budget[0], 0):
                    break
                used += len(chunk)
                block.append(f"=== RECORD: {r} ===\n{chunk}")
            budget[0] -= used
            code_paths = "\n".join(_ranked([p for p in paths if is_readable_path(p)], deg)[:200])
            reply = call("decisions", "decisions", {"RECORDS": "\n\n".join(block), "PATHS": code_paths})
            for entry in reply.get("entries") or []:
                if isinstance(entry, dict) and entry.get("record") in records:
                    ai["decisions"][entry["record"]] = {
                        "changes": " ".join(str(entry.get("changes") or "not found in code").split()),
                        "sources": [x for x in entry.get("sources") or [] if isinstance(x, str)],
                    }
    return ai, usages


def write_repo_docs_pages(
    conn, org_id: str, connection: dict, clone_dir: Path, map_data: dict, *, only_pages: Optional[List[str]] = None,
    offer_all: bool = False, prior: Optional[dict] = None,
) -> Dict[str, Any]:
    """The whole AI pass (VD10): code pages, then the model's calls, then every link resolved
    and every body checked, then one transaction. `only_pages` (U43's close pass, the click)
    rewrites just those page keys; the Overview is always refreshed. Any failure raises with
    nothing written (VD11)."""
    ctx = _LinkContext(clone_dir, map_data, {}, conn, org_id, connection["id"])
    only = None if only_pages is None else set(only_pages)
    # M3: a stale split page `contracts/<slug>` is rewritten through the one contracts call,
    # and every contracts page that call produces is written with it.
    if only is not None and any(k.startswith("contracts/") for k in only):
        only.add("contracts")
    want = (lambda key: True) if only is None else (
        lambda key: key in only or (key == "workflows" and any(k.startswith("workflows/") for k in only)))
    ai, usages = _run_ai_calls(conn, org_id, connection, map_data, ctx, want, offer_all=offer_all, prior=prior)
    if only is not None and "contracts" in only:
        only |= {e["key"] for e in ai["extra_pages"] if e["kind"] == "contracts"}
    pages, links = build_code_pages(conn, org_id, connection, clone_dir, map_data, ai=ai, ctx=ctx, only_pages=only)
    if only is None:
        # U43 (VD8): a full write deletes every page it did not produce, so the request
        # decision pages are carried through unchanged (equal content_hash -> untouched).
        built_keys = {p["page_key"] for p in pages}
        for row in monitoring_db.list_repo_docs_pages(conn, org_id, connection["id"]):
            if row["page_key"].startswith(REQUEST_DECISION_PREFIX) and row["page_key"] not in built_keys:
                stored = monitoring_db.get_repo_docs_page(conn, org_id, connection["id"], row["page_key"])
                pages.append({k: stored[k] for k in (
                    "page_key", "kind", "title", "folder_path", "summary", "body_md", "origin", "commit_sha")})
                links.extend(
                    {k: v for k, v in l.items() if k not in ("id", "tenant_id", "repo_connection_id", "checked_at")}
                    for l in stored["links"]
                )
    monitoring_db.replace_repo_docs_pages(
        conn, org_id, connection["id"], pages, links,
        only_page_keys=None if only is None else sorted(only | {"overview"}),
    )
    tick = ai["ticked"]
    result = {"pages_written": [p["page_key"] for p in pages], "calls": usages,
              "assert_storable_runs": ctx.assert_storable_runs, "ticked_paths": tick["paths"],
              "files_skipped": sum(len(v) for v in tick["skipped"].values())}
    if tick["failures"]:  # VD4.3: said in the job output, never silent
        result["skip_check_failed"] = (
            f"skip check failed for {repo_full_name_from_url(connection.get('remote_url')) or connection['id']}: "
            f"{'; '.join(dict.fromkeys(tick['failures']))} — every file read")
    return result


def part_summary(conn, org_id: str, repo_connection_id: str, path: str) -> Optional[Tuple[str, Optional[str]]]:
    """`(summary, prior_summary)` for a part at `path`: its folder page, else the nearest parent
    folder page that has a summary (VD14). A whole-repo part (`""` / `.`) returns None — it keeps
    the repository-level description (ADR 0159 §1)."""
    parts = [x for x in (path or "").strip().strip("/").split("/") if x and x != "."]
    while parts:
        page = monitoring_db.get_repo_docs_page(conn, org_id, repo_connection_id, "folders/" + "/".join(parts))
        if page and page.get("summary"):
            return page["summary"], page.get("prior_summary")
        parts.pop()
    return None


# --- the `repo_docs` onboarding step (VD8) --------------------------------------------


def run_repo_docs_step(
    org_id: str, connection_id: str, clone_dir: Path, map_data: dict, notify: Callable, *,
    write_pages: bool, rewrite_stale: bool = False, also_pages: tuple = (),
    prior: Optional[dict] = None, offer_all: bool = False,
) -> None:
    """Every read runs the link check; a first read or a new repo also writes the code pages
    (the AI pass, all of it in one transaction). The click's re-read (`rewrite_stale`, VD12)
    checks first, then rewrites only the pages the check found stale (and the Overview).
    Failure is loud: the step is recorded `error`, the previous pages stay as they were (VD11)."""
    conn = monitoring_db.get_connection()
    try:
        detail: Dict[str, Any] = {}
        if write_pages:
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            detail.update(write_repo_docs_pages(
                conn, org_id, connection, clone_dir, map_data, offer_all=offer_all, prior=prior))
            detail["read_rules"] = READ_RULES  # VD4.8: only a full write that finished says so
        elif prior and prior.get("read_rules"):
            # a link check or a partial rewrite keeps what the last full write recorded
            detail["read_rules"], detail["ticked_paths"] = prior["read_rules"], prior.get("ticked_paths") or []
        detail.update(check_repo_docs_links(conn, org_id, connection_id, clone_dir))
        if rewrite_stale and not write_pages and (detail["pages_stale"] or also_pages):
            # `also_pages` (U43, VD6): folder pages a merged request added files under — not
            # stale by the link check, but out of date all the same. () = the click as before.
            to_rewrite = sorted(set(detail["pages_stale"]) | set(also_pages))
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            rewrite = write_repo_docs_pages(
                conn, org_id, connection, clone_dir, map_data, only_pages=to_rewrite, prior=prior
            )
            detail["pages_rewritten"] = sorted(set(to_rewrite) | {"overview"})
            detail["calls"] = rewrite["calls"]
            if rewrite.get("skip_check_failed"):
                detail["skip_check_failed"] = rewrite["skip_check_failed"]
            detail.update(check_repo_docs_links(conn, org_id, connection_id, clone_dir))
        detail["commit_sha"] = head_sha(clone_dir)
        notify("repo_docs", "done", detail)
    finally:
        conn.close()
