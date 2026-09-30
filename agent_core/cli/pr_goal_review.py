"""`agent-cli pr-goal-review` — the hosted job that reviews one PR link against its
request's goal (ADR 0230 §2). Enqueued by `agent_monitoring/api/_helpers.py::
enqueue_pr_goal_reviews` when Release readiness goes live (and once for a link added
while it is), or by the Review again route for one link.

It reads the request in the owner's words, the feature brief, the acceptance criteria
(latest `feature_spec`, a draft labelled draft), the PR's full diff through the org's
GitHub App, that PR's newest build report and the Verification outcome; stores the review
in the request's `pr_reviews` meta; and upserts one plain PR comment. Advisory: nothing
here resolves, blocks or merges anything (ADR 0230 §6, ADR 0153 §4).

Every failure becomes a visible marker on the review with a plain reason — never a blank
(ADR 0201 posture). A comment failure is recorded on the review and never fails it.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core import git_credentials
from agent_core.agents.pr_goal_review import (
    COMMENT_HEADER,
    PrGoalReviewAgent,
    PrGoalReviewError,
    cap_diff,
    render_comment,
)
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_core.integrations.github_api import fetch_pr_diff_via_api, upsert_sticky_pr_comment
from agent_core.integrations.github_pr import resolve_pr_connection_id
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

_PLATFORM_ROOT = Path(__file__).resolve().parent.parent.parent


class _ReviewFailure(RuntimeError):
    """A refusal before or around the model call, already worded for the request page."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


def _repo_connection(conn, org_id: str, repo: str) -> dict:
    """The org's own connection for the link's `owner/repo` — never another org's (the
    lookup is org-scoped), matched the way every other PR→connection match is."""
    connections = monitoring_db.list_repo_connections(conn, org_id)
    matched = resolve_pr_connection_id(connections, repo)
    if matched is None:
        raise _ReviewFailure(f"{repo} is not a repository connected to this organisation.")
    return next(c for c in connections if c["id"] == matched)


def _acceptance_criteria(conn, org_id: str, dossier_id: str, connection_id: str) -> Tuple[List[str], bool]:
    """`(criteria, is_draft)` from the latest live `feature_spec` — this repo's if the
    request has one per repo, signed preferred over draft (ADR 0230 §2: a draft is used and
    labelled draft)."""
    specs = [
        p for p in monitoring_db.list_packets(
            conn, org_id, type="feature_spec", subject_type="dossier", subject_id=dossier_id,
        )
        if p["status"] in ("signed", "draft")
    ]
    mine = [p for p in specs if connection_id in (p.get("repo_connection_ids") or [])]
    pool = mine or specs
    signed = [p for p in pool if p["status"] == "signed"]
    spec = (signed or pool or [None])[-1]
    if spec is None:
        return [], False
    criteria = [str(c).strip() for c in ((spec.get("payload_json") or {}).get("acceptance_criteria") or []) if str(c).strip()]
    return criteria, spec["status"] != "signed"


def _verification(conn, org_id: str, dossier: dict) -> dict:
    from agent_monitoring.api._helpers import (  # sanctioned lazy import, as qe_draft (map/02)
        _newest_stage_gate,
        _test_coverage_test_plan,
    )

    gate = _newest_stage_gate(monitoring_db.list_approvals(conn, org_id), dossier, "test_coverage")
    return {
        "qa_sign_off": (gate or {}).get("status") or "not opened",
        "qa_decision": (gate or {}).get("decision"),
        "qa_reason": (gate or {}).get("reason"),
        "test_plan": _test_coverage_test_plan(conn, org_id, dossier),
    }


def _plain(e: Exception) -> str:
    if isinstance(e, _ReviewFailure):
        return str(e)
    if isinstance(e, PrGoalReviewError):
        return f"The review could not be written — {e}."
    return f"The review could not run — {type(e).__name__}: {e}"


