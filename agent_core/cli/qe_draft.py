"""`agent-cli qe-draft` — the hosted job that drafts a feature's `test_plan` (unit U18,
ADR 0202). Triggered by `POST /api/runs` when a reported build succeeds with a PR and a
dossier that ratifies `qa_test_owner` (`agent_monitoring/api/_helpers.py::enqueue_qe_draft_job`,
called from `api_ingest_run`). This is now the **only** place the QE agent runs — moved out
of `agent-cli build`'s self-check (ADR 0202 §3), which kept writing under a local, unhosted
tenant on every real feature (finding F4).

Every write in this module uses the job's own `--org-id`. Nothing reads `tenant_id` off a
packet, and nothing falls back to `"local"` (ADR 0202 §2)."""
import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from agent_core.agents.qa_engineering import QeAgent, QeDraftError, changed_test_files, list_test_layout
from agent_core.cli._clone import per_run_checkout
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_core import git_credentials
from agent_core.integrations.github_api import (
    QA_CHECK_NAME,
    GitHubPermissionMissing,
    create_check_run,
    fetch_pr_diff_via_api,
    get_pull_request,
)
from agent_core.integrations.github_pr import resolve_pr_connection_id
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record


class _QeDraftFailure(RuntimeError):
    """Any refusal before the draft call itself — no connection match, no admitted spec,
    a GitHub read failure — folded into the same fail-open handling as a `QeDraftError`
    from the model call (ADR 0201 §1: one failure path, one marker)."""


def _resolve_repo_connection(conn, org_id: str, dossier_id: str, repo: str) -> dict:
    """VD4: the dossier's ratified (live, non-withdrawn) `repo_handoff` connection whose
    repo name matches the run's `repo`, using `resolve_pr_connection_id`'s own comparison
    so this never disagrees with how a PR's own repo is matched elsewhere."""
    handoffs = [
        p for p in monitoring_db.list_packets(
            conn, org_id, type="repo_handoff", subject_type="dossier", subject_id=dossier_id,
        )
        if p["status"] != "withdrawn"
    ]
    connection_ids = [
        cid for p in handoffs for cid in (p.get("repo_connection_ids") or []) if cid
    ]
    connections = [
        c for c in (monitoring_db.get_repo_connection(conn, org_id, cid) for cid in connection_ids)
        if c is not None
    ]
    matched_id = resolve_pr_connection_id(connections, repo) if "/" in repo else None
    if matched_id is None:
        # `repo` on a native run is often a bare directory name, not `owner/repo`
        # (`report-run`'s `--repo`) — fall back to a tail match against each ratified
        # connection's own remote, same tail `resolve_pr_connection_id` computes.
        for c in connections:
            full = git_credentials.repo_full_name_from_url(c.get("remote_url")) or ""
            if full.split("/")[-1].lower() == repo.lower():
                matched_id = c["id"]
                break
    if matched_id is None:
        raise _QeDraftFailure(
            f"no ratified repo connection on dossier {dossier_id!r} matches run repo {repo!r}"
        )
    return next(c for c in connections if c["id"] == matched_id)


def _admitted_feature_spec(conn, org_id: str, dossier_id: str) -> dict:
    packets = [
        p for p in monitoring_db.list_packets(
            conn, org_id, type="feature_spec", subject_type="dossier", subject_id=dossier_id,
        )
        if p["status"] == "signed"
    ]
    if not packets:
        raise _QeDraftFailure(f"dossier {dossier_id!r} has no signed feature_spec to draft against")
    return packets[-1]


