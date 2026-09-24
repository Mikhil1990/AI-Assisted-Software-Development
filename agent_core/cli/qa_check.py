"""`agent-cli qa-check` — the hosted job that closes the "VyomGrid · QA sign-off" GitHub
check (unit U20, ADR 0207 §1/§4). Enqueued by `agent_monitoring/api/_app.py::api_sign_packet`
(a signed dossier `test_plan` → `outcome="success"`) and by
`agent_monitoring/api/_helpers.py::resolve_approval_decision` (a `test_coverage` gate
rejected/killed/recycled → `outcome="action_required"`), never called inline (ADR 0059: no
GitHub call in a request path).

Reads `qa_check_runs` from the dossier's meta (opened by `agent_core/cli/qe_draft.py`) and,
for each `"<owner>/<repo>#<pr>"` entry, fetches the **current** head sha and completes the
check on it via `update_check_run` — which re-creates the run on a new head by itself
(VD1/VD6: a check run is pinned to one commit; a push after signing leaves the new head
unchecked by design). A dossier with no `qa_check_runs` is a no-op that exits 0."""
import argparse
import sys

from agent_core import git_credentials
from agent_core.integrations.github_api import GitHubPermissionMissing, get_pull_request, update_check_run
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record


def _resolve_owner_repo_connection(connections: list, owner: str, repo_name: str) -> dict:
    """The dossier's ratified repo connection whose remote matches `owner/repo_name`
    (same tail-match precedent as `qe_draft.py::_resolve_repo_connection`)."""
    full = f"{owner}/{repo_name}".lower()
    for c in connections:
        if (git_credentials.repo_full_name_from_url(c.get("remote_url")) or "").lower() == full:
            return c
    raise RuntimeError(f"no ratified repo connection matches {owner}/{repo_name!r}")


def cmd_qa_check(args: argparse.Namespace) -> int:
    org_id, dossier_id, outcome, reason = args.org_id, args.dossier_id, args.outcome, args.reason
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
        if dossier is None:
            print(f"Error: no dossier {dossier_id!r} for org {org_id!r}.", file=sys.stderr)
            return 1

        from agent_monitoring.api._helpers import split_dossier_claims

        _, meta = split_dossier_claims(dossier.get("claims_json"))
        qa_check_runs = meta.get("qa_check_runs") or {}
        if not qa_check_runs:
            print(f'{{"dossier_id": "{dossier_id}", "status": "no_check_runs"}}')
            return 0

        handoffs = [
            p for p in monitoring_db.list_packets(
                conn, org_id, type="repo_handoff", subject_type="dossier", subject_id=dossier_id,
            )
            if p["status"] != "withdrawn"
        ]
        connection_ids = [cid for p in handoffs for cid in (p.get("repo_connection_ids") or []) if cid]
        connections = [
            c for c in (monitoring_db.get_repo_connection(conn, org_id, cid) for cid in connection_ids)
            if c is not None
        ]
    finally:
        conn.close()

    run_record = start_run_record(
        tenant_id=org_id, repo="", pr_number=0, action="qa-check",
        initiated_by=args.initiated_by, dossier_id=dossier_id,
    )
    title = "VyomGrid · QA sign-off"
    conclusion = "success" if outcome == "success" else "action_required"
    summary = reason or ("Test plan signed." if outcome == "success" else "Sent back for QA revision.")
    completed = []
    try:
        for key, check_run_id in qa_check_runs.items():
            owner_repo, _, pr_str = key.rpartition("#")
            owner, repo_name = owner_repo.split("/", 1)
            pr_number = int(pr_str)
            connection = _resolve_owner_repo_connection(connections, owner, repo_name)
            conn = monitoring_db.get_connection()
            try:
                credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
            finally:
                conn.close()
            if credential is None:
                raise RuntimeError(f"no GitHub credential for {owner}/{repo_name} (the org's GitHub App installation)")
            pr = get_pull_request(credential[1], owner, repo_name, pr_number)
            head_sha = (pr.get("head") or {}).get("sha")
            new_id = update_check_run(
                credential[1], owner, repo_name, check_run_id,
                head_sha=head_sha, status="completed", conclusion=conclusion,
                title=title, summary=summary,
            )
            completed.append({"key": key, "check_run_id": new_id})
    except GitHubPermissionMissing as e:
        # VD7: the closer's own run is marked failed with the same permission text — no
        # fallback credential, no retry.
        finish_run_record(run_record.run_id, status="failed", context=_empty_context(), error=str(e))
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        finish_run_record(run_record.run_id, status="failed", context=_empty_context(), error=f"{type(e).__name__}: {e}")
        print(f"Error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    finish_run_record(run_record.run_id, status="succeeded", context=_empty_context())
    print(f'{{"dossier_id": "{dossier_id}", "outcome": "{outcome}", "completed": {len(completed)}}}')
    return 0


def _empty_context():
    from agent_core.context.context_bus import ContextBus

    return ContextBus()
