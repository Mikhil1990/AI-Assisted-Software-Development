"""`agent-cli close-update` — what a shipped request changed, carried into the repo docs
(unit U43, ADR 0235 §1–§3, spec phase-b/86 VD4–VD7, VD15).

Enqueued only by `agent_monitoring/api/_helpers.py::_approve_dossier_gate` after the closing
go/no-go writes its `closed` experience entry — never by a kill, a recycle or the admin
hand-close — and run by the worker, never in the API process (ADR 0015). It reads GitHub
read-only (ADR 0153): each PR link's `merged` flag and, for a merged one, its changed files.
Then, per connection with a merged PR, it makes the Re-run click's re-read: one
`cmd_onboard_repo(trigger="reread", rewrite_stale_repo_docs=True)` that also rewrites the folder
pages the PR's added files fall under. There is no second re-read or rewrite path here.
Before each re-read it also refreshes that connection's clone-cache mirror (`_clone.refresh_cache`,
ADR 0193), so the next planning or audit job clones the merged code, not a copy up to 24h old.

The close is written before this job exists; nothing here can undo or block it."""
import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from agent_core import git_credentials
from agent_core.git_redaction import redact_git_output
from agent_core.close_proposals import CANDIDATE_SECTIONS, propose_close_amendments
from agent_core.repo_docs import (
    decisions_index_with_request_pages, render_request_decision_page, request_decision_page_key,
)
from agent_core.cli._clone import refresh_cache
from agent_core.cli.onboard import cmd_onboard_repo, record_reread_failure
from agent_core.integrations.github_api import compare_commits, get_pull_request, list_pull_request_files
from agent_monitoring import db as monitoring_db

NOTHING_MERGED_LINE = "nothing merged for this request yet — Re-run understanding after merging"
# ADR 0251: the most merged-code text one proposal call carries. Never a silent cut — whatever does not
# fit is named under "Not shown" in the prompt and in the job output.
_PATCH_CHARS = 60000
_PAGE_CHARS = 20000


def _folder_pages_for_added_files(files: List[dict], page_keys: List[str]) -> List[str]:
    """For each `added` file, the longest stored `folders/<p>` page whose `<p>` is a prefix of
    the file's folder (VD6). A file under no folder page adds nothing."""
    folders = sorted((k[len("folders/"):], k) for k in page_keys if k.startswith("folders/"))
    found = set()
    for f in files:
        if f.get("status") != "added":
            continue
        folder = f["filename"].rsplit("/", 1)[0] if "/" in f["filename"] else ""
        best = None
        for path, key in folders:
            if folder == path or folder.startswith(path + "/"):
                if best is None or len(path) > len(best[0]):
                    best = (path, key)
        if best:
            found.add(best[1])
    return sorted(found)


def _skip_pages_already_at_merge(
    reads: dict, stored: List[dict], candidates: List[str], skipped: List[str],
) -> List[str]:
    """VD6 note: drop a candidate folder page whose stored `commit_sha` already contains every merge
    commit of this connection (`compare_commits` status `ahead` or `identical`), printing one line per
    page. No `commit_sha` or a failed compare keeps the page — a rewrite, never a silent skip."""
    shas = {p["page_key"]: p.get("commit_sha") for p in stored}
    kept: List[str] = []
    for key in candidates:
        statuses = []
        try:
            if not shas.get(key) or not reads["shas"]:
                raise ValueError("no stored commit_sha")
            for merge_sha in reads["shas"]:
                statuses.append(
                    compare_commits(reads["token"], reads["owner"], reads["repo"], merge_sha, shas[key]).get("status")
                )
        except Exception:
            kept.append(key)
            continue
        if all(st in ("ahead", "identical") for st in statuses):
            line = f"skipped {key}: already written from {shas[key][:8]} (compare: {', '.join(statuses)})"
            print(line)
            skipped.append(line)
        else:
            kept.append(key)
    return kept


