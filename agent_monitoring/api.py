import json
import os
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from agent_monitoring import db

TEMPLATES_DIR = Path(__file__).parent / "templates"

PIPELINE_STAGES = ["product_understanding", "incident_learning", "change_impact", "code_correction"]


class JobCreateRequest(BaseModel):
    """POST /api/jobs body — `argv` is the exact CLI args that would follow `agent-cli
    <action>` from a terminal (see agent_core/orchestrator.py::enqueue_job's docstring
    for why: passed through verbatim rather than re-derived from a second flag-mapping
    layer that would drift from agent_core/cli.py's actual argparse definitions)."""

    action: str
    argv: List[str] = Field(default_factory=list)
    tenant_id: str = "local"
    priority: int = 0
    timeout_seconds: int = 1800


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


# No auth boundary yet (task 02, phase-d/01) — "local" is the only org that exists
# pre-hosted-onboarding, so it stands in for the authenticated org until the auth
# boundary derives a real one from the caller's credential.
_UNSCOPED_ORG_ID = "local"


def _approve_patch_approval(conn, approval: dict, org_id: str) -> dict:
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
    return db.get_approval(conn, org_id, approval["id"])


def approve_approval(conn, approval_id: str, org_id: str = _UNSCOPED_ORG_ID) -> dict:
    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "code_correction_patch":
        return _approve_patch_approval(conn, approval, org_id)

    code, out, err = _run_gh(["pr", "merge", approval["pr_url"], "--merge"])
    if code != 0:
        raise RuntimeError(f"gh pr merge failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="approved")
    return db.get_approval(conn, org_id, approval_id)


def reject_approval(conn, approval_id: str, reason: str, org_id: str = _UNSCOPED_ORG_ID) -> dict:
    if not reason or not reason.strip():
        raise ValueError("A reject reason is required")

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "code_correction_patch":
        # No branch/PR exists yet at this stage — nothing to close on GitHub, just record it.
        db.resolve_approval(conn, approval_id, status="rejected", reason=reason)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Patch rejected: {reason}")
        return db.get_approval(conn, org_id, approval_id)

    code, out, err = _run_gh(["pr", "close", approval["pr_url"], "--comment", reason])
    if code != 0:
        raise RuntimeError(f"gh pr close failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="rejected", reason=reason)
    return db.get_approval(conn, org_id, approval_id)


SPA_DIST_DIR = Path(__file__).parent / "frontend" / "dist"


def create_app(db_path: Optional[Path] = None, enable_worker_pool: bool = True) -> FastAPI:
    # Orchestrator v1's JobWorkerPool (agent_core/orchestrator.py) runs inside this
    # process — `agent-cli serve` is the only long-running process this wedge has, so
    # that's where the background job dispatcher lives too, started/stopped via the
    # app's lifespan. `enable_worker_pool=False` lets callers (or tests, if they ever
    # start using TestClient's context-manager form, which triggers lifespan) opt out
    # without needing a separate create_app variant.
    worker_pool = None
    if enable_worker_pool:
        from agent_core.orchestrator import JobWorkerPool

        worker_pool = JobWorkerPool(
            max_workers=int(os.environ.get("AGENT_ORCHESTRATOR_MAX_WORKERS", "2")),
            max_per_tenant=int(os.environ.get("AGENT_ORCHESTRATOR_MAX_PER_TENANT", "1")),
            agent_cli_command=os.environ.get("AGENT_ORCHESTRATOR_CLI_COMMAND", "agent-cli"),
            db_path=db_path,
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if worker_pool:
            worker_pool.start()
        yield
        if worker_pool:
            worker_pool.stop()

    app = FastAPI(title="Agent Monitoring Platform", lifespan=lifespan)
    app.state.db_path = db_path
    app.state.worker_pool = worker_pool
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["fromjson"] = json.loads

    # CORS for the Vite dev server (`npm run dev`, default port 5173) hitting /api/* on
    # this process's port (default 8000) during local frontend development. Backend still
    # binds 127.0.0.1 only (see agent-cli serve) — this only widens which *origins* on the
    # same machine may call it, not which hosts can reach it.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
            return db.list_runs(conn, tenant_id or _UNSCOPED_ORG_ID, status=status, limit=limit, offset=offset)
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str, tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, tenant_id or _UNSCOPED_ORG_ID, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return run

    @app.get("/api/runs/{run_id}/context")
    def api_get_run_context(run_id: str, tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, tenant_id or _UNSCOPED_ORG_ID, run_id)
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

    @app.get("/api/stats")
    def api_stats(tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.get_stats(conn, tenant_id or _UNSCOPED_ORG_ID)
        finally:
            conn.close()

    # --- Job queue (Orchestrator v1) ------------------------------------

    @app.post("/api/jobs")
    def api_create_job(job: JobCreateRequest):
        conn = db.get_connection(app.state.db_path)
        try:
            job_id = db.create_job(
                conn,
                job.tenant_id,
                action=job.action,
                args_json=json.dumps({"argv": job.argv}),
                priority=job.priority,
                timeout_seconds=job.timeout_seconds,
            )
            return db.get_job(conn, job_id)
        finally:
            conn.close()

    @app.get("/api/jobs")
    def api_list_jobs(status: Optional[str] = None, tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_jobs(conn, tenant_id or _UNSCOPED_ORG_ID, status=status)
        finally:
            conn.close()

    @app.get("/api/jobs/{job_id}")
    def api_get_job(job_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            job = db.get_job(conn, job_id)
        finally:
            conn.close()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/pause")
    def api_pause_job(job_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.pause_job(conn, job_id):
                raise HTTPException(status_code=409, detail="Job is not queued (already running/paused/finished)")
            return db.get_job(conn, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/resume")
    def api_resume_job(job_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.resume_job(conn, job_id):
                raise HTTPException(status_code=409, detail="Job is not paused")
            return db.get_job(conn, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel_job(job_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            result = db.cancel_job(conn, job_id)
            if result is None:
                raise HTTPException(status_code=404, detail="Job not found")
            return db.get_job(conn, job_id)
        finally:
            conn.close()

    @app.get("/api/approvals")
    def api_list_approvals(status: Optional[str] = None, tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_approvals(conn, tenant_id or _UNSCOPED_ORG_ID, status=status)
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
            runs = db.list_runs(conn, tenant_id or _UNSCOPED_ORG_ID, status=status, limit=100)
        finally:
            conn.close()
        return templates.TemplateResponse(
            request, "run_list.html", {"runs": runs, "tenant_id": tenant_id, "status": status}
        )

    @app.get("/runs/{run_id}")
    def ui_run_detail(request: Request, run_id: str, tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, tenant_id or _UNSCOPED_ORG_ID, run_id)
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
    def ui_approvals(request: Request, status: Optional[str] = "pending", tenant_id: Optional[str] = None):
        conn = db.get_connection(app.state.db_path)
        try:
            approvals = db.list_approvals(conn, tenant_id or _UNSCOPED_ORG_ID, status=status if status else None)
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

    # --- React/Vite SPA (Phase B v1.5) ----------------------------------
    # Mounted at /app, not at "/" — the plan calls for the SPA to eventually replace the
    # Jinja2 UI, but "not in the same pass — keeps a rollback path": the /, /runs/{id},
    # /approvals routes above stay exactly as they are so nothing that already works
    # today changes behavior. Serves the built static bundle only if `npm run build` has
    # been run (agent_monitoring/frontend/dist exists) — absent in a fresh checkout, so
    # this mount is skipped rather than erroring. See agent_monitoring/frontend/README.md
    # for the dev-mode (Vite dev server + this API's CORS) vs. build-and-mount workflow.
    if SPA_DIST_DIR.is_dir():
        from fastapi.responses import HTMLResponse
        from fastapi.staticfiles import StaticFiles

        # Hashed assets (JS/CSS) get their own mount, served as real static files.
        assets_dir = SPA_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/app/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

        # Everything else under /app/* (including deep client-side routes like
        # /app/runs/<id> on a hard refresh) serves the same index.html and lets
        # react-router-dom's client-side routing take over — StaticFiles(html=True)'s
        # index-serving only covers the mount root, not arbitrary sub-paths, so a plain
        # mount alone would 404 on refresh of any route but "/app/".
        index_html = (SPA_DIST_DIR / "index.html").read_text(encoding="utf-8")

        @app.get("/app")
        @app.get("/app/{full_path:path}")
        def spa_fallback(full_path: str = ""):
            return HTMLResponse(index_html)

    return app