def cmd_pr_goal_review(args: argparse.Namespace) -> int:
    from agent_monitoring.api._helpers import (  # sanctioned lazy import, as qe_draft (map/02)
        request_build_evidence,
        request_pr_links,
        set_pr_review,
    )

    org_id, dossier_id, pr_url = args.org_id, args.dossier_id, args.pr_url
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
        if dossier is None:
            print(f"Error: no request {dossier_id!r} for org {org_id!r}.", file=sys.stderr)
            return 1
        link = next((l for l in request_pr_links(dossier) if l["url"] == pr_url), None)
        if link is None:
            # ADR 0230 §2: a link removed from the request is never reviewed or commented.
            print(f'{{"skipped": "{pr_url} is no longer a PR link on request {dossier_id}"}}')
            return 0
        set_pr_review(conn, org_id, dossier_id, pr_url, {"status": "running", "error": None})
    finally:
        conn.close()

    run_record = start_run_record(
        tenant_id=org_id, repo=link["repo"], pr_number=link["number"],
        action="pr-goal-review", initiated_by=args.initiated_by, dossier_id=dossier_id,
    )
    owner, repo_name = link["repo"].split("/", 1)
    token: Optional[str] = None
    try:
        conn = monitoring_db.get_connection()
        try:
            connection = _repo_connection(conn, org_id, link["repo"])
            credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
            criteria, criteria_draft = _acceptance_criteria(conn, org_id, dossier_id, connection["id"])
            brief = monitoring_db.get_dossier_feature_brief(conn, org_id, dossier_id)
            evidence = request_build_evidence(conn, org_id, dossier) or {}
            build = next((b for b in evidence.get("builds") or [] if b["pr_url"] == pr_url), None)
            verification = _verification(conn, org_id, dossier)
        finally:
            conn.close()
        if credential is None:
            raise _ReviewFailure(
                f"VyomGrid can't read {link['repo']} — the organisation's GitHub App isn't installed for it."
            )
        token = credential[1]
        try:
            diff_text, _files, _meta = fetch_pr_diff_via_api(token, owner, repo_name, link["number"])
        except Exception as e:  # noqa: BLE001 — worded for the page
            raise _ReviewFailure(f"VyomGrid couldn't read this pull request's changes from GitHub ({e}).") from e
        diff, not_read = cap_diff(diff_text)

        config = load_config(_PLATFORM_ROOT, agent="pr_goal_review")
        if not config_has_credentials(config):
            raise _ReviewFailure("The review model isn't configured on this server (no API key).")
        review = PrGoalReviewAgent(build_llm_client(config)).review(
            request_text=dossier.get("request_text") or dossier.get("title") or "",
            brief=brief,
            criteria=criteria,
            criteria_draft=criteria_draft,
            pr_url=pr_url,
            diff=diff,
            not_read=not_read,
            build_report=(build or {}).get("report") or "",
            verification=verification,
        )
    except Exception as e:  # noqa: BLE001 — ADR 0201 posture: a visible marker, never a blank
        reason = _plain(e)
        conn = monitoring_db.get_connection()
        try:
            set_pr_review(conn, org_id, dossier_id, pr_url, {"status": "failed", "error": reason, "failed_at": _now()})
        finally:
            conn.close()
        finish_run_record(run_record.run_id, status="failed", context=_empty_context(), error=reason)
        print(f"Error: PR goal review NOT written: {reason}", file=sys.stderr)
        return 1

    reviewed_at = _now()
    result = {
        "status": "done",
        "error": None,
        "reviewed_at": reviewed_at,
        "recommendation": review["recommendation"],
        "summary": review["summary"],
        "criteria": review["criteria"],
        "changes": review["changes"],
        "criteria_source": "draft" if criteria_draft else ("signed" if criteria else "none"),
        "not_read": not_read,
        "build_run_id": (build or {}).get("run_id"),
    }
    # ADR 0230 §4: one plain comment per PR, upserted in place under its own marker. Never a
    # review state, approval, request-changes, label, merge or push. A failure is recorded
    # in plain words and never fails the review.
    try:
        body = render_comment(
            review, reviewed_at=reviewed_at, request_title=dossier.get("title") or "this request",
            criteria_draft=criteria_draft, not_read=not_read,
        )
        posted = upsert_sticky_pr_comment(token, owner, repo_name, link["number"], body, header=COMMENT_HEADER)
        result["comment"] = {"action": posted.get("_action"), "url": posted.get("html_url"), "error": None}
    except Exception as e:  # noqa: BLE001
        text = str(e)
        if "403" in text or "Pull requests: write" in text:
            text = ("VyomGrid's GitHub App can't write comments on this repository — "
                    "grant it 'Pull requests: write' to see this review on the PR.")
        result["comment"] = {"action": None, "url": None, "error": text}

    conn = monitoring_db.get_connection()
    try:
        set_pr_review(conn, org_id, dossier_id, pr_url, result)
    finally:
        conn.close()
    finish_run_record(run_record.run_id, status="succeeded", context=_empty_context())
    print(f'{{"dossier_id": "{dossier_id}", "pr_url": "{pr_url}", "recommendation": "{review["recommendation"]}"}}')
    return 0


def _empty_context():
    from agent_core.context.context_bus import ContextBus

    return ContextBus()
