import hmac
import json
import os
import subprocess
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from agent_monitoring import auth, db
from agent_monitoring.auth import AuthConfig, Identity

TEMPLATES_DIR = Path(__file__).parent / "templates"

PIPELINE_STAGES = ["product_understanding", "incident_learning", "change_impact", "code_correction"]


class JobCreateRequest(BaseModel):
    """POST /api/jobs body — `argv` is the exact CLI args that would follow `agent-cli
    <action>` from a terminal (see agent_core/orchestrator.py::enqueue_job's docstring
    for why: passed through verbatim rather than re-derived from a second flag-mapping
    layer that would drift from agent_core/cli.py's actual argparse definitions). No
    `tenant_id`/`org_id` field: the org is the caller's authenticated org and nothing
    else (spec-plan.md § Review Notes #1) — allowing the client to name one here would
    reopen the exact hole this task closes on the query-param routes."""

    action: str
    argv: List[str] = Field(default_factory=list)
    priority: int = 0
    timeout_seconds: int = 1800


class OrgCreateRequest(BaseModel):
    name: str


class OrgUpdateRequest(BaseModel):
    name: str


class InviteCreateRequest(BaseModel):
    email: str


class RepoConnectionCreateRequest(BaseModel):
    """`cache_config_ref` is a name resolved through agent_core/secrets.py::SecretResolver
    at use time — never a plaintext credential (ADR 0015). There is deliberately no
    `access_token` field."""

    provider: str
    remote_url: str
    default_branch: Optional[str] = None
    cache_mode: str = "customer_vpc"
    cache_config_ref: Optional[str] = None


class ApiTokenCreateRequest(BaseModel):
    name: str
    expires_in_days: Optional[int] = None


class AgentSettingUpdateRequest(BaseModel):
    """PATCH /api/orgs/{org_id}/agents/{name} body — enabled is the only writable state
    (D2): no `repo_scope`, per D2's org-wide-only resolution."""

    enabled: bool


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


def _agent_card(entry: dict, org_id: str, org_setting: Optional[dict]) -> dict:
    """Join a registry.py entry (spec: phase-d/02, D1) with this org's
    org_agent_settings row — a missing row means default-enabled (spec's Data Changes
    note)."""
    return {**entry, "enabled": org_setting["enabled"] if org_setting else True}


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


def approve_approval(conn, org_id: str, approval_id: str) -> dict:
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


def reject_approval(conn, org_id: str, approval_id: str, reason: str) -> dict:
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


def _check_csrf(identity: Identity, provided: Optional[str]) -> None:
    """CSRF only applies to cookie-authenticated requests (D9/ADR 0020) — `local` never
    issues a session cookie at all, and a bearer PAT has no ambient browser credential
    for a forged cross-site request to ride on, so both are exempt by construction."""
    if identity.auth_source != "cookie":
        return
    if not provided or not identity.csrf or not hmac.compare_digest(provided, identity.csrf):
        raise HTTPException(status_code=403, detail="CSRF token missing or invalid")