def _is_github_connection(c: dict) -> bool:
    """A `github` connection, or a `generic` one on github.com — what import-product creates.
    Both resolve through the GitHub App adapter below (ADR 0127)."""
    provider = c.get("provider") or "github"
    if provider == "github":
        return True
    url = str(c.get("remote_url") or "").lower()
    return provider == "generic" and re.match(r"^(https?://([^/@]+@)?|ssh://git@|git@)github\.com[:/]", url) is not None


def _merged_files_by_connection(
    conn, org_id: str, dossier: dict, skipped: List[str], reads: Dict[str, dict], failures: List[str],
    unread: List[str],
) -> Dict[str, List[dict]]:
    """`{connection_id: [changed files of every merged PR in it]}`, reading GitHub read-only. `reads`
    gets `{connection_id: {token, owner, repo, shas}}` for the compare. A PR that is not merged, has
    no connection or no token is named in `skipped` (VD5); a GitHub read that raises is a failure of
    that repo only, named in `failures`, and the other PRs are still read (contract C4/C15).

    spec phase-b/95 VD9: a PR link that could not be checked — no connection, no token, or a GitHub
    read that raised — is also named in `unread`. It is never "no change" (owner, 2026-10-04)."""
    from agent_monitoring.api._helpers import request_pr_links

    connections = [c for c in monitoring_db.list_repo_connections(conn, org_id) if _is_github_connection(c)]
    merged: Dict[str, List[dict]] = {}
    for link in request_pr_links(dossier):
        url = link["url"]
        connection = next(
            (c for c in connections
             if (git_credentials.repo_full_name_from_url(c.get("remote_url")) or "").lower() == link["repo"].lower()),
            None,
        )
        if connection is None:
            skipped.append(f"skipped {url}: no connection")
            unread.append(f"{url}: no repo connection")
            continue
        owner, repo = link["repo"].split("/", 1)
        try:
            credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
            if credential is None:
                skipped.append(f"skipped {url}: no GitHub token")
                unread.append(f"{url}: no GitHub token")
                continue
            pr = get_pull_request(credential[1], owner, repo, link["number"])
            print(f"{url}: merged={bool(pr.get('merged'))}")
            if not pr.get("merged"):
                skipped.append(f"skipped {url}: not merged")
                continue
            files = list_pull_request_files(credential[1], owner, repo, link["number"])
        except Exception as exc:  # noqa: BLE001 - one repo's GitHub read never stops the others
            failures.append(f"GitHub read of {url} ({redact_git_output(str(exc))})")
            unread.append(f"{url}: GitHub read failed ({redact_git_output(str(exc))})")
            continue
        merged.setdefault(connection["id"], []).extend(files)
        info = reads.setdefault(connection["id"], {"token": credential[1], "owner": owner, "repo": repo, "shas": []})
        if pr.get("merge_commit_sha"):
            info["shas"].append(pr["merge_commit_sha"])
    return merged


def _signed_feature_spec_payload(conn, org_id: str, dossier_id: str) -> dict:
    """The dossier's latest signed `feature_spec` payload, or `{}` (VD8)."""
    signed = [
        p for p in monitoring_db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id, type="feature_spec")
        if p.get("status") == "signed"
    ]
    if not signed:
        return {}
    latest = max(signed, key=lambda p: (p.get("version") or 0, p.get("signed_at") or ""))
    payload = latest.get("payload_json") or {}
    return json.loads(payload) if isinstance(payload, str) else payload


