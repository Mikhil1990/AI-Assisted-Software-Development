"""SRE reliability-posture signal collection (spec phase-b/25 unit R10, ADR 0061 §1 — the
SRE agent is a *problem-finder*).

`collect_signals(...)` is a deterministic, no-LLM pass that gathers what R6, R8 and the
architecture-compliance audit already know into one `SignalBundle` for `SREAgent`:

- cloud inventory + presence/absence drift (unit R6 — skip when no cloud is bound)
- recent CI pipeline runs (unit R8 — skip when no CI system is given)
- the latest architecture-compliance `audit_reports` row (`phase-4/01` — consumed, not re-run)
- recent incident postmortems (`<repo>/incidents/*.md` — skip when there are none)

Every sub-signal is tagged `present` / `absent` — a missing source is recorded, never an
error (VD3, D1's rule). This module issues only read calls (it reuses the R6/R8 read
adapters and one store read); it proposes nothing and opens no gate.
`tests/agent_core/test_cloud_query_readonly.py` greps this file.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class SubSignal:
    name: str
    present: bool
    data: Any = None
    note: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "present": self.present, "data": self.data, "note": self.note}


@dataclass
class SignalBundle:
    cloud_inventory: SubSignal
    cloud_drift: SubSignal
    pipeline_runs: SubSignal
    architecture_audit: SubSignal
    incidents: SubSignal

    def to_dict(self) -> dict:
        return {
            "cloud_inventory": self.cloud_inventory.to_dict(),
            "cloud_drift": self.cloud_drift.to_dict(),
            "pipeline_runs": self.pipeline_runs.to_dict(),
            "architecture_audit": self.architecture_audit.to_dict(),
            "incidents": self.incidents.to_dict(),
        }

    def absent_sources(self) -> List[str]:
        return [
            s.name
            for s in (
                self.cloud_inventory, self.cloud_drift, self.pipeline_runs,
                self.architecture_audit, self.incidents,
            )
            if not s.present
        ]


def _cloud_signals(repo_root: Path, tenant_env) -> tuple:
    if tenant_env is None:
        absent = SubSignal("cloud inventory", False, note="no cloud connected")
        return absent, SubSignal("cloud drift", False, note="no cloud connected")
    from agent_core.infra_audit import (
        discover_bicep_files,
        run_live_drift_check,
        run_live_inventory,
    )

    inv_sig = SubSignal("cloud inventory", False, note="read failed")
    drift_sig = SubSignal("cloud drift", False, note="not checked")
    try:
        report = run_live_inventory(tenant_env)
        inv_sig = SubSignal(
            "cloud inventory", True,
            data=[{"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
                  for r in report.resources],
        )
    except (ValueError, ImportError) as exc:
        return SubSignal("cloud inventory", False, note=str(exc)), drift_sig
    try:
        if getattr(tenant_env, "cloud_provider", None) == "azure" and discover_bicep_files(repo_root):
            drift = run_live_drift_check(repo_root, tenant_env)
            drift_sig = SubSignal(
                "cloud drift", True,
                data={
                    "missing": [{"symbolic_name": d.symbolic_name, "resource_type": d.resource_type}
                                for d in drift.missing],
                    "undeclared": [{"symbolic_name": d.symbolic_name, "resource_type": d.resource_type}
                                   for d in drift.undeclared],
                },
            )
        else:
            drift_sig = SubSignal("cloud drift", False, note="drift check is Azure + Bicep only")
    except (ValueError, ImportError) as exc:
        drift_sig = SubSignal("cloud drift", False, note=str(exc))
    return inv_sig, drift_sig


def _pipeline_signal(ci_system: Optional[str], ctx) -> SubSignal:
    if not ci_system:
        return SubSignal("pipeline runs", False, note="no CI system specified")
    try:
        from agent_core.integrations import pipeline_query

        pipelines = pipeline_query.list_pipelines(ci_system, ctx)
        runs: list = []
        for p in pipelines:
            for r in pipeline_query.recent_runs(ci_system, p.id, ctx, limit=10):
                runs.append({
                    "pipeline": p.name, "id": r.id, "status": r.status,
                    "conclusion": r.conclusion, "failed": r.failed,
                })
        return SubSignal("pipeline runs", True, data=runs)
    except (ValueError, ImportError) as exc:
        return SubSignal("pipeline runs", False, note=str(exc))


def _architecture_audit_signal() -> SubSignal:
    try:
        from agent_monitoring import db as monitoring_db

        conn = monitoring_db.get_connection()
        try:
            row = monitoring_db.get_latest_audit_report(conn, kind="compliance")
        finally:
            conn.close()
    except Exception as exc:  # a store read that failed is an absent signal, not a crash
        return SubSignal("architecture audit", False, note=str(exc))
    if not row:
        return SubSignal("architecture audit", False, note="no compliance audit has been run")
    import json

    try:
        findings = json.loads(row["findings_json"])
    except (ValueError, KeyError, TypeError):
        findings = []
    return SubSignal(
        "architecture audit", True,
        data={"findings": findings, "narrative": row.get("narrative")},
    )


def _incident_signal(repo_root: Path) -> SubSignal:
    from agent_core.logs.store import load_agent_view

    view = load_agent_view()  # the one loader: mirror + app-recorded incidents, deduped
    if view is not None:
        records = [
            {"title": str(i.get("title", "")), "date": str(i.get("date") or i.get("incident_date") or ""),
             "severity": str(i.get("severity") or "")}
            for i in view[0]
        ]
        if records:
            return SubSignal("incidents", True, data=records)
        return SubSignal("incidents", False, note="no incidents recorded for this product")
    incidents_dir = repo_root / "incidents"
    if not incidents_dir.is_dir():
        return SubSignal("incidents", False, note="no <repo>/incidents/ directory")
    from agent_core.agents.incident_learning import _parse_postmortem

    records = []
    for path in sorted(incidents_dir.glob("*.md")):
        data = _parse_postmortem(path)
        if data:
            records.append({
                "title": str(data.get("title", path.stem)),
                "date": str(data.get("date", "")),
                "severity": str(data.get("severity", "")),
            })
    if not records:
        return SubSignal("incidents", False, note="incidents/ is empty or unparseable")
    return SubSignal("incidents", True, data=records)


def collect_signals(
    repo_root: Path,
    tenant_env=None,
    ci_system: Optional[str] = None,
    pipeline_ctx=None,
) -> SignalBundle:
    """Gather the reliability-posture signals deterministically. `tenant_env` bound ⇒ the
    R6 cloud read runs; `ci_system` given ⇒ the R8 pipeline read runs (`pipeline_ctx` is
    the `PipelineQueryContext`); the architecture-compliance audit and incidents are read
    from local state. Any source that is missing or errors is tagged `absent` — never
    fatal (VD3)."""
    repo_root = Path(repo_root)
    inv_sig, drift_sig = _cloud_signals(repo_root, tenant_env)
    return SignalBundle(
        cloud_inventory=inv_sig,
        cloud_drift=drift_sig,
        pipeline_runs=_pipeline_signal(ci_system, pipeline_ctx),
        architecture_audit=_architecture_audit_signal(),
        incidents=_incident_signal(repo_root),
    )
