"""Brain claims checked against the repo docs (unit U42, ADR 0234, ADR 0236; spec phase-b/85).

For each of the drafted sections 01, 03 and 12 at its current version, a model extracts the
claims the text makes about the code and code marks each one against U41's repo docs
(`repo_docs_pages` / `repo_docs_links`):

- `name` / `route` claims are checked by code alone against **verified** links (VD3);
- `where` claims ("pause and exclusions live in one place") go through one model call that
  only *cites* repo-docs lines; code decides the mark from the citations (VD4);
- `table` claims are always *not checked* (U41 VD2: repo docs don't link tables).

The model never sees a mark and never writes one. One row per section version goes to
`section_claim_checks`; **a failure writes no row for that section** and is raised after the
loop, so a broken check can never read as "all found" (VD7, ADR 0122). Nothing here writes
`baseline_sections`; the only `approvals` writes are `return_flagged_signatures` (VD9), and only
for a section with a `not_found` claim. The marks never block a sign-off (ADR 0234, ADR 0039).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent_core.audit import _route_key
from agent_core.baseline_ops import SECTION_SHAPES
from agent_core.repo_docs import is_never_open
from agent_monitoring import db as monitoring_db
from agent_monitoring import staleness

SECTIONS = ("01", "03", "12")
MAX_LINES_PER_CLAIM = 40
MAX_LINES_PER_CALL = 200
_PROMPT_ROOT = Path(__file__).resolve().parent / "prompts" / "brain_claims"
_KINDS = ("name", "route", "where", "table")
_STOP = frozenset({"that", "this", "with", "from", "them", "then", "than", "into", "have", "been", "will", "when"})
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
NOT_CHECKED_TABLE = "repo docs don't link tables"
NOT_CHECKED_MENTIONED = "named in your repo docs, not linked to code"
MAX_SEARCH_FILE_BYTES = 1 << 20
_DOC_SUFFIXES = (".md", ".mdx", ".txt", ".rst")


class BrainClaimsError(RuntimeError):
    """One or more sections could not be checked; each is named with its reason."""


# --- the docs the marks read -----------------------------------------------------------------


class _Docs:
    """Every repo-docs page and link of the org's connections, loaded once per run (one product
    per org today, ADR 0077, so that is the product's set)."""

    def __init__(self, conn, org_id: str, product_id: Optional[str] = None):
        self.labels: Dict[str, str] = {}  # connection -> repo name
        self.block_keys: Dict[str, List[str]] = {}  # connection -> the part block keys it realizes
        self.lines: Dict[str, Tuple[str, str, int, str]] = {}  # line id -> (connection, page_key, line_no, text)
        self.links: Dict[Tuple[str, str, int], List[dict]] = {}  # (connection, page_key, line_no) -> verified links
        self.verified: List[dict] = []
        self.stale: List[dict] = []  # links whose target no longer checks out
        self.without_docs: List[str] = []
        self.fingerprint_parts: List[Tuple[str, str, str, str]] = []
        connections = monitoring_db.list_repo_connections(conn, org_id)
        with_pages = []
        for c in connections:
            pages = monitoring_db.list_repo_docs_pages(conn, org_id, c["id"])
            label = _repo_label(c)
            self.labels[c["id"]] = label
            try:
                state = json.loads(c.get("onboarding_state") or "{}")
            except ValueError:
                state = {}
            step = (state.get("steps") or {}).get("repo_docs") or {}
            if not pages or step.get("status") == "error":
                self.without_docs.append(label)
            for p in pages:
                self.fingerprint_parts.append((c["id"], p["page_key"], p["content_hash"], p["status"]))
            if pages:
                with_pages.append((c, label, pages))
        if product_id:
            for r in monitoring_db.list_block_realizations(conn, org_id, product_id):
                keys = self.block_keys.setdefault(r["repo_connection_id"], [])
                if r["block_key"] not in keys:
                    keys.append(r["block_key"])
        many = len(with_pages) > 1
        for c, label, pages in with_pages:
            for link in monitoring_db.list_repo_docs_links(conn, org_id, c["id"]):
                if link["status"] == "verified":
                    self.links.setdefault((c["id"], link["page_key"], link["line_no"]), []).append(link)
                    self.verified.append({**link, "connection": c["id"]})
                elif link["status"] == "stale":
                    self.stale.append(link)
            for p in pages:
                page = monitoring_db.get_repo_docs_page(conn, org_id, c["id"], p["page_key"])
                for n, text in enumerate((page["body_md"] or "").splitlines(), start=1):
                    line_id = f"{label}/{p['page_key']}:{n}" if many else f"{p['page_key']}:{n}"
                    self.lines[line_id] = (c["id"], p["page_key"], n, text)

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(sorted(self.fingerprint_parts)).encode("utf-8")).hexdigest()

    def links_on(self, line_id: str) -> List[dict]:
        conn_id, key, n, _ = self.lines[line_id]
        return self.links.get((conn_id, key, n), [])


