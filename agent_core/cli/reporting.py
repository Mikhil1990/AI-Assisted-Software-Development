"""agent-cli report-run / report-baseline / report-docs-mirror, plus the fail-open spool + input-gated baseline-section report the onboarding steps reuse."""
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


def cmd_report_run(args: argparse.Namespace) -> int:
    """Report an already-completed native-skill run to the hosted backend (phase-b/13,
    ADR 0044). Fail-open: the ONLY non-zero exit is a usage error (argparse). A rejected
    PAT, an unreachable host, a 5xx, a timeout — all append the record to
    ~/.agent-platform/spool/runs.jsonl and exit 0. Reads AGENT_PLATFORM_API_URL and
    AGENT_PLATFORM_PAT from the environment; both unset ⇒ spool silently (the developer
    has not opted in). Every invocation flushes the spool oldest-first before posting."""
    from datetime import datetime, timezone

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled run(s); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    missing = [
        name
        for name, val in (("--action", args.action), ("--status", args.status), ("--started-at", args.started_at))
        if not val
    ]
    if missing:
        report_run_parser_error = f"report-run: the following arguments are required: {', '.join(missing)}"
        print(report_run_parser_error, file=sys.stderr)
        return 2

    repo = args.repo or Path(args.repo_path).resolve().name
    body: dict = {
        "action": args.action,
        "repo": repo,
        "pr_number": args.pr,
        "status": args.status,
        "started_at": args.started_at,
        "completed_at": args.completed_at or datetime.now(timezone.utc).isoformat(),
    }
    if args.report_file:
        body["report"] = Path(args.report_file).read_text(encoding="utf-8")
    if args.error:
        body["error"] = args.error
    if args.context_file:
        body["context_snapshot"] = json.loads(Path(args.context_file).read_text(encoding="utf-8"))

    run_id = None
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_run

        try:
            run_id = post_run(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    if run_id is not None:
        # Mirrors instrumentation.RUN_ID_MARKER_PREFIX so the skill can cite the run.
        print(f"AGENT_PLATFORM_RUN_ID:{run_id}")
        return 0

    dropped = _append_spool(body)
    if pat:
        msg = (
            f"run not reported ({reason}); spooled to ~/.agent-platform/spool/runs.jsonl, "
            "will retry on the next agent-cli report-run"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return 0


def _flush_baseline_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled baseline section oldest-first (sibling of `_flush_spool`).
    Stop at the first failure, keeping that record and all after it."""
    from agent_core.hosted_client import HostedClientError, post_baseline_section

    lines = _spool_lines(BASELINE_SPOOL_PATH)
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_baseline_section(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, BASELINE_SPOOL_PATH)
    return flushed, len(remainder), error


def cmd_report_baseline(args: argparse.Namespace) -> int:
    """Report one derived arc42 baseline section to the hosted backend (unit D1,
    ADR 0047 — sibling of `agent-cli report-run`). Fail-open: the ONLY non-zero exit is a
    usage error. A rejected PAT, an unreachable host, a 5xx, a timeout — all append the
    record to ~/.agent-platform/spool/baseline.jsonl and exit 0. Reads
    AGENT_PLATFORM_API_URL and AGENT_PLATFORM_PAT; both unset ⇒ spool silently. Every
    invocation flushes the spool oldest-first before posting."""
    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_baseline_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled section(s); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    text = args.text
    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8")

    missing = [
        name
        for name, val in (
            ("--repo-connection-id", args.repo_connection_id),
            ("--arc42-section", args.arc42_section),
            ("--text/--text-file", text),
        )
        if not val
    ]
    if missing:
        print(
            f"report-baseline: the following arguments are required: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 2

    body: dict = {
        "repo_connection_id": args.repo_connection_id,
        "arc42_section": args.arc42_section,
        "text": text,
    }
    if args.produced_by:
        body["produced_by"] = args.produced_by
    if getattr(args, "input_digest", None):
        body["input_digest"] = args.input_digest

    result = _post_or_spool_baseline(body, api_url=api_url, pat=pat, flush_error=flush_error)
    if result is not None:
        print(
            f"baseline section {result.get('arc42_section')} "
            f"v{result.get('version')} ({result.get('status')})"
        )
    return 0


def _post_or_spool_baseline(
    body: dict, *, api_url: Optional[str], pat: Optional[str], flush_error: str = ""
) -> Optional[dict]:
    """Fail-open POST of one baseline section to `POST /api/baseline/sections` (unit D1).

    Returns the server's `{arc42_section, version, status}` on success, else `None` after
    appending `body` to `~/.agent-platform/spool/baseline.jsonl` for the next flush. Never
    raises for a transport/auth/5xx failure — the spool is the retry mechanism (ADR 0044
    style). Shared by `agent-cli report-baseline` and `derive_and_report_baseline_section`.
    """
    have_creds = bool(api_url and pat)
    reason = ""
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_baseline_section

        try:
            return post_baseline_section(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    dropped = _append_spool(body, BASELINE_SPOOL_PATH)
    if pat:
        msg = (
            f"baseline section not reported ({reason}); spooled to "
            "~/.agent-platform/spool/baseline.jsonl, will retry on the next "
            "agent-cli report-baseline"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return None


def _flush_doc_mirror_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled docs-mirror batch oldest-first (sibling of
    `_flush_baseline_spool`). Stop at the first failure, keeping that record and all
    after it."""
    from agent_core.hosted_client import HostedClientError, post_docs_mirror_files

    lines = _spool_lines(DOC_MIRROR_SPOOL_PATH)
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_docs_mirror_files(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder, DOC_MIRROR_SPOOL_PATH)
    return flushed, len(remainder), error


def cmd_report_docs_mirror(args: argparse.Namespace) -> int:
    """Report the current documentation file set for one repo connection to the hosted
    backend (unit D7, ADR 0075 — sibling of `agent-cli report-baseline`). Fail-open: the
    ONLY non-zero exit is a usage error. A rejected PAT, an unreachable host, a 5xx, a
    timeout — all append the record to ~/.agent-platform/spool/docs-mirror.jsonl and exit
    0. Reads AGENT_PLATFORM_API_URL and AGENT_PLATFORM_PAT; both unset ⇒ spool silently.
    Every invocation flushes the spool oldest-first before posting.

    `--files-json` points at a file holding `[{"path": ..., "text": ...}, ...]` — the
    *complete* current file set for the connection (the backend reconciles to exactly
    this list, ADR 0075 Decision 3)."""
    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    have_creds = bool(api_url and pat)

    flush_error = ""
    if have_creds:
        flushed, pending, flush_error = _flush_doc_mirror_spool(api_url, pat)
        if flushed or pending:
            print(f"flushed {flushed} spooled docs-mirror batch(es); {pending} still pending")

    if getattr(args, "flush_only", False):
        return 0

    missing = [
        name
        for name, val in (
            ("--repo-connection-id", args.repo_connection_id),
            ("--files-json", args.files_json),
        )
        if not val
    ]
    if missing:
        print(
            f"report-docs-mirror: the following arguments are required: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 2

    files = json.loads(Path(args.files_json).read_text(encoding="utf-8"))
    body: dict = {"repo_connection_id": args.repo_connection_id, "files": files}

    have_creds = bool(api_url and pat)
    reason = ""
    result = None
    if have_creds and not flush_error:
        from agent_core.hosted_client import HostedClientError, post_docs_mirror_files

        try:
            result = post_docs_mirror_files(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            reason = str(exc)
    elif flush_error:
        reason = f"spool flush failed ({flush_error})"
    else:
        reason = "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT not set"

    if result is not None:
        print(f"docs-mirror reported: {len(result.get('files', []))} file(s)")
        return 0

    dropped = _append_spool(body, DOC_MIRROR_SPOOL_PATH)
    if pat:
        msg = (
            f"docs-mirror not reported ({reason}); spooled to "
            "~/.agent-platform/spool/docs-mirror.jsonl, will retry on the next "
            "agent-cli report-docs-mirror"
        )
        if dropped:
            msg += f" — spool cap reached, dropped {dropped} oldest record(s)"
        print(msg, file=sys.stderr)
    return 0


def _input_document_file_set(input_doc: dict) -> set:
    """Every repo-relative path already named in an assembled input document — the
    authoritative candidate list an `llm` `realized_by` entry must be a member of
    (spec phase-d/11 Review Note: the model selects a subset, it never introduces a
    path). Parses the `Name (path)` codebase-map-summary tokens plus any plain string
    that looks like a path."""
    found: set = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            for m in re.findall(r"\(([^()]+\.[A-Za-z0-9_]+)\)", v):
                found.add(m)
            if "/" in v and " " not in v and v.count(".") >= 1:
                found.add(v)

    walk(input_doc)
    return found


def derive_and_report_baseline_section(
    section: str,
    input_doc: dict,
    *,
    llm_client,
    repo_connection_id: str,
    produced_by: Optional[str] = None,
    structural_paths: Optional[list] = None,
) -> dict:
    """Input-gated draft-and-report of one arc42 baseline section (unit D1, ADR 0048).

    1. compute `input_digest` from `input_doc` + the section's `prompt_version`
    2. if the backend already holds that digest for this section → **skip** (no LLM call,
       no POST) and return `{"arc42_section", "input_digest", "skipped": True}`
    3. otherwise draft the prose with `BaselineDeriver(llm_client)` and report it through
       the same fail-open spool path `agent-cli report-baseline` uses

    A digest-GET transport failure is treated as "proceed to draft" (fail-open). Callers:
    `cmd_onboard_repo` (01/03/12) and `cmd_open_dossier` (11/10).
    """
    from agent_core.baseline_deriver import (
        BaselineDeriver,
        PRODUCED_BY,
        compute_input_digest,
        load_section_prompt,
        structural_artifacts,
    )
    from agent_core.hosted_client import HostedClientError, get_baseline_section_digest

    _sys, _user, prompt_version = load_section_prompt(section)
    digest = compute_input_digest(section, input_doc, prompt_version)

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")

    if api_url and pat:
        try:
            stored = get_baseline_section_digest(
                api_url=api_url, pat=pat,
                repo_connection_id=repo_connection_id, arc42_section=section,
            )
            if stored is not None and stored == digest:
                return {"arc42_section": section, "input_digest": digest, "skipped": True}
        except HostedClientError:
            pass  # fail-open: draft anyway

    derived = BaselineDeriver(llm_client).derive(section, input_doc)
    text = derived.text

    # Correspondence edges (spec phase-d/11, VD1/VD5): the deterministic structural spine
    # from the same input document + the LLM `realized_by` enrichment, filtered to the
    # paths the input document actually offered (the model narrows within candidates, it
    # never introduces a path). Best-effort — an edge failure must not stop the report.
    correspondence: list = []
    try:
        structural = sorted({p for p in (structural_paths or []) if p})
        candidates = set(structural) | _input_document_file_set(input_doc)
        correspondence = [{"artifact_path": p, "source": "structural"} for p in structural]
        emitted = set(structural)
        for p in derived.realized_by:
            if p in candidates and p not in emitted:
                emitted.add(p)
                correspondence.append({"artifact_path": p, "source": "llm"})
    except Exception as exc:  # noqa: BLE001 - edges are best-effort (phase-c/02 contract)
        logger.warning("correspondence edge assembly skipped for section %s: %s", section, exc)
        correspondence = []

    body = {
        "repo_connection_id": repo_connection_id,
        "arc42_section": section,
        "text": text,
        "produced_by": produced_by or PRODUCED_BY.get(section),
        "input_digest": digest,
        "correspondence": correspondence,
    }

    flushed_error = ""
    if api_url and pat:
        _f, _p, flushed_error = _flush_baseline_spool(api_url, pat)
    result = _post_or_spool_baseline(body, api_url=api_url, pat=pat, flush_error=flushed_error)
    if result is None:
        return {"arc42_section": section, "input_digest": digest, "spooled": True}
    return {**result, "input_digest": digest, "skipped": False}
