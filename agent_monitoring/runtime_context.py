"""`GET /api/runtime/context`'s server-side compose (unit R19, ADR 0152 §1, spec
phase-d/30 `tasks/06`) — one read joining reads that already exist, so a developer
does not stitch together nine round trips. Composes existing `db.`/`_helpers.`
functions; the one join with no `db.` function of its own is called out below.

ADR 0238 (spec phase-b/87 VD2): every planning run reads this same bundle, which also
carries the connection's `repo_docs` and, under `dossier`, `session_digests`,
`intake_answers` and `dossier_learnings` — full data; the caps live in the run's loader
(`agent_core/cli/run_inputs.py`), never here.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Optional

from agent_monitoring import db, packet_types
from agent_monitoring.api._helpers import (
    SECTION_ACCOUNTABLE_PERSONA,
    _compose_feature_brief_log,
    _handoff_view,
    dossier_required_personas,
    required_packet_types_for_personas,
    split_dossier_claims,
)

# The full arc42 section roster (`_helpers.SECTION_ACCOUNTABLE_PERSONA`'s keys) — reused
# rather than re-listed, so `absent` never drifts from the one place that already
# enumerates every section number.
ARC42_SECTION_NUMBERS = tuple(sorted(SECTION_ACCOUNTABLE_PERSONA.keys()))


class RuntimeContextNotFound(Exception):
    """An unknown or other-org repo connection or dossier (ADR 0152 §1). The route
    turns this into a bare `404` — never a `403` that would tell an other-org caller
    the id exists at all."""


def _context_version(items: list) -> str:
    """VD12: `"sha256:" + sha256(json.dumps(sorted(items), separators=(",", ":")))`,
    each item `[kind, key, version_or_hash]`. Sorting here (not just in the response
    lists) is what makes two calls over an unchanged bundle hash identically
    regardless of dict/db iteration order."""
    canonical = json.dumps(sorted(items), separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_runtime_context(
    conn, org_id: str, repo_connection_id: str, dossier_id: Optional[str] = None
) -> dict:
    """ADR 0152 §1's bundle: `repo`, `repo_docs`, `product` (with `absent`), `blocks`,
    optional `dossier` (with `session_digests`, `intake_answers`, `dossier_learnings`,
    ADR 0238), and `context_version`. Raises `RuntimeContextNotFound` for an unknown or
    other-org `repo_connection_id` / `dossier_id`.

    Never includes `work_kind` (ADR 0107 §4), the docs mirror (ADR 0247 admits only the
    named `build_commands` pages below), compiled skills, or the **section** digest (ADR 0152 §1, ADR 0238) — the dossier row's `work_kind` column is
    never read into any value placed in the response. The session digests it does carry
    are the dossier's own `sessions` rows, a different object.
    """
    repo_row = db.get_repo_connection(conn, org_id, repo_connection_id)
    if repo_row is None:
        raise RuntimeContextNotFound(f"repo connection {repo_connection_id!r} not found")

    repo_profile = db.get_repo_connection_repo_profile(conn, org_id, repo_connection_id) or {}
    repo = {
        "id": repo_connection_id,
        "remote_url": repo_row.get("remote_url"),
        "repo_profile": repo_profile.get("repo_profile") or "",
        "repo_profile_version": repo_profile.get("repo_profile_version"),
    }

    # One product profile per org (ADR 0077, org ≡ tenant ADR 0067) — the same
    # get-or-create the existing `POST /api/orgs/{id}/product-profile` route uses, so a
    # repo connection onboarded before the product profile was touched still resolves.
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    org_row = db.get_org(conn, org_id)
    product_row = db.get_or_create_org_product_profile(
        conn, org_id,
        name=(org_row or {}).get("name") or "Product",
        ontology_version=CURRENT_ONTOLOGY_VERSION,
    )
    product_id = product_row["id"]

    baseline_rows = db.get_baseline_sections(conn, org_id, product_id)
    present_sections = {r["arc42_section"]: r for r in baseline_rows}
    sections = sorted(
        (
            {
                "arc42_section": num,
                "text": row["text"],
                "status": row["status"],
                "version": row["version"],
            }
            for num, row in present_sections.items()
        ),
        key=lambda s: s["arc42_section"],
    )
    absent = sorted(n for n in ARC42_SECTION_NUMBERS if n not in present_sections)
    product = {"id": product_id, "sections": sections, "absent": absent}

    blocks_rows = db.list_product_blocks(conn, org_id, product_id)
    block_updated_at = {b["block_key"]: b.get("updated_at") for b in blocks_rows}
    seams_rows = db.list_seams_with_consumers(conn, org_id, product_id)

    # No `db.` function filters `block_realizations` by `repo_connection_id` (the
    # existing `/api/products/{id}/realizations` route reads the whole product-scoped
    # list and lets the SPA group it) — filtered here in Python over
    # `db.list_block_realizations`'s full result rather than a new query.
    all_realizations = db.list_block_realizations(conn, org_id, product_id)
    this_repo_realizations = [
        r for r in all_realizations if r["repo_connection_id"] == repo_connection_id
    ]
    realized_keys = sorted({r["block_key"] for r in this_repo_realizations})

    blocks = []
    for block in blocks_rows:
        if block["block_key"] not in realized_keys:
            continue
        provides = sorted(
            (s for s in seams_rows if s.get("provider_block_key") == block["block_key"]),
            key=lambda s: s["seam_key"],
        )
        consumes = sorted(
            (
                s for s in seams_rows
                if any(c["consumer_block_key"] == block["block_key"] for c in s.get("consumers", []))
            ),
            key=lambda s: s["seam_key"],
        )
        realizations = sorted(
            (r for r in this_repo_realizations if r["block_key"] == block["block_key"]),
            key=lambda r: r["path"],
        )
        blocks.append({
            "block_key": block["block_key"],
            "name": block["name"],
            "purpose": block["purpose"],
            "kind": block["kind"],
            "owner_persona": block.get("owner_persona"),
            "realizations": [{"path": r["path"], "source": r["source"]} for r in realizations],
            "provides": provides,
            "consumes": consumes,
        })
    blocks.sort(key=lambda b: b["block_key"])

    # ADR 0238 (VD2): the connection's repo-docs set, every page in `page_key` order with
    # its body — uncapped here; `[]` for a connection with no pages yet.
    repo_docs = []
    for page in db.list_repo_docs_pages(conn, org_id, repo_connection_id):
        full = db.get_repo_docs_page(conn, org_id, repo_connection_id, page["page_key"]) or {}
        repo_docs.append({
            "page_key": page["page_key"],
            "title": page["title"],
            "version": page["version"],
            "content_hash": page["content_hash"],
            "status": page["status"],
            "body_md": full.get("body_md") or "",
        })

    result: dict = {"repo": repo, "product": product, "blocks": blocks, "repo_docs": repo_docs}

    # ADR 0247 (P8): the repo's real build/test commands live in the mirrored docs, which the
    # bundle otherwise excludes. Only the named pages ride: the root CLAUDE.md / AGENTS.md and
    # the mirrored pages those name by path. Pages are verbatim; the loader splits, never cuts.
    result["build_commands"] = _build_command_pages(conn, org_id, repo_connection_id)

    # ADR 0261 §2 (spec phase-b/96 VD15): the table of contents of every repo of the product.
    # Not in `version_items` — `context_version` and `plan-context` stay as they were (VD13).
    result["repo_docs_toc"] = _repo_docs_toc(conn, org_id, repo_connection_id, all_realizations)

    version_items: list = [["repo_profile", repo_connection_id, repo["repo_profile_version"]]]
    for p in repo_docs:
        version_items.append(["repo_docs_page", p["page_key"], p["version"]])
    for pg in result["build_commands"]:
        version_items.append(["build_command_page", pg["file_path"], pg["content_hash"]])
    for s in sections:
        version_items.append(["baseline_section", s["arc42_section"], s["version"]])
    for b in blocks:
        version_items.append(["block", b["block_key"], block_updated_at.get(b["block_key"])])
    for r in this_repo_realizations:
        version_items.append(
            ["realization", f"{r['block_key']}:{r['path']}", r.get("updated_at")]
        )
    included_seam_keys = sorted({
        s["seam_key"] for b in blocks for s in (b["provides"] + b["consumes"])
    })
    seams_by_key = {s["seam_key"]: s for s in seams_rows}
    for seam_key in included_seam_keys:
        version_items.append(["seam", seam_key, seams_by_key[seam_key].get("updated_at")])

    if dossier_id is not None:
        dossier_row = db.get_dossier(conn, org_id, dossier_id)
        if dossier_row is None:
            raise RuntimeContextNotFound(f"dossier {dossier_id!r} not found")

        dossier_status = json.loads(dossier_row["sections_json"] or "{}")
        dossier_sections = [
            {
                "arc42_section": num,
                "status": status,
                "text": present_sections[num]["text"] if num in present_sections else None,
            }
            for num, status in sorted(dossier_status.items())
        ]

        ratified = dossier_required_personas(dossier_row)["ratified"]
        if ratified is None:
            required_state = "no_ratified_set"
            required_entries: list = []
        elif not ratified:
            required_state = "empty_ratified_set"
            required_entries = []
        else:
            required_state = "ratified"
            claims = json.loads(dossier_row["claims_json"] or "{}")
            required_entries = []
            for ptype in required_packet_types_for_personas(ratified):
                spec = packet_types.PACKET_TYPES[ptype]
                rows = db.list_packets(
                    conn, org_id, subject_type=spec.subject_type, subject_id=dossier_id, type=ptype,
                )
                persona = spec.producer_persona_or_agent
                required_entries.append({
                    "type": ptype,
                    "owing_persona": persona,
                    "assignee": claims.get(persona),
                    "packet": rows[-1] if rows else None,
                })

        handoff_packets = db.list_packets(
            conn, org_id, subject_type="dossier", subject_id=dossier_id,
            type="repo_handoff", repo_connection_id=repo_connection_id,
        )
        handoff = _handoff_view(handoff_packets[0]) if handoff_packets else None

        # unit U15 (ADR 0196 §3): the brief rides the bundle verbatim, never re-derived —
        # the same row `GET /api/dossiers/{id}` reads. `None` when intake has not drafted
        # one yet. The composed log joins the same three sources that route reads.
        feature_brief = db.get_dossier_feature_brief(conn, org_id, dossier_id)

        # ADR 0238 (VD2): the dossier's own session digest (ADR 0049) — not the section
        # digest, which stays out of the bundle (ADR 0152 §1).
        session = db.get_session_by_dossier_id(conn, org_id, dossier_id)
        session_digests = (
            [{
                "session_id": session["id"],
                "digest_markdown": session["digest_markdown"],
                "reviewed_at": session.get("reviewed_at"),
                "expires_at": session.get("expires_at"),
            }]
            if session is not None and session.get("digest_markdown")
            else []
        )

        # ADR 0238 (VD2): the same answered set a planning replay's `--clarifying-answers`
        # file holds — `_helpers._maybe_resume_planning`'s filter, oldest first.
        intake_answers = []
        for a in sorted(
            db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id),
            key=lambda r: r["created_at"],
        ):
            if a["status"] not in ("approved", "rejected") or a.get("decision") == "kill":
                continue
            payload = json.loads(a["patch_data"] or "{}")
            if not payload.get("answers") or payload.get("resolved_via"):
                continue
            intake_answers.append({
                "approval_id": a["id"],
                "persona": a.get("persona"),
                "stage": payload.get("stage"),
                "questions": payload.get("questions") or [],
                "answers": payload["answers"],
                # spec phase-b/88 VD5: the source line needs both.
                "answer_sources": payload.get("answer_sources"),
                "resolved_by": a.get("resolved_by"),
                "resolved_at": a.get("resolved_at"),
            })

        # ADR 0238 (VD2): the request's learning ledger (ADR 0189), newest first.
        dossier_learnings = [
            {k: e.get(k) for k in (
                "event", "origin_kind", "origin_type", "origin_id",
                "author_persona", "author_user_id", "created_at", "text",
            )}
            for e in db.list_dossier_learnings(conn, org_id, dossier_id)
        ]

        # ADR 0247 (D5): what the security reviewer and the UX designer sign — the intake
        # pass's stored halves, the same source `_open_persona_gate` copies into the gate.
        _, dossier_meta = split_dossier_claims(dossier_row.get("claims_json"))
        gate_conditions = {
            "constraints": dossier_meta.get("constraints") or [],
            "ux_intent": dossier_meta.get("ux_intent") or [],
        }

        result["dossier"] = {
            "id": dossier_id,
            "gate_conditions": gate_conditions,
            "sections": dossier_sections,
            "required_packets": {"state": required_state, "entries": required_entries},
            "handoff": handoff,
            "feature_brief": feature_brief,
            "feature_brief_log": _compose_feature_brief_log(conn, org_id, dossier_row),
            "session_digests": session_digests,
            "intake_answers": intake_answers,
            "dossier_learnings": dossier_learnings,
        }

        for s in dossier_sections:
            version_items.append(
                ["dossier_section", f"{dossier_id}:{s['arc42_section']}", s["status"]]
            )
        if handoff is not None:
            version_items.append(
                ["handoff", repo_connection_id, handoff["section_05_version"]]
            )
        if feature_brief is not None:
            version_items.append(["feature_brief", dossier_id, feature_brief.get("version")])
        for d in session_digests:
            version_items.append([
                "session_digest", d["session_id"],
                d["reviewed_at"] or "sha256:" + hashlib.sha256(d["digest_markdown"].encode("utf-8")).hexdigest(),
            ])
        for a in intake_answers:
            version_items.append(["intake_answer", a["approval_id"], a["resolved_at"]])
        for e in dossier_learnings:
            version_items.append(["learning", e["origin_id"] or e["created_at"], e["created_at"]])

    result["context_version"] = _context_version(version_items)
    return result


# ADR 0247 (P8): the mirrored pages the planner reads for build/test commands.
BUILD_COMMAND_ROOT_FILES = ("CLAUDE.md", "AGENTS.md")
# A page one of the root files names by path rides too, whatever its size (ADR 0248 §3: the
# loader cap and the reading pass handle size) — but only when it actually carries a run
# command, so a named brief, roadmap or log stays out.
_COMMAND_HINT_RE = re.compile(r"`(?:uv run|\./gradlew|gradlew|npm |npx |pytest|make |cargo |go test|mvn |dotnet |pnpm |yarn )")


def _build_command_pages(conn, org_id: str, repo_connection_id: str) -> list:
    """The root CLAUDE.md / AGENTS.md of the connection's docs mirror, plus each mirrored
    page they name by path that carries a run command. `[]` when nothing is mirrored."""
    files = {f["file_path"]: f for f in db.get_doc_mirror_files(conn, org_id, repo_connection_id)}
    chosen = [p for p in BUILD_COMMAND_ROOT_FILES if p in files]
    for root in list(chosen):
        text = files[root].get("text") or ""
        for path in sorted(files):
            body = files[path].get("text") or ""
            if path not in chosen and path in text and _COMMAND_HINT_RE.search(body):
                chosen.append(path)
    return [
        {"file_path": p, "version": files[p]["version"], "content_hash": files[p]["content_hash"],
         "text": files[p].get("text") or ""}
        for p in chosen
    ]


# ADR 0232's cross-repo link form, `repo-docs:<connection_id>/<page_key>` (`agent_core.repo_docs`).
_CROSS_REPO_LINK_PREFIX = "repo-docs:"


def _repo_docs_toc(conn, org_id: str, own_connection_id: str, all_realizations: list) -> list:
    """Spec phase-b/96 VD15: one entry per connection of the org that has repo-docs pages
    (VD2 — one product per org), the bundle's own repo first, then by repo name. Each page
    is named in VD1's `<repo>:<page_key>` form in `links_to`; `body_md` rides only for the
    other repos, since the own repo's bodies are already in `repo_docs`."""
    from agent_core.git_credentials import repo_full_name_from_url

    repos = []
    for rc in db.list_repo_connections(conn, org_id):
        pages = db.list_repo_docs_pages(conn, org_id, rc["id"])
        if pages:
            repos.append((rc, repo_full_name_from_url(rc.get("remote_url")) or rc["id"], pages))
    names = {rc["id"]: name for rc, name, _ in repos}
    keys = {rc["id"]: {p["page_key"] for p in pages} for rc, _, pages in repos}

    toc = []
    for rc, name, pages in repos:
        links_to: dict = {}
        for link in db.list_repo_docs_links(conn, org_id, rc["id"]):
            target = link["target_path"] or ""
            if not target.startswith(_CROSS_REPO_LINK_PREFIX):
                continue
            target_conn, _, target_key = target[len(_CROSS_REPO_LINK_PREFIX):].partition("/")
            if target_key in keys.get(target_conn, ()):
                links_to.setdefault(link["page_key"], set()).add(f"{names[target_conn]}:{target_key}")
        own = rc["id"] == own_connection_id
        entries = []
        for page in pages:
            entry = {
                "page_key": page["page_key"],
                "kind": page["kind"],
                "title": page["title"],
                "folder_path": page["folder_path"],
                "summary": page["summary"],
                "version": page["version"],
                "content_hash": page["content_hash"],
                "links_to": sorted(links_to.get(page["page_key"], ())),
            }
            if not own:
                full = db.get_repo_docs_page(conn, org_id, rc["id"], page["page_key"]) or {}
                entry["body_md"] = full.get("body_md") or ""
            entries.append(entry)
        toc.append({
            "repo_connection_id": rc["id"],
            "repo": name,
            "realizations": sorted(
                ({"block_key": r["block_key"], "path": r["path"]}
                 for r in all_realizations if r["repo_connection_id"] == rc["id"]),
                key=lambda r: (r["block_key"], r["path"]),
            ),
            "pages": entries,
        })
    toc.sort(key=lambda e: (e["repo_connection_id"] != own_connection_id, e["repo"]))
    return toc