def _write_repo_adr_page(org_id: str, dossier: dict, connection_id: str, rewritten: List[str]) -> int:
    """VD8: the repo-ADR page for this request on one merged connection, plus the `decisions`
    index line. Returns the number of pages written (0 or 1). Raises `UnstorableText`."""
    conn = monitoring_db.get_connection()
    try:
        payload = _signed_feature_spec_payload(conn, org_id, dossier["id"])
        decisions = payload.get("decisions_verified") or []
        if not decisions:
            return 0
        key = request_decision_page_key(dossier["id"])
        stored = monitoring_db.list_repo_docs_pages(conn, org_id, connection_id)
        if not rewritten and any(p["page_key"] == key for p in stored):
            return 0  # a repeat run rewrote nothing: keep the page and its `Changes:` as the first run wrote them
        stored_keys = {p["page_key"] for p in stored} | {key, "decisions"}
        base = os.environ.get("AGENT_MONITORING_APP_BASE_URL") or "https://app.vyomgrid.com"
        rendered = render_request_decision_page(
            connection_id, stored_keys, dossier_id=dossier["id"],
            request_title=dossier.get("title") or dossier.get("request_text") or dossier["id"],
            serves_url=f"{base.rstrip('/')}/orgs/{org_id}/dossiers/{dossier['id']}",
            decisions=decisions, alternatives=payload.get("alternatives_considered") or [], rewritten=rewritten,
        )
        request_pages = [
            (p["page_key"], p["title"]) for p in stored if p["page_key"].startswith("decisions/request-") and p["page_key"] != key
        ] + [(key, rendered["page"]["title"])]
        index = decisions_index_with_request_pages(conn, org_id, connection_id, request_pages, stored_keys)
        monitoring_db.replace_repo_docs_pages(
            conn, org_id, connection_id, [rendered["page"], index["page"]], rendered["links"] + index["links"],
            only_page_keys=[key, "decisions"],
        )
        return 1
    finally:
        conn.close()


def _signed_record_text(conn, org_id: str, dossier: dict, helpers) -> str:
    """The signed record the brain half reads, as lines (VD9): the decision record, the sections the
    request ratified, the signed `feature_spec` and the stored session digest. Empty when the request
    holds none of the four, so a model is never asked to propose from nothing."""
    record = helpers._assemble_decision_record(conn, org_id, dossier)
    lines: List[str] = []
    for g in record.get("gates") or []:
        extra = "; ".join(str(x) for x in (g.get("reason"), *(g.get("conditions") or [])) if x)
        lines.append(f"{g.get('gate')} ({g.get('persona')}): {g.get('verb')} by {g.get('resolved_by')}" + (f" — {extra}" if extra else ""))
    closed = record.get("closed") or {}
    if closed.get("reason"):
        lines.append(f"Closed: {closed['reason']}")
    for b in record.get("send_backs") or []:
        lines.append(f"Sent back {b.get('section')}: {b.get('reason')}")
    snapshot = helpers._experience_snapshot(conn, org_id, dossier)
    if lines and snapshot.get("ratified_sections"):
        lines.append("Ratified sections: " + ", ".join(sorted(snapshot["ratified_sections"])))
    spec = _signed_feature_spec_payload(conn, org_id, dossier["id"])
    spec_lines: List[str] = []
    for key, value in spec.items():
        for item in value if isinstance(value, list) else [value]:
            spec_lines.append(f"{key}: " + (item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)))
    session = monitoring_db.get_session_by_dossier_id(conn, org_id, dossier["id"]) or {}
    digest = (session.get("digest_markdown") or "").strip()
    if not (lines or spec_lines or digest):
        return ""
    parts = [f"Request: {dossier.get('request_text') or dossier.get('title') or ''}".strip()]
    for title, body in (("The decision record", lines), ("The signed feature spec", spec_lines), ("The session digest", [digest] if digest else [])):
        if body:
            parts += ["", f"## {title}", *body]
    return "\n".join(parts)


