"""agent-cli propose-guardrail / sync-docs / index-docs / materialize-session-digests / write-session-digest."""
import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.context.context_bus import ContextBus, FeatureSpecBuildApproval, PolicyGuardrailCandidate
from agent_core.models.providers import create_config_from_dict
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.code_correction import CodeCorrectionAgent, apply_and_propose_patch
from agent_core.agents.feature_planning import FeaturePlanningAgent
from agent_core.agents.feature_build import FeatureBuildAgent
from agent_core.agents.pr_review import PRReviewAgent
from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError
from agent_core.agents.audit import ArchitectureAuditAgent
from agent_core.agents.infra_audit import InfraDigestAgent
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.audit import run_deterministic_pass
from agent_core.infra_audit import (
    discover_bicep_files,
    run_live_drift_check,
    run_live_inventory,
    run_template_parsing,
)
from agent_core.models.tenant import (
    AwsEnvironment,
    AzureEnvironment,
    GcpEnvironment,
    TenantEnvironment,
)
from agent_core.context.codebase_map import CodebaseMap
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_local_repo_path,
)
from agent_core.git_context import format_no_diff_help, resolve_impact_diff
from agent_core import git_credentials
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, resolve_sandbox_config, truncate_diff
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)


def cmd_propose_guardrail(args: argparse.Namespace) -> int:
    """Deterministic guardrail-approval step (no LLM call) — persists a candidate
    constitution rule authored elsewhere (natively, by a Claude Code incident-learning
    skill session reasoning about an RCA) as a `policy_guardrail` approval. Mirrors
    apply-patch: this agent never derives the rule itself, incident_learning.py stays
    deterministic (phase-3/01), and the RCA narrative that produced this rule is not a
    separate report artifact (phase-3/05 Task 01 Step 3 correction, 2026-08-24)."""
    repo_root = Path(args.repo_path).resolve()
    org_id = getattr(args, "org_id", None)
    candidate = PolicyGuardrailCandidate(
        category=args.category,
        rule_text=args.rule_text,
        source_incident=args.source_incident,
        implicated_files=args.implicated_files or [],
        rationale=args.rationale or "",
        repo_root=str(repo_root),
        rules_path=args.rules_path,
        repo_connection_id=getattr(args, "connection_id", None) or "",
    )

    run_record = start_run_record(
        tenant_id=org_id or "local",
        repo=repo_root.name,
        pr_number=0,
        action="propose-guardrail",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    conn = monitoring_db.get_connection()
    try:
        approval_id = monitoring_db.create_guardrail_approval(
            conn, run_record.run_id, candidate.model_dump_json()
        )
        from agent_monitoring.notifications import notify_approval_created

        notify_approval_created(
            "policy_guardrail",
            run_record.run_id,
            conn=conn,
            org_id=run_record.tenant_id,
            approval_id=approval_id,
        )
    finally:
        conn.close()

    finish_run_record(
        run_record.run_id,
        status="pending_approval",
        context=ContextBus(metadata={"repo_root": str(repo_root), "guardrail_candidate": candidate.model_dump()}),
    )
    print(json.dumps({"approval_id": approval_id, "run_id": run_record.run_id}, indent=2))
    return 0


def cmd_sync_docs(args: argparse.Namespace) -> int:
    """Sync Confluence/Notion pages into local markdown under constitution/docs/ — a
    one-time/on-demand pull, not a live query on every agent run. Matches the wedge's
    local-first architecture: ProductUnderstandingAgent already only reads local files
    (codebase-map.json, product-rules.md), and now also lists constitution/docs/*.md."""
    repo_root = Path(args.repo_path).resolve()
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = repo_root / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    written: List[Path] = []

    if args.source == "confluence":
        from agent_core.integrations.confluence import confluence_client_from_env, page_to_markdown_doc

        client = confluence_client_from_env()
        if not client:
            print(
                "Error: set CONFLUENCE_BASE_URL, CONFLUENCE_EMAIL, and CONFLUENCE_API_TOKEN.",
                file=sys.stderr,
            )
            return 1
        if args.page_id:
            pages = [client.get_page(pid) for pid in args.page_id]
        elif args.space_key:
            pages = [client.get_page(p["id"]) for p in client.list_space_pages(args.space_key, limit=args.limit)]
        else:
            print("Error: --page-id or --space-key is required for --source confluence", file=sys.stderr)
            return 1
        for page in pages:
            doc = page_to_markdown_doc(page, client.base_url)
            path = output_dir / f"confluence-{page.get('id')}.md"
            path.write_text(doc, encoding="utf-8")
            written.append(path)

    elif args.source == "notion":
        from agent_core.integrations.notion import blocks_to_markdown, notion_client_from_env, page_to_markdown_doc

        client = notion_client_from_env()
        if not client:
            print("Error: set NOTION_API_KEY.", file=sys.stderr)
            return 1
        if not args.page_id:
            print("Error: --page-id is required for --source notion", file=sys.stderr)
            return 1
        for page_id in args.page_id:
            page = client.get_page(page_id)
            body_md = blocks_to_markdown(client.get_block_children(page_id))
            doc = page_to_markdown_doc(page, body_md)
            path = output_dir / f"notion-{page_id}.md"
            path.write_text(doc, encoding="utf-8")
            written.append(path)

    else:
        print(f"Error: unknown --source {args.source!r} (expected confluence or notion)", file=sys.stderr)
        return 1

    for path in written:
        print(f"Wrote {path}")
    print(f"\nSynced {len(written)} doc(s) to {output_dir}")
    return 0


def cmd_index_docs(args: argparse.Namespace) -> int:
    """Build the Docs<->Code Bridge Index (Phase C): parse Markdown headings under
    constitution/, incidents/, docs/ into sections, resolve which codebase-map.json
    files each section discusses, and write the result to a small local SQLite bridge
    table. ProductUnderstandingAgent then uses it to filter synced_docs by relevance to
    the current diff instead of listing every synced doc unconditionally. No LLM call;
    re-run any time docs or codebase-map.json change (idempotent — replaces prior
    entries per doc, not additive)."""
    from agent_core.context import docs_bridge

    repo_root = Path(args.repo_path).resolve()
    db_path = Path(args.db_path) if args.db_path else None
    if db_path and not db_path.is_absolute():
        db_path = repo_root / db_path

    stats = docs_bridge.build_index(repo_root, db_path=db_path)
    resolved_path = docs_bridge.resolve_db_path(repo_root, db_path)
    print(
        f"Indexed {stats['docs_indexed']} doc(s), {stats['sections_indexed']} section(s), "
        f"{stats['mentions_indexed']} file mention(s) -> {resolved_path}"
    )
    return 0


def cmd_materialize_session_digests(args: argparse.Namespace) -> int:
    """Project closed sessions' digests (Phase D spec 09) onto
    `<repo>/session-digests/*.md` and re-index the bridge with that root included, so
    Product Understanding can retrieve them (D2/D5, Verified Decisions). Does not change
    `docs_bridge.DEFAULT_DOC_ROOTS` — the extra root is passed explicitly here only,
    per the task's own invariant that other `build_index()` callers stay unaffected."""
    from agent_core.context import docs_bridge

    repo_root = Path(args.repo_path).resolve()
    db_path = Path(args.db_path) if args.db_path else None
    if db_path and not db_path.is_absolute():
        db_path = repo_root / db_path

    conn = monitoring_db.get_connection()
    try:
        sessions = monitoring_db.list_org_sessions_with_digests(conn, args.org_id)
    finally:
        conn.close()

    written = docs_bridge.materialize_session_digests(repo_root, sessions)
    stats = docs_bridge.build_index(
        repo_root, doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + ("session-digests",), db_path=db_path
    )
    print(
        f"Materialized {written} session digest(s) -> {repo_root / 'session-digests'}; "
        f"indexed {stats['docs_indexed']} doc(s), {stats['sections_indexed']} section(s)"
    )
    return 0


def cmd_write_session_digest(args: argparse.Namespace) -> int:
    """Stage 2 of the two-stage session digest (Phase D spec 09 task 03, D9 / ADR 0049).
    Async job enqueued by the dossier-close path. Assembles a deterministic input
    document from the session's linked runs + bound dossier, computes its input digest,
    and **no-ops on a stored-digest match** — an unchanged re-run makes zero LLM calls.
    Otherwise it re-drafts the four narrative sections with an `LLMClient`, keeps the
    deterministic frontmatter, re-materialises, and stores the new input digest.

    Fail-open (unlike `cmd_onboard_repo`'s hard-fail): no LLM credentials, an LLM error,
    or an ingest failure all log and exit 0 — the Stage-1 deterministic digest stands. A
    dossier close must never be held hostage to this job."""
    from agent_core.agents import session_digest as sd
    from agent_core.context import docs_bridge

    org_id = args.org_id
    session_id = args.session_id
    repo_path = args.repo_path or os.environ.get("AGENT_REPO_ROOT")

    conn = monitoring_db.get_connection()
    try:
        session = monitoring_db.get_session(conn, org_id, session_id)
        if not session:
            print(f"session {session_id} not found for org {org_id}", file=sys.stderr)
            return 0
        runs = monitoring_db.list_session_runs(conn, session_id)
        context_jsons = [monitoring_db.get_context_snapshot(conn, r["run_id"]) for r in runs]
        dossier = (
            monitoring_db.get_dossier(conn, org_id, session["dossier_id"])
            if session.get("dossier_id") else None
        )
        closing_resolved_by = None
        if dossier and dossier.get("primary_run_id"):
            fs = [
                a for a in monitoring_db.list_approvals(conn, org_id)
                if a["run_id"] == dossier["primary_run_id"]
                and a["type"] == "feature_scope" and a["status"] == "approved"
            ]
            if fs:
                closing_resolved_by = fs[-1].get("resolved_by")

        input_document = sd.assemble_session_input_document(
            session, runs, context_jsons, dossier=dossier,
            closing_gate_resolved_by=closing_resolved_by,
        )
        _system, _user, prompt_version = sd.load_session_digest_prompt()
        computed = sd.compute_session_input_digest(input_document, prompt_version)

        if session.get("input_digest") == computed:
            print("write-session-digest: input unchanged; skipping (no LLM call)")
            return 0

        config = load_config(Path(repo_path) if repo_path else Path("."), agent="session_digest")
        if not config_has_credentials(config):
            print("write-session-digest: no LLM configured; keeping the deterministic digest")
            return 0

        try:
            draft = sd.SessionDigestDeriver(build_llm_client(config)).derive(input_document)
            new_markdown = sd.splice_llm_body(session["digest_markdown"], draft)
            monitoring_db.save_session_digest(
                conn, session_id, new_markdown,
                digest_path=session.get("digest_path"),
                expires_at=session.get("expires_at"),
            )
            monitoring_db.set_session_input_digest(conn, session_id, computed)
            sessions = monitoring_db.list_org_sessions_with_digests(conn, org_id)
        except Exception as exc:  # fail-open
            print(f"write-session-digest: draft/ingest failed ({exc}); Stage-1 digest stands", file=sys.stderr)
            return 0
    finally:
        conn.close()

    if repo_path:
        try:
            docs_bridge.materialize_session_digests(Path(repo_path).resolve(), sessions)
            docs_bridge.build_index(
                Path(repo_path).resolve(),
                doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + (docs_bridge.SESSION_DIGESTS_ROOT,),
            )
        except Exception as exc:  # fail-open
            print(f"write-session-digest: re-index failed ({exc}); digest saved, index stale", file=sys.stderr)
    print(f"write-session-digest: re-drafted digest for session {session_id}")
    return 0
