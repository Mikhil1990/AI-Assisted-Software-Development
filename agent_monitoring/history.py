import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "agent_history.jsonl"


class AgentRunRecord(BaseModel):
    run_id: str
    tenant_id: str
    repo: str
    pr_number: int
    action: str
    # ADR 0149 (unit R19): there is no more per-org deployment-mode switch. `"native"` is
    # the only value ever written now (ADR 0107 §1/§2); the column stays for history.
    deployment_model: str = "native"
    status: str
    started_at: str
    completed_at: Optional[str] = None
    error: Optional[str] = None
    report_chars: Optional[int] = None
    comment_action: Optional[str] = None
    initiated_by: Optional[str] = None
    # phase-b/11 (P6, ADR 0046). All nullable; `None` = "not captured for this engine",
    # never "$0" / "0 tokens". SDK engine → cost + tokens; legacy → tokens only
    # (cost_usd None, no rate table); native → all None. prompt_hash is the effective
    # prompt of the run's primary agent ("sha256:" + 16 hex chars).
    cost_usd: Optional[float] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    prompt_hash: Optional[str] = None
    # unit D14 (ADR 0107 §1/§2). The dossier/packet a native run was admitted against at
    # Step 0 — both optional, so reporting stays fail-open (ADR 0044) and a run with no
    # work request (change-impact, incident-learning) is unaffected. Never backfilled.
    dossier_id: Optional[str] = None
    packet_id: Optional[str] = None


class AgentHistoryEngine:
    """Append-only audit trail for agent runs (Model B requirement).

    Dual-writes to SQLite (`agent_monitoring/db.py`) alongside the JSONL log so Phase B's
    read API/UI has a queryable store. JSONL remains the source of truth for `list_runs`;
    a SQLite failure is logged and swallowed, never allowed to break the JSONL write.
    """

    def __init__(self, storage_path: Optional[Path] = None, sqlite_path: Optional[Path] = None):
        env_path = os.environ.get("AGENT_HISTORY_PATH")
        self.storage_path = storage_path or (Path(env_path) if env_path else DEFAULT_HISTORY_PATH)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.sqlite_path = sqlite_path

    def start_run(
        self,
        tenant_id: str,
        repo: str,
        pr_number: int,
        action: str,
        initiated_by: Optional[str] = None,
        dossier_id: Optional[str] = None,
    ) -> AgentRunRecord:
        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            repo=repo,
            pr_number=pr_number,
            action=action,
            status="running",
            started_at=datetime.now(timezone.utc).isoformat(),
            initiated_by=initiated_by,
            dossier_id=dossier_id,
        )
        self._append(record)
        self._write_sqlite_start(record)
        return record

    def complete_run(
        self,
        run_id: str,
        status: str,
        report: Optional[str] = None,
        error: Optional[str] = None,
        comment_action: Optional[str] = None,
        cost_usd: Optional[float] = None,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        prompt_hash: Optional[str] = None,
    ) -> None:
        report_chars = len(report) if report else None
        record = AgentRunRecord(
            run_id=run_id,
            tenant_id="",
            repo="",
            pr_number=0,
            action="",
            status=status,
            started_at="",
            completed_at=datetime.now(timezone.utc).isoformat(),
            error=error,
            report_chars=report_chars,
            comment_action=comment_action,
            cost_usd=cost_usd,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            prompt_hash=prompt_hash,
        )
        self._append(record, event_type="complete", patch_run_id=run_id)
        self._write_sqlite_complete(
            run_id, status, error, report_chars, comment_action,
            cost_usd, input_tokens, output_tokens, prompt_hash,
        )

    def record_terminal_run(self, record: AgentRunRecord) -> None:
        """Persist an already-completed run in one call — both JSONL events plus SQLite.

        For runs that executed outside this process and are reported after the fact
        (phase-b/13 native-skill runs, POST /api/runs). Unlike ``start_run`` /
        ``complete_run``, the caller owns ``run_id`` and the real
        ``started_at`` / ``completed_at`` timestamps. ``record`` must already carry a
        terminal ``status``. JSONL stays the source of truth (ADR 0009); the SQLite
        dual-write is best-effort exactly as in ``start_run``.
        """
        self._append(record, event_type="start")
        self._append(
            AgentRunRecord(
                run_id=record.run_id,
                tenant_id=record.tenant_id,
                repo=record.repo,
                pr_number=record.pr_number,
                action=record.action,
                status=record.status,
                started_at=record.started_at,
                completed_at=record.completed_at,
                error=record.error,
                report_chars=record.report_chars,
                cost_usd=record.cost_usd,
                input_tokens=record.input_tokens,
                output_tokens=record.output_tokens,
                prompt_hash=record.prompt_hash,
            ),
            event_type="complete",
            patch_run_id=record.run_id,
        )
        # `record` is already terminal, so the single INSERT OR REPLACE writes the final
        # row (status + completed_at included) — no separate complete write needed.
        self._write_sqlite_start(record)

    def _append(
        self,
        record: AgentRunRecord,
        event_type: str = "start",
        patch_run_id: Optional[str] = None,
    ) -> None:
        entry = {"event": event_type, **record.model_dump(exclude_none=True)}
        if patch_run_id:
            entry["patch_run_id"] = patch_run_id
        try:
            with open(self.storage_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as exc:
            logger.error("Failed to write agent history: %s", exc)

    def _write_sqlite_start(self, record: AgentRunRecord) -> None:
        try:
            from agent_monitoring import db

            conn = db.get_connection(self.sqlite_path)
            try:
                db.record_run_start(conn, record)
            finally:
                conn.close()
        except Exception as exc:
            logger.error("Failed to dual-write agent run start to SQLite: %s", exc)

    def _write_sqlite_complete(
        self,
        run_id: str,
        status: str,
        error: Optional[str],
        report_chars: Optional[int],
        comment_action: Optional[str],
        cost_usd: Optional[float] = None,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        prompt_hash: Optional[str] = None,
    ) -> None:
        try:
            from agent_monitoring import db

            conn = db.get_connection(self.sqlite_path)
            try:
                db.record_run_complete(
                    conn, run_id, status, error=error, report_chars=report_chars,
                    comment_action=comment_action, cost_usd=cost_usd,
                    input_tokens=input_tokens, output_tokens=output_tokens,
                    prompt_hash=prompt_hash,
                )
            finally:
                conn.close()
        except Exception as exc:
            logger.error("Failed to dual-write agent run completion to SQLite: %s", exc)

    def list_runs(self, org_id: str, limit: int = 50) -> List[dict]:
        if not self.storage_path.is_file():
            return []

        runs: dict = {}
        with open(self.storage_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                if entry.get("event") == "start":
                    runs[entry["run_id"]] = entry
                elif entry.get("event") == "complete" and entry.get("patch_run_id"):
                    run_id = entry["patch_run_id"]
                    if run_id in runs:
                        runs[run_id].update(
                            {
                                "status": entry.get("status"),
                                "completed_at": entry.get("completed_at"),
                                "error": entry.get("error"),
                                "report_chars": entry.get("report_chars"),
                                "comment_action": entry.get("comment_action"),
                            }
                        )

        result = [r for r in runs.values() if r.get("tenant_id") == org_id]
        return sorted(result, key=lambda r: r.get("started_at", ""), reverse=True)[:limit]
