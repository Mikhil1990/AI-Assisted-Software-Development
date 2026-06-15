import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "agent_history.jsonl"


class AgentRunRecord(BaseModel):
    run_id: str
    tenant_id: str
    repo: str
    pr_number: int
    action: str
    deployment_model: str = "B"
    status: str
    started_at: str
    completed_at: Optional[str] = None
    error: Optional[str] = None
    report_chars: Optional[int] = None
    comment_action: Optional[str] = None


class AgentHistoryEngine:
    """Append-only audit trail for agent runs (Model B requirement)."""

    def __init__(self, storage_path: Optional[Path] = None):
        env_path = os.environ.get("AGENT_HISTORY_PATH")
        self.storage_path = storage_path or (Path(env_path) if env_path else DEFAULT_HISTORY_PATH)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def start_run(
        self,
        tenant_id: str,
        repo: str,
        pr_number: int,
        action: str,
        deployment_model: str = "B",
    ) -> AgentRunRecord:
        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            repo=repo,
            pr_number=pr_number,
            action=action,
            deployment_model=deployment_model,
            status="running",
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        self._append(record)
        return record

    def complete_run(
        self,
        run_id: str,
        status: str,
        report: Optional[str] = None,
        error: Optional[str] = None,
        comment_action: Optional[str] = None,
    ) -> None:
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
            report_chars=len(report) if report else None,
            comment_action=comment_action,
        )
        self._append(record, event_type="complete", patch_run_id=run_id)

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

    def list_runs(self, tenant_id: Optional[str] = None, limit: int = 50) -> List[dict]:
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

        result = list(runs.values())
        if tenant_id:
            result = [r for r in result if r.get("tenant_id") == tenant_id]
        return sorted(result, key=lambda r: r.get("started_at", ""), reverse=True)[:limit]
