"""What a planning run reads (ADR 0238, spec phase-b/87 VD1–VD7) — the one loader and the
one render every planning run uses (`plan` full/analysis/design and `level-2`), and that
Claude Code's `plan-context`/`context` reuse, so there is no second slicer.

`load_run_inputs` fetches the runtime-context bundle once, by the same transport switch
`_run_feature_planning`'s `_submit` uses, and writes the repo profile and the dossier's
session digest into the run's tree before Product Understanding runs. `render_run_inputs`
turns the bundle into the prompt slots, under the caps, and the context manifest that is
stored on the `feature_spec` packet. The caps live here and only here (VD5).
"""
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

# VD5 — characters. Repo docs count page bodies only.
CAPS = {
    "repo_profile": 16_000,
    "repo_docs": 24_000,
    "brief": 6_000,
    "intake_answers": 6_000,
    "learnings": 6_000,
    "session_digests": 8_000,
    "build_commands": 12_000,
}
CUT_MARK = "… (cut at the cap)"

NOT_LOADED_NO_CONNECTION = "none: no repo connection — not loaded"
NOT_LOADED_NO_REQUEST = "none: no request — not loaded"


class RunInputsError(Exception):
    """The bundle could not be read (VD8). The run fails loudly; there is no fallback to
    planning without it."""


@dataclass
class RunInputs:
    bundle: dict
    source: str  # "hosted_db" | "api"
    code_files: List[str] = field(default_factory=list)


def platform_pat() -> Optional[str]:
    """The one transport switch (ADR 0152 §3/§4, ADR 0153 §4): a PAT on a developer's
    machine means "over HTTP"; a hosted worker (marked, and holding only the platform's
    internal admission credential) or a bare local run means "this process's database"."""
    if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") == "1":
        return None
    return os.environ.get("AGENT_PLATFORM_PAT")


def load_run_inputs(
    org_id: Optional[str],
    repo_connection_id: str,
    dossier_id: Optional[str],
    repo_root: Path,
    *,
    phase: str,
) -> RunInputs:
    """Fetch the bundle (VD1), write the capped profile and the dossier's digest into
    `repo_root` (VD3), and return the bundle, its source, and the brief's `touches` paths
    that exist under `repo_root` (VD5). Raises `RunInputsError` when the fetch fails."""
    pat = platform_pat()
    try:
        if pat:
            from agent_core import hosted_client

            bundle = hosted_client.get_runtime_context(
                repo_connection_id, dossier_id, api_url=hosted_client.resolve_api_url(), pat=pat,
            )
            source = "api"
        else:
            from agent_monitoring import db as monitoring_db
            from agent_monitoring.runtime_context import build_runtime_context

            conn = monitoring_db.get_connection()
            try:
                bundle = build_runtime_context(conn, org_id, repo_connection_id, dossier_id=dossier_id)
            finally:
                conn.close()
            source = "hosted_db"
    except Exception as exc:  # noqa: BLE001 - RuntimeContextNotFound, HostedClientError, any DB error
        raise RunInputsError(str(exc) or exc.__class__.__name__) from exc

    profile_text, _ = _capped_profile(bundle)
    if profile_text:
        from agent_core.cli.native import _materialize_repo_profile

        _materialize_repo_profile(repo_root, profile_text)

    # VD3: for Product Understanding's own reader only — the prompt gets the digest
    # through the `{{SESSION_DIGESTS}}` slot (Review Note 1). `repo_root` may be a
    # developer's own `--repo-path` checkout, so this writes the dossier's digests and
    # never removes another file there (`prune=False`).
    digests = (bundle.get("dossier") or {}).get("session_digests") or []
    if digests:
        from agent_core.context.docs_bridge import materialize_session_digests

        materialize_session_digests(repo_root, [
            {"id": d["session_id"], "digest_markdown": d["digest_markdown"], "expires_at": d.get("expires_at")}
            for d in digests
        ], prune=False)

    return RunInputs(bundle=bundle, source=source, code_files=_touches_files(bundle, repo_root))


