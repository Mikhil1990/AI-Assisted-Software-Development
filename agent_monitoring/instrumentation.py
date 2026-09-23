import logging
import sys
from pathlib import Path
from typing import Optional

from agent_core.context.context_bus import ContextBus
from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

logger = logging.getLogger(__name__)

# Printed to stderr by every start_run_record() call so a caller that only has the CLI
# subprocess's captured output (agent_core/orchestrator.py::_run_job, which merges
# stderr into stdout) can recover the run_id without a second query. This is the only
# link between a queued job and the run its subprocess produces — jobs.run_id is set
# from this marker in complete_job(), see orchestrator.py's _extract_run_id_marker().
RUN_ID_MARKER_PREFIX = "AGENT_PLATFORM_RUN_ID:"


def start_run_record(
    tenant_id: str,
    repo: str,
    pr_number: int,
    action: str,
    storage_path: Optional[Path] = None,
    sqlite_path: Optional[Path] = None,
    initiated_by: Optional[str] = None,
    dossier_id: Optional[str] = None,
) -> AgentRunRecord:
    """Start a run record (JSONL + SQLite dual-write via AgentHistoryEngine). ADR 0149
    (unit R19): there is no more deployment-mode switch to stamp — every caller here is
    an `agent-cli`-driven run, and `AgentRunRecord.deployment_model` defaults to
    `"native"` (ADR 0107 §1/§2). `dossier_id` (unit U18, ADR 0202 §2 VD6) joins this run
    to its dossier for a hosted job whose action has no other work-request field, e.g.
    `qe-draft`."""
    engine = AgentHistoryEngine(storage_path=storage_path, sqlite_path=sqlite_path)
    record = engine.start_run(
        tenant_id=tenant_id,
        repo=repo,
        pr_number=pr_number,
        action=action,
        initiated_by=initiated_by,
        dossier_id=dossier_id,
    )
    print(f"{RUN_ID_MARKER_PREFIX}{record.run_id}", file=sys.stderr, flush=True)
    return record


def finish_run_record(
    run_id: str,
    status: str,
    context: ContextBus,
    error: Optional[str] = None,
    report: Optional[str] = None,
    comment_action: Optional[str] = None,
    storage_path: Optional[Path] = None,
    sqlite_path: Optional[Path] = None,
) -> None:
    """Complete a run record and persist the ContextBus snapshot for the run-detail page.

    Best-effort: a snapshot-save failure is logged, never raised — matches the same error
    tolerance as the underlying JSONL/SQLite dual-write.
    """
    engine = AgentHistoryEngine(storage_path=storage_path, sqlite_path=sqlite_path)
    engine.complete_run(
        run_id,
        status=status,
        report=report,
        error=error,
        comment_action=comment_action,
        # phase-b/11 (P6): LLM usage totals + effective-prompt hash accumulated on the
        # ContextBus during the run. All Optional — None when nothing supplied a value.
        cost_usd=context.llm_cost_usd,
        input_tokens=context.llm_input_tokens,
        output_tokens=context.llm_output_tokens,
        prompt_hash=context.prompt_hash,
    )

    try:
        from agent_monitoring import db

        conn = db.get_connection(sqlite_path)
        try:
            db.save_context_snapshot(conn, run_id, context.to_json())
        finally:
            conn.close()
    except Exception as exc:
        logger.error("Failed to persist context snapshot for run %s: %s", run_id, exc)
