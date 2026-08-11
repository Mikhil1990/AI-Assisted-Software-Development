import json
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from agent_monitoring import db

TEMPLATES_DIR = Path(__file__).parent / "templates"

PIPELINE_STAGES = ["product_understanding", "incident_learning", "change_impact", "code_correction"]


def _run_gh(args: List[str]) -> Tuple[int, str, str]:
    """Shell out to the `gh` CLI. Isolated so tests can monkeypatch it."""
    try:
        result = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
        return result.returncode, result.stdout, result.stderr
    except Exception as exc:
        return -1, "", str(exc)


def derive_pipeline_stages(action: str, context: Optional[dict], run_status: str) -> List[dict]:
    """Derive per-stage reached/skipped/failed status from a persisted ContextBus snapshot.

    Only meaningful for `impact`/`correct` actions (the four-agent loop). A run record is
    only ever created *after* Product Understanding and Incident Learning have already
    completed (see agent_core/cli.py) — an earlier failure there means no run row exists
    at all — so both stages are "reached" whenever a run row exists for these actions.
    """
    if action not in ("impact", "correct"):
        return []

    context = context or {}
    stages = [
        {"name": "product_understanding", "label": "Product Understanding", "status": "reached"},
        {"name": "incident_learning", "label": "Incident Learning", "status": "reached"},
    ]

    change_impact_report = context.get("change_impact_report")
    if change_impact_report:
        cia_status = "reached"
    elif run_status == "failed":
        cia_status = "failed"
    else:
        cia_status = "skipped"
    stages.append({"name": "change_impact", "label": "Change Impact Analysis", "status": cia_status})

    if action == "correct":
        code_correction = context.get("code_correction")
        if code_correction:
            cc_status = "reached"
        elif run_status == "failed" and cia_status == "reached":
            cc_status = "failed"
        else:
            cc_status = "skipped"
        stages.append({"name": "code_correction", "label": "Code Correction", "status": cc_status})

    return stages


def _approve_patch_approval(conn, approval: dict) -> dict:
    """Resume the pre-apply gate: a human approved the patch, so now actually apply it
    on a branch, run the sandbox test command, and open a PR if it passes. On success,
    chains a new `code_correction_pr` approval for the usual merge-approval step; on
    failure, resolves this approval as 'apply_failed' rather than 'approved' since the
    human's approval didn't actually result in a PR to review."""
    from agent_core.agents.code_correction import apply_and_propose_patch
    from agent_monitoring.notifications import notify_approval_created

    data = json.loads(approval["patch_data"] or "{}")
    result = apply_and_propose_patch(
        repo_root=Path(data["repo_root"]),
        patch=data["patch"],
        explanation=data["explanation"],
        test_command=data["test_command"],
        incident_titles=data["incident_titles"],
        change_impact_report=data["change_impact_report"],
        branch_prefix=data.get("branch_prefix", "code-correction"),
    )

    if result.status == "proposed" and result.pr_url:
        db.resolve_approval(conn, approval["id"], status="approved")
        if approval["run_id"]:
            db.create_approval(conn, approval["run_id"], "code_correction_pr", result.pr_url)
            db.record_run_complete(conn, approval["run_id"], status="succeeded")
            notify_approval_created("code_correction_pr", approval["run_id"], pr_url=result.pr_url)
    else:
        db.resolve_approval(conn, approval["id"], status="apply_failed", reason=result.detail or result.status)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=result.detail or result.status)
    return db.get_approval(conn, approval["id"])