def _touches_files(bundle: dict, repo_root: Path) -> List[str]:
    """VD5 / contract C2a: the files the brief points at, kept where the path is a file in
    `repo_root`. Intake writes `touches` as `{block_keys, seam_keys, repos, note}`, so the
    files are the realization paths of the bundle's `blocks` named by `touches.block_keys`.
    A realization that is a folder yields the files git tracks under it. A list (or
    comma-separated string) of paths still works. Any other shape names no files."""
    brief = (bundle.get("dossier") or {}).get("feature_brief") or {}
    touches = brief.get("touches")
    if isinstance(touches, dict):
        keys = {k for k in (touches.get("block_keys") or []) if isinstance(k, str)}
        paths = [
            r.get("path")
            for b in bundle.get("blocks") or []
            if b.get("block_key") in keys
            for r in b.get("realizations") or []
        ]
    elif isinstance(touches, str):
        paths = [t.strip() for t in touches.split(",")]
    elif isinstance(touches, list):
        paths = touches
    else:
        return []
    out: List[str] = []
    for path in paths:
        if not isinstance(path, str) or not path:
            continue
        # A realization is often a folder ("backend", "android") — the code to read is the
        # files git tracks under it, so ignored/build output never counts (ADR 0245).
        found = _tracked_files(repo_root, path) if (repo_root / path).is_dir() else [path] if (repo_root / path).is_file() else []
        out.extend(f for f in found if f not in out)
    return out