def _repo_label(connection: dict) -> str:
    url = (connection.get("remote_url") or connection["id"]).rstrip("/")
    return url.rsplit("/", 1)[-1].removesuffix(".git") or connection["id"]


def docs_fingerprint(conn, org_id: str, product_id: str) -> str:
    """sha256 of the sorted `(repo_connection_id, page_key, content_hash, status)` tuples of
    every repo-docs page of the org's connections (VD5; one product per org, ADR 0077)."""
    return _Docs(conn, org_id).fingerprint()


# --- claims -----------------------------------------------------------------------------------


def _claim_id(section: str, unit_key: str, kind: str, quote: str) -> str:
    """Derived, never model-supplied (as `audit.promise_id`)."""
    return hashlib.sha256("\0".join([section, unit_key, kind, quote]).encode("utf-8")).hexdigest()[:12]


def _prompt(name: str) -> str:
    return (_PROMPT_ROOT / f"{name}.md").read_text(encoding="utf-8")


def _parse_reply(raw: str, key: str, label: str) -> list:
    text = re.sub(r"^```(?:json)?\s*\n|```\s*$", "", (raw or "").strip())
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get(key), list):
            return data[key]
    raise RuntimeError(f"the model's '{label}' reply was not the stated JSON")


class _Model:
    """The `LLMClient`, resolved lazily — a run that needs no call needs no credentials."""

    def __init__(self, client=None):
        self._client = client
        self.usages: List[dict] = []

    def call(self, label: str, user: str) -> str:
        if self._client is None:
            from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

            config = load_config(Path(__file__).resolve().parent.parent, agent="brain_claims")
            if not config_has_credentials(config):
                raise RuntimeError("no credentials: LLM API key not found in environment or config files")
            self._client = build_llm_client(config)
        raw = self._client.call(_prompt("system"), user)
        u = getattr(self._client, "last_usage", None)
        self.usages.append({"call": label, "input_tokens": getattr(u, "input_tokens", None),
                            "output_tokens": getattr(u, "output_tokens", None)})
        return raw


def extract_claims(section_row: dict, model: _Model) -> Tuple[List[dict], int]:
    """`(claims, dropped)`. The reply is parsed, then each claim is held to the section's own
    text: its `unit_key` must be a unit and its `quote` must appear verbatim in that unit (VD2).
    A claim that fails is dropped and counted, never silently."""
    section = section_row["arc42_section"]
    shape = SECTION_SHAPES[section]
    units = {u.key: u for u in shape.parse(section_row["text"]).units}
    if not units:
        return [], 0
    listing = "\n\n".join(f"### {u.label}\n{u.body.strip()}" for u in units.values())
    user = _prompt("extract").replace("{{SECTION}}", section).replace("{{UNITS}}", listing)
    replies = _parse_reply(model.call(f"extract:{section}", user), "claims", f"extract:{section}")
    claims: List[dict] = []
    seen: set = set()
    dropped = 0
    for r in replies:
        if not isinstance(r, dict) or r.get("kind") not in _KINDS:
            dropped += 1
            continue
        quote = str(r.get("quote") or "").strip()
        unit = units.get(shape.normalize(str(r.get("unit_key") or "")))
        if quote.startswith("Planned:"):
            continue  # already worded as a plan: not extracted (VD2)
        target = str(r.get("target") or "").strip()
        if (unit is None or not quote or (quote not in unit.body and quote not in unit.label)
                or (r["kind"] in ("name", "route", "table")
                    and (not target or target.casefold() not in f"{unit.label}\n{unit.body}".casefold()))):
            dropped += 1
            continue
        cid = _claim_id(section, unit.label, r["kind"], quote)
        if cid in seen:
            continue
        seen.add(cid)
        claims.append({"claim_id": cid, "kind": r["kind"], "unit_key": unit.label, "quote": quote, "target": target})
    return claims, dropped


# --- the marks (code decides) -----------------------------------------------------------------


