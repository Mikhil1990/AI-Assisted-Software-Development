"""Whole-repo critical-promise audit (phase-b/46, ADR 0171) — the deterministic half.

Makes no LLM call and touches no database. It holds the promise record, the parse that drops
every extraction output that does not name its document, claim and type (VD1), the per-type
checkers that answer "does the code keep it?" against a checkout (VD3), the capped candidate
set and the fingerprint over deterministic results only (VD3/VD4). What the model does —
extract promises, rank and explain the broken ones — lives in `agents/audit.py`; this module
is what decides, per ADR 0006, whether a promise is kept.

`MAX_CANDIDATES` is the narration call's cost ceiling: it never sees more broken promises than
this, so its input is bounded by construction.
"""

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from agent_core.context.codebase_map import CodebaseMap

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 20
MAX_FINDINGS = 10
PROMISE_TYPES = ("route", "table", "guard", "env_var")

_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next"}
_MAX_FILE_BYTES = 1_000_000
_MIGRATION_DIR_NAMES = {"migrations", "alembic", "versions"}


@dataclass(frozen=True)
class Promise:
    """One checkable claim a stored document makes. `id` is derived, never model-supplied,
    so the same claim is the same id on every run."""

    id: str
    document: str
    claim: str
    promise_type: str
    target: str


@dataclass(frozen=True)
class Verdict:
    """`kept is None` means unchecked — no rule could answer it (limits line only)."""

    promise: Promise
    kept: Optional[bool]
    anchor: Optional[str]


@dataclass(frozen=True)
class AuditResult:
    candidates: List[Verdict] = field(default_factory=list)
    unchecked: List[Verdict] = field(default_factory=list)
    fingerprint: str = ""


def document_path(document: str) -> str:
    """The file part of a `path#section` / `path:line` citation."""
    return re.split(r"[#:]", document, maxsplit=1)[0].strip()


def promise_id(document: str, promise_type: str, target: str) -> str:
    raw = "\x00".join([document_path(document), promise_type, target.strip()])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def parse_promises(raw: str, known_documents: Sequence[str]) -> Tuple[List[Promise], int]:
    """`(promises, dropped)` from an extraction reply. Drops, in code, every entry missing a
    document, a claim, a known type or a target — or naming a document that is not in the
    set the model was shown. A reply that is not a JSON list raises: it is a failed run."""
    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*\n(.*?)```\s*$", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    try:
        items = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"promise extraction reply is not JSON: {exc}") from exc
    if not isinstance(items, list):
        raise ValueError("promise extraction reply is not a JSON list")

    known = set(known_documents)
    promises: Dict[str, Promise] = {}
    dropped = 0
    for item in items:
        if not isinstance(item, dict):
            dropped += 1
            continue
        document = str(item.get("document") or "").strip()
        claim = str(item.get("claim") or "").strip()
        ptype = str(item.get("promise_type") or "").strip()
        target = str(item.get("target") or "").strip()
        if not (document and claim and target) or ptype not in PROMISE_TYPES \
                or document_path(document) not in known:
            logger.debug("dropping uncited/untyped promise: %r", item)
            dropped += 1
            continue
        pid = promise_id(document, ptype, target)
        promises.setdefault(pid, Promise(pid, document, claim, ptype, target))
    return sorted(promises.values(), key=lambda p: (document_path(p.document), p.id)), dropped


class CheckoutIndex:
    """Text of the checkout's files, read lazily and only from inside `root`. `read_paths`
    is what the run touched — the row-4.8 assertion (nothing outside the checkout)."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.read_paths: List[Path] = []
        self._files: Optional[Dict[str, str]] = None

    def files(self) -> Dict[str, str]:
        if self._files is None:
            self._files = {}
            for path in sorted(self.root.rglob("*")):
                rel = path.relative_to(self.root)
                if any(part in _SKIP_DIRS for part in rel.parts) or not path.is_file():
                    continue
                if path.stat().st_size > _MAX_FILE_BYTES:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                self.read_paths.append(path.resolve())
                self._files[rel.as_posix()] = text
        return self._files

    def has_file(self, rel: str) -> bool:
        target = (self.root / rel).resolve()
        return self.root in target.parents and target.is_file()


_PARAM_RE = re.compile(r"\{[^}]*\}|:[A-Za-z_]\w*")


def _route_key(route: str) -> str:
    return _PARAM_RE.sub("{}", route.strip()).rstrip("/") or "/"


def _check_route(p: Promise, cmap: CodebaseMap, index: CheckoutIndex) -> Verdict:
    endpoints = cmap.data.endpoints
    if not endpoints:
        return Verdict(p, None, None)
    parts = p.target.split(None, 1)
    method, path = (parts[0].upper(), parts[1]) if len(parts) == 2 and parts[0].isalpha() else (None, p.target)
    want = _route_key(path)
    for ep in endpoints:
        if _route_key(ep.route) == want and (method is None or ep.method.upper() == method):
            return Verdict(p, True, ep.handler_file or ep.route)
    return Verdict(p, False, want)


def _check_table(p: Promise, cmap: CodebaseMap, index: CheckoutIndex) -> Verdict:
    migrations = {
        rel: text for rel, text in index.files().items()
        if _MIGRATION_DIR_NAMES & set(Path(rel).parts[:-1])
    }
    if not migrations:
        return Verdict(p, None, None)
    pattern = re.compile(rf"\b{re.escape(p.target)}\b")
    for rel, text in migrations.items():
        if pattern.search(text):
            return Verdict(p, True, rel)
    return Verdict(p, False, p.target)


def _check_literal(p: Promise, cmap: CodebaseMap, index: CheckoutIndex) -> Verdict:
    for rel, text in index.files().items():
        if p.target in text:
            return Verdict(p, True, rel)
    return Verdict(p, False, p.target)


_CHECKERS = {"route": _check_route, "table": _check_table, "guard": _check_literal, "env_var": _check_literal}


def check_promise(p: Promise, cmap: CodebaseMap, index: CheckoutIndex) -> Verdict:
    return _CHECKERS[p.promise_type](p, cmap, index)


def _fingerprint(verdicts: List[Verdict]) -> str:
    """Hash over every deterministic verdict, never the narrative — 'nothing changed' is a
    computable claim."""
    payload = json.dumps(
        [{"id": v.promise.id, "kept": v.kept, "anchor": v.anchor} for v in verdicts],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_deterministic_pass(
    promises: Sequence[Promise],
    codebase_map: CodebaseMap,
    index: CheckoutIndex,
    max_candidates: int = MAX_CANDIDATES,
) -> AuditResult:
    verdicts = sorted(
        (check_promise(p, codebase_map, index) for p in promises),
        key=lambda v: (document_path(v.promise.document), v.promise.id),
    )
    broken = [v for v in verdicts if v.kept is False][:max_candidates]
    unchecked = [v for v in verdicts if v.kept is None]
    return AuditResult(candidates=broken, unchecked=unchecked, fingerprint=_fingerprint(verdicts))