def _tracked_files(repo_root: Path, folder: str) -> List[str]:
    try:
        done = subprocess.run(
            ["git", "ls-files", "-z", "--", folder], cwd=repo_root, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [f for f in done.stdout.split("\0") if f] if done.returncode == 0 else []


def _capped_profile(bundle: Optional[dict]) -> Tuple[str, int]:
    """The profile text as it enters the run (capped), and its full length."""
    profile = ((bundle or {}).get("repo") or {}).get("repo_profile") or ""
    kept, _, _ = _cap_items([profile], CAPS["repo_profile"]) if profile else ([], 0, [])
    return ("".join(kept), len(profile))


def _cap_items(items: List[str], cap: int, *, sizes: Optional[List[int]] = None) -> Tuple[List[str], int, List[int]]:
    """VD5 trimming: whole items in order while they fit; the item that crosses the cap is
    cut at it and ends with `CUT_MARK`; later items are left out. `sizes` lets a caller
    count only part of an item (repo docs count bodies, not their headings) — then each
    item is `(head, body)` joined by the caller and only the body is cut. Returns the kept
    texts, the characters kept (counted the way the cap counts), and the left-out indices."""
    kept: List[str] = []
    used = 0
    left_out: List[int] = []
    for i, item in enumerate(items):
        size = len(item) if sizes is None else sizes[i]
        if used >= cap:
            left_out.append(i)
            continue
        if used + size <= cap:
            kept.append(item)
            used += size
            continue
        room = cap - used
        cut_at = len(item) - size + room  # cut the counted part only
        kept.append(item[:cut_at] + "\n" + CUT_MARK)
        used = cap
    return kept, used, left_out


def _remainders(items: List[str], cap: int, key: str, *, sizes: Optional[List[int]] = None) -> List[dict]:
    """What `_cap_items` leaves out, for the reading pass (ADR 0247, ADR 0244 §7 — split,
    never cut): the tail of the item that crossed the cap and every later item, whole.
    Same walk as `_cap_items`, so the two always agree on where the line falls."""
    out: List[dict] = []
    used = 0
    for i, item in enumerate(items):
        size = len(item) if sizes is None else sizes[i]
        if used >= cap:
            out.append({"key": key, "text": item})
            continue
        if used + size <= cap:
            used += size
            continue
        cut_at = len(item) - size + (cap - used)
        out.append({"key": key, "text": "(continues from the previous text)\n" + item[cut_at:]})
        used = cap
    return out


def _row(key: str, label: str, *, count: int = 0, chars_kept: Optional[int] = None,
         chars_total: Optional[int] = None, version=None, reason: Optional[str] = None,
         source: Optional[str] = None) -> dict:
    if reason:
        state = "none"
    elif chars_total is not None and chars_kept is not None and chars_kept < chars_total:
        state = "trimmed"
    else:
        state = "included"
    row = {
        "key": key, "label": label, "state": state, "count": count,
        "chars_kept": chars_kept, "chars_total": chars_total, "version": version, "reason": reason,
    }
    if source:
        row["source"] = source
    return row


def _count_answer_lines(text: str) -> int:
    return sum(1 for line in text.splitlines() if "] Q: " in line)


def _count_learning_blocks(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.startswith("event: "))


def render_run_inputs(
    bundle: Optional[dict],
    *,
    phase: str,
    source: Optional[str],
    answers_file_text: Optional[str] = None,
    learnings_file_text: Optional[str] = None,
    code_files=(),
) -> Tuple[dict, dict]:
    """The prompt slots (VD4) and the context manifest (VD7). `bundle` is `None` when the
    run has no repo connection — nothing was fetched. An argv answers/learnings file wins
    over the bundle's same field, which is then not rendered (VD6)."""
    from agent_core.agents.qa_engineering import _render_brief
    from agent_monitoring.answer_lines import _append_answer_lines, dossier_learning_block

    slots: dict = {}
    rows: List[dict] = []
    overflow: List[dict] = []  # ADR 0247: text past a cap, read in a separate pass — never dropped
    dossier = (bundle or {}).get("dossier")
    # VD1 / N1: the four request rows say "no request" whenever there is no dossier half
    # (no connection, or a connection without a request); the two repo rows say
    # "no repo connection" only when nothing was fetched.
    no_dossier_reason = NOT_LOADED_NO_REQUEST

    # --- brief
    brief = (dossier or {}).get("feature_brief")
    if dossier is None:
        rows.append(_row("brief", "brief", reason=no_dossier_reason))
    elif not brief:
        rows.append(_row("brief", "brief", reason="none: no brief drafted yet"))
    else:
        text = _render_brief(brief)
        kept, chars, _ = _cap_items([text], CAPS["brief"])
        overflow += _remainders([text], CAPS["brief"], "brief")
        slots["FEATURE_BRIEF"] = "".join(kept)
        rows.append(_row("brief", "brief", count=1, chars_kept=chars, chars_total=len(text),
                         version=brief.get("version")))

    # --- intake answers
    if answers_file_text is not None:
        items = [b for b in answers_file_text.split("\n\n") if b.strip()]
        kept, chars, _ = _cap_items(items, CAPS["intake_answers"])
        overflow += _remainders(items, CAPS["intake_answers"], "intake_answers")
        slots["CLARIFYING_ANSWERS"] = "\n\n".join(kept)
        rows.append(_row("intake_answers", "intake answers", count=_count_answer_lines(answers_file_text),
                         chars_kept=chars, chars_total=sum(len(i) for i in items), source="replay file"))
    elif dossier is None:
        rows.append(_row("intake_answers", "intake answers", reason=no_dossier_reason))
    elif not dossier.get("intake_answers"):
        rows.append(_row("intake_answers", "intake answers", reason="none: no answered questions on this request"))
    else:
        items = []
        for a in dossier["intake_answers"]:
            lines: List[str] = []
            _append_answer_lines(lines, {"id": a["approval_id"], "persona": a.get("persona"),
                                         "resolved_by": a.get("resolved_by")},
                                 {"questions": a["questions"], "answers": a["answers"],
                                  "answer_sources": a.get("answer_sources")})
            items.append("\n".join(lines).strip())
        kept, chars, _ = _cap_items(items, CAPS["intake_answers"])
        overflow += _remainders(items, CAPS["intake_answers"], "intake_answers")
        slots["CLARIFYING_ANSWERS"] = "\n\n".join(kept)
        rows.append(_row("intake_answers", "intake answers",
                         count=sum(len(a["questions"]) for a in dossier["intake_answers"]),
                         chars_kept=chars, chars_total=sum(len(i) for i in items)))

    # --- learnings (newest first)
    if learnings_file_text is not None:
        import re

        items = [b for b in re.split(r"(?m)^(?=---\nevent: )", learnings_file_text) if b.strip()]
        kept, chars, _ = _cap_items(items, CAPS["learnings"])
        overflow += _remainders(items, CAPS["learnings"], "learnings")
        slots["DOSSIER_LEARNINGS"] = "\n".join(kept)
        rows.append(_row("learnings", "learnings", count=_count_learning_blocks(learnings_file_text),
                         chars_kept=chars, chars_total=sum(len(i) for i in items), source="replay file"))
    elif dossier is None:
        rows.append(_row("learnings", "learnings", reason=no_dossier_reason))
    elif not dossier.get("dossier_learnings"):
        rows.append(_row("learnings", "learnings", reason="none: no learnings on this request"))
    else:
        items = [dossier_learning_block(e) for e in dossier["dossier_learnings"]]
        kept, chars, _ = _cap_items(items, CAPS["learnings"])
        overflow += _remainders(items, CAPS["learnings"], "learnings")
        slots["DOSSIER_LEARNINGS"] = "\n".join(kept)
        rows.append(_row("learnings", "learnings", count=len(items),
                         chars_kept=chars, chars_total=sum(len(i) for i in items)))

    # --- session digests (newest first; an expired digest never reaches the prompt, ADR 0049)
    from agent_core.context.docs_bridge import digest_expired

    live_digests = [d for d in (dossier or {}).get("session_digests") or [] if not digest_expired(d.get("expires_at"))]
    if dossier is None:
        rows.append(_row("session_digests", "session digests", reason=no_dossier_reason))
    elif not live_digests:
        rows.append(_row("session_digests", "session digests", reason="none: no sessions on this request"))
    else:
        items = [f"### Session {d['session_id']}\n\n{d['digest_markdown']}" for d in live_digests]
        kept, chars, _ = _cap_items(items, CAPS["session_digests"])
        overflow += _remainders(items, CAPS["session_digests"], "session_digests")
        slots["SESSION_DIGESTS"] = "\n\n".join(kept)
        rows.append(_row("session_digests", "session digests", count=len(items),
                         chars_kept=chars, chars_total=sum(len(i) for i in items)))

    # --- repo docs (bodies count against the cap; pages in page_key order)
    pages = (bundle or {}).get("repo_docs")
    if bundle is None:
        rows.append(_row("repo_docs", "repo docs", reason=NOT_LOADED_NO_CONNECTION))
    elif not pages:
        rows.append(_row("repo_docs", "repo docs", reason="none: not generated yet"))
    else:
        items = [f"### {p['title']} (`{p['page_key']}`, v{p['version']})\n\n{p['body_md']}" for p in pages]
        sizes = [len(p["body_md"]) for p in pages]
        kept, chars, left_out = _cap_items(items, CAPS["repo_docs"], sizes=sizes)
        overflow += _remainders(items, CAPS["repo_docs"], "repo_docs", sizes=sizes)
        text = "\n\n".join(kept)
        if left_out:
            text += "\n\nOther pages (not in the text above; read in a separate pass, notes follow in the prompt):\n" + "\n".join(
                f"- {pages[i]['title']} (`{pages[i]['page_key']}`)" for i in left_out
            )
        slots["REPO_DOCS"] = text
        slots["REPO_DOCS_PAGES"] = [p["page_key"] for i, p in enumerate(pages) if i not in left_out]
        rows.append(_row("repo_docs", "repo docs", count=len(pages) - len(left_out),
                         chars_kept=chars, chars_total=sum(sizes)))

    # --- build and test commands (ADR 0247): the repo's own named docs, verbatim
    commands = (bundle or {}).get("build_commands")
    if bundle is None:
        rows.append(_row("build_commands", "build and test commands", reason=NOT_LOADED_NO_CONNECTION))
    elif not commands:
        rows.append(_row("build_commands", "build and test commands", reason="none: no CLAUDE.md or AGENTS.md mirrored"))
    else:
        items = [f"### `{c['file_path']}`\n\n{c['text']}" for c in commands]
        kept, chars, _ = _cap_items(items, CAPS["build_commands"])
        overflow += _remainders(items, CAPS["build_commands"], "build_commands")
        slots["BUILD_COMMANDS"] = "\n\n".join(kept)
        rows.append(_row("build_commands", "build and test commands", count=len(commands),
                         chars_kept=chars, chars_total=sum(len(i) for i in items)))

    # --- the security reviewer's constraints and the UX designer's intent (ADR 0247, D5)
    conditions = (dossier or {}).get("gate_conditions") or {}
    constraints = conditions.get("constraints") or []
    ux_intent = conditions.get("ux_intent") or []
    if dossier is None:
        rows.append(_row("gate_conditions", "security and UX conditions", reason=no_dossier_reason))
    elif not constraints and not ux_intent:
        rows.append(_row("gate_conditions", "security and UX conditions", reason="none: none drafted on this request"))
    else:
        lines: List[str] = []
        if constraints:
            lines += ["### Security constraints (the security reviewer signs these)"] + [
                f"- {c.get('constraint')} — source: {c.get('source')}" for c in constraints
            ]
        if ux_intent:
            lines += ["", "### UX intent (the UX designer signs this)"] + [
                f"- {u.get('intent')} — source: {u.get('source')}" for u in ux_intent
            ]
        slots["GATE_CONDITIONS"] = "\n".join(lines).strip()
        slots["GATE_CONDITIONS_ROWS"] = {"constraints": constraints, "ux_intent": ux_intent}
        rows.append(_row("gate_conditions", "security and UX conditions", count=len(constraints) + len(ux_intent),
                         chars_kept=len(slots["GATE_CONDITIONS"]), chars_total=len(slots["GATE_CONDITIONS"])))

    # --- repo profile (written into the tree by the loader, capped the same way)
    if bundle is None:
        rows.append(_row("repo_profile", "repo profile", reason=NOT_LOADED_NO_CONNECTION))
    else:
        profile_text, profile_total = _capped_profile(bundle)
        if not profile_text:
            rows.append(_row("repo_profile", "repo profile", reason="none: repo not onboarded"))
        else:
            kept_chars = min(profile_total, CAPS["repo_profile"])
            # ADR 0248 §2: the rest of the profile goes to the reading pass, like every other cap.
            overflow += _remainders([bundle["repo"]["repo_profile"]], CAPS["repo_profile"], "repo_profile")
            rows.append(_row("repo_profile", "repo profile", count=1, chars_kept=kept_chars,
                             chars_total=profile_total,
                             version=(bundle.get("repo") or {}).get("repo_profile_version")))

    # --- code facts (Product Understanding's render, scoped by these files; its cap is ADR 0121's)
    code_files = list(code_files)
    if code_files:
        rows.append(_row("code_facts", "code facts", count=len(code_files)))
    else:
        rows.append(_row("code_facts", "code facts", reason="none: the brief names no part with tracked files in this repo"))

    slots["OVERFLOW"] = overflow
    manifest = {
        "phase": phase,
        "source": source,
        "context_version": (bundle or {}).get("context_version"),
        "inputs": rows,
    }
    return slots, manifest


# --- spec phase-b/96 (ADR 0261): a planning run reads the repo-docs pages chosen for the
# request, whole. `render_run_inputs` above is not edited for this (VD13 — `plan-context`
# reads it); level-2, Design and a local `plan` apply the choice after it.
REPO_DOCS_SLOT_CHARS = 100_000  # VD5 — page bodies, counted as CAPS["repo_docs"] counts
CHOICE_ORDER = ("fixed", "block", "link", "picker", "plan asked")  # VD8 fill order
_FIXED_PAGE_KEYS = ("overview", "entry-points", "contracts", "decisions")


def _is_request_page(page_key: str) -> bool:
    return page_key.startswith("decisions/request-")


def repo_docs_toc_pages(bundle: Optional[dict]) -> dict:
    """VD1/VD15: every page of every repo in the table of contents, keyed `<repo>:<page_key>`,
    in table order, with its body — the own repo's from `repo_docs`, the others' from the toc."""
    own_id = ((bundle or {}).get("repo") or {}).get("id")
    own_bodies = {p["page_key"]: p["body_md"] for p in (bundle or {}).get("repo_docs") or []}
    pages: dict = {}
    for entry in (bundle or {}).get("repo_docs_toc") or []:
        own = entry["repo_connection_id"] == own_id
        for page in entry["pages"]:
            body = own_bodies.get(page["page_key"], "") if own else page.get("body_md") or ""
            pages[f"{entry['repo']}:{page['page_key']}"] = {**page, "repo": entry["repo"], "own": own, "body_md": body}
    return pages


def repo_docs_toc_lines(bundle: Optional[dict], marks: Optional[dict] = None) -> List[str]:
    """VD4: one line per page, own repo first; a chosen page's line ends with its reason."""
    marks = marks or {}
    lines = []
    for key, p in repo_docs_toc_pages(bundle).items():
        summary = " ".join((p.get("summary") or "").split()) or "(no summary)"
        line = f"- `{key}` — {p['kind']} — {p['title']} — {p.get('folder_path') or '-'} — {summary}"
        lines.append(line + (f" [chosen: {marks[key]}]" if key in marks else ""))
    return lines


def rule_choice(bundle: Optional[dict]) -> List[Tuple[str, str]]:
    """VD3: `[(key, reason)]` — the fixed pages of the own repo and of the brief's
    `touches.repos`; the folder pages under the realization paths of `touches.block_keys`;
    then one link step from those pages. A `decisions/request-*` page is never fixed, and
    the link step never starts from or adds one."""
    pages = repo_docs_toc_pages(bundle)
    touches = (((bundle or {}).get("dossier") or {}).get("feature_brief") or {}).get("touches")
    touches = touches if isinstance(touches, dict) else {}
    repos = {p["repo"] for p in pages.values() if p["own"]}
    repos |= {r for r in touches.get("repos") or [] if isinstance(r, str)}
    chosen: dict = {}
    for key, p in pages.items():
        if p["repo"] in repos and (p["page_key"] in _FIXED_PAGE_KEYS or p["page_key"].startswith("contracts/")):
            chosen.setdefault(key, "fixed")
    block_keys = {k for k in touches.get("block_keys") or [] if isinstance(k, str)}
    paths = [
        (entry["repo"], r["path"].strip("/"))
        for entry in (bundle or {}).get("repo_docs_toc") or []
        for r in entry.get("realizations") or []
        if r["block_key"] in block_keys and r["path"].strip("/")
    ]
    for key, p in pages.items():
        folder = (p.get("folder_path") or "").strip("/")
        if p["kind"] == "folder" and folder and any(
            repo == p["repo"] and (folder == path or folder.startswith(path + "/")) for repo, path in paths
        ):
            chosen.setdefault(key, "block")
    for key in list(chosen):
        if _is_request_page(pages[key]["page_key"]):
            continue
        for target in pages[key].get("links_to") or []:
            if target in pages and not _is_request_page(pages[target]["page_key"]):
                chosen.setdefault(target, "link")
    return list(chosen.items())


def apply_repo_docs_choice(
    slots: dict,
    manifest: dict,
    bundle: Optional[dict],
    chosen: List[Tuple[str, str]],
    skipped: List[str],
    gone=(),
    ignored_asks=(),
    *,
    pick_calls: int = 0,
    plan_calls: int = 1,
) -> None:
    """VD8/VD12/VD13: fill `REPO_DOCS` with the chosen pages, whole, in reason order then key,
    up to `REPO_DOCS_SLOT_CHARS` of bodies. A page that does not fit is never cut: it goes
    whole to the reading pass (`OVERFLOW`, key `repo_docs`), and later pages are still tried.
    Replaces the render's repo-docs slot, overflow items and manifest row in place."""
    pages = repo_docs_toc_pages(bundle)
    rank = {reason: i for i, reason in enumerate(CHOICE_ORDER)}
    ordered = sorted(chosen, key=lambda kr: (rank.get(kr[1], len(rank)), kr[0]))
    overflow = [o for o in slots.get("OVERFLOW") or [] if o["key"] != "repo_docs"]
    kept: List[str] = []
    left_out: List[str] = []
    used = 0
    for key, _ in ordered:
        p = pages[key]
        text = f"### {p['title']} (`{key}`, v{p['version']})\n\n{p['body_md']}"
        if used + len(p["body_md"]) <= REPO_DOCS_SLOT_CHARS:
            kept.append(text)
            used += len(p["body_md"])
        else:
            left_out.append(key)
            overflow.append({"key": "repo_docs", "text": text})
    text = "\n\n".join(kept)
    if left_out:
        text += "\n\nOther chosen pages (not in the text above; read in a separate pass, notes follow in the prompt):\n" + "\n".join(
            f"- {pages[k]['title']} (`{k}`)" for k in left_out
        )
    toc_text = "\n".join(repo_docs_toc_lines(bundle, dict(ordered)))
    slots["REPO_DOCS"] = text
    slots["REPO_DOCS_PAGES"] = [k for k, _ in ordered if k not in left_out]
    slots["REPO_DOCS_TOC"] = toc_text
    slots["OVERFLOW"] = overflow

    row = _row("repo_docs", "repo docs", count=len(ordered), chars_kept=used,
               chars_total=sum(len(p["body_md"]) for p in pages.values()))
    row["state"] = "included"  # the pages left out were not chosen, not trimmed
    row.update({
        # VD8: the characters sent to the pass — the pages left out, whole, with their headings,
        # joined the way the pass joins them.
        "pass_chars": len("\n\n".join(o["text"] for o in overflow if o["key"] == "repo_docs")),
        "chosen": [{"key": k, "reason": r} for k, r in ordered],
        "skipped": list(skipped),
        "gone": list(gone),
        "ignored_asks": list(ignored_asks),
        "toc_chars": len(toc_text),
        "pick_calls": pick_calls,
        "plan_calls": plan_calls,
    })
    rows = manifest.setdefault("inputs", [])
    for i, existing in enumerate(rows):
        if existing.get("key") == "repo_docs":
            rows[i] = row
            break
    else:
        rows.append(row)
