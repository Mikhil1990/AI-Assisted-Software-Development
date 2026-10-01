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

from agent_core.context.codebase_map_project import CODE_SUFFIXES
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
BUILD_FILE_NAMES = {"pyproject.toml", "package.json", "dockerfile", "makefile", "go.mod", "cargo.toml"}
BUILD_FILE_PREFIXES = ("build.gradle", "settings.gradle")

# VD4: files the pass never opens.
_NEVER_OPEN_SUFFIXES = (".pem", ".key", ".p12", ".jks", ".keystore", ".properties")

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)[A-Za-z0-9_.-]*(secret|token|passw|api[_-]?key|private[_-]?key|dsn|conn(ection)?[_-]?string)"
    r"\w*\s*[=:]\s*\S+"
)
_TEST_SEGMENTS = {"test", "tests", "__tests__", "spec"}


class UnstorableText(ValueError):
    """A page body that may not be stored (ADR 0232 §2)."""


def assert_storable(text: str, read_files: Dict[str, str]) -> None:
    """Raise `UnstorableText` on a fenced code block, a line of >= 60 characters that appears
    verbatim in a file the pass read, or a secret-shaped assignment. Env var **names** are
    identifiers and pass; values never do."""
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
        if _SECRET_ASSIGNMENT.search(line):
            raise UnstorableText("a secret-shaped assignment cannot be stored")


def is_readable_path(path: str) -> bool:
    """True when the pass may open `path` (size is checked by the reader): a code suffix or a
    build file by name, and not on the never-open list."""
    name = PurePosixPath(path).name.lower()
    if name.startswith(".env") or "secret" in name or name.endswith(_NEVER_OPEN_SUFFIXES):
        return False
    if name in BUILD_FILE_NAMES or name.startswith(BUILD_FILE_PREFIXES):
        return True
    return PurePosixPath(path).suffix.lower() in READ_SUFFIXES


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


def _is_test_path(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name
    return (
        bool(_TEST_SEGMENTS & set(p.parts[:-1]))
        or name.startswith("test_")
        or re.search(r"_test\.[^.]+$", name) is not None
        or re.search(r"Test\.[^.]+$", name) is not None
    )


def _folder_of(path: str, depth: int = FOLDER_PAGE_MAX_DEPTH) -> str:
    parts = PurePosixPath(path).parts[:-1]
    return "/".join(parts[:depth]) if parts else ""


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
        page.add(f"- Decided: {d.get('answer')}")
        page.add(f"- Decided by: {d.get('closed_by_persona') or 'unassigned'}")
        changed = sorted(rewritten)
        page.add(
            "- Changes: " + (", ".join(f"`{k}`" for k in changed) if changed else "none"),
            [_page_link(connection_id, k, stored_keys) for k in changed],
        )
    body = "\n".join(page.lines).rstrip() + "\n"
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
    body = "\n".join(keep).rstrip() + "\n"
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
        self.assert_storable_runs = 0

    def text(self, path: str) -> str:
        """A readable blob's text (<= 1 MiB), else empty. Never opens a never-open file."""
        if path not in self._text:
            text = ""
            if path in self.blobs and is_readable_path(path):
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
            route_link = {"target_kind": "route", "target_path": handler, "target_name": ep["route"]}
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
        else:
            page.add("What it does: not described yet")
        page.add()
        page.add("## Files")
        direct = [f for f in files if f.startswith(prefix) and "/" not in f[len(prefix):]]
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
        body = "\n".join(p.lines).rstrip() + "\n"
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


def select_files(paths, ctx: _LinkContext, budget: List[int], deg: Dict[str, int], hint=None) -> List[Tuple[str, str]]:
    """<= 12 readable files, each cut to 8,000 characters, drawn from `budget[0]` characters
    left for the whole repo (VD9). Records what it read in `ctx.read_files`."""
    out: List[Tuple[str, str]] = []
    for path in _ranked([p for p in paths if p in ctx.blobs and is_readable_path(p)], deg, hint):
        if len(out) >= MAX_FILES_PER_PAGE or budget[0] <= 0:
            break
        chunk = ctx.read_files.get(path)  # already read this pass: reused, not charged again
        if chunk is None:
            chunk = ctx.text(path)[:MAX_CHARS_PER_FILE][: budget[0]]
            if not chunk:
                continue
            budget[0] -= len(chunk)
            ctx.read_files[path] = chunk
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


def _run_ai_calls(conn, org_id: str, connection: dict, map_data: dict, ctx: _LinkContext,
                  want: Callable[[str], bool]) -> Tuple[dict, List[dict]]:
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

    def code_count(folder: str) -> int:
        return sum(1 for p in paths if p.startswith(folder + "/") and PurePosixPath(p).suffix.lower() in READ_SUFFIXES)

    ordered = sorted((f["path"] for f in report), key=lambda f: (f.count("/"), -code_count(f), f))
    for n, folder in enumerate(ordered):
        if not want(f"folders/{folder}"):
            continue
        if n >= MAX_FOLDER_CALLS or budget[0] <= 0:
            ai["over_limit"].add(folder)
            continue
        files = select_files([p for p in paths if p.startswith(folder + "/")], ctx, budget, deg)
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
    conn, org_id: str, connection: dict, clone_dir: Path, map_data: dict, *, only_pages: Optional[List[str]] = None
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
    ai, usages = _run_ai_calls(conn, org_id, connection, map_data, ctx, want)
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
    return {"pages_written": [p["page_key"] for p in pages], "calls": usages,
            "assert_storable_runs": ctx.assert_storable_runs}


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
            detail.update(write_repo_docs_pages(conn, org_id, connection, clone_dir, map_data))
        detail.update(check_repo_docs_links(conn, org_id, connection_id, clone_dir))
        if rewrite_stale and not write_pages and (detail["pages_stale"] or also_pages):
            # `also_pages` (U43, VD6): folder pages a merged request added files under — not
            # stale by the link check, but out of date all the same. () = the click as before.
            to_rewrite = sorted(set(detail["pages_stale"]) | set(also_pages))
            connection = monitoring_db.get_repo_connection(conn, org_id, connection_id)
            rewrite = write_repo_docs_pages(
                conn, org_id, connection, clone_dir, map_data, only_pages=to_rewrite
            )
            detail["pages_rewritten"] = sorted(set(to_rewrite) | {"overview"})
            detail["calls"] = rewrite["calls"]
            detail.update(check_repo_docs_links(conn, org_id, connection_id, clone_dir))
        detail["commit_sha"] = head_sha(clone_dir)
        notify("repo_docs", "done", detail)
    finally:
        conn.close()