def _mark(claim: dict, mark: str, *, links=None, cited=None, reason: str = "") -> dict:
    # A signer's keep-as-a-plan travels with the claim through a re-check (VD9 note 2026-09-30).
    return {**{k: claim[k] for k in ("claim_id", "kind", "unit_key", "quote", "target")},
            "mark": mark, "links": links or [], "cited_lines": cited or [], "reason": reason,
            **{k: claim.get(k) for k in ("action", "acted_by", "acted_at")}}


def _link_view(link: dict) -> dict:
    return {"target_kind": link["target_kind"], "target_path": link["target_path"],
            "target_name": link.get("target_name"), "page_key": link["page_key"], "line_no": link["line_no"]}


def _name_links(name: str, docs: _Docs) -> List[dict]:
    """Verified links that name it: a `target_name` equal to the name (a `Class.method` also by
    its method part), or a verified `file` link whose file stem equals the name."""
    out = []
    for link in docs.verified:
        tn = link.get("target_name")
        if link["target_kind"] == "route":
            continue
        if tn and name in (tn, tn.rsplit(".", 1)[-1]):
            out.append(link)
        elif link["target_kind"] == "file" and Path(link["target_path"]).stem == name:
            out.append(link)
        elif link["target_kind"] == "file" and ("/" in name or Path(name).suffix) and link["target_path"] == name:
            out.append(link)  # spec 91 VD3: a path or file name is found by the file link to exactly it
    return out


def _names(text: str, word: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])", text, re.I) is not None


def _route_links(claim: dict, docs: _Docs) -> List[dict]:
    """Verified `route` links only (spec phase-b/91 VD2). The path part of a link's `target_name`
    is compared (`"POST /v1/ask"`; a legacy link has just the path). The connections the claim names
    (its repo name or one of its part block keys in the quote or unit key) are tried first."""
    parts = claim["target"].split(None, 1)
    want = _route_key(parts[1] if len(parts) == 2 and parts[0].isalpha() else claim["target"])
    said = f"{claim.get('quote', '')}\n{claim.get('unit_key', '')}"

    def path_of(link: dict) -> str:
        tn = (link.get("target_name") or "").split(None, 1)
        return tn[1] if len(tn) == 2 and tn[0].isalpha() else (link.get("target_name") or "")

    routes = [l for l in docs.verified if l["target_kind"] == "route" and _route_key(path_of(l)) == want]
    named = {c for c, label in docs.labels.items()
             if _names(said, label) or any(_names(said, k) for k in docs.block_keys.get(c, []))}
    return [l for l in routes if l["connection"] in named] or routes


def mark_code_claims(claims: List[dict], docs: _Docs) -> List[Optional[dict]]:
    """The `name` / `route` / `table` marks. `where` claims are returned as `None` for
    `mark_where_claims`. A connection whose repo docs are absent or in error makes **every**
    claim not checked, with the repo named — it never makes one found (VD3)."""
    if docs.without_docs:
        return [_mark(c, "not_checked", reason=_missing(docs)) for c in claims]
    out: List[Optional[dict]] = []
    for c in claims:
        if c["kind"] == "where":
            out.append(None)
        elif c["kind"] == "table":
            out.append(_mark(c, "not_checked", reason=NOT_CHECKED_TABLE))
        else:
            hits = _name_links(c["target"], docs) if c["kind"] == "name" else _route_links(c, docs)
            if hits:
                seen, shown = set(), []
                for h in hits:
                    key = (h["target_path"], h.get("target_name"))
                    if key not in seen:
                        seen.add(key)
                        shown.append(_link_view(h))
                reason = ""
                if c["kind"] == "route":
                    reason = "route link in " + ", ".join(sorted({docs.labels[h["connection"]] for h in hits}))
                out.append(_mark(c, "found", links=shown[:5], reason=reason))
            elif c["kind"] == "name" and _mentioned(c["target"], docs) and not _name_links(c["target"], _Only(docs.stale)):
                # owner ruling 2026-09-30 (VD3 note): named in a repo-docs line but never linked
                # to its own code is unknown, not absent. A *stale* link stays not_found.
                out.append(_mark(c, "not_checked", reason=NOT_CHECKED_MENTIONED))
            else:
                out.append(_mark(c, "not_found", reason="no verified link in the repo docs"))
    return out


class _Only:
    """`_name_links` reads `.verified`; this lets it read another list of links."""

    def __init__(self, links: List[dict]):
        self.verified = links


def _mentioned(name: str, docs: _Docs) -> bool:
    pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")
    return any(pat.search(text) for (_c, _k, _n, text) in docs.lines.values())


def _missing(docs: _Docs) -> str:
    return f"repo docs not written for {', '.join(docs.without_docs)}"