def _require_org_membership(conn, identity: Identity, org_id: str) -> dict:
    """Permission-denied distinguishable from not-found (spec-plan.md Implementation
    Plan step 8): an org that doesn't exist is 404; an org that exists but the caller
    isn't a member of is 403. Only used for routes that name an org explicitly in the
    path — the run/job/approval routes never let the caller name an org at all, so
    there's no "exists but not yours" case to distinguish there."""
    org = db.get_org(conn, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Org not found")
    if not db.is_org_member(conn, org_id, identity.user_id):
        raise HTTPException(status_code=403, detail="Not a member of this org")
    return org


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

    # Read once at process start (D11) — every request below consults this same
    # cached value, never re-reads config, never infers the mode from OIDC presence.
    # `hosted` with incomplete OIDC config raises here, failing the app's construction
    # (and therefore `agent-cli serve`'s boot) rather than serving unauthenticated.
    auth_config: AuthConfig = auth.load_auth_config()

    app = FastAPI(title="Agent Monitoring Platform", lifespan=lifespan)
    app.state.db_path = db_path
    app.state.worker_pool = worker_pool
    app.state.auth_config = auth_config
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
        allow_credentials=True,
    )

    oauth_client = None
    if auth_config.mode == "hosted":
        from authlib.integrations.starlette_client import OAuth
        from starlette.middleware.sessions import SessionMiddleware

        # Transient storage for the OIDC authorization-code+PKCE round trip's
        # state/nonce/code_verifier only — unrelated to, and a different cookie than,
        # the long-lived HttpOnly session cookie auth.py issues on a successful callback.
        app.add_middleware(
            SessionMiddleware,
            secret_key=auth_config.session_secret,
            session_cookie="agent_platform_oauth_state",
            max_age=600,
            same_site="lax",
            https_only=True,
        )

        oauth = OAuth()
        oauth.register(
            name="oidc",
            server_metadata_url=f"{auth_config.oidc_issuer.rstrip('/')}/.well-known/openid-configuration",
            client_id=auth_config.oidc_client_id,
            client_secret=auth_config.oidc_client_secret,
            client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
        )
        oauth_client = oauth.oidc

    def get_conn():
        conn = db.get_connection(app.state.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def get_identity(request: Request) -> Identity:
        """One dependency, two extractors (spec-plan.md step 5): a session cookie or a
        `Authorization: Bearer` PAT, both resolving to the same (user, org) shape.
        Nothing downstream knows which surface the caller came in on except via
        `auth_source`, which only gates CSRF enforcement."""
        if auth_config.mode == "local":
            conn = db.get_connection(app.state.db_path)
            try:
                auth.ensure_local_identity(conn)
            finally:
                conn.close()
            return Identity(org_id=auth.LOCAL_ORG_ID, user_id=auth.LOCAL_USER_ID, email=None, auth_source="local")

        cookie_token = request.cookies.get(auth.SESSION_COOKIE_NAME)
        if cookie_token:
            payload = auth.decode_session_token(auth_config, cookie_token)
            if payload:
                return Identity(
                    org_id=payload["org_id"],
                    user_id=payload["sub"],
                    email=None,
                    auth_source="cookie",
                    csrf=payload.get("csrf"),
                )

        authz_header = request.headers.get("authorization", "")
        if authz_header.lower().startswith("bearer "):
            token = authz_header[len("bearer "):].strip()
            token_hash = auth.hash_api_token(token)
            conn = db.get_connection(app.state.db_path)
            try:
                token_row = db.get_api_token_by_hash(conn, token_hash)
                if token_row and (not token_row["expires_at"] or token_row["expires_at"] > _now_iso()):
                    db.touch_api_token(conn, token_row["id"])
                    return Identity(
                        org_id=token_row["org_id"], user_id=token_row["user_id"], email=None, auth_source="bearer"
                    )
            finally:
                conn.close()

        raise HTTPException(status_code=401, detail="Authentication required")

    def require_csrf_header(request: Request, identity: Identity = Depends(get_identity)) -> Identity:
        _check_csrf(identity, request.headers.get("x-csrf-token"))
        return identity

    def require_csrf_form(identity: Identity = Depends(get_identity), csrf_token: Optional[str] = Form(None)) -> Identity:
        _check_csrf(identity, csrf_token)
        return identity

    # --- Auth (D1/D9/D11, ADR 0020) --------------------------------------

    @app.get("/api/me")
    def api_me(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            orgs = [{"id": auth.LOCAL_ORG_ID, "name": "Local"}] if identity.auth_source == "local" else [
                {"id": o["id"], "name": o["name"]} for o in db.list_orgs_for_user(conn, identity.user_id)
            ]
        finally:
            conn.close()
        return {
            "user_id": identity.user_id,
            "org_id": identity.org_id,
            "auth_mode": auth_config.mode,
            "orgs": orgs,
        }

    @app.post("/auth/logout")
    def auth_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(auth.SESSION_COOKIE_NAME)
        resp.delete_cookie(auth.CSRF_COOKIE_NAME)
        return resp

    if oauth_client is not None:

        @app.get("/auth/login")
        async def auth_login(request: Request):
            redirect_uri = request.url_for("auth_callback")
            return await oauth_client.authorize_redirect(request, redirect_uri)

        @app.get("/auth/callback")
        async def auth_callback(request: Request):
            token = await oauth_client.authorize_access_token(request)
            userinfo = token.get("userinfo")
            if not userinfo:
                userinfo = await oauth_client.userinfo(token=token)
            oidc_subject = userinfo["sub"]
            email = userinfo.get("email") or f"{oidc_subject}@unknown"

            conn = db.get_connection(app.state.db_path)
            try:
                user = db.get_user_by_oidc_subject(conn, oidc_subject)
                if user is None:
                    # First sign-in (D3): a personal org is created in the same pass,
                    # so a solo user never sees an org-creation step.
                    user_id = str(uuid.uuid4())
                    db.create_user(
                        conn, user_id, email=email, oidc_subject=oidc_subject, display_name=userinfo.get("name")
                    )
                    org_id = str(uuid.uuid4())
                    db.create_org(conn, org_id, name=f"{email}'s Org")
                    db.add_org_member(conn, org_id, user_id)
                else:
                    user_id = user["id"]
                    orgs = db.list_orgs_for_user(conn, user_id)
                    org_id = orgs[0]["id"]
            finally:
                conn.close()

            csrf_value = auth.new_csrf_token()
            session_token = auth.create_session_token(auth_config, user_id, org_id, csrf_value)
            resp = RedirectResponse(url="/app")
            resp.set_cookie(
                auth.SESSION_COOKIE_NAME,
                session_token,
                httponly=True,
                secure=True,
                samesite="lax",
                max_age=auth.SESSION_TTL_SECONDS,
            )
            resp.set_cookie(
                auth.CSRF_COOKIE_NAME,
                csrf_value,
                httponly=False,
                secure=True,
                samesite="lax",
                max_age=auth.SESSION_TTL_SECONDS,
            )
            return resp

    # --- Orgs, members, invites, repo connections ------------------------

    @app.get("/api/orgs")
    def api_list_orgs(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            if identity.auth_source == "local":
                return [{"id": auth.LOCAL_ORG_ID, "name": "Local"}]
            return db.list_orgs_for_user(conn, identity.user_id)
        finally:
            conn.close()

    @app.post("/api/orgs")
    def api_create_org(body: OrgCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            org_id = str(uuid.uuid4())
            db.create_org(conn, org_id, body.name)
            db.add_org_member(conn, org_id, identity.user_id)
            return db.get_org(conn, org_id)
        finally:
            conn.close()

    @app.patch("/api/orgs/{org_id}")
    def api_update_org(org_id: str, body: OrgUpdateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not body.name.strip():
                raise HTTPException(status_code=422, detail="Org name cannot be empty")
            db.update_org_name(conn, org_id, body.name.strip())
            return db.get_org(conn, org_id)
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/members")
    def api_list_members(org_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_org_members(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/invites")
    def api_create_invite(org_id: str, body: InviteCreateRequest, identity: Identity = Depends(require_csrf_header)):
        """No roles in v1 (D6) — an invite is membership grant, nothing more. A teammate
        who has never signed in yet has no `users` row (users are created only via OIDC
        sign-in, matched on `oidc_subject`), so there is nothing to add to `org_members`
        until they sign in themselves; this route only completes for an email that
        already has an account."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            invitee = db.get_user_by_email(conn, body.email)
            if not invitee:
                raise HTTPException(
                    status_code=404,
                    detail="No account exists yet for that email — they must sign in once before they can be added.",
                )
            db.add_org_member(conn, org_id, invitee["id"])
            return {"org_id": org_id, "user_id": invitee["id"], "email": body.email}
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/repos")
    def api_list_repos(org_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_repo_connections(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos")
    def api_create_repo(org_id: str, body: RepoConnectionCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            connection_id = str(uuid.uuid4())
            db.create_repo_connection(
                conn,
                connection_id,
                org_id,
                provider=body.provider,
                remote_url=body.remote_url,
                default_branch=body.default_branch,
                cache_mode=body.cache_mode,
                cache_config=body.cache_config_ref,
            )
            return db.get_repo_connection(conn, org_id, connection_id)
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/repos/{repo_id}")
    def api_delete_repo(org_id: str, repo_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.delete_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return {"ok": True}
        finally:
            conn.close()

    # --- Bearer PATs (D9, ADR 0020) ---------------------------------------

    @app.get("/api/tokens")
    def api_list_tokens(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            tokens = db.list_api_tokens(conn, identity.user_id)
        finally:
            conn.close()
        # Never the secret — prefix + created/last-used only (API Contract).
        return [
            {
                "id": t["id"],
                "name": t["name"],
                "prefix": t["prefix"],
                "created_at": t["created_at"],
                "last_used_at": t["last_used_at"],
                "expires_at": t["expires_at"],
                "revoked_at": t["revoked_at"],
            }
            for t in tokens
        ]

    @app.post("/api/tokens")
    def api_create_token(body: ApiTokenCreateRequest, identity: Identity = Depends(require_csrf_header)):
        plaintext, prefix, token_hash = auth.generate_api_token()
        expires_at = None
        if body.expires_in_days:
            from datetime import datetime, timedelta, timezone

            expires_at = (datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)).isoformat()

        conn = db.get_connection(app.state.db_path)
        try:
            if identity.auth_source == "local":
                auth.ensure_local_identity(conn)
            token_id = str(uuid.uuid4())
            db.create_api_token(
                conn, token_id, identity.user_id, identity.org_id, body.name, token_hash, prefix, expires_at
            )
        finally:
            conn.close()
        # The plaintext appears exactly once, here, and is never recoverable afterward.
        return {"id": token_id, "name": body.name, "prefix": prefix, "token": plaintext, "expires_at": expires_at}

    @app.delete("/api/tokens/{token_id}")
    def api_revoke_token(token_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.revoke_api_token(conn, identity.user_id, token_id):
                raise HTTPException(status_code=404, detail="Token not found")
            return {"ok": True}
        finally:
            conn.close()

    # --- JSON API -----------------------------------------------------

    @app.get("/api/runs")
    def api_list_runs(status: Optional[str] = None, limit: int = 50, offset: int = 0, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_runs(conn, identity.org_id, status=status, limit=limit, offset=offset)
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return run

    @app.get("/api/runs/{run_id}/context")
    def api_get_run_context(run_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
            snapshot = db.get_context_snapshot(conn, run_id) if run else None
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
    def api_stats(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.get_stats(conn, identity.org_id)
        finally:
            conn.close()

    # --- Agent registry (Phase D spec 02) --------------------------------

    @app.get("/api/agents")
    def api_list_agents(identity: Identity = Depends(get_identity)):
        from agent_core.agents.registry import get_agent_registry

        conn = db.get_connection(app.state.db_path)
        try:
            settings_by_name = {
                s["agent_name"]: s for s in db.list_org_agent_settings(conn, identity.org_id)
            }
            return [
                _agent_card(entry, identity.org_id, settings_by_name.get(entry["name"]))
                for entry in get_agent_registry()
            ]
        finally:
            conn.close()

    @app.get("/api/agents/{name}")
    def api_get_agent(name: str, identity: Identity = Depends(get_identity)):
        from agent_core.agents.registry import get_agent_registry

        entry = next((e for e in get_agent_registry() if e["name"] == name), None)
        if not entry:
            raise HTTPException(status_code=404, detail="Agent not found")
        conn = db.get_connection(app.state.db_path)
        try:
            setting = db.get_org_agent_setting(conn, identity.org_id, name)
            recent_runs = [
                r for r in db.list_runs(conn, identity.org_id, limit=200) if r.get("action") == name
            ][:10]
        finally:
            conn.close()
        card = _agent_card(entry, identity.org_id, setting)
        card["recent_runs"] = recent_runs
        return card

    @app.patch("/api/orgs/{org_id}/agents/{name}")
    def api_update_agent_setting(
        org_id: str,
        name: str,
        body: AgentSettingUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        from agent_core.agents.registry import get_agent_registry

        if not any(e["name"] == name for e in get_agent_registry()):
            raise HTTPException(status_code=404, detail="Agent not found")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.set_org_agent_setting(conn, org_id, name, body.enabled, identity.user_id)
        finally:
            conn.close()

    # --- Job queue (Orchestrator v1) ------------------------------------

    @app.post("/api/jobs")
    def api_create_job(job: JobCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            setting = db.get_org_agent_setting(conn, identity.org_id, job.action)
            if setting and not setting["enabled"]:
                raise HTTPException(status_code=403, detail=f"Agent '{job.action}' is disabled for this org")
            job_id = db.create_job(
                conn,
                identity.org_id,
                action=job.action,
                args_json=json.dumps({"argv": job.argv}),
                priority=job.priority,
                timeout_seconds=job.timeout_seconds,
            )
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.get("/api/jobs")
    def api_list_jobs(status: Optional[str] = None, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_jobs(conn, identity.org_id, status=status)
        finally:
            conn.close()

    @app.get("/api/jobs/{job_id}")
    def api_get_job(job_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            job = db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/pause")
    def api_pause_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.pause_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not queued (already running/paused/finished)")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/resume")
    def api_resume_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.resume_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not paused")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            result = db.cancel_job(conn, identity.org_id, job_id)
            if result is None:
                raise HTTPException(status_code=404, detail="Job not found")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.get("/api/approvals")
    def api_list_approvals(status: Optional[str] = None, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_approvals(conn, identity.org_id, status=status)
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/approve")
    def api_approve(approval_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return approve_approval(conn, identity.org_id, approval_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/reject")
    def api_reject(
        approval_id: str,
        reason: str = Form(...),
        identity: Identity = Depends(get_identity),
        csrf_token: Optional[str] = Form(None),
    ):
        _check_csrf(identity, csrf_token)
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return reject_approval(conn, identity.org_id, approval_id, reason)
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
    def ui_run_list(request: Request, status: Optional[str] = None, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            runs = db.list_runs(conn, identity.org_id, status=status, limit=100)
        finally:
            conn.close()
        return templates.TemplateResponse(
            request, "run_list.html", {"runs": runs, "status": status}
        )

    @app.get("/runs/{run_id}")
    def ui_run_detail(request: Request, run_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
            snapshot = db.get_context_snapshot(conn, run_id) if run else None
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
    def ui_approvals(request: Request, status: Optional[str] = "pending", identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            approvals = db.list_approvals(conn, identity.org_id, status=status if status else None)
        finally:
            conn.close()
        csrf_token = identity.csrf if identity.auth_source == "cookie" else None
        return templates.TemplateResponse(
            request, "approvals.html", {"approvals": approvals, "status": status, "csrf_token": csrf_token}
        )

    @app.post("/ui/approvals/{approval_id}/approve")
    def ui_approve(approval_id: str, identity: Identity = Depends(require_csrf_form)):
        conn = db.get_connection(app.state.db_path)
        try:
            approve_approval(conn, identity.org_id, approval_id)
        except (LookupError, ValueError, RuntimeError):
            pass  # surfaced via status staying pending on the inbox page for v1
        finally:
            conn.close()
        return RedirectResponse(url="/approvals", status_code=303)

    @app.post("/ui/approvals/{approval_id}/reject")
    def ui_reject(
        approval_id: str,
        reason: str = Form(...),
        identity: Identity = Depends(get_identity),
        csrf_token: Optional[str] = Form(None),
    ):
        _check_csrf(identity, csrf_token)
        conn = db.get_connection(app.state.db_path)
        try:
            reject_approval(conn, identity.org_id, approval_id, reason)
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


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