def _existing_test_plan(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    packets = monitoring_db.list_packets(
        conn, org_id, type="test_plan", subject_type="dossier", subject_id=dossier_id,
    )
    return packets[-1] if packets else None


def _dossier_details_url(org_id: str, dossier_id: str) -> Optional[str]:
    """The dossier's §10 page in the app (ADR 0207 §1, VD2) — the check's `details_url`.
    There is no per-section anchor in the SPA today, so this points at the dossier page
    itself; `None` (omitted) when no base URL is configured (local/dev)."""
    base = (os.environ.get("AGENT_MONITORING_APP_BASE_URL") or "").rstrip("/")
    return f"{base}/orgs/{org_id}/dossiers/{dossier_id}" if base else None


def _open_qa_check(org_id: str, dossier_id: str, run: dict, dossier: dict, *, summary: str) -> None:
    """ADR 0207 §1/§3/§4 (VD3, VD7): open 'VyomGrid · QA sign-off' `in_progress` on the PR's
    head sha, whether the draft succeeded or failed — a required check that is never posted
    blocks the PR forever (spec Review Note 3). Only for a dossier that ratifies
    `qa_test_owner` (the same condition the draft itself used). Runs after the draft's own
    outcome is already recorded and **never** changes `cmd_qe_draft`'s exit code: every
    failure here — a missing repo connection, no credential, a `403` naming
    `GitHubPermissionMissing`, any other exception — is caught and written to the dossier's
    meta as `qa_check_error` instead of raised (VD7: no fallback credential, no retry)."""
    from agent_monitoring.api._helpers import dossier_required_personas, merge_dossier_meta, split_dossier_claims

    ratified = dossier_required_personas(dossier).get("ratified") or []
    if "qa_test_owner" not in ratified:
        return
    conn = monitoring_db.get_connection()
    try:
        try:
            connection = _resolve_repo_connection(conn, org_id, dossier_id, run.get("repo") or "")
            owner, repo_name = (git_credentials.repo_full_name_from_url(connection.get("remote_url")) or "").split("/", 1)
            credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
            if credential is None:
                raise _QeDraftFailure(f"no GitHub credential for {owner}/{repo_name} (the org's GitHub App installation)")
            pr_number = run.get("pr_number") or 0
            pr = get_pull_request(credential[1], owner, repo_name, pr_number)
            head_sha = (pr.get("head") or {}).get("sha")
            check_id = create_check_run(
                credential[1], owner, repo_name,
                head_sha=head_sha, name=QA_CHECK_NAME, status="in_progress",
                title=QA_CHECK_NAME, summary=summary,
                details_url=_dossier_details_url(org_id, dossier_id),
            )
            _, meta = split_dossier_claims(dossier.get("claims_json"))
            existing_runs = meta.get("qa_check_runs") or {}
            key = f"{owner}/{repo_name}#{pr_number}"
            merge_dossier_meta(conn, org_id, dossier_id, {"qa_check_runs": {**existing_runs, key: check_id}})
        except GitHubPermissionMissing as e:
            merge_dossier_meta(conn, org_id, dossier_id, {"qa_check_error": str(e)})
        except Exception as e:  # noqa: BLE001 — VD3: any other failure is recorded, never raised
            merge_dossier_meta(conn, org_id, dossier_id, {"qa_check_error": f"{type(e).__name__}: {e}"})
    finally:
        conn.close()


def cmd_qe_draft(args: argparse.Namespace) -> int:
    org_id, dossier_id, run_id = args.org_id, args.dossier_id, args.run_id
    conn = monitoring_db.get_connection()
    try:
        run = monitoring_db.get_run(conn, org_id, run_id)
        if run is None:
            print(f"Error: no run {run_id!r} for org {org_id!r}.", file=sys.stderr)
            return 1
        dossier = monitoring_db.get_dossier(conn, org_id, dossier_id)
        if dossier is None:
            print(f"Error: no dossier {dossier_id!r} for org {org_id!r}.", file=sys.stderr)
            return 1

        # U17's skip-if-exists guard (Review Note 3): a draft already sitting for this
        # dossier means skip, unless it was sent back (superseded is the sent-back
        # shape — a fresh version is expected). A `draft`/`signed` current row skips.
        existing = _existing_test_plan(conn, org_id, dossier_id)
        if existing is not None and existing["status"] in ("draft", "signed"):
            print(f"{{\"skipped\": \"a {existing['status']} test_plan already exists for dossier {dossier_id!r}\"}}")
            return 0
    finally:
        conn.close()

    run_record = start_run_record(
        tenant_id=org_id, repo=run.get("repo") or "", pr_number=run.get("pr_number") or 0,
        action="qe-draft", initiated_by=args.initiated_by, dossier_id=dossier_id,
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            connection = _resolve_repo_connection(conn, org_id, dossier_id, run.get("repo") or "")
            spec_packet = _admitted_feature_spec(conn, org_id, dossier_id)
            brief = monitoring_db.get_dossier_feature_brief(conn, org_id, dossier_id)
            # unit U21 (ADR 0208 §2 VD5): the product's §11 gives the QE call something to
            # ground a risk in, same as the "Past incidents" block does for planning.
            product_risks_section = monitoring_db.get_baseline_section(conn, org_id, dossier["product_id"], "11")
            product_risks_text = (product_risks_section or {}).get("text") or ""

            from agent_monitoring.api._helpers import _compose_feature_brief_log  # ADR 0131, VD3 — sanctioned lazy import (map/02)

            composed_log = _compose_feature_brief_log(conn, org_id, dossier)
        finally:
            conn.close()

        pr_number = run.get("pr_number") or 0
        owner, repo_name = (git_credentials.repo_full_name_from_url(connection.get("remote_url")) or "").split("/", 1)
        conn = monitoring_db.get_connection()
        try:
            credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
        finally:
            conn.close()
        if credential is None:
            raise _QeDraftFailure(f"no GitHub credential for {owner}/{repo_name} (the org's GitHub App installation)")
        diff_text, _files, _metadata = fetch_pr_diff_via_api(credential[1], owner, repo_name, pr_number)
        # ADR 0229 §5: the PR's own test files, by path, over the whole diff (`_files` stops at 30)
        _test_paths, test_diff, rest_diff = changed_test_files(diff_text)

        with per_run_checkout(org_id, connection["id"]) as clone_dir:
            config = load_config(clone_dir, agent="qa_engineering")
            if not config_has_credentials(config):
                raise _QeDraftFailure("LLM API key not found in environment or config files")
            test_layout = list_test_layout(clone_dir)
            try:
                draft = QeAgent(build_llm_client(config)).draft(
                    spec_payload=spec_packet.get("payload_json"),
                    patch=rest_diff,
                    changed_tests=test_diff,
                    brief_text={"brief": brief, "log": composed_log},
                    test_layout=test_layout,
                    product_risks_text=product_risks_text,
                )
            except QeDraftError as e:
                raise _QeDraftFailure(str(e)) from e

        coverage_notes = draft["coverage_notes"]
        if draft.get("question"):
            coverage_notes = f'{coverage_notes}\n\nQuestion for the signer: {draft["question"]}'
        test_plan_payload = {
            "cases": draft["cases"],
            "coverage_notes": coverage_notes,
            "plain_summary": draft["plain_summary"],
            # `_regenerate_recycled_packet` (agent_monitoring/api/_helpers.py) replays this
            # exact invocation on a recycle — the QE block used to stash this pointing back
            # at `agent-cli build`; now that the draft itself lives here, it points at
            # itself so a QA reviewer's "send back" keeps working (ADR 0202 §3 left this
            # open; recorded as closed here rather than silently dropped).
            "_recycle_action": "qe-draft",
            "_recycle_argv": ["--org-id", org_id, "--dossier-id", dossier_id, "--run-id", run_id],
        }
        conn = monitoring_db.get_connection()
        try:
            existing = _existing_test_plan(conn, org_id, dossier_id)
            if existing is not None and existing["status"] == "superseded":
                # A sent-back draft — this call regenerates it (U17 Review Note 1's
                # recycle/skip-if-exists asymmetry, carried forward unchanged).
                monitoring_db.supersede_packet(
                    conn, org_id, existing["id"], payload_json=test_plan_payload,
                    producer="agent", produced_by="qe",
                )
            else:
                monitoring_db.create_packet(
                    conn, org_id, type="test_plan", producer="agent", produced_by="qe",
                    subject_type="dossier", subject_id=dossier_id,
                    payload_json=test_plan_payload, status="draft",
                )
            brief_note = draft["coverage_notes"]
            if draft.get("question"):
                brief_note += f" Question for the signer: {draft['question']}"
            # unit U21 (ADR 0208 §2 VD5/VD6): the after-build risks layer rides this same
            # append entry, informational only — never signed, omitted when empty.
            brief_entry = {"gate": "test_coverage", "text": brief_note}
            if draft.get("risks"):
                brief_entry["risks"] = draft["risks"]
            monitoring_db.append_dossier_feature_brief(conn, org_id, dossier_id, brief_entry)
        finally:
            conn.close()
    except Exception as e:
        error_text = f"{type(e).__name__}: {e}"
        finish_run_record(run_record.run_id, status="failed", context=_empty_context(), error=error_text)
        print(f"Error: test plan NOT drafted: {error_text}", file=sys.stderr)
        # ADR 0207 §1/§3 (VD3): the check opens even when the draft fails — a failure must
        # be visible on the PR, never silently pass. This never changes the exit code below.
        _open_qa_check(org_id, dossier_id, run, dossier, summary=error_text)
        return 1

    finish_run_record(run_record.run_id, status="succeeded", context=_empty_context())
    print(f'{{"dossier_id": "{dossier_id}", "status": "drafted"}}')
    _open_qa_check(org_id, dossier_id, run, dossier, summary=draft["plain_summary"])
    return 0


def _empty_context():
    from agent_core.context.context_bus import ContextBus

    return ContextBus()