def _words(text: str) -> set:
    words = set()
    for token in re.findall(r"[A-Za-z0-9]+", text):
        for w in _CAMEL.findall(token):
            w = w.casefold()
            if len(w) >= 4 and w not in _STOP:
                words.add(w)
    return words


def _candidates(claim: dict, docs: _Docs, widen: bool) -> List[str]:
    """Every candidate line, best-shared first. `widen` (§09 only, phase-b/86 VD3 note): a shared
    4-letter word stem counts as shared, then every line of the `contracts*` and `entry-points`
    pages follows in page order."""
    want = _words(claim["quote"])
    stems = {w[:4] for w in want}
    scored = []
    for line_id, (_c, _k, _n, text) in docs.lines.items():
        words = _words(text)
        shared = len(want & words)
        if widen:
            shared = max(shared, len(stems & {w[:4] for w in words}))
        if shared:
            scored.append((-shared, line_id))
    scored.sort()
    out = [line_id for _s, line_id in scored]
    if widen:
        seen = set(out)
        out += [i for i, (_c, key, _n, _t) in docs.lines.items()
                if (key.startswith("contracts") or key == "entry-points") and i not in seen]
    return out


def candidate_lines(claim: dict, docs: _Docs, limit: int = MAX_LINES_PER_CLAIM, widen: bool = False) -> List[str]:
    """Repo-docs lines sharing at least one content word with the claim, best-shared first (VD4)."""
    return _candidates(claim, docs, widen)[:limit]