def _merged_code_text(
    conn, org_id: str, record: str, merged: Dict[str, List[dict]], names: Dict[str, str],
    rewritten: Dict[str, List[str]],
) -> Tuple[str, List[str]]:
    """The merged code as proposal input (ADR 0251): per repo `owner/name`, the changed files and their
    diffs, then the repo-docs pages this close's re-read rewrote. Files the signed record names come
    first. A diff or page that has none (binary, very large) or does not fit its budget is never cut
    in the middle: it is returned in the second value as `repo: path (why)`, and listed in the text."""
    parts: List[str] = []
    not_shown: List[str] = []
    patch_left, page_left = _PATCH_CHARS, _PAGE_CHARS
    for cid in sorted(merged):
        name = names[cid]
        files = sorted(
            merged[cid], key=lambda f: not (f["filename"] in record or f["filename"].rsplit("/", 1)[-1] in record)
        )
        parts += [f"### {name}", "Changed files:", *(f"- {f['filename']} ({f.get('status') or 'changed'})" for f in files)]
        for f in files:
            patch = f.get("patch") or ""
            if not patch:
                not_shown.append(f"{name}: {f['filename']} (no diff available)")
            elif len(patch) > patch_left:
                not_shown.append(f"{name}: {f['filename']} (over the size limit)")
            else:
                patch_left -= len(patch)
                parts += ["", f"#### Diff of {f['filename']}", patch]
        for key in rewritten.get(cid) or []:
            page = monitoring_db.get_repo_docs_page(conn, org_id, cid, key) or {}
            body = (page.get("body_md") or "").strip()
            if not body:
                continue
            if len(body) > page_left:
                not_shown.append(f"{name}: repo-docs page {key} (over the size limit)")
                continue
            page_left -= len(body)
            parts += ["", f"#### Repo-docs page {key} (rewritten by this close)", body]
    if not_shown:
        parts += ["", "Not shown (reason in brackets):", *(f"- {x}" for x in not_shown)]
    return "\n".join(parts), not_shown


def _build_record_findings(conn, org_id: str, dossier: dict, helpers) -> dict:
    """spec phase-b/95 VD2: the `wrong` results of this request's build records, routed by the
    evidence item they test. Read from the structured `build_records` (Review Note 3), never from
    digest text, and outside the decision record's own wrapper so a failed lookup is said, not
    swallowed. `{by_section, repo_docs_keys, not_written, unrouted, used, records, error}`."""
    out: dict = {"by_section": {}, "repo_docs_keys": [], "not_written": [], "unrouted": [], "used": 0,
                 "records": 0, "error": None, "tested": []}
    try:
        records = helpers._dossier_build_records(conn, org_id, dossier)
    except Exception as exc:  # noqa: BLE001 - the close still runs; the reason is printed
        out["error"] = str(exc) or type(exc).__name__
        return out
    out["records"] = len(records)
    for record in records:
        for r in record.get("evidence_results") or []:
            eid = r.get("id")
            # spec phase-b/92 VD3 note 2026-10-04: one item may stand for the same statement on
            # several pages (`also_in`) — each page is routed, so no copy is left uncorrected
            places = [(r.get("source"), str(r.get("ref") or ""))] + [
                (w.get("source"), str(w.get("ref") or "")) for w in r.get("also_in") or [] if isinstance(w, dict)
            ]
            for source, ref in places:
                # VD6 / Review Note 6: every tested brain statement counts, confirmed as well as wrong
                if source == "brain" and ref and ref not in out["tested"]:
                    out["tested"].append(ref)
                if r.get("result") != "wrong":
                    continue
                if source == "brain" and ref in CANDIDATE_SECTIONS:
                    out["by_section"].setdefault(ref, []).append(
                        {"id": eid, "quote": r.get("quote"), "code_ref": r.get("code_ref"), "note": r.get("note")}
                    )
                    out["used"] += 1
                elif source == "repo_docs" and ref:
                    if ref not in out["repo_docs_keys"]:
                        out["repo_docs_keys"].append(ref)
                    out["used"] += 1
                elif source == "brain":
                    # Review Note 4: 05, 07, 09, 10, 11 stay in the digest's build record only
                    out["not_written"].append(f"{eid} §{ref}")
                else:
                    out["unrouted"].append(f"{eid} (no evidence item with that id)")
    return out


def _stamp_code_checked(org_id: str, dossier: dict, sections: List[str], at: str) -> List[str]:
    """Spec phase-b/95 VD6: date each tested brain section. Metadata only —
    `set_section_code_checked_at` updates that one column, so no text, version or signature
    moves. A section with no row is skipped. Returns the sections that were dated."""
    from agent_monitoring.api import _helpers as helpers  # the `cli/pipeline.py` precedent

    dated: List[str] = []
    conn = monitoring_db.get_connection()
    try:
        product_id = dossier.get("product_id") or helpers._resolve_org_product_id(conn, org_id)
        for section in sorted(sections):
            if monitoring_db.set_section_code_checked_at(conn, org_id, product_id, section, at):
                dated.append(section)
    finally:
        conn.close()
    return dated