def approve_approval(conn, approval_id: str) -> dict:
    approval = db.get_approval(conn, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "code_correction_patch":
        return _approve_patch_approval(conn, approval)

    code, out, err = _run_gh(["pr", "merge", approval["pr_url"], "--merge"])
    if code != 0:
        raise RuntimeError(f"gh pr merge failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="approved")
    return db.get_approval(conn, approval_id)


def reject_approval(conn, approval_id: str, reason: str) -> dict:
    if not reason or not reason.strip():
        raise ValueError("A reject reason is required")

    approval = db.get_approval(conn, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "code_correction_patch":
        # No branch/PR exists yet at this stage — nothing to close on GitHub, just record it.
        db.resolve_approval(conn, approval_id, status="rejected", reason=reason)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Patch rejected: {reason}")
        return db.get_approval(conn, approval_id)

    code, out, err = _run_gh(["pr", "close", approval["pr_url"], "--comment", reason])
    if code != 0:
        raise RuntimeError(f"gh pr close failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="rejected", reason=reason)
    return db.get_approval(conn, approval_id)


def create_app(db_path: Optional[Path] = None) -> FastAPI:
    app = FastAPI(title="Agent Monitoring Platform")
    app.state.db_path = db_path
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["fromjson"] = json.loads

    def get_conn():
        conn = db.get_connection(app.state.db_path)
        try:
            yield conn
        finally:
            conn.close()

    # --- JSON API -----------------------------------------------------

    @app.get("/api/runs")
    def api_list_runs(tenant_id: Optional[str] = None, status: Optional[str] = None, limit: int = 50, offset: int = 0):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_runs(conn, tenant_id=tenant_id, status=status, limit=limit, offset=offset)
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return run

    @app.get("/api/runs/{run_id}/context")
    def api_get_run_context(run_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, run_id)
            snapshot = db.get_context_snapshot(conn, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        if not snapshot:
            return JSONResponse({"context": None, "pipeline_stages": []})
        context = json.loads(snapshot)
        stages = derive_pipeline_stages(run.get("action", ""), context, run.get("status", ""))
        return {"context": context, "pipeline_stages": stages}

    @app.get("/api/approvals")
    def api_list_approvals(status: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_approvals(conn, status=status)
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/approve")
    def api_approve(approval_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return approve_approval(conn, approval_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/reject")
    def api_reject(approval_id: str, reason: str = Form(...)):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return reject_approval(conn, approval_id, reason)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
        finally:
            conn.close()

    # --- Server-rendered UI --------------------------------------------
    # Plain HTML forms (no JS framework/CDN dependency) posting to the /ui/*
    # routes below, which call the same core functions as the JSON API and
    # redirect back — matches the "no build step, local-first" decision
    # without pulling in htmx as an external asset.

    @app.get("/")
    def ui_run_list(request: Request, tenant_id: Optional[str] = None, status: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            runs = db.list_runs(conn, tenant_id=tenant_id, status=status, limit=100)
        finally:
            conn.close()
        return templates.TemplateResponse(
            request, "run_list.html", {"runs": runs, "tenant_id": tenant_id, "status": status}
        )

    @app.get("/runs/{run_id}")
    def ui_run_detail(request: Request, run_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, run_id)
            snapshot = db.get_context_snapshot(conn, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        context = json.loads(snapshot) if snapshot else None
        stages = derive_pipeline_stages(run.get("action", ""), context, run.get("status", ""))
        return templates.TemplateResponse(
            request,
            "run_detail.html",
            {
                "run": run,
                "context": context,
                "context_json": json.dumps(context, indent=2) if context else None,
                "stages": stages,
            },
        )

    @app.get("/approvals")
    def ui_approvals(request: Request, status: Optional[str] = "pending"):
        conn = db.get_connection(app.state.db_path)
        try:
            approvals = db.list_approvals(conn, status=status if status else None)
        finally:
            conn.close()
        return templates.TemplateResponse(request, "approvals.html", {"approvals": approvals, "status": status})

    @app.post("/ui/approvals/{approval_id}/approve")
    def ui_approve(approval_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            approve_approval(conn, approval_id)
        except (LookupError, ValueError, RuntimeError):
            pass  # surfaced via status staying pending on the inbox page for v1
        finally:
            conn.close()
        return RedirectResponse(url="/approvals", status_code=303)

    @app.post("/ui/approvals/{approval_id}/reject")
    def ui_reject(approval_id: str, reason: str = Form(...)):
        conn = db.get_connection(app.state.db_path)
        try:
            reject_approval(conn, approval_id, reason)
        except (LookupError, ValueError, RuntimeError):
            pass
        finally:
            conn.close()
        return RedirectResponse(url="/approvals", status_code=303)

    return app