def mark_where_claims(
    claims: List[dict], docs: _Docs, model: _Model, section: str,
    widen: bool = False, stats: Optional[dict] = None,
) -> Dict[str, dict]:
    """Marks for the `where` claims of one section, keyed by claim id. One model call; the
    model returns verdicts and citations only. `found` / `not_found` need at least one cited
    line that exists and carries a verified link; anything else is `not_checked` (VD4).
    `stats["candidates_cut"]` gets the lines a cap kept out of the call."""
    where = [c for c in claims if c["kind"] == "where"]
    if not where or docs.without_docs:
        return {}
    per_claim = max(1, min(MAX_LINES_PER_CLAIM, MAX_LINES_PER_CALL // len(where)))
    full = {c["claim_id"]: _candidates(c, docs, widen) for c in where}
    cands = {cid: ids[:per_claim] for cid, ids in full.items()}
    if stats is not None:
        stats["candidates_cut"] = stats.get("candidates_cut", 0) + sum(
            max(0, len(full[cid]) - per_claim) for cid in full)
    shown = list(dict.fromkeys(l for ids in cands.values() for l in ids))
    marks: Dict[str, dict] = {}
    if not shown:
        return {c["claim_id"]: _mark(c, "not_checked", reason="no repo-docs line speaks to it") for c in where}
    user = (_prompt("check")
            .replace("{{CLAIMS}}", "\n".join(f"{c['claim_id']} — {c['quote']}" for c in where))
            .replace("{{LINES}}", "\n".join(f"{i} — {docs.lines[i][3]}" for i in shown)))
    replies = _parse_reply(model.call(f"check:{section}", user), "checks", f"check:{section}")
    by_id = {str(r.get("claim_id")): r for r in replies if isinstance(r, dict)}
    for c in where:
        r = by_id.get(c["claim_id"])
        verdict = (r or {}).get("verdict")
        cites = [str(x) for x in ((r or {}).get("cites") or []) if isinstance(x, str)]
        valid = [x for x in dict.fromkeys(cites) if x in docs.lines and docs.links_on(x)]
        if r is None or verdict not in ("backed", "contradicted", "silent"):
            marks[c["claim_id"]] = _mark(c, "not_checked", reason="the check gave no verdict for it")
        elif verdict == "silent":
            marks[c["claim_id"]] = _mark(c, "not_checked", reason="the repo docs are silent on it")
        elif not valid:
            gone = [x for x in cites if x not in docs.lines]
            why = f"cited line not in the repo docs: {', '.join(gone)}" if gone else "no cited line carries a verified link"
            marks[c["claim_id"]] = _mark(c, "not_checked", reason=why)
        elif verdict == "backed":
            links = [_link_view(l) for x in valid for l in docs.links_on(x)][:5]
            marks[c["claim_id"]] = _mark(c, "found", links=links, cited=valid)
        else:
            links = [_link_view(l) for x in valid for l in docs.links_on(x)][:5]  # the card shows what the docs cite
            marks[c["claim_id"]] = _mark(c, "not_found", links=links, cited=valid, reason="from your docs, not found in code")
    return marks


# --- the step ---------------------------------------------------------------------------------


def _needs_search(m: dict) -> bool:
    return m["kind"] == "name" and (m["mark"] == "not_found" or (m["mark"] == "not_checked" and m.get("reason") == NOT_CHECKED_MENTIONED))


class _CodeSearch:
    """Spec phase-b/91 VD8: a `name` claim no repo-docs link backs is searched for, whole-word and
    case-sensitive, in the code of each connection's repo. One `clone` (default `per_run_checkout`)
    per connection per run, opened on first need and closed with `stack`; written docs never count;
    nothing from a clone is kept but the mark's `<repo>/<path>:<line>` reason."""

    def __init__(self, docs: _Docs, org_id: str, clone: Optional[Callable], stack: contextlib.ExitStack):
        self.docs, self.org_id, self.stack = docs, org_id, stack
        self.clone = clone
        self.roots: Dict[str, Any] = {}  # connection -> clone path, or the error it failed with
        self.found: Dict[str, str] = {}  # name -> "<repo>/<path>:<line>"
        self.misses: Dict[str, set] = {}  # connection -> names already searched there without a hit

    def _root(self, conn_id: str):
        if conn_id not in self.roots:
            if self.clone is None:
                from agent_core.cli._clone import per_run_checkout as default_clone
                self.clone = default_clone
            try:
                self.roots[conn_id] = Path(self.stack.enter_context(self.clone(self.org_id, conn_id)))
            except Exception as exc:  # noqa: BLE001 - becomes the claim's not_checked reason
                self.roots[conn_id] = exc
        return self.roots[conn_id]

    def _scan(self, root: Path, label: str, names: List[str]) -> Dict[str, str]:
        pats = {n: re.compile(r"\b" + re.escape(n) + r"\b") for n in names}
        hits: Dict[str, str] = {}
        paths = []
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d != ".git"]
            paths += [(Path(dirpath, f).relative_to(root).as_posix(), Path(dirpath, f)) for f in files]
        for rel, full in sorted(paths):
            if len(hits) == len(pats):
                break
            if (rel.lower().endswith(_DOC_SUFFIXES) or is_never_open(rel) or full.is_symlink()
                    or not full.is_file() or full.stat().st_size > MAX_SEARCH_FILE_BYTES):
                continue
            data = full.read_bytes()
            if b"\0" in data[:8192]:
                continue
            todo = [n for n in pats if n not in hits]
            for line_no, line in enumerate(data.decode("utf-8", errors="ignore").splitlines(), start=1):
                for n in list(todo):
                    if pats[n].search(line):
                        hits[n] = f"{label}/{rel}:{line_no}"
                        todo.remove(n)
                if not todo:
                    break
        return hits

    def apply(self, marked: List[dict]) -> Tuple[List[dict], List[str]]:
        """`(marks, errors)`: each `not_found` name claim — and each one only mentioned in the repo docs
        (`NOT_CHECKED_MENTIONED`) — becomes `found` on a hit, `not_found` on a miss in every connection,
        `not_checked` when a connection could not be cloned and no other connection has a hit; `errors`
        names each failure."""
        names = sorted({m["target"] for m in marked if _needs_search(m)})
        if not names:
            return marked, []
        failed: Dict[str, str] = {}
        for conn_id, label in self.docs.labels.items():
            todo = [n for n in names if n not in self.found and n not in self.misses.setdefault(conn_id, set())]
            if not todo:
                continue
            root = self._root(conn_id)
            if isinstance(root, Exception):
                failed[label] = f"{type(root).__name__}: {root}"
                continue
            hits = self._scan(root, label, todo)
            self.found.update({n: v for n, v in hits.items() if n not in self.found})
            self.misses[conn_id] |= set(todo) - set(hits)
        out = []
        for m in marked:
            if _needs_search(m):
                if m["target"] in self.found:
                    m = {**m, "mark": "found", "reason": f"text match in {self.found[m['target']]}"}
                elif not failed and m["mark"] == "not_checked":
                    m = {**m, "mark": "not_found", "reason": "no verified link in the repo docs and not found in code"}
                elif failed:
                    repo, err = next(iter(failed.items()))
                    m = {**m, "mark": "not_checked", "reason": f"code search failed for {repo}: {err}"}
            out.append(m)
        return out, [f"code search failed for {r}: {e}" for r, e in failed.items()]


def _mark_all(
    claims: List[dict], docs: _Docs, model: _Model, section: str,
    widen: bool = False, stats: Optional[dict] = None,
) -> List[dict]:
    marks = mark_code_claims(claims, docs)
    where = mark_where_claims(claims, docs, model, section, widen, stats)
    return [m if m is not None else where[c["claim_id"]] for c, m in zip(claims, marks)]


def _aware(ts: str) -> datetime:
    d = datetime.fromisoformat(ts)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _flags(claims: List[dict]) -> set:
    """The claim ids a check row flags: `not_found` and not already kept as a plan."""
    return {c["claim_id"] for c in claims if c.get("mark") == "not_found" and not c.get("action")}


def return_flagged_signatures(conn, org_id: str, section_row: dict, check_row: dict) -> int:
    """VD9: a signature made before its version's flagging check returns as needs re-signing.

    For every approved, non-stale ratification of this section whose snapshot version equals the
    checked version, whose `resolved_at` is earlier than the check, and that has no open gate for
    (section, persona, version): mark it stale against that version, then open a fresh gate for
    the same persona and assignee that supersedes it. The store calls are the ones
    `staleness.recompute_section_staleness` uses; that function is neither edited nor called.

    ADR 0236 §3 (VD9 note 2026-09-30): a signature made after the signer saw the flags is never
    returned for them. It returns only when this row flags a claim that was not `not_found` in
    the latest row for (section, version) checked before the signature — the card the signer
    saw. No such row → every flag counts (the one-time re-check). A claim kept as a plan never
    counts. Idempotent: `stale` is monotonic and the open-gate lookup stops a duplicate. Returns
    how many signatures were returned."""
    version = check_row["section_version"]
    section, section_id = section_row["arc42_section"], section_row["id"]
    checked_at = _aware(check_row["checked_at"])
    flags = _flags(json.loads(check_row["claims_json"]))
    if not flags:
        return 0
    returned = 0
    for appr in monitoring_db.list_resolved_section_ratifications(conn, org_id, section_id):
        if appr.get("stale") or staleness._snapshot_version(appr) != version:
            continue
        if not appr.get("resolved_at") or _aware(appr["resolved_at"]) >= checked_at:
            continue
        seen = monitoring_db.get_latest_section_claim_check(
            conn, org_id, section_id, version, before=appr["resolved_at"])
        if seen and not flags - {c["claim_id"] for c in json.loads(seen["claims_json"]) if c.get("mark") == "not_found"}:
            continue  # every flag was already on the card the signer saw
        if monitoring_db.find_open_section_ratification(conn, org_id, section_id, appr.get("persona"), version):
            continue
        monitoring_db.mark_ratification_stale(conn, appr["id"], against_version=version)
        monitoring_db.create_section_ratification_approval(
            conn, org_id,
            baseline_section_id=section_id, arc42_section=section, target_version=version,
            persona=appr.get("persona"), assigned_to=appr.get("assigned_to"), supersedes=appr["id"],
            extra_patch_data={**(staleness._substitute_flag(appr) or {}),
                              **staleness.reliability_digest_patch_data(conn, org_id, section)},
        )
        returned += 1
    return returned


class ClaimActionError(ValueError):
    """A keep-as-a-plan / remove request that cannot be applied; the route turns it into a 422."""


def plan_claim_actions(
    section: str, text: str, claims: List[dict], actions: List[dict], user: str
) -> Tuple[str, List[dict]]:
    """VD12 steps 1–2 and the claim half of step 6: turn the signer's choices into one change list,
    apply it with `baseline_ops.apply_ops` through `SECTION_SHAPES[section]` (no model), and return
    `(new_text, new_claims)`. A removed claim is absent from `new_claims`; a kept one carries
    `action = kept_as_plan` and its quote as rewritten. Raises `ClaimActionError` for an unknown
    or not-flagged claim, a quote the text no longer holds, or any op `apply_ops` rejects."""
    from agent_core.baseline_ops import apply_ops

    shape = SECTION_SHAPES[section]
    by_id = {c["claim_id"]: c for c in claims}
    chosen: Dict[str, str] = {}
    for a in actions:
        claim = by_id.get(a["claim_id"])
        if claim is None:
            raise ClaimActionError(f"unknown claim {a['claim_id']!r}")
        if claim["mark"] != "not_found" or claim.get("action"):
            raise ClaimActionError(f"claim {a['claim_id']!r} is not a flagged claim")
        if a["claim_id"] in chosen:
            raise ClaimActionError(f"claim {a['claim_id']!r} chosen twice")
        chosen[a["claim_id"]] = a["action"]

    parsed = shape.parse(text)
    units = {u.key: u for u in parsed.units}
    per_unit: Dict[str, List[dict]] = {}
    for cid in chosen:
        per_unit.setdefault(shape.normalize(by_id[cid]["unit_key"]), []).append(by_id[cid])

    ops: List[dict] = []
    rewritten: Dict[str, str] = {}  # claim_id -> new quote, for kept claims
    dropped_units: set = set()
    for key, group in per_unit.items():
        unit = units.get(key)
        if unit is None:
            raise ClaimActionError(f"{group[0]['unit_key']!r} is no longer in the section")
        if section == "12":
            if any(chosen[c["claim_id"]] == "remove" for c in group):
                dropped_units.add(key)
                ops.append({"op": "drop", shape.key_field: unit.label,
                            "evidence": f"removed at sign-off by {user}: not found in code"})
            else:
                body = unit.body if unit.body.startswith("Planned: ") else f"Planned: {unit.body}"
                ops.append({"op": "amend", shape.key_field: unit.label, shape.body_field: body})
                rewritten.update({c["claim_id"]: c["quote"] for c in group})
            continue
        body = unit.body.strip()
        for c in group:
            if c["quote"] not in body:
                raise ClaimActionError(f"the line {c['quote']!r} is no longer in {unit.label!r}")
            if chosen[c["claim_id"]] == "keep_as_plan":
                body = body.replace(c["quote"], f"Planned: {c['quote']}", 1)
                rewritten[c["claim_id"]] = f"Planned: {c['quote']}"
            else:
                body = body.replace(c["quote"], "", 1)
        body = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", body)).strip()
        ops.append({"op": "amend", shape.key_field: unit.label, shape.body_field: body})

    new_text, rejected = apply_ops(text, parsed, ops, {"text": text}, shape)
    if rejected:
        raise ClaimActionError("; ".join(rejected))
    if new_text == text:
        raise ClaimActionError("the choices change nothing in the section")

    now = datetime.now(timezone.utc).isoformat()
    out: List[dict] = []
    for c in claims:
        if shape.normalize(c["unit_key"]) in dropped_units or chosen.get(c["claim_id"]) == "remove":
            continue
        if c["claim_id"] in rewritten:
            c = {**c, "quote": rewritten[c["claim_id"]], "action": "kept_as_plan", "acted_by": user, "acted_at": now}
        out.append(c)
    return new_text, out


def section_09_claims(text: str) -> List[dict]:
    """§09's claims, built by code (ADR 0237 §3, spec phase-b/86 VD3): one `where` claim per entry,
    `unit_key` the entry's heading, `quote` its `Decision:` line. `not stated` → no claim."""
    claims: List[dict] = []
    seen: set = set()
    for block in re.split(r"(?m)^## ", text or "")[1:]:
        heading, _, rest = block.partition("\n")
        heading = heading.strip()
        m = re.search(r"(?m)^- Decision: (.+)$", rest)
        quote = m.group(1).strip() if m else ""
        if not heading or not quote or quote == "not stated":
            continue
        cid = _claim_id("09", heading, "where", quote)
        if cid not in seen:
            seen.add(cid)
            claims.append({"claim_id": cid, "kind": "where", "unit_key": heading, "quote": quote, "target": ""})
    return claims


def check_text(
    conn, org_id: str, product_id: str, arc42_section: str, text: str, client: Any = None,
    *, claims: Optional[List[dict]] = None, dropped: int = 0,
    docs: Optional[_Docs] = None, model: Optional[_Model] = None, search: Optional[_CodeSearch] = None,
) -> Dict[str, Any]:
    """Extract (unless `claims` are given: a reused or code-built set), then mark one section's
    text against the repo docs. Writes nothing; returns `{claims_json, limits_json,
    docs_fingerprint}` (spec phase-b/86 VD14). `docs` / `model` let a caller share one load and read
    the model's usages."""
    docs = docs or _Docs(conn, org_id, product_id)
    model = model or _Model(client)
    if claims is None:
        claims, dropped = extract_claims({"arc42_section": arc42_section, "text": text}, model)
    stats: dict = {}
    marked = _mark_all(claims, docs, model, arc42_section, widen=arc42_section == "09", stats=stats)
    search_errors: List[str] = []
    if search is not None:
        marked, search_errors = search.apply(marked)
    limits = {"dropped": dropped, "not_checked": sum(1 for m in marked if m["mark"] == "not_checked"),
              "repos_without_docs": docs.without_docs}
    if arc42_section == "09":
        limits["candidates_cut"] = stats.get("candidates_cut", 0)  # 01/03/12 limits stay as they were
    out = {"claims_json": json.dumps(marked), "limits_json": json.dumps(limits),
           "docs_fingerprint": docs.fingerprint()}
    if search is not None:
        out["search_errors"] = search_errors
    return out


def check_brain_claims(
    conn, org_id: str, product_id: str, client: Any = None, clone: Optional[Callable] = None
) -> Dict[str, dict]:
    """Mark the code claims of sections 01, 03 and 12 at their current versions and write one
    `section_claim_checks` row each (VD6). Per section: a row for the current docs fingerprint
    → skipped with no call; a row under another fingerprint → its claims are reused (no
    extraction call) and only the marks re-run; otherwise extract, then mark. Any failure
    writes no row for that section; the function raises `BrainClaimsError` after the loop,
    naming each failed section, and sections already written stay written (VD7).

    §09, when it has a row, is checked after them with claims built by code (`section_09_claims`,
    phase-b/86 VD3): it is not in `SECTIONS`, so the claim-actions route still refuses it.

    Returns `{section: {"outcome", "claims", "calls"}}` for the sections that ran."""
    docs = _Docs(conn, org_id, product_id)
    fingerprint = docs.fingerprint()
    model = _Model(client)
    out: Dict[str, dict] = {}
    failures: List[str] = []
    with contextlib.ExitStack() as stack:  # clones opened for the code search close here (VD8)
        search = _CodeSearch(docs, org_id, clone, stack)
        _check_sections(conn, org_id, product_id, docs, fingerprint, model, search, out, failures)
    if failures:
        raise BrainClaimsError("; ".join(failures))
    return out


@contextlib.contextmanager
def code_search(conn, org_id: str, product_id: str, clone: Optional[Callable] = None):
    """`(docs, search)` for a caller of `check_text` outside the button (the shipped-close pass):
    the same VD8 code search, clones closed on exit. Pass both to `check_text`."""
    docs = _Docs(conn, org_id, product_id)
    with contextlib.ExitStack() as stack:
        yield docs, _CodeSearch(docs, org_id, clone, stack)


def _check_sections(conn, org_id, product_id, docs, fingerprint, model, search, out, failures) -> None:
    for section in SECTIONS + ("09",):
        row = monitoring_db.get_baseline_section(conn, org_id, product_id, section)
        if section == "09" and row is None:
            continue  # no record, no row, nothing to check (ADR 0237 §2)
        if row is None or not (row.get("text") or "").strip():
            out[section] = {"outcome": "no section text"}
            continue
        version = row["version"]
        try:
            if monitoring_db.get_section_claim_check(conn, org_id, row["id"], version, fingerprint):
                out[section] = {"outcome": "skipped"}
                continue
            calls_before = len(model.usages)
            prior = monitoring_db.get_latest_section_claim_check(conn, org_id, row["id"], version)
            claims, dropped = None, 0
            if section == "09":
                claims, outcome = section_09_claims(row["text"]), "built"
            elif prior:
                claims = [{**{k: c.get(k, "") for k in ("claim_id", "kind", "unit_key", "quote", "target")},
                           **{k: c.get(k) for k in ("action", "acted_by", "acted_at")}}
                          for c in json.loads(prior["claims_json"])]
                dropped = int(json.loads(prior["limits_json"]).get("dropped", 0))
                outcome = "reused"
            else:
                outcome = "extracted"
            checked = check_text(conn, org_id, product_id, section, row["text"], claims=claims,
                                 dropped=dropped, docs=docs, model=model, search=search)
            if checked["search_errors"]:
                # No row: rows are insert-only per (section, version, fingerprint), so a stored
                # not_checked row would stop the next run from searching again (VD8, VD7).
                failures.append(f"{section}: {'; '.join(checked['search_errors'])}")
                continue
            marked = json.loads(checked["claims_json"])
            limits = json.loads(checked["limits_json"])
            check_row = {
                "product_id": product_id, "baseline_section_id": row["id"], "arc42_section": section,
                "section_version": version, "docs_fingerprint": checked["docs_fingerprint"],
                "claims_json": checked["claims_json"], "limits_json": checked["limits_json"],
                "status": "done", "error": None,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
            monitoring_db.insert_section_claim_check(conn, org_id, check_row)
            out[section] = {"outcome": outcome, "claims": marked, "limits": limits,
                            "calls": model.usages[calls_before:]}
            if _flags(marked):
                out[section]["returned_signatures"] = return_flagged_signatures(conn, org_id, row, check_row)
        except Exception as exc:  # noqa: BLE001 - collected, raised after the loop (VD7)
            failures.append(f"{section}: {exc}")