def _open_proposal_cards(
    org_id: str, dossier: dict, failures: List[str],
    code: Optional[Tuple[Dict[str, List[dict]], Dict[str, str], Dict[str, List[str]]]] = None,
    skipped: Optional[List[str]] = None, findings: Optional[Dict[str, List[dict]]] = None,
    unread: Optional[List[str]] = None,
) -> Dict[str, int]:
    """The brain half (VD9, VD11; spec phase-b/95 VD1–VD4): propose from the merged code and the
    build record's findings — the signed record only words them — then open one pending
    `section_ratification` card per section that has a proposal. Nothing is written to
    `baseline_sections` here — the proposal lives only on its card (ADR 0237 §1).

    A connection whose merged files have no diff at all is added to `unread` (VD9) and none of its
    text is used. Returns `{cards, behaviour, correction, dropped_record_only, calls, code_read}`."""
    from agent_monitoring.api import _helpers as helpers  # the `cli/pipeline.py` precedent

    stats = {"cards": 0, "behaviour": 0, "correction": 0, "dropped_record_only": 0, "calls": 0, "code_read": 0}
    findings = findings or {}
    conn = monitoring_db.get_connection()
    try:
        product_id = dossier.get("product_id") or helpers._resolve_org_product_id(conn, org_id)
        record = _signed_record_text(conn, org_id, dossier, helpers)
        merged, names, rewritten = code or ({}, {}, {})
        readable = {cid: files for cid, files in merged.items() if any(f.get("patch") for f in files)}
        for cid in sorted(set(merged) - set(readable)):
            if unread is not None:
                unread.append(f"{names.get(cid, cid)}: no changed file has a diff")
        merged_code = ""
        if readable:
            try:
                merged_code, not_shown = _merged_code_text(conn, org_id, record, readable, names, rewritten)
                stats["code_read"] = len(readable)
            except Exception as exc:  # noqa: BLE001 - corrections still run; VD9 says why
                failures.append(f"brain proposals (merged code not read: {exc})")
                if unread is not None:
                    unread.append(f"merged code text could not be built ({exc})")
                merged_code, not_shown = "", []
            if not_shown:
                line = "merged code not shown: " + "; ".join(not_shown)
                print(line)
                if skipped is not None:
                    skipped.append(line)
        if not (record or findings):
            return stats
        opened_for = set()
        for a in monitoring_db.list_approvals(conn, org_id):
            if a.get("type") != "section_ratification":
                continue
            try:
                p = json.loads(a.get("patch_data") or "{}")
            except (TypeError, ValueError):
                continue
            cp = p.get("close_proposal")
            if isinstance(cp, dict) and cp.get("dossier_id") == dossier["id"] and cp.get("product_id") == product_id:
                opened_for.add(p.get("arc42_section"))
        # VD3: a read diff calls every candidate section; otherwise only sections with a finding
        result = propose_close_amendments(
            conn, org_id, product_id, record, skip=opened_for, merged_code=merged_code,
            findings=findings, call_all=bool(merged_code),
        )
        stats["calls"], stats["dropped_record_only"] = result["calls"], result["dropped_record_only"]
        for f in result["failures"]:
            failures.append(f"section {f['section']} proposal ({f['reason']})")
        title = dossier.get("title") or dossier.get("request_text") or dossier["id"]
        for section, prop in result["proposals"].items():
            persona = helpers.SECTION_ACCOUNTABLE_PERSONA[section]
            assigned_to, is_substitute = helpers._resolve_org_persona_assignee(conn, org_id, persona)
            monitoring_db.create_section_ratification_approval(
                conn, org_id,
                baseline_section_id=prop["baseline_section_id"] or str(uuid.uuid4()),
                arc42_section=section, target_version=prop["version"], persona=persona, assigned_to=assigned_to,
                extra_patch_data={
                    "assignee_is_substitute": is_substitute,
                    "close_proposal": {
                        "dossier_id": dossier["id"], "request_title": title, "product_id": product_id,
                        "proposed_text": prop["proposed_text"], "before_text": prop["before_text"],
                        "diff": helpers.prose_diff(prop["before_text"], prop["version"], prop["proposed_text"], "proposed"),
                        "evidence": prop["evidence"], "ops": prop["ops"], "dropped_ops": prop["dropped_ops"],
                        "dropped_record_only": prop["dropped_record_only"],
                    },
                },
            )
            stats["cards"] += 1
            for op in prop["ops"]:
                stats[op["label"]] += 1
        return stats
    finally:
        conn.close()


def cmd_close_update(args: argparse.Namespace) -> int:
    org_id, dossier_id = args.org_id, args.dossier_id
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
        entries = [e for e in monitoring_db.list_experience_entries(conn, org_id) if e["dossier_id"] == dossier_id]
        if not dossier or dossier.get("status") != "closed" or not entries or entries[-1]["event"] != "closed":
            print(f"Error: dossier {dossier_id} is not closed", file=sys.stderr)
            return 1
        skipped: List[str] = []
        failures: List[str] = []
        unread: List[str] = []
        reads: Dict[str, dict] = {}
        merged = _merged_files_by_connection(conn, org_id, dossier, skipped, reads, failures, unread)
        connections = {c["id"]: c for c in monitoring_db.list_repo_connections(conn, org_id)}
        stored_pages = {cid: monitoring_db.list_repo_docs_pages(conn, org_id, cid) for cid in merged}
        from agent_monitoring.api import _helpers as helpers  # the `cli/pipeline.py` precedent
        findings = _build_record_findings(conn, org_id, dossier, helpers)
    finally:
        conn.close()

    for line in skipped:
        print(line)
    if not merged and not unread:  # a PR that could not be read is never "nothing merged" (VD9)
        print(NOTHING_MERGED_LINE)
    if findings["error"]:
        print(f"build records not read: {findings['error']}")
    for line in findings["not_written"]:
        print(f"not written (section closed to the close): {line}")
    for line in findings["unrouted"]:
        print(f"finding not used: {line}")

    # VD2: a repo-docs page a wrong finding names joins the re-read of each merged repo that holds it.
    # The owner (2026-10-04): no re-read is started for it alone — the output says so instead.
    finding_pages: Dict[str, List[str]] = {}
    for key in findings["repo_docs_keys"]:
        holders = [cid for cid in sorted(merged) if any(p["page_key"] == key for p in stored_pages[cid])]
        for cid in holders:
            finding_pages.setdefault(cid, []).append(key)
        if not holders:
            print(f"repo-docs page {key} not rewritten: no re-read ran for its repo")

    repos_updated: List[str] = []
    pages_rewritten: Dict[str, List[str]] = {}
    names: Dict[str, str] = {}
    rewritten_by_cid: Dict[str, List[str]] = {}
    repo_adr_pages = 0
    for cid in sorted(merged):
        c = connections[cid]
        # X3 / ADR 0070: job output names a repo `owner/name`, never its raw URL.
        name = git_credentials.repo_full_name_from_url(c.get("remote_url")) or cid
        names[cid] = name
        also = _folder_pages_for_added_files(merged[cid], [p["page_key"] for p in stored_pages[cid]])
        also = _skip_pages_already_at_merge(reads[cid], stored_pages[cid], also, skipped)
        # a page a finding names is wrong whatever commit wrote it, so it never takes the skip above
        also = sorted(set(also) | set(finding_pages.get(cid) or []))
        # ADR 0193 §2: the merged code is new, so the connection's clone-cache mirror is
        # refreshed now rather than waiting out its 24h TTL. Best-effort; never blocks the re-read.
        print(f"code cache for {name}: {refresh_cache(org_id, cid)}")
        exit_code = cmd_onboard_repo(argparse.Namespace(
            repo_url=c["remote_url"], scan_root=c.get("scan_root") or "src", org_id=org_id,
            connection_id=cid, trigger="reread", reindex=True, rewrite_stale_repo_docs=True,
            extra_repo_docs_pages=also,
        ))
        if exit_code != 0:
            reason = record_reread_failure(org_id, cid, exit_code)
            failures.append(f"{name} ({reason})")
            continue
        conn = monitoring_db.get_connection()
        try:
            row = monitoring_db.get_repo_connection(conn, org_id, cid) or {}
        finally:
            conn.close()
        step = (json.loads(row.get("onboarding_state") or "{}").get("steps") or {}).get("repo_docs") or {}
        repos_updated.append(name)
        pages_rewritten[name] = step.get("pages_rewritten") or []
        rewritten_by_cid[cid] = pages_rewritten[name]
        try:
            repo_adr_pages += _write_repo_adr_page(org_id, dossier, cid, pages_rewritten[name])
        except Exception as exc:  # noqa: BLE001 - UnstorableText or a store error: this repo only
            failures.append(f"{name} (repo ADR page not stored: {exc})")

    stats = {"cards": 0, "behaviour": 0, "correction": 0, "dropped_record_only": 0, "calls": 0, "code_read": 0}
    try:
        stats = _open_proposal_cards(
            org_id, dossier, failures, (merged, names, rewritten_by_cid), skipped,
            findings=findings["by_section"], unread=unread,
        )
    except Exception as exc:  # noqa: BLE001 - the repo-docs half already ran; say what failed
        failures.append(f"brain proposals ({exc})")

    # VD6: the close is shipped here (the job exists only after a `closed` entry). Date every tested section.
    code_checked: List[str] = []
    if findings["tested"]:
        try:
            code_checked = _stamp_code_checked(
                org_id, dossier, findings["tested"], datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:  # noqa: BLE001 - the cards and re-read already ran; say what failed
            failures.append(f"code-checked date ({exc})")
    print(f"code_checked: {code_checked}")

    # VD9: merged code that could not be read is never "no change" — said here and on the brief
    merged_state = "not read" if unread else "read" if stats["code_read"] else "no PR"
    if unread:
        reason = "; ".join(unread)
        print(f"merged code not read: {reason}")
        tail = (
            f"Behaviour cards were proposed only from the {stats['code_read']} repo(s) that were read."
            if stats["code_read"] else "No behaviour cards were proposed."
        )
        try:
            conn = monitoring_db.get_connection()
            try:
                brief = monitoring_db.append_dossier_feature_brief(conn, org_id, dossier_id, {
                    "gate": "close_update",
                    "text": f"Close update could not read the merged code ({reason}). {tail}",
                })
            finally:
                conn.close()
            if brief is None:
                print("brief line not written: the request has no brief")
        except Exception as exc:  # noqa: BLE001 - the work is done; a brief line is best-effort, say what failed
            failures.append(f"brief line ({exc})")

    print(json.dumps({
        "repos_updated": repos_updated, "pages_rewritten": pages_rewritten, "repo_adr_pages": repo_adr_pages,
        "cards_opened": stats["cards"], "skipped": skipped, "failures": failures,
        "merged_code": merged_state, "merged_code_not_read": unread, "model_calls": stats["calls"],
        "dropped_record_only": stats["dropped_record_only"], "build_records": findings["records"],
        "build_records_error": findings["error"], "code_checked": code_checked, "findings_used": findings["used"],
        "repo_docs_pages_from_findings": {names.get(c, c): k for c, k in finding_pages.items()},
        "findings_not_written": findings["not_written"], "findings_unrouted": findings["unrouted"],
    }))
    print(
        f"close-update: {stats['cards']} cards; behaviour ops {stats['behaviour']}; correction ops "
        f"{stats['correction']}; dropped_record_only {stats['dropped_record_only']}; merged code {merged_state}"
    )
    for f in failures:
        print(f"Error: {f}" if f.startswith(("section ", "brain proposals", "code-checked date", "brief line", "GitHub read ")) else f"Error: couldn't re-read {f}", file=sys.stderr)
    return 1 if failures else 0
