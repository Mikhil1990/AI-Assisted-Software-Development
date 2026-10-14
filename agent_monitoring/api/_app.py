"""The application factory. Split from the old monolithic api.py per ADR 0088;
still imported as `agent_monitoring.api.create_app`.
"""

# ADR 0088 split: _helpers carries every module-level helper, Pydantic body and
# constant the factory and its routes close over. Pull the whole namespace in
# (including the underscore-prefixed helpers, which `import *` would skip).
from agent_monitoring.api import _helpers as _helpers
globals().update({_k: _v for _k, _v in vars(_helpers).items() if not _k.startswith("__")})
from fastapi import Response  # noqa: E402 - after the _helpers namespace pull above
from collections import deque  # noqa: E402 - after the _helpers namespace pull above
def create_app(
    db_path: Optional[Path] = None,
    enable_worker_pool: bool = True,
    enable_digest_scheduler: bool = True,
    enable_scheduler_loop: bool = True,
) -> FastAPI:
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

    # ADR 0023: digest-frequency notification email is a second daemon thread in this
    # same process, started/stopped the same way as worker_pool. In local/CLI mode (ADR
    # 0016) no conn/org_id ever reach notify_approval_created, so nothing is ever queued
    # and each pass is a harmless no-op — no need to gate this on auth mode.
    digest_scheduler = None
    if enable_digest_scheduler:
        from agent_core.orchestrator import DigestScheduler

        digest_scheduler = DigestScheduler(
            interval_seconds=float(os.environ.get("AGENT_DIGEST_INTERVAL_SECONDS", "3600")),
            db_path=db_path,
        )

    # Phase 4 spec 03 (Scheduled Audit Runner): a third daemon thread in this same
    # process, started/stopped the same way as worker_pool and digest_scheduler — the
    # shared cron trigger Cases 6/7 depend on. Only ever writes `jobs` rows via
    # enqueue_job(); never executes a scheduled action directly.
    scheduler_loop = None
    if enable_scheduler_loop:
        from agent_core.scheduler import SchedulerLoop

        scheduler_loop = SchedulerLoop(
            poll_interval=float(os.environ.get("AGENT_SCHEDULER_POLL_INTERVAL_SECONDS", "60")),
            db_path=db_path,
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if worker_pool:
            worker_pool.start()
        if digest_scheduler:
            digest_scheduler.start()
        if scheduler_loop:
            scheduler_loop.start()
        yield
        if worker_pool:
            worker_pool.stop()
        if digest_scheduler:
            digest_scheduler.stop()
        if scheduler_loop:
            scheduler_loop.stop()

    # Read once at process start (D11) — every request below consults this same
    # cached value, never re-reads config, never infers the mode from OIDC presence.
    # `hosted` with incomplete OIDC config raises here, failing the app's construction
    # (and therefore `agent-cli serve`'s boot) rather than serving unauthenticated.
    auth_config: AuthConfig = auth.load_auth_config()

    # Phase D spec 09 (task 02): session digests and file-context retrieval need a
    # filesystem path to the repo being worked on (to write/read `session-digests/*.md`
    # so docs_bridge can index them) — no per-org/per-repo filesystem resolver exists
    # anywhere else in this codebase (repo_connections only stores a remote_url and a
    # secrets-ref, never a local checkout path). Read once at process start, same
    # single-config-read convention as auth_config just above. `None` when unset — the
    # three routes that need it degrade to a clear 503 rather than a repo_root of ".".
    # User-confirmed scope for this pass: local/single-repo deployments only.
    repo_root_env = os.environ.get("AGENT_REPO_ROOT")
    session_repo_root: Optional[Path] = Path(repo_root_env).resolve() if repo_root_env else None

    app = FastAPI(title="Agent Monitoring Platform", lifespan=lifespan)
    app.state.db_path = db_path
    app.state.worker_pool = worker_pool
    app.state.digest_scheduler = digest_scheduler
    app.state.scheduler_loop = scheduler_loop
    app.state.auth_config = auth_config
    app.state.session_repo_root = session_repo_root
    # T3 connector-escalation git/`gh` publisher — the no-op base unless a hosted
    # deployment sets AGENT_PLATFORM_ESCALATION_PUBLISH (ADR 0089). Off by default so a
    # `/validate` call — including one made by the test suite — never mutates this repo.
    app.state.connector_escalation_publisher = _resolve_escalation_publisher()

    # Both no-ops unless their env var is set — see agent_monitoring/telemetry.py.
    telemetry.configure_azure_monitor(app)
    telemetry.configure_debug_capture(app)

    # The SPA bundle shipped ~242 KB uncompressed (~73 KB gzipped) because nothing
    # compressed it — the single biggest item on a cold dashboard load. 500 bytes is
    # above the point where framing overhead stops paying for itself, and text/event-stream
    # is excluded automatically by Starlette (it never buffers a streaming response).
    app.add_middleware(GZipMiddleware, minimum_size=500)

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

    # --- Auth (D1/D9/D11, ADR 0020) --------------------------------------

    def _me_payload(conn, identity: Identity, org_id: Optional[str] = None) -> dict:
        """Shared by `GET /api/me` and `POST /api/session/switch-org` so there is one
        representation of the identity shape, not two (spec-plan.md task 01 step 1).
        `org_id` overrides `identity.org_id` for the switch-org response, where the new
        cookie's org differs from the `Identity` resolved from the *old* cookie earlier
        in the same request."""
        effective_org = org_id or identity.org_id
        orgs = [
            {
                "id": o["id"],
                "name": o["name"],
                "role": db.get_org_role(conn, o["id"], identity.user_id),
            }
            for o in db.list_orgs_for_user(conn, identity.user_id)
        ]
        profile = db.get_user_profile(conn, identity.user_id) or {}
        return {
            "user_id": identity.user_id,
            "email": profile.get("email"),
            "first_name": profile.get("first_name"),
            "last_name": profile.get("last_name"),
            "job_title": profile.get("job_title"),
            "display_name": derive_display_name(profile.get("first_name"), profile.get("last_name")),
            "org_id": effective_org,
            # Caller's role in the *effective* org (Review Note 7 — per-current-org, not
            # global). Drives the SPA's admin-control gating; server-enforced by
            # `_require_org_admin` (ADR 0045, spec phase-b/10).
            "role": db.get_org_role(conn, effective_org, identity.user_id),
            "orgs": orgs,
        }

    @app.get("/api/me")
    def api_me(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return _me_payload(conn, identity)
        finally:
            conn.close()

    @app.put("/api/me/profile")
    def api_update_my_profile(body: ProfileUpdateRequest, identity: Identity = Depends(require_csrf_header)):
        """A person's own name and job title (ADR 0181) — the caller's row only, no admin
        gate (ADR 0045 governs org config, not a person's own name)."""
        conn = db.get_connection(app.state.db_path)
        try:
            db.update_user_profile(conn, identity.user_id, body.first_name, body.last_name, body.job_title)
            return _me_payload(conn, identity)
        finally:
            conn.close()

    @app.post("/auth/logout")
    def auth_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(auth.SESSION_COOKIE_NAME)
        resp.delete_cookie(auth.CSRF_COOKIE_NAME)
        return resp

    @app.get("/auth/login")
    async def auth_login(request: Request):
        redirect_uri = request.url_for("auth_callback")
        return await oauth_client.authorize_redirect(request, redirect_uri)

    @app.get("/auth/founder/{token}")
    async def auth_founder_start(token: str, request: Request):
        """Landing on a founder link redirects into the normal Auth0 flow (unit P8,
        ADR 0091 §2) — sign-in itself is unchanged; only what happens after it differs.
        The token rides through the OIDC round trip in the same transient,
        signed-cookie session `authorize_redirect` already uses for its own
        state/nonce/code_verifier (the `SessionMiddleware` registered above), under a
        key of its own so it never collides with authlib's. `_auth_callback_impl`
        pops it back out and validates it there — this route does not look the token
        up at all, so a bad/expired/consumed token here still degrades to an ordinary
        sign-in rather than a broken page before the user even reaches Auth0."""
        request.session["founder_token"] = token
        redirect_uri = request.url_for("auth_callback")
        return await oauth_client.authorize_redirect(request, redirect_uri)

    @app.get("/auth/callback")
    async def auth_callback(request: Request):
        """Thin wrapper around the real callback. This route used to fail as a bare 500 with
        no logging anywhere, which made a production sign-in outage undiagnosable — the
        container's stdout is block-buffered on App Service, so nothing reached the log
        stream either. Log the traceback (flushed, so buffering cannot swallow it) and
        return it in the response body only when AGENT_MONITORING_DEBUG_AUTH_ERRORS is set."""
        try:
            return await _auth_callback_impl(request)
        except HTTPException:
            # A deliberate, already-meaningful status (e.g. the 403 for an unverified
            # address trying to adopt an account) — not an unexpected failure.
            raise
        except Exception:
            tb = traceback.format_exc()
            logger.exception("OIDC callback failed")
            # print(flush=True) because uvicorn's stdout is block-buffered in the container;
            # logger alone has been observed not to reach the platform log stream.
            print("OIDC callback failed:\n" + tb, flush=True)
            if os.environ.get("AGENT_MONITORING_DEBUG_AUTH_ERRORS"):
                return JSONResponse(
                    status_code=500,
                    content={"error": "oidc_callback_failed", "traceback": tb.splitlines()[-30:]},
                )
            raise

    async def _auth_callback_impl(request: Request):
        token = await oauth_client.authorize_access_token(request)
        userinfo = token.get("userinfo")
        if not userinfo:
            userinfo = await oauth_client.userinfo(token=token)
        oidc_subject = userinfo["sub"]
        raw_email = userinfo.get("email")
        email = raw_email or f"{oidc_subject}@unknown"
        # Only a provider-verified address may adopt an existing account (see below).
        email_verified = bool(raw_email) and userinfo.get("email_verified") is True

        def _resolve_user() -> Tuple[str, Optional[str]]:
            """Org founding is founder-link-only (ADR 0091) — a sign-in with no org
            memberships returns `org_id=None`; it never creates one. Email
            normalization for account linking (VD11) lands with the founder-link
            path in Task 02, not here."""
            conn = db.get_connection(app.state.db_path)
            try:
                user = db.get_user_by_oidc_subject(conn, oidc_subject)
                if user is None:
                    # The identity provider changed (Entra ID -> Auth0, phase-b/12): the same
                    # person returns with a new `sub`, so no row matches on subject even though
                    # their account exists. Adopt it instead of inserting a duplicate, which
                    # violated UNIQUE(users.email) and broke sign-in in production.
                    #
                    # Linking on email is only safe for a provider-verified address, so an
                    # unverified one must never adopt an account — that would be an account
                    # takeover. Exactly one issuer is configured, so a verified address here
                    # identifies the same person across connections.
                    existing = db.get_user_by_email(conn, email)
                    if existing is not None:
                        if not email_verified:
                            raise HTTPException(
                                status_code=403,
                                detail="An account with this email already exists, but the "
                                "identity provider did not report the address as verified.",
                            )
                        db.update_user_oidc_subject(conn, existing["id"], oidc_subject)
                        orgs = db.list_orgs_for_user(conn, existing["id"])
                        org_id = orgs[0]["id"] if orgs else None
                        return existing["id"], org_id
                    # First sign-in with no founder-link token (ADR 0091): a user account is
                    # created with zero org memberships; the SPA shows the waiting screen
                    # until an admin adds them.
                    user_id = str(uuid.uuid4())
                    # Seed-once (ADR 0181 §3): only this create path carries the claims; the
                    # adoption path and returning sign-ins never touch the name columns.
                    db.create_user(
                        conn,
                        user_id,
                        email=email,
                        oidc_subject=oidc_subject,
                        first_name=userinfo.get("given_name"),
                        last_name=userinfo.get("family_name"),
                    )
                    return user_id, None
                orgs = db.list_orgs_for_user(conn, user["id"])
                org_id = orgs[0]["id"] if orgs else None
                return user["id"], org_id
            finally:
                conn.close()

        # Blocking DB work in an async route — off the event loop, same reason as
        # the activity stream above. This one runs on every sign-in, and on a first
        # sign-in it does three writes.
        user_id, org_id = await asyncio.to_thread(_resolve_user)

        # Founder-link consume (unit P8, ADR 0091 §2, VD1-VD5/VD14). Only attempted for
        # a waiting user (`org_id is None`) — an already-org-scoped sign-in has nothing
        # for a founder link to found. `request.session` is the same transient,
        # signed-cookie session `authorize_redirect` uses for its own OIDC state; the
        # token was stashed there by `/auth/founder/{token}` and is popped exactly once
        # here, whether or not it turns out to be usable.
        founder_token = request.session.pop("founder_token", None)
        founder_error: Optional[str] = None
        if founder_token and org_id is None:

            def _consume_founder_link() -> Tuple[Optional[str], Optional[str]]:
                conn = db.get_connection(app.state.db_path)
                try:
                    link = db.get_founder_link(conn, founder_token)
                    now = _now_iso()
                    if link is None or link["consumed_at"] is not None or link["expires_at"] <= now:
                        # Missing, already consumed, or past TTL — degrade to the ordinary
                        # zero-org sign-in path (Task 01), not an error (VD3, Step 3).
                        return None, None
                    if link["email"].strip().lower() != email.strip().lower() or not email_verified:
                        # A mismatched (or unverified) email does not consume the token,
                        # and must surface a message rather than silently skip founding
                        # (Step 3) — the signer needs to know to use the invited address.
                        return None, "email_mismatch"
                    if not db.consume_founder_link(conn, founder_token, user_id, now):
                        # Lost a race with a concurrent consume of the same token.
                        return None, None
                    new_org_id = str(uuid.uuid4())
                    # A default name, not a naming prompt (VD4 allows either shape for the
                    # smaller diff) — the new admin renames it via the existing
                    # PATCH /api/orgs/{org_id} control (Settings > Org) immediately after
                    # landing, the same control any org already uses to rename itself.
                    db.create_org(conn, new_org_id, name=f"{email.split('@')[0]}'s Team")
                    db.add_org_member(conn, new_org_id, user_id, role="admin")
                    return new_org_id, None
                finally:
                    conn.close()

            org_id, founder_error = await asyncio.to_thread(_consume_founder_link)

        csrf_value = auth.new_csrf_token()
        session_token = auth.create_session_token(auth_config, user_id, org_id, csrf_value)
        redirect_url = "/app?founder_error=email_mismatch" if founder_error == "email_mismatch" else "/app"
        resp = RedirectResponse(url=redirect_url)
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
            return db.list_orgs_for_user(conn, identity.user_id)
        finally:
            conn.close()

    @app.post("/api/orgs")
    def api_create_org(identity: Identity = Depends(require_csrf_header)):
        """In-app org creation is retired (unit P8, ADR 0091 VD10) — founder-link
        mint/consume is the only path to a new org. The route stays registered (rather
        than deleted) so a stale client gets an explicit 403 instead of a bare 404;
        it 403s unconditionally for every caller, admin included — there is no
        exception path."""
        raise HTTPException(
            status_code=403,
            detail="Creating a new organization in-app is no longer supported. Ask "
            "the product owner for a founder link to found a new team.",
        )

    @app.patch("/api/orgs/{org_id}")
    def api_update_org(org_id: str, body: OrgUpdateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if not body.name.strip():
                raise HTTPException(status_code=422, detail="Org name cannot be empty")
            db.update_org_name(conn, org_id, body.name.strip())
            return db.get_org(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/session/switch-org")
    def api_switch_org(body: OrgSwitchRequest, identity: Identity = Depends(require_csrf_header)):
        """Re-mints the session cookie for a different org (phase-d/04 D4, task 01 step 1).
        `identity.org_id` is baked into the cookie/PAT at mint time (auth.py's
        create_session_token) — there is no other way to change which org a session is
        scoped to. Cookie sessions only: a PAT is already minted per-org (spec 07's
        model), and `local` mode has exactly one org, so both 403 rather than switching."""
        if identity.auth_source != "cookie":
            raise HTTPException(
                status_code=403,
                detail="Only a cookie-authenticated web session can switch org. A PAT is minted for one org — mint a new one for the target org instead.",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, body.org_id)
            payload = _me_payload(conn, identity, org_id=body.org_id)
        finally:
            conn.close()

        csrf_value = auth.new_csrf_token()
        session_token = auth.create_session_token(auth_config, identity.user_id, body.org_id, csrf_value)
        resp = JSONResponse(payload)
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

    @app.get("/api/orgs/{org_id}/members")
    def api_list_members(org_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return [
                {
                    "user_id": m["user_id"],
                    "email": m["email"],
                    "display_name": derive_display_name(m["first_name"], m["last_name"]),
                    "joined_at": m["joined_at"],
                    "role": m["role"],
                }
                for m in db.list_org_members(conn, org_id)
            ]
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/personas")
    def api_list_org_personas(org_id: str, identity: Identity = Depends(get_identity)):
        """Org-level persona slots (unit R7, ADR 0063 §2). Any member may read — display
        is open to all (ADR 0037). Returns `[{persona, user_id, assigned_by, assigned_at}]`."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_org_personas(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/personas")
    def api_assign_org_persona(
        org_id: str, body: AssignOrgPersonaRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """An org admin assigns an org-level persona slot to one of the org's members
        (unit R7, ADR 0063 §2 — the SRE/Ops approver on every Track C `cloud_change`
        gate). Reassigning is an admin act, not a `409`: it overwrites and re-points every
        still-pending `cloud_change` approval for the org (mirrors S3's backfill)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.persona not in ALLOWED_ORG_PERSONAS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Unknown org persona '{body.persona}' (allowed: {list(ALLOWED_ORG_PERSONAS)})",
                )
            members = {m["user_id"] for m in db.list_org_members(conn, org_id)}
            if body.user_id not in members:
                raise HTTPException(status_code=422, detail="user_id is not a member of this org")
            db.set_org_persona(
                conn, org_id, body.persona, body.user_id, assigned_by=identity.user_id
            )
            if body.persona == "sre_ops":
                # `cloud_change` gates are SRE/Ops's; the slots ADR 0151 §2 added
                # (tech_lead / product_manager / architect) re-point nothing.
                db.reassign_pending_cloud_change_approvals(conn, org_id, body.user_id)
            return db.get_org_persona(conn, org_id, body.persona)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/invites")
    def api_create_invite(org_id: str, body: InviteCreateRequest, identity: Identity = Depends(require_csrf_header)):
        """No roles in v1 (D6) — an invite is membership grant, nothing more. A teammate
        who has never signed in yet has no `users` row (users are created only via OIDC
        sign-in, matched on `oidc_subject`), so there is nothing to add to `org_members`
        until they sign in themselves; this route only completes for an email that
        already has an account. Sends a notification email on success (unit P8 tasks/03,
        VD8) reusing `email_client_from_env` the same way founder-invite mint does —
        never fails the request on a channel outage."""
        email = body.email.strip().lower()
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            invitee = db.get_user_by_email(conn, email)
            if not invitee:
                raise HTTPException(
                    status_code=404,
                    detail="No account exists yet for that email — they must sign in once before they can be added.",
                )
            db.add_org_member(conn, org_id, invitee["id"])
            org = db.get_org(conn, org_id)
        finally:
            conn.close()

        email_client = email_client_from_env()
        if email_client:
            try:
                email_client.send(
                    email,
                    "You've been added to a team",
                    f"You've been added to \"{org['name']}\" on the Agent Platform. "
                    "Sign in to see it in your org switcher.",
                )
            except Exception as exc:  # never fail the invite on a channel outage
                logger.error("Team-add email to %s failed: %s", email, exc)

        return {"org_id": org_id, "user_id": invitee["id"], "email": email}

    @app.post("/api/founder-invites")
    def api_create_founder_invite(
        body: FounderInviteCreateRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """Mint a founder link (unit P8, ADR 0091 §1). Gated by a static allowlist read
        at process start into `auth_config.founder_emails` — deliberately not a role and
        not the ADR 0017 platform-admin boundary (VD1). The target email is only bound
        to the token; the new admin names their own org/team when they consume it (VD4).
        Returns the raw URL regardless of whether the email send succeeded (VD5) — the
        owner is never blocked on mail delivery."""
        if (identity.email or "").strip().lower() not in auth_config.founder_emails:
            raise HTTPException(status_code=403, detail="Not authorized to found new organizations")
        target_email = body.email.strip().lower()
        if not target_email:
            raise HTTPException(status_code=422, detail="email is required")

        token = auth.new_founder_token()
        minted_at = datetime.now(timezone.utc)
        expires_at = minted_at + timedelta(days=7)
        conn = db.get_connection(app.state.db_path)
        try:
            db.create_founder_link(
                conn, token, target_email, identity.user_id, minted_at.isoformat(), expires_at.isoformat()
            )
        finally:
            conn.close()

        base_url = (os.environ.get("AGENT_MONITORING_APP_BASE_URL") or "").rstrip("/")
        url = f"{base_url}/auth/founder/{token}" if base_url else f"/auth/founder/{token}"

        email_client = email_client_from_env()
        if email_client:
            try:
                email_client.send(
                    target_email,
                    "You're invited to found a team",
                    f"Follow this link to create your team:\n\n{url}\n\n"
                    "This link expires in 7 days and can only be used once.",
                )
            except Exception as exc:  # never fail the mint on a channel outage (notifications.py's pattern)
                logger.error("Founder-link email to %s failed: %s", target_email, exc)

        return {"url": url, "email": target_email, "expires_at": expires_at.isoformat()}

    @app.put("/api/orgs/{org_id}/members/{user_id}")
    def api_set_member_role(
        org_id: str,
        user_id: str,
        body: MemberRoleUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Change a member's org role (phase-b/10 unit S1, VD6). Admin-only. The last
        admin cannot be demoted — demoting the sole admin (or, for any future member-
        removal path, removing them) would make the org unrecoverable through the API,
        so it 409s. An admin may demote themselves while another admin remains."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.role not in ("admin", "member"):
                raise HTTPException(status_code=422, detail="role must be 'admin' or 'member'")
            current = db.get_org_role(conn, org_id, user_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Not a member of this org")
            if body.role == "member" and current == "admin" and db.count_org_admins(conn, org_id) <= 1:
                raise HTTPException(status_code=409, detail="Cannot remove the last admin")
            db.set_org_role(conn, org_id, user_id, body.role)
            return {"user_id": user_id, "role": body.role}
        finally:
            conn.close()

    def _runtime_config_body(conn, org_id: str, row: Optional[dict]) -> dict:
        """Shape `GET /api/orgs/{id}/runtime-config` returns — the stored row, or the
        defaults for an org an admin has not configured yet. Every field here is a
        reference or a routing value; there is no credential to withhold (ADR 0015).

        unit U3 (ADR 0139 VD2): `repos` is computed here, not read from a second row —
        this is the one payload both Settings → Connected repos and the Product page
        fetch, so the readiness count can never disagree between the two screens.

        unit U3 tasks/04 (ADR 0141 §2-§3, VD14): `last_understood_at` and
        `code_changed_since_understood` are computed here too, for the same reason —
        any connection's `last_reindexed_at` newer than the product's
        `last_understood_at` means a push refreshed the code map since the last time
        the product was understood."""
        row = row or {}
        product_id = _resolve_org_product_id(conn, org_id)
        profile = db.get_product_profile(conn, org_id, product_id)
        last_understood_at = (profile or {}).get("last_understood_at")
        code_changed_since_understood = any(
            r.get("last_reindexed_at") and (not last_understood_at or r["last_reindexed_at"] > last_understood_at)
            for r in db.list_repo_connections(conn, org_id)
        )
        return {
            "cloud_provider": row.get("cloud_provider"),
            "key_vault_uri": row.get("key_vault_uri"),
            "secrets_manager_arn": row.get("secrets_manager_arn"),
            "secret_manager_project": row.get("secret_manager_project"),
            "github_installation_id": row.get("github_installation_id"),
            "ado_organization": row.get("ado_organization"),
            "ado_project": row.get("ado_project"),
            "updated_at": row.get("updated_at"),
            "updated_by": row.get("updated_by"),
            "configured": bool(row),
            "expected_repo_count": row.get("expected_repo_count"),
            "repos": repos_readiness(conn, org_id),
            "last_understood_at": last_understood_at,
            "code_changed_since_understood": code_changed_since_understood,
        }

    @app.get("/api/orgs/{org_id}/runtime-config")
    def api_get_org_runtime_config(org_id: str, identity: Identity = Depends(get_identity)):
        """The org's per-org runtime routing config (unit P7, ADR 0065). Any member may
        read — display is open to all (ADR 0037); admin-only controls edit it. task 02
        adds the runtime's scoped-PAT consumption of this same endpoint."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return _runtime_config_body(conn, org_id, db.get_org_runtime_config(conn, org_id))
        finally:
            conn.close()

    @app.put("/api/orgs/{org_id}/expected-repo-count")
    def api_put_expected_repo_count(
        org_id: str,
        body: ExpectedRepoCountUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Admin states how many repositories make up this product (unit U3, ADR 0139
        VD1). Its own route, not folded into `PUT .../runtime-config`: that endpoint's
        body is a full replace submitted by the (separate) cloud runtime-config form,
        which does not carry this field — reusing it would null the count out on every
        unrelated cloud-config save."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.expected_repo_count < 1:
                raise HTTPException(status_code=422, detail="expected_repo_count must be >= 1")
            db.set_org_expected_repo_count(
                conn, org_id, body.expected_repo_count, updated_by=identity.user_id
            )
            return _runtime_config_body(conn, org_id, db.get_org_runtime_config(conn, org_id))
        finally:
            conn.close()

    @app.put("/api/orgs/{org_id}/runtime-config")
    def api_put_org_runtime_config(
        org_id: str,
        body: RuntimeConfigUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Set the org's runtime routing config — admin-only (ADR 0045, config mutation).
        Validates: `cloud_provider` (if set) names exactly the one binding field that is
        populated; each binding value is a secret-store *reference*, never a credential
        (ADR 0015 / ADR 0065 §4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            set_bindings = {
                f: getattr(body, f) for f in _RUNTIME_CONFIG_BINDING_FIELDS if getattr(body, f)
            }
            if body.cloud_provider is not None:
                if body.cloud_provider not in CLOUD_BINDING_FIELD:
                    raise HTTPException(
                        status_code=422,
                        detail=f"cloud_provider must be one of {list(CLOUD_BINDING_FIELD)}",
                    )
                expected = CLOUD_BINDING_FIELD[body.cloud_provider]
                if set(set_bindings) - {expected}:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"cloud_provider='{body.cloud_provider}' allows only the "
                            f"'{expected}' binding; got {sorted(set_bindings)}"
                        ),
                    )
            elif set_bindings:
                raise HTTPException(
                    status_code=422,
                    detail="a secret-store binding requires cloud_provider to be set",
                )
            for field, value in set_bindings.items():
                _validate_binding_reference(field, value)
            db.upsert_org_runtime_config(
                conn,
                org_id,
                cloud_provider=body.cloud_provider,
                key_vault_uri=body.key_vault_uri or None,
                secrets_manager_arn=body.secrets_manager_arn or None,
                secret_manager_project=body.secret_manager_project or None,
                github_installation_id=body.github_installation_id,
                ado_organization=body.ado_organization or None,
                ado_project=body.ado_project or None,
                updated_by=identity.user_id,
            )
            return _runtime_config_body(conn, org_id, db.get_org_runtime_config(conn, org_id))
        finally:
            conn.close()

    # --- The cloud-grant OIDC issuer (unit R12, ADR 0078 §1) -------------------
    #
    # These two routes are DELIBERATELY UNAUTHENTICATED and must stay that way.
    # AWS STS and GCP STS fetch them anonymously, from outside our network, at every
    # token exchange. Behind `get_identity` they would pass every test in this repo and
    # fail in production with an opaque `InvalidIdentityToken` from a customer's STS
    # (spec phase-b/30 Review Note 2). They are registered with no auth dependency for
    # the same reason `/healthz` is, and `tests/agent_monitoring/test_cloud_grants.py`
    # asserts a 200 with neither a cookie nor an Authorization header.
    #
    # They serve AWS and GCP only. The Azure leg does not use this issuer — it federates
    # through a managed identity in our own tenant (ADR 0080).

    @app.get("/.well-known/openid-configuration")
    def api_cloud_issuer_discovery(request: Request):
        """The OIDC discovery document a customer's cloud reads to find our JWKS.
        Public, unauthenticated, cacheable."""
        from agent_core import cloud_issuer as issuer_mod

        base = str(request.base_url).rstrip("/")
        return issuer_mod.discovery_document(issuer=issuer_mod.issuer_url(default=base))

    @app.get("/.well-known/jwks.json")
    def api_cloud_issuer_jwks():
        """Our public signing keys. **Every** configured key is published, not just the
        one we sign with — that overlap is what makes rotation safe (Review Note 3).
        Returns `{"keys": []}` rather than erroring when the issuer is not configured:
        a 200 with nothing to offer is honest; a 500 on a public route is not."""
        from agent_core import cloud_issuer as issuer_mod

        return issuer_mod.jwks_document()

    # --- Customer-granted cloud access (unit R12, ADR 0078 + ADR 0080) ------------

    def _cloud_grant_body(row: dict, conn=None, org_id: Optional[str] = None) -> dict:
        """What a grant looks like over the wire. Safe to return whole: under ADR 0078
        there is no customer credential in existence, so there is nothing to withhold —
        every field is a reference, an identifier, or lifecycle state.

        The evidence fields (unit R13, ADR 0081 §1) are what makes the panel stateless
        with respect to validation: `checks` / `warnings` / `write_capable_roles` are the
        *stored* outcome of the last validate that actually got an answer from the
        customer's cloud, not whatever the in-memory HTTP response of a validate call
        happened to hold. A `check_failed` grant still carries them, dated by
        `last_validated_at`, alongside `last_check_attempted_at` naming when the failed
        attempt itself ran (VD3).

        The `denial_is_evidence` fields (unit R14 `tasks/03`, ADR 0081 §5) are the one
        place the "is this denial proof of a least-privilege boundary?" judgment is made:
        it is `connector_failures.is_evidence_of_least_privilege` and nothing else — `True`
        for `permission_denied` and no other class, because a `service_disabled` denial is
        byte-identical on an over-privileged account and proves nothing. The evidence panel
        reads these booleans instead of re-deriving the rule or matching a provider message
        (spec Evaluation Criterion 3).

        `other_orgs_share_tenant` (unit R17 tasks/03, VD5) is computed only when `conn` and
        `org_id` are passed — the single-grant read and the delete route, the two call
        sites that precede an irreversible disconnect. It is a **boolean only**: never the
        count, never the other org's id or name (ADR 0090 §3)."""
        from agent_core import connector_failures

        def _annotate_check(check: dict) -> dict:
            denied = check.get("ok") is False
            return {
                **check,
                "denial_is_evidence": bool(
                    denied
                    and connector_failures.is_evidence_of_least_privilege(
                        check.get("failure_class")
                    )
                ),
            }

        body = {
            "cloud": row["cloud"],
            "audience": row["audience"],
            "external_id": row["external_id"],
            "feature_scopes": _split_scopes(row["feature_scopes"]),
            "aws_role_arn": row["aws_role_arn"],
            # unit R16 (ADR 0087 §1) — the AWS-only region list; `[]` when unconfigured
            # (the blocked state, VD2), never a substituted default.
            "aws_regions": _split_scopes(row.get("aws_regions")),
            # The per-grant CloudFormation stack name (ADR 0084 §1), derived here so the
            # panel's revocation command names the stack that actually exists. Derived in
            # exactly one place — the panel must never rebuild it from `AWS_STACK_NAME_BASE`
            # in TypeScript, because these strings are an ADR-level decision and a second
            # copy is a second thing to drift. `None` for a non-AWS grant, and for a grant
            # minted before `external_id` existed, whose deployed stack we cannot name.
            "aws_stack_name": _aws_grant_stack_name(row),
            "gcp_workload_identity_provider": row["gcp_workload_identity_provider"],
            "gcp_service_account_email": row["gcp_service_account_email"],
            "azure_tenant_id": row["azure_tenant_id"],
            "azure_consent_status": row["azure_consent_status"],
            "azure_subscription_id": row["azure_subscription_id"],
            "azure_resource_group": row["azure_resource_group"],
            "azure_log_analytics_workspace_id": row["azure_log_analytics_workspace_id"],
            # unit R17 tasks/03 (ADR 0090 §3) — the exact `az role assignment delete`
            # commands for THIS org's own access, derived here so the panel's revocation
            # copy never rebuilds them from a base string in TypeScript (same convention
            # as `aws_stack_name` above). `[]` for a non-Azure grant, or one with no
            # resolvable scope yet.
            "azure_role_removal_commands": _azure_grant_role_removal_commands(row),
            "preflight_can_create_identity": row["preflight_can_create_identity"],
            "status": row["status"],
            "last_validated_at": row["last_validated_at"],
            "last_error": row["last_error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "updated_by": row["updated_by"],
            "checks": [_annotate_check(c) for c in (row.get("validation_checks") or [])],
            "warnings": row.get("validation_warnings") or [],
            "write_capable_roles": row.get("write_capable_roles") or [],
            "validation_failure_class": row.get("validation_failure_class"),
            # `True` only when the stored top-level class is `permission_denied` — the
            # panel's badge-adjacent "verified boundary" wording is gated on this, never
            # on the HTTP status or the class string in the client (ADR 0081 §5).
            "validation_denial_is_evidence": connector_failures.is_evidence_of_least_privilege(
                row.get("validation_failure_class")
            ),
            "validation_raw_error": row.get("validation_raw_error"),
            "validated_by": row.get("validated_by"),
            "last_check_attempted_at": row.get("last_check_attempted_at"),
            # The delegated-cloud-step wait state (unit R14, ADR 0082 §3) — row-derived
            # (VD1), `None` until a link is issued, never carrying the `jti` or the token.
            "delegation": _delegation_state(row),
            # unit R17 tasks/03 (VD5, ADR 0090 §3) — Azure only, `False` for every other
            # cloud/status and whenever `conn`/`org_id` were not passed. A boolean only:
            # never the count, never the other org's id or name. Always present (never
            # omitted) so the wire shape stays constant across every route that returns a
            # grant, matching every other field here.
            "other_orgs_share_tenant": (
                bool(
                    conn is not None
                    and org_id is not None
                    and row["cloud"] == "azure"
                    and row["status"] == "active"
                    and row.get("azure_tenant_id")
                    and db.count_other_active_cloud_grants_by_tenant(
                        conn, org_id, "azure", row["azure_tenant_id"]
                    )
                    > 0
                )
            ),
        }
        return body

    @app.get("/api/orgs/{org_id}/cloud-grants")
    def api_list_cloud_grants(org_id: str, identity: Identity = Depends(get_identity)):
        """Every cloud this org has connected. An org with none gets `200` and an empty
        list — not a `404`; "no cloud connected yet" is a state, not an error.

        **Membership, not admin** (amended in `tasks/05`). [ADR 0045](../docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
        gates configuration *mutation*; a read is not a mutation, and "which clouds are we
        connected to, and are they healthy?" is state every member of the org should be
        able to see. There is nothing to withhold: under ADR 0078 no customer credential
        exists, so `_cloud_grant_body` is references and lifecycle state only. Every other
        grant route — create, patch, template, validate, delete — stays admin-only."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return {"grants": [_cloud_grant_body(r) for r in db.list_org_cloud_grants(conn, org_id)]}
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_get_cloud_grant(org_id: str, cloud: str, request: Request):
        """One grant. Reachable by an org **member** (state, not a mutation — like the list
        route) or by a **delegation capability** for exactly this `(org, cloud)` (unit R14,
        ADR 0082 §3). The capability's first successful read is what stamps
        `delegation_opened_at` — the admin's wait state turning from "sent" to "opened"."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            if _delegation_claims(request) is not None:
                _authorize_cloud_grant_action(request, conn, org_id, cloud, mutating=False)
                db.mark_org_cloud_grant_delegation_opened(conn, org_id, cloud)
            else:
                _require_org_membership(conn, get_identity(request), org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            return _cloud_grant_body(row, conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/cloud-grants", status_code=201)
    def api_create_cloud_grant(
        org_id: str,
        body: CloudGrantCreateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Start connecting one cloud — admin-only (ADR 0045: a grant is a config
        mutation). Mints the grant's opaque identifiers and stores it `pending`; it does
        not become usable until a live `validate` passes (VD4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            cloud = (body.cloud or "").strip().lower()
            if cloud not in CLOUD_GRANT_CLOUDS:
                raise HTTPException(
                    status_code=422, detail=f"cloud must be one of {list(CLOUD_GRANT_CLOUDS)}"
                )
            scopes = _validate_feature_scopes(cloud, body.feature_scopes)
            if db.get_org_cloud_grant(conn, org_id, cloud):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"This org already has a {cloud} grant. Delete it first — an "
                        "audience is minted once and never rotated in place (VD6)."
                    ),
                )
            from agent_core import cloud_issuer as issuer_mod

            # VD6a / ADR 0080 §3: an Entra managed-identity federated credential takes the
            # fixed audience `api://AzureADTokenExchange` and can carry no per-org claim,
            # so an azure grant stores NULL rather than a minted-but-inert value that a
            # later reader would mistake for a control.
            mint = cloud != "azure"
            db.upsert_org_cloud_grant(
                conn,
                org_id,
                cloud,
                audience=issuer_mod.mint_opaque_identifier() if mint else None,
                external_id=issuer_mod.mint_opaque_identifier() if mint else None,
                feature_scopes=",".join(scopes),
                preflight_can_create_identity=_validate_preflight(
                    body.preflight_can_create_identity
                ),
                status="pending",
                updated_by=identity.user_id,
            )
            return _cloud_grant_body(db.get_org_cloud_grant(conn, org_id, cloud))
        finally:
            conn.close()

    @app.patch("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_update_cloud_grant(
        org_id: str,
        cloud: str,
        body: CloudGrantUpdateRequest,
        request: Request,
    ):
        """Record what the admin's — or the delegate's — own console produced. Read-merge-
        write, so a partial body never clobbers a field it did not mention (the failure
        mode VD1 cited when it chose a table over columns on `org_runtime_config`).

        Reachable under a **delegation capability** for this one grant (unit R14, ADR 0082
        §3) — that is the paste-back half of the delegated flow. A delegate **cannot**
        change `feature_scopes` (they are baked into the artifact at render time, and
        widening them in a delegate's browser would produce a grant that no longer matches
        the deployed role) or the pre-flight routing answer: those stay admin-only, and a
        capability that carries either is a 403, not a silent drop.

        Marking Azure consent here is a **claim**, not an activation: `status` is
        untouched, and only a passing validate sets `active` (VD4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            access = _authorize_cloud_grant_action(
                request, conn, org_id, cloud, mutating=True
            )
            if access.is_delegate and (
                body.feature_scopes is not None
                or body.preflight_can_create_identity is not None
            ):
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "A connection link cannot change what this grant can read or its "
                        "readiness answer — ask an org admin."
                    ),
                )
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            scopes = (
                _validate_feature_scopes(cloud, body.feature_scopes)
                if body.feature_scopes is not None
                else _split_scopes(row["feature_scopes"])
            )

            def _merge(field: str):
                value = getattr(body, field)
                return row[field] if value is None else (value.strip() or None)

            # unit R16 (ADR 0087 §1): `aws_regions` is a list, not a scalar reference
            # string, so it gets its own merge — `None` keeps what is stored, `[]` (or a
            # list of only blanks) explicitly clears it back to unconfigured (VD2).
            aws_regions = (
                row.get("aws_regions")
                if body.aws_regions is None
                else (",".join(r.strip() for r in body.aws_regions if r and r.strip()) or None)
            )

            db.upsert_org_cloud_grant(
                conn,
                org_id,
                cloud,
                feature_scopes=",".join(scopes),
                aws_role_arn=_merge("aws_role_arn"),
                aws_regions=aws_regions,
                gcp_workload_identity_provider=_merge("gcp_workload_identity_provider"),
                gcp_service_account_email=_merge("gcp_service_account_email"),
                azure_tenant_id=_merge("azure_tenant_id"),
                azure_consent_status=_merge("azure_consent_status"),
                azure_subscription_id=_merge("azure_subscription_id"),
                azure_resource_group=_merge("azure_resource_group"),
                azure_log_analytics_workspace_id=_merge(
                    "azure_log_analytics_workspace_id"
                ),
                preflight_can_create_identity=(
                    row["preflight_can_create_identity"]
                    if body.preflight_can_create_identity is None
                    else _validate_preflight(body.preflight_can_create_identity)
                ),
                status=row["status"],
                # Attributed to the link, not to the admin who issued it, for a delegated
                # paste-back (ADR 0082 §3, Evaluation Criterion 8).
                updated_by=access.actor,
            )
            return _cloud_grant_body(db.get_org_cloud_grant(conn, org_id, cloud))
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/cloud-grants/{cloud}/template")
    def api_cloud_grant_template(org_id: str, cloud: str, request: Request, account_state: str = ""):
        """The artifact the admin — or the delegate — runs in their **own** console to
        create the trust (VD2). Reachable under a **delegation capability** for this one
        grant (unit R14, ADR 0082 §3): reading the template, including the ADR 0084 signed
        quick-create URL the AWS branch mints, is one of the four operations the link may
        reach.

        Rendering text is not execution, so [ADR 0015](../docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
        is not in tension: nothing here reaches a customer's cloud. The AWS branch returns a
        CloudFormation template carrying an IAM OIDC provider for this issuer and a role
        whose trust policy pins **both** this grant's audience and its subject with
        `StringEquals`, plus an inline policy holding exactly the actions for the granted
        scopes. `ReadOnlyAccess` is never emitted (ADR 0078 §5, Review Note 6).

        The GCP branch returns a `gcloud` sequence **and** an equivalent Terraform snippet
        building a Workload Identity Pool, an OIDC provider pinning this grant's audience
        and subject, a service account carrying only the roles for the granted scopes, and a
        single-`principal://` impersonation binding. `roles/viewer` is never emitted and no
        `principalSet://…/*` binding is ever produced. Azure is `tasks/04`.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _authorize_cloud_grant_action(request, conn, org_id, cloud, mutating=False)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            from agent_core import cloud_credentials, cloud_issuer as issuer_mod

            # Azure returns BEFORE the issuer check on purpose: the Azure leg federates
            # through a managed identity in our own tenant and our OIDC issuer has no part
            # in it (ADR 0080 §1), so a deployment with no issuer configured can still
            # render an Azure artifact. Requiring the issuer here would fail the Azure
            # branch for a reason that does not apply to it.
            if cloud == "azure":
                try:
                    rendered = cloud_credentials.render_azure_grant_template(
                        app_client_id=os.environ.get(
                            cloud_credentials.AZURE_GRANT_APP_CLIENT_ID_ENV, ""
                        ),
                        tenant_id=row["azure_tenant_id"],
                        feature_scopes=_split_scopes(row["feature_scopes"]),
                        subscription_id=row["azure_subscription_id"],
                        resource_group=row["azure_resource_group"],
                    )
                except cloud_credentials.CloudCredentialError as exc:
                    raise HTTPException(status_code=503, detail=str(exc)) from exc
                return {
                    "cloud": "azure",
                    "format": "consent+az",
                    "filename": "vyomgrid-cloud-grant.sh",
                    "consent_url": rendered["consent_url"],
                    "app_client_id": rendered["app_client_id"],
                    "roles": rendered["roles"],
                    "assignments": rendered["assignments"],
                    "commands": "\n".join(rendered["commands"]),
                    "instructions": rendered["instructions"],
                }

            issuer = issuer_mod.issuer_url()
            if not issuer:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "This deployment has no cloud-issuer URL configured "
                        f"({issuer_mod.ISSUER_URL_ENV_VAR}); a template cannot be rendered "
                        "without the issuer the customer's cloud will trust."
                    ),
                )
            subject = issuer_mod.subject_for_org(org_id)
            scopes = _split_scopes(row["feature_scopes"])
            if cloud == "gcp":
                try:
                    rendered = cloud_credentials.render_gcp_grant_template(
                        issuer_url=issuer,
                        audience=row["audience"],
                        subject=subject,
                        feature_scopes=scopes,
                        # The project the admin already told us about, if they have. Only a
                        # default for one shell variable — nothing here reaches their cloud.
                        project_id=(db.get_org_runtime_config(conn, org_id) or {}).get(
                            "secret_manager_project"
                        ),
                        # unit R17 (ADR 0090 §2): per-grant pool/provider/service-account
                        # IDs, mirroring the AWS route's `external_id=` just below.
                        external_id=row["external_id"] or "",
                    )
                except cloud_credentials.CloudCredentialError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                return {
                    "cloud": "gcp",
                    "format": "gcloud+terraform",
                    "filename": "vyomgrid-cloud-grant.sh",
                    "roles": rendered["roles"],
                    "apis": rendered["apis"],
                    "attribute_condition": rendered["attribute_condition"],
                    "gcloud": "\n".join(rendered["gcloud"]),
                    "terraform": rendered["terraform"],
                    "instructions": [
                        "Open Cloud Shell (or a local gcloud) signed in to the GCP project "
                        "you want to connect, as a user who can manage IAM.",
                        "Edit PROJECT_ID at the top of the script if it is not already "
                        "your project, then run the whole sequence.",
                        "Terraform is offered as an equivalent — run one or the other, "
                        "not both.",
                        "Copy the two values the script prints — the Workload Identity "
                        "provider resource name and the service-account email — and paste "
                        "them back here to finish connecting.",
                    ],
                }
            # unit R17 (ADR 0090 §1): the account/role split. No silent default — an admin
            # who has not answered "has this AWS account connected before" gets a 400
            # naming the fix, the same "no silent default" precedent as R16's AWS regions.
            account_state = (account_state or "").strip().lower()
            if account_state not in ("new", "existing"):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "account_state must be 'new' or 'existing' — has this AWS account "
                        "already been connected to VyomGrid before, by this org or another?"
                    ),
                )
            try:
                if account_state == "existing":
                    template = cloud_credentials.render_aws_role_template(
                        issuer_url=issuer,
                        audience=row["audience"],
                        subject=subject,
                        feature_scopes=scopes,
                        # Per-grant role name (ADR 0084 §1). Derived from the grant's
                        # opaque external id; never read back as a key.
                        external_id=row["external_id"] or "",
                    )
                else:
                    template = cloud_credentials.render_aws_combined_template(
                        issuer_url=issuer,
                        audience=row["audience"],
                        subject=subject,
                        feature_scopes=scopes,
                        external_id=row["external_id"] or "",
                    )
            except cloud_credentials.CloudCredentialError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            # `existing` — the account already has our OIDC provider (ADR 0090 §1). No
            # quick-create link: the customer must discover their own provider's ARN
            # first, so the artifact is the role-only stack plus the two commands that do
            # it — never a same-stack `{Ref}` this stack does not own.
            if account_state == "existing":
                return {
                    "cloud": "aws",
                    "format": "cloudformation",
                    "filename": "vyomgrid-cloud-grant-role.json",
                    "template": template,
                    "add_client_id_command": cloud_credentials.aws_add_client_id_command(
                        "<the account's existing VyomGrid provider ARN>", row["audience"] or ""
                    ),
                    "list_providers_command": cloud_credentials.aws_list_providers_command(),
                    "instructions": [
                        "Find this account's existing VyomGrid OIDC provider ARN: run "
                        f"`{cloud_credentials.aws_list_providers_command()}` and look for "
                        "the provider whose URL matches this platform's issuer.",
                        "Extend that provider's trust for this grant: run "
                        "`aws iam add-client-id-to-open-id-connect-provider "
                        "--open-id-connect-provider-arn <the ARN you just found> "
                        f"--client-id {row['audience']}`.",
                        "Sign in to the AWS account, as a user who can create IAM roles, "
                        "and deploy this role-only template — CloudFormation -> Create "
                        "stack -> With new resources -> Upload a template file — passing "
                        "that same provider ARN as the OidcProviderArn parameter.",
                        "Copy the stack's RoleArn output and paste it back here to finish "
                        "connecting.",
                    ],
                }

            # `new` — the combined, first-connection stack (ADR 0090 §1). The CloudFormation
            # quick-create link (ADR 0084 §3) is served at a short-lived signed URL —
            # unguessable, tamper-evident, single-purpose, and carrying no audience — that
            # AWS's own console fetches anonymously. Minted fresh on every fetch, so
            # re-opening the panel (or the panel's "new link" control) re-issues it without
            # touching the grant. Download-and-upload stays the primary, always-visible
            # path for a reviewer who wants to read the template first (ADR 0082 §4).
            #
            # unit R16 (ADR 0087 §2, VD2): the console link needs *a* region to open in —
            # the deployed IAM resources are global, so which one is cosmetic — but there
            # is no other region to substitute when none is configured. No
            # `AGENT_AWS_REGION`/`"us-east-1"` fallback; a `400` names the fix, matching
            # this route's existing `CloudCredentialError` -> `400` pattern above.
            regions = cloud_credentials.parse_aws_regions(row.get("aws_regions"))
            if not regions:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "No AWS region is configured for this grant yet. Configure at "
                        "least one region in Settings -> Connect cloud before generating "
                        "a quick-create link."
                    ),
                )
            region = regions[0]
            token = auth.create_cloud_template_token(
                request.app.state.auth_config, org_id, "aws"
            )
            template_url = f"{issuer.rstrip('/')}/api/cloud-grant-templates/aws?token={token}"
            stack_name = cloud_credentials.aws_grant_stack_name(row["external_id"] or "")
            quick_create_url = (
                f"https://{region}.console.aws.amazon.com/cloudformation/home"
                f"?region={region}#/stacks/create/review"
                f"?templateURL={urllib.parse.quote(template_url, safe='')}"
                f"&stackName={stack_name}"
            )
            return {
                "cloud": "aws",
                "format": "cloudformation",
                "filename": "vyomgrid-cloud-grant.json",
                "template": template,
                "quick_create": {
                    "console_url": quick_create_url,
                    "template_url": template_url,
                    "stack_name": stack_name,
                    "expires_in_seconds": auth.CLOUD_TEMPLATE_TOKEN_TTL_SECONDS,
                },
                "instructions": [
                    "Sign in to the AWS account you want to connect, as a user who can "
                    "create IAM roles.",
                    "Use the quick-create link to open CloudFormation with this template "
                    "pre-loaded — or, to read it first, download it and CloudFormation -> "
                    "Create stack -> With new resources -> Upload a template file.",
                    "Acknowledge that it creates IAM resources, then create the stack.",
                    "Copy the stack's RoleArn output and paste it back here to finish "
                    "connecting.",
                ],
            }
        finally:
            conn.close()

    @app.get("/api/cloud-grant-templates/aws")
    def api_public_aws_grant_template(request: Request, token: str = ""):
        """One AWS grant's CloudFormation template, at a short-lived signed URL (ADR 0084
        §3, spec phase-b/31 `tasks/03`).

        **Public and unauthenticated by construction** — the third such route in this unit,
        after the two `/.well-known/` documents. AWS CloudFormation's own backend fetches a
        `templateURL` anonymously when a customer opens a quick-create stack, exactly as
        AWS/GCP STS fetch `/.well-known/jwks.json`; behind the session cookie or the PAT
        check this would fail in production while passing every test.

        The bearer is the signed `token` query parameter. It carries only
        `{purpose, org_id, cloud, iat, exp}` — **never the grant's audience**, which lives
        in the body where it must (it is the trust-policy pin). A bad signature, a tampered
        payload, an expired `exp` or a token minted for another purpose are all one `403`
        with no body. The token is not a session and confers nothing else.

        Rendering text is not execution ([ADR 0015](../docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
        is not in tension): nothing here reaches a customer's cloud.
        """
        claims = auth.decode_cloud_template_token(request.app.state.auth_config, token or "")
        if not claims or claims.get("cloud") != "aws" or not claims.get("org_id"):
            raise HTTPException(
                status_code=403,
                detail=(
                    "This template link is invalid or has expired. Re-issue it from "
                    "Settings -> Connect cloud."
                ),
            )
        org_id = claims["org_id"]
        conn = db.get_connection(app.state.db_path)
        try:
            row = db.get_org_cloud_grant(conn, org_id, "aws")
            if not row:
                raise HTTPException(status_code=404, detail="No aws grant for this org")
            from agent_core import cloud_credentials, cloud_issuer as issuer_mod

            issuer = issuer_mod.issuer_url()
            if not issuer:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "This deployment has no cloud-issuer URL configured "
                        f"({issuer_mod.ISSUER_URL_ENV_VAR}); a template cannot be rendered."
                    ),
                )
            try:
                # This signed link only ever backs the `new`-account quick-create flow
                # (ADR 0084 §3); the `existing`-account role-only template has no
                # quick-create link to serve (ADR 0090 §1) and is never fetched here.
                return cloud_credentials.render_aws_combined_template(
                    issuer_url=issuer,
                    audience=row["audience"],
                    subject=issuer_mod.subject_for_org(org_id),
                    feature_scopes=_split_scopes(row["feature_scopes"]),
                    external_id=row["external_id"] or "",
                )
            except cloud_credentials.CloudCredentialError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/cloud-grants/{cloud}/validate")
    def api_validate_cloud_grant(org_id: str, cloud: str, request: Request):
        """One live exchange and one live read per granted scope — the only path to
        `active` (VD4).

        Reachable under a **delegation capability** for this one grant (unit R14, ADR 0082
        §3): running validate is the last of the four operations the link may reach, and a
        delegate needs it to finish. The evidence row records the capability as the actor,
        never the admin who issued the link (Evaluation Criterion 8).

        Admin-or-capability, and **on demand only**. There is deliberately no scheduled
        re-validation: a periodic sweep across every connected org is the poller
        [ADR 0068](../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
        forbids (Review Note 8).

        Over-privilege is reported as a warning and the grant **still activates** (VD5(d)) —
        the customer's own IAM is the authority on what they choose to grant.

        **`check_failed`, not `invalid`, for a failure on our side** (unit R13, ADR 0081
        §2). `validate_*_grant` already turns every exchange/read the customer's cloud
        actually answered into a normal outcome dict — that path is unchanged and still
        persists `active` / `invalid` / `pending` with its evidence. What is new is the
        `except` below: it only ever catches an exception the validators deliberately let
        through (currently `ImportError` for a missing optional SDK — see
        `cloud_credentials.py`'s `except ImportError: raise` guards), i.e. one raised
        structurally inside our own process before the customer's cloud was ever asked
        anything. That write passes `checks=None`, which is what tells the store to leave
        yesterday's evidence exactly where it was (VD3) rather than overwrite it with
        nothing.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            access = _authorize_cloud_grant_action(
                request, conn, org_id, cloud, mutating=True
            )
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            from agent_core import cloud_credentials

            try:
                if cloud == "azure":
                    # Every scope the Azure reads need is on the grant itself (migration
                    # 0032), so unlike AWS's region and GCP's project there is nothing to
                    # pull from `org_runtime_config` — that row carries THIS deployment's
                    # subscription, which belongs to a different party and must not be
                    # conflated with the customer's.
                    outcome = cloud_credentials.validate_azure_grant(dict(row), org_id)
                elif cloud == "gcp":
                    outcome = cloud_credentials.validate_gcp_grant(
                        dict(row),
                        org_id,
                        # The project the reads run against. `None` lets the validator
                        # derive it from the grant's own service-account email / provider
                        # name.
                        project=(db.get_org_runtime_config(conn, org_id) or {}).get(
                            "secret_manager_project"
                        ),
                    )
                else:
                    # unit R16 (ADR 0087 §2, VD2): the grant's own configured region
                    # list — never `AGENT_AWS_REGION`/`"us-east-1"`. An empty list is not
                    # special-cased here; `validate_aws_grant` itself reports the blocked
                    # `region_configured` check and returns a normal `invalid` outcome.
                    outcome = cloud_credentials.validate_aws_grant(
                        dict(row),
                        org_id,
                        regions=list(cloud_credentials.parse_aws_regions(row.get("aws_regions"))),
                    )
            except Exception as exc:  # noqa: BLE001 — this IS the check_failed boundary
                platform_message = (
                    f"We could not complete this check: {exc}. This is a problem on our "
                    "side, not your configuration — retrying in a moment usually clears it."
                )
                db.set_org_cloud_grant_validation(
                    conn,
                    org_id,
                    cloud,
                    "check_failed",
                    platform_message,
                    raw_error=str(exc),
                    actor=access.actor,
                )
                fresh = db.get_org_cloud_grant(conn, org_id, cloud)
                return {
                    "cloud": cloud,
                    "status": "check_failed",
                    "checks": fresh.get("validation_checks") or [],
                    "warnings": fresh.get("validation_warnings") or [],
                    "write_capable_roles": fresh.get("write_capable_roles") or [],
                    # A platform-side failure is not typed into the connector taxonomy —
                    # the `check_failed` status already carries "this was ours" (ADR 0081
                    # §2, migration 0033). The stored class from prior real evidence is
                    # left untouched.
                    "failure_class": fresh.get("validation_failure_class"),
                    "last_error": platform_message,
                    # A `check_failed` is our problem, not the customer's configuration —
                    # the connector remediation pass (unit R15) is for classified failures
                    # the customer's cloud actually answered, so it does not run here.
                    "remediation": None,
                    "grant": _cloud_grant_body(fresh),
                }

            db.set_org_cloud_grant_validation(
                conn,
                org_id,
                cloud,
                outcome["status"],
                outcome.get("last_error"),
                checks=outcome["checks"],
                warnings=outcome["warnings"],
                write_capable_roles=outcome.get("write_capable_roles") or [],
                # The deterministic connector failure class (unit R13, spec phase-b/31
                # tasks/02, ADR 0081 §3) — `None` on a clean `active` grant.
                failure_class=outcome.get("failure_class"),
                raw_error=outcome.get("last_error"),
                actor=access.actor,
            )
            fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            # T1 Guide (unit R15, ADR 0083): explain a classified failure in the customer's
            # terms and give the exact fix. Only for a failure the customer's cloud actually
            # answered — an `active` grant (including an over-privileged one, which R14's
            # banner already surfaces) has nothing to guide. Fail-open: `None` on any
            # trouble, and the validate response is unchanged.
            remediation = (
                _attach_connector_remediation(conn, org_id, cloud, fresh, outcome)
                if outcome["status"] not in ("active", "check_failed")
                else None
            )
            # T2 re-render + T3 escalation (unit R15 `tasks/03`, ADR 0083 §1/§3/§5) — same
            # gate as T1: only for a failure the customer's cloud actually answered. T2 may
            # demote the grant back to `pending`, so `fresh` is re-read after it runs.
            escalation = (
                _attach_connector_t2_t3(
                    conn,
                    app.state.db_path,
                    org_id,
                    cloud,
                    fresh,
                    outcome,
                    _render_grant_artifact_text(conn, org_id, cloud, fresh),
                    app.state.connector_escalation_publisher,
                )
                if outcome["status"] not in ("active", "check_failed")
                else {"t2": None, "t3": None}
            )
            if escalation.get("t2"):
                fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            return {
                **outcome,
                "remediation": remediation,
                "t2": escalation.get("t2"),
                "t3": escalation.get("t3"),
                "grant": _cloud_grant_body(fresh),
            }
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_delete_cloud_grant(
        org_id: str, cloud: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Forget our record of the grant.

        **This revokes nothing in the customer's account.** Only they can do that, so the
        response says which action is still theirs, in plain language (VD7). Reporting
        "disconnected" without saying so would leave a live trust relationship the admin
        believes they have removed.

        VD6 mints a fresh audience on the next `POST` for this org+cloud, so deleting an
        `active` grant orphans whatever trust the customer already configured in their
        cloud console against the old audience. The message says so explicitly for an
        `active` grant, instead of warning only about revocation.

        For Azure, the response also carries `other_orgs_share_tenant` (unit R17 tasks/03,
        VD5) — a boolean only, computed from the row **before** it is deleted, never the
        count or the sibling org's identity. Informational only: our row is always ours to
        forget, and the delete proceeds regardless (VD7 from R12 is unchanged)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            cloud = (cloud or "").strip().lower()
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            other_orgs_share_tenant = False
            if (
                row
                and cloud == "azure"
                and row["status"] == "active"
                and row.get("azure_tenant_id")
            ):
                other_orgs_share_tenant = (
                    db.count_other_active_cloud_grants_by_tenant(
                        conn, org_id, "azure", row["azure_tenant_id"]
                    )
                    > 0
                )
            if not db.delete_org_cloud_grant(conn, org_id, cloud):
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            message = (
                f"Removed this platform's record of the {cloud} grant. Access is NOT "
                f"revoked until you {CLOUD_GRANT_REVOCATION_STEP.get(cloud, 'remove the trust relationship in your cloud console')} "
                "— only you can do that, and it takes effect immediately."
            )
            if row and row["status"] == "active" and cloud != "azure":
                message += (
                    " Reconnecting will mint a new audience (VD6), so the trust you "
                    "already configured in your cloud console for the old one will stop "
                    "validating — you will need to redo that setup, not just re-paste the "
                    "same values."
                )
            response = {
                "ok": True,
                "cloud": cloud,
                "revocation_required": True,
                "message": message,
            }
            if cloud == "azure":
                response["other_orgs_share_tenant"] = other_orgs_share_tenant
            return response
        finally:
            conn.close()

    # --- The delegated cloud step: issue / revoke the capability (unit R14, ADR 0082 §3) ---

    @app.post("/api/orgs/{org_id}/cloud-grants/{cloud}/delegation", status_code=201)
    def api_issue_cloud_grant_delegation(
        org_id: str,
        cloud: str,
        body: CloudGrantDelegationRequest,
        request: Request,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Mint a signed, single-purpose, expiring link that lets whoever holds cloud
        access finish **this** grant for **this** org with no account (ADR 0082 §3).
        Admin-only — issuing a capability is a configuration act (ADR 0045).

        The link is not mailed (the hosted deployment holds no mailer, and an emailed
        capability is a worse artifact to leak than a copied one): the admin copies it.
        `recipient` is what they say they sent it to, shown back in the wait state.

        Re-issuing overwrites the previous link with a fresh `jti` and **never** re-mints
        the grant's `audience` or `external_id` (ADR 0082 §1, spec VD2) — those columns
        are in none of `set_org_cloud_grant_delegation`'s statements."""
        recipient = (body.recipient or "").strip()
        if not recipient:
            raise HTTPException(
                status_code=422,
                detail="recipient is required — the name or email of whoever will finish the connection",
            )
        if len(recipient) > 200:
            raise HTTPException(status_code=422, detail="recipient must be 200 characters or fewer")
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _require_org_admin(conn, identity, org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            if row["status"] == "active":
                raise HTTPException(
                    status_code=409,
                    detail="This grant is already connected — there is nothing left to delegate.",
                )
            jti = auth.new_delegation_jti()
            now = _now_iso()
            expires_at = (
                datetime.now(timezone.utc)
                + timedelta(seconds=auth.CLOUD_DELEGATION_TOKEN_TTL_SECONDS)
            ).isoformat()
            db.set_org_cloud_grant_delegation(
                conn,
                org_id,
                cloud,
                jti=jti,
                recipient=recipient,
                issued_by=identity.user_id,
                issued_at=now,
                expires_at=expires_at,
            )
            token = auth.create_cloud_delegation_token(
                request.app.state.auth_config, org_id, cloud, jti
            )
            base = str(request.base_url).rstrip("/")
            link = (
                f"{base}/app/?delegation_token={urllib.parse.quote(token, safe='')}"
                f"&org={urllib.parse.quote(org_id, safe='')}&cloud={cloud}"
            )
            fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            return {
                "cloud": cloud,
                "link": link,
                "expires_in_seconds": auth.CLOUD_DELEGATION_TOKEN_TTL_SECONDS,
                "delegation": _delegation_state(fresh),
            }
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/cloud-grants/{cloud}/delegation")
    def api_revoke_cloud_grant_delegation(
        org_id: str, cloud: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Revoke the delegation link now. Immediate: `revoke_org_cloud_grant_delegation`
        clears `delegation_jti`, so the next request under the old link fails the `jti`
        match within the same request cycle — there is no cached allow (Evaluation
        Criterion 4). Admin-only. `audience` / `external_id` are untouched."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _require_org_admin(conn, identity, org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            revoked = db.revoke_org_cloud_grant_delegation(conn, org_id, cloud)
            return {
                "cloud": cloud,
                "revoked": revoked,
                "delegation": _delegation_state(db.get_org_cloud_grant(conn, org_id, cloud)),
            }
        finally:
            conn.close()

    @app.get("/api/runtime/tenant-config")
    def api_runtime_tenant_config(
        tenant_id: Optional[str] = None,
        repo: Optional[str] = None,
        installation_id: Optional[int] = None,
        identity: Identity = Depends(get_identity),
    ):
        """The hosted source behind `TenantRegistry` (unit P7, ADR 0065 §3) — the
        execution runtime reads routing config here over a scoped PAT (ADR 0044) and
        never touches the hosted DB (ADR 0060). No selector ⇒ the caller's own org; a
        `tenant_id` / `repo` full-name / GitHub App `installation_id`
        selector resolves another key to an org, which must still be the caller's own
        (else `403`/`404`). `tenant_id` is not an authorization decision (ADR 0065 §6) —
        this check only stops one org reading another's config over a shared PAT. The
        body carries binding **references** only, never a resolved secret."""
        given = [s for s in (tenant_id, repo, installation_id) if s is not None]
        if len(given) > 1:
            raise HTTPException(
                status_code=422,
                detail="pass at most one of tenant_id / repo / installation_id",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            if tenant_id is not None:
                target = tenant_id
            elif repo is not None:
                target = db.find_org_id_by_repo_full_name(conn, repo)
            elif installation_id is not None:
                target = db.find_org_id_by_installation_id(conn, installation_id)
            else:
                target = identity.org_id

            if target is None:
                raise HTTPException(status_code=404, detail="No tenant matches that selector")
            if target != identity.org_id:
                raise HTTPException(status_code=403, detail="That tenant belongs to another org")
            if db.get_org(conn, identity.org_id) is None:
                raise HTTPException(status_code=404, detail="Org not found")
            return _build_tenant_config_dict(conn, identity.org_id)
        finally:
            conn.close()

    @app.get("/api/runtime/context")
    def api_get_runtime_context(
        repo_connection_id: str,
        dossier_id: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        """The mid-task context bundle (unit R19, ADR 0152 §1, spec phase-d/30
        `tasks/06`) — `repo`, `repo_docs`, `product` (with `absent`), `blocks`, an
        optional `dossier` (with `session_digests`, `intake_answers` and
        `dossier_learnings`, ADR 0238), and a stable `context_version` (VD12). One read so
        `agent-cli context`/`plan-context`, Claude Code and every planning run don't
        stitch together nine round trips. PAT or cookie; `404` for a `repo_connection_id`
        or `dossier_id` in another org — never the docs mirror, compiled skills, the
        **section** digest, or `work_kind` (ADR 0107 §4). Composed entirely from
        `agent_monitoring.runtime_context.build_runtime_context`."""
        from agent_monitoring.runtime_context import RuntimeContextNotFound, build_runtime_context

        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return build_runtime_context(
                    conn, identity.org_id, repo_connection_id, dossier_id=dossier_id
                )
            except RuntimeContextNotFound as exc:
                raise HTTPException(status_code=404, detail=str(exc))
        finally:
            conn.close()

    @app.post("/api/runtime/plan-submissions")
    def api_submit_plan(
        body: PlanSubmissionRequest,
        check_only: bool = False,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """The one submit route a plan drafted anywhere lands through (unit R19,
        ADR 0152 §3, VD13). PAT or cookie — drafting is checked by persona (ADR 0151 §3),
        not by auth source; a decision (marking it ready) is the cookie-only step, not
        this one. `?check_only=true` runs only the drafting-persona check and writes
        nothing (VD15) — `204` or `403`. Otherwise `201` for a new submission, `200` for
        an idempotent repeat (same `submission_key`), `403` for a non-owner, `404` for a
        `dossier_id` in another org."""
        from agent_monitoring.plan_submissions import submit_plan

        conn = db.get_connection(app.state.db_path)
        try:
            if body.dossier_id and db.get_dossier(conn, identity.org_id, body.dossier_id) is None:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                result = submit_plan(
                    conn, identity.org_id, identity, body.model_dump(exclude_none=True),
                    check_only=check_only, analysis_only=bool(body.analysis_only),
                )
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                # A body naming no subject at all (neither `dossier_id` nor `run_id`) —
                # `submit_plan`'s own guard, surfaced as the 422 it is rather than a 500.
                raise HTTPException(status_code=422, detail=str(exc))
            if check_only:
                return Response(status_code=204)
            status_code = 200 if result["idempotent"] else 201
            return JSONResponse(result, status_code=status_code)
        finally:
            conn.close()

    @app.post("/api/runtime/questions")
    def api_ask_questions(
        body: AskQuestionsRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """A Claude Code session asks a question mid-build (unit U19, ADR 0204 §3, VD7).
        PAT or cookie — a coding-tool token may ask, never answer (ADR 0151); answering
        stays the existing approval routes. Opens through `_open_planning_question_gates`
        (routing check, dedup, assignment chain) — no second opening path. `404` for a
        dossier in another org, `422` for a `stage` outside `GATE_QUESTION_ROUTING` or a
        question the routing row refuses, an empty question, or one naming no persona or kind.
        Each question gets the stage's default `target_stage` when it names none, and one
        about a stage ahead of the live one is queued, not opened (ADR 0218 §2/§3/§6) —
        the same split `submit_plan` runs. `text` is accepted for `question` (older plugins)."""
        from agent_monitoring.personas import GATE_QUESTION_ROUTING, default_target_stage
        from agent_monitoring.plan_submissions import _open_planning_question_gates

        if body.stage not in GATE_QUESTION_ROUTING:
            raise HTTPException(status_code=422, detail=f"unknown stage {body.stage!r}")
        if not body.questions:
            raise HTTPException(status_code=422, detail="no questions given")
        questions = []
        for q in body.questions:
            text = str(q.get("question") or q.get("text") or "").strip()
            if not text:
                raise HTTPException(status_code=422, detail="a question has no text")
            if not q.get("persona") or not q.get("kind"):
                raise HTTPException(status_code=422, detail=f"question {text!r} names no persona or kind")
            # Checked here for every question, not only those opened now: a queued one would
            # otherwise first meet the routing row when its stage goes live.
            if q["kind"] not in GATE_QUESTION_ROUTING[body.stage].get(q["persona"], frozenset()):
                raise HTTPException(
                    status_code=422,
                    detail=f"(stage={body.stage!r}, persona={q['persona']!r}, kind={q['kind']!r}) is not admitted by this stage's routing row",
                )
            questions.append({
                **{k: v for k, v in q.items() if k != "text"},
                "question": text,
                "target_stage": q.get("target_stage") or default_target_stage(body.stage),
            })
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, body.dossier_id)
            if dossier is None:
                raise HTTPException(status_code=404, detail="Dossier not found")
            open_now, deferred = split_questions_by_target_stage(dossier, questions, conn, identity.org_id)
            opened = []
            if open_now:
                opened = _open_planning_question_gates(
                    conn, identity.org_id, None, body.dossier_id, open_now,
                    replay_action=None, replay_argv=None, stage=body.stage, asked_by=identity.user_id,
                )
            if deferred:
                queue_pending_stage_questions(
                    conn, identity.org_id, body.dossier_id, deferred,
                    replay_action=None, replay_argv=None, stage=body.stage, asked_by=identity.user_id,
                )
            return {"opened": opened, "queued": sum(len(v) for v in deferred.values())}
        finally:
            conn.close()

    @app.get("/api/runtime/ready-work")
    def api_ready_work(identity: Identity = Depends(require_org_identity)):
        """The work that is ready for the calling person to act on (unit R19, ADR 0152
        §5, VD14) — `ready` / `sent_back` / `fix_ready` / `waiting_on_questions`, scoped
        to the dossier assignments or org-scoped slots the caller holds (an admin sees
        the whole org). PAT or cookie — a read, not a decision."""
        from agent_monitoring.plan_submissions import ready_work

        conn = db.get_connection(app.state.db_path)
        try:
            return ready_work(conn, identity.org_id, identity)
        finally:
            conn.close()

    @app.get("/api/tenants")
    def api_list_tenants(identity: Identity = Depends(get_identity)):
        """Credential-free tenant list — spec phase-1/08 § API Contract (unit P7).
        Resolves through `TenantRegistry`, so it serves the `config/tenants.json`
        entries on the local-dev / self-hosted path; on the hosted path
        `list_tenants()` is empty and the caller falls back to free text. The payload
        carries **no** secret-store binding or credential (`key_vault_uri`,
        `secrets_manager_arn`, `secret_manager_project`) — this data is display-only
        and, per ADR 0065 §6, `tenant_id` is never an authorization decision."""
        from agent_core.tenant_registry import TenantRegistry, TenantRegistryError

        try:
            tenants = TenantRegistry().list_tenants()
        except TenantRegistryError:
            logger.exception("tenant registry is unreadable; serving empty tenant list")
            return []
        return [
            {
                "tenant_id": t.tenant_id,
                "repos": list(t.repos),
                "cloud_provider": t.environment.cloud_provider if t.environment else None,
            }
            for t in tenants
        ]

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
            _require_org_admin(conn, identity, org_id)
            _validate_remote_url(body.remote_url)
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
                scan_root=body.scan_root or "src",
            )
            return db.get_repo_connection(conn, org_id, connection_id)
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/repos/{repo_id}")
    def api_delete_repo(org_id: str, repo_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            product_id = _resolve_org_product_id(conn, org_id)
            if not db.delete_repo_connection(conn, org_id, repo_id, product_id=product_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return {"ok": True}
        finally:
            conn.close()

    # --- GitHub App install (unit X1, spec phase-b/38 tasks/03, ADR 0127 §4 + ADR 0128) ----

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/github-install")
    def api_start_github_install(
        org_id: str, repo_id: str, request: Request, identity: Identity = Depends(require_csrf_header)
    ):
        """Start (or resume) the one-click install for a hosted GitHub connection. Admin-only
        (ADR 0045). Returns GitHub's install URL carrying a signed, 15-minute `state` bound
        to this org and this connection; the SPA navigates to it. Mints nothing else and
        writes nothing — re-entry after a closed tab is just calling this again."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            if (repo.get("provider") or "").lower() != "github":
                raise HTTPException(status_code=422, detail="The GitHub App install is for GitHub connections only (ADR 0127 §5)")
        finally:
            conn.close()
        slug = os.environ.get("GITHUB_APP_SLUG", "").strip()
        if not slug:
            raise HTTPException(status_code=503, detail="The GitHub App is not configured on this deployment (GITHUB_APP_SLUG)")
        state = auth.create_github_install_state(request.app.state.auth_config, org_id, repo_id)
        return {
            "install_url": f"https://github.com/apps/{urllib.parse.quote(slug)}/installations/new"
            f"?state={urllib.parse.quote(state, safe='')}",
            "expires_in_seconds": auth.GITHUB_INSTALL_STATE_TTL_SECONDS,
        }

    _INSTALL_REFUSALS = {
        "state_missing": (400, "The link back from GitHub carried no state, so it cannot be tied to an org."),
        "state_expired": (400, "This install link expired. Start the install again from Settings."),
        "state_invalid": (400, "The state on the link back from GitHub is not one this app issued."),
        "state_wrong_purpose": (400, "The state on this link was issued for something other than a GitHub App install."),
        "not_org_admin": (403, "Only an admin of the org this install was started for can finish it."),
        "setup_action_not_install": (400, "GitHub did not report an install or an update of the App."),
        "installation_id_not_integer": (400, "GitHub's installation id is missing or is not a number."),
        "authorization_code_missing": (400, "GitHub did not return the authorization code needed to confirm the installation is yours."),
        "installation_not_yours": (403, "That installation is not one your GitHub account can see."),
        "connection_not_found": (404, "The repo connection this install was started for no longer exists."),
        "github_app_not_configured": (503, "The GitHub App's authorization settings are not configured on this deployment."),
        "github_check_failed": (502, "GitHub could not be reached to confirm the installation."),
    }

    def _refuse_install(reason: str) -> HTTPException:
        status, message = _INSTALL_REFUSALS[reason]
        # print(flush=True) for the same block-buffered-stdout reason as /auth/callback.
        print(f"github install callback refused: {reason}", flush=True)
        return HTTPException(
            status_code=status,
            detail={"reason": reason, "message": f"{message} Nothing was saved."},
        )

    @app.get("/auth/github/install/callback")
    def github_install_callback(
        request: Request,
        state: Optional[str] = None,
        installation_id: Optional[str] = None,
        setup_action: Optional[str] = None,
        code: Optional[str] = None,
        identity: Identity = Depends(get_identity),
    ):
        """Where GitHub sends the admin after installing or updating the App (ADR 0127 §4).

        Not an issuer and not a sign-in: it grants no session and sets no cookie (ADR 0032)
        — the caller must already be signed in. Every check refuses with its own reason and
        says nothing was saved (Review Note 4); the only success path writes the id and then
        redirects. The installation must be visible to the caller's own GitHub account,
        proved with a user token used once and discarded (ADR 0128 §1)."""
        from agent_core.integrations import github_app
        from agent_core.secrets import default_resolver

        claims, reason = auth.decode_github_install_state(request.app.state.auth_config, state)
        if reason:
            raise _refuse_install(reason)
        org_id, connection_id = claims["org_id"], claims["connection_id"]

        conn = db.get_connection(app.state.db_path)
        try:
            if db.get_org_role(conn, org_id, identity.user_id) != "admin":
                raise _refuse_install("not_org_admin")
            if setup_action not in ("install", "update"):
                raise _refuse_install("setup_action_not_install")
            if not installation_id or not re.fullmatch(r"[0-9]{1,19}", installation_id):
                raise _refuse_install("installation_id_not_integer")
            install_id = int(installation_id)
            if not db.get_repo_connection(conn, org_id, connection_id):
                raise _refuse_install("connection_not_found")
            if not code:
                raise _refuse_install("authorization_code_missing")

            client_id = os.environ.get("GITHUB_APP_CLIENT_ID", "").strip()
            client_secret = default_resolver().resolve("github-app-client-secret", env_var="GITHUB_APP_CLIENT_SECRET")
            if not client_id or not client_secret:
                raise _refuse_install("github_app_not_configured")
            try:
                user_token = github_app.exchange_user_authorization_code(client_id, client_secret, code)
                visible = github_app.user_can_access_installation(user_token, install_id)
            except Exception as exc:  # noqa: BLE001 — any GitHub failure refuses; never writes
                logger.error("github install ownership check failed: %s", exc)
                raise _refuse_install("github_check_failed") from exc
            if not visible:
                raise _refuse_install("installation_not_yours")

            if not db.set_repo_connection_github_installation_id(conn, org_id, connection_id, install_id):
                raise _refuse_install("connection_not_found")
        finally:
            conn.close()

        return RedirectResponse(
            url=f"/app/orgs/{urllib.parse.quote(org_id, safe='')}/settings"
            f"?github_install=connected&repo={urllib.parse.quote(connection_id, safe='')}",
            status_code=303,
        )

    # --- Onboarding (Phase D spec 06, D1/D2/D3/D6; local-first unit X3) ---------

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/onboard")
    def api_onboard_repo(
        org_id: str, repo_id: str,
        body: Optional[RepoScanRootUpdateRequest] = None,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Enqueues `agent-cli onboard-repo` as a job (Orchestrator v1) — indexing a real
        repo exceeds any sane HTTP timeout. Every connection is hosted (ADR 0149): our
        servers always do the reading. An optional `scan_root` in the body (G6 Layer 2)
        is persisted before the job is enqueued, so a correction from the checklist
        sticks for next time too."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            if body and body.scan_root:
                db.update_repo_connection_scan_root(conn, org_id, repo_id, body.scan_root)
                repo = db.get_repo_connection(conn, org_id, repo_id)
            job_id = enqueue_reindex_job(conn, org_id, repo, identity.email or "unknown")
            return db.get_job(conn, org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/reindex")
    def api_reindex_repo(
        org_id: str, repo_id: str,
        body: Optional[RepoScanRootUpdateRequest] = None,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Manual re-index trigger (Step 8) for an already-onboarded repo — same job as
        `/onboard`, exposed under its own name so the UI's "reindex now" action doesn't
        read like re-running first-run onboarding. Doesn't touch `last_push_seen_at`:
        that column tracks webhook push delivery specifically. Same optional `scan_root`
        correction as `/onboard` (G6 Layer 2)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            if body and body.scan_root:
                db.update_repo_connection_scan_root(conn, org_id, repo_id, body.scan_root)
                repo = db.get_repo_connection(conn, org_id, repo_id)
            # unit U3 (ADR 0141 §3, VD12): a manual Re-read is read-only — it never
            # re-runs the interview or the product derivation, only `onboard`'s bare
            # `--trigger` (omitted) is left to derive first_read/reread/new_repo itself.
            job_id = enqueue_reindex_job(conn, org_id, repo, identity.email or "unknown", trigger="reread")
            return db.get_job(conn, org_id, job_id)
        finally:
            conn.close()

    def _onboarding_prerequisites(conn, org_id: str, repo: dict, steps: dict) -> list:
        """The hard prerequisites for an onboard + interview to succeed, each with a live
        state (unit D6, phase-d/13 tasks/03 Step 3). Plain language — a non-technical
        admin (ADR 0045) must be able to act on every `action` string without knowing a
        field key. `status` is one of `ok` / `missing` / `warn` / `unknown`."""
        rc = db.get_org_runtime_config(conn, org_id) or {}
        out = []

        repo_step = steps.get("repo_reachable") or steps.get("clone") or {}
        if repo_step.get("status") == "done":
            out.append({"key": "repo_reachable", "label": "Repository reachable",
                        "status": "ok", "detail": "last onboard reached the repository", "action": None})
        elif repo_step.get("status") == "error":
            out.append({"key": "repo_reachable", "label": "Repository reachable", "status": "missing",
                        "detail": repo_step.get("error") or "the last onboard could not reach the repository",
                        "action": "Check the repo URL and that the runtime has access to it."})
        else:
            out.append({"key": "repo_reachable", "label": "Repository reachable", "status": "unknown",
                        "detail": "not checked yet — run an onboard", "action": None})

        provider = rc.get("cloud_provider")
        binding_field = CLOUD_BINDING_FIELD.get(provider or "")
        if not rc:
            out.append({"key": "runtime_config", "label": "Runtime configuration", "status": "warn",
                        "detail": "not configured — the runtime will use default settings, no cloud connected",
                        "action": "An admin can set the cloud provider under Runtime configuration."})
        else:
            out.append({"key": "runtime_config", "label": "Runtime configuration", "status": "ok",
                        "detail": "custom settings"
                                  + (f", cloud {provider}" if provider else ", no cloud provider"),
                        "action": None})

        if not provider:
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "ok",
                        "detail": "no cloud provider selected — no secret store binding needed", "action": None})
        elif binding_field and rc.get(binding_field):
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "ok",
                        "detail": f"{provider} binding is set", "action": None})
        else:
            label = {"azure": "Key Vault URI", "aws": "Secrets Manager ARN",
                     "gcp": "Secret Manager project id"}.get(provider, "secret store binding")
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "missing",
                        "detail": f"{provider} is selected but its {label} is not set",
                        "action": f"An admin must enter the {label} under Runtime configuration."})

        interview = steps.get("interview") or {}
        if interview.get("skipped") and "credential" in str(interview.get("reason", "")).lower():
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "missing",
                        "detail": "the last onboard skipped the interview — no AI model credentials were configured",
                        "action": "A developer must configure an Anthropic (or configured provider) API key on the runtime, then re-onboard."})
        elif interview and not interview.get("skipped"):
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "ok",
                        "detail": "the last onboard ran the interview", "action": None})
        else:
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "unknown",
                        "detail": "verified on the runtime, not from here — run `agent-cli doctor` on the machine that runs onboarding",
                        "action": None})

        return out

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/onboarding")
    def api_get_onboarding(org_id: str, repo_id: str, identity: Identity = Depends(get_identity)):
        from agent_core import git_redaction

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            state = json.loads(repo["onboarding_state"]) if repo.get("onboarding_state") else {"status": "not_started", "steps": {}}
            last_push_seen_at = repo.get("last_push_seen_at")
            last_reindexed_at = repo.get("last_reindexed_at")
            # Step 9's "simple threshold" staleness signal: a push arrived that no
            # completed reindex has caught up to yet (e.g. webhook-triggered job still
            # running, or delivery never resulted in a queued job at all).
            stale = bool(last_push_seen_at) and (
                not last_reindexed_at or last_push_seen_at > last_reindexed_at
            )
            steps = state.get("steps", {})
            prerequisites = _onboarding_prerequisites(conn, org_id, repo, steps)
            return {
                "repo_id": repo_id,
                "status": state.get("status", "not_started"),
                "steps": state.get("steps", {}),
                "error": state.get("error"),
                "has_repo_profile": bool(repo.get("repo_profile")),
                "last_push_seen_at": last_push_seen_at,
                "last_reindexed_at": last_reindexed_at,
                "stale": stale,
                # unit X3 / ADR 0070 §5: a row stored before write-time validation may
                # still carry an embedded PAT. Surface it as an admin action (rotate the
                # token, re-enter the URL) — the stored value is never rewritten here.
                "credential_in_url": git_redaction.url_has_embedded_credentials(repo.get("remote_url")),
                # G6 Layer 2 — "where does your code live?"; the connect form / checklist
                # input's current value.
                "scan_root": repo.get("scan_root") or "src",
                # unit D6 (phase-d/13 tasks/03 Step 3): the hard prerequisites for a
                # successful onboard + interview and their live state, so the admin
                # learns what is missing here rather than from a git error.
                "prerequisites": prerequisites,
            }
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/onboarding-state", status_code=200)
    def api_ingest_onboarding_state(
        org_id: str,
        repo_id: str,
        body: OnboardingStateIngestRequest,
        identity: Identity = Depends(get_identity),
    ):
        """Reports onboarding progress for a connection, PAT-authenticated, same
        `get_identity` dependency as `POST /api/runs`. The org is the PAT's own org;
        `org_id` in the path must match it."""
        if identity.org_id != org_id:
            raise HTTPException(status_code=404, detail="Repo connection not found")
        conn = db.get_connection(app.state.db_path)
        try:
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            state = dict(body.onboarding_state)
            db.update_repo_connection_onboarding_state(conn, org_id, repo_id, json.dumps(state))
            branch = ((state.get("steps") or {}).get("repo_reachable") or {}).get("default_branch")
            if isinstance(branch, str) and branch:  # phase-b/40 VD3
                db.set_repo_connection_default_branch_if_empty(conn, org_id, repo_id, branch)
            if state.get("status") == "succeeded":
                db.record_repo_connection_reindexed(conn, org_id, repo_id)
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/repo-profile")
    def api_repo_repo_profile_action(
        org_id: str, repo_id: str, body: RepoProfileActionRequest, identity: Identity = Depends(require_csrf_header)
    ):
        if body.action not in ("template", "skip"):
            raise HTTPException(status_code=422, detail="action must be 'template' or 'skip'")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            content = STARTER_REPO_PROFILE_TEMPLATE if body.action == "template" else None
            db.set_repo_connection_repo_profile(conn, org_id, repo_id, content)
            return {"repo_id": repo_id, "action": body.action}
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/repo-profile")
    def api_get_repo_profile(org_id: str, repo_id: str, identity: Identity = Depends(get_identity)):
        """The repo profile's current body + content-hash version (unit D9, ADR 0096 §4,
        `tasks/04`) — read by the Settings editor and by a customer runtime that has no
        DB access. Org membership only, same as every other repo-scoped route; there is
        no `updated_at` here (spec's Migration: none for this task — no column exists to
        carry one, and ADR 0096 §4 explicitly wants no staleness/timestamp state beyond
        the content hash)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            data = db.get_repo_connection_repo_profile(conn, org_id, repo_id)
            if data is None:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return {"body": data["repo_profile"] or "", "version": data["repo_profile_version"]}
        finally:
            conn.close()

    @app.put("/api/orgs/{org_id}/repos/{repo_id}/repo-profile")
    def api_put_repo_profile(
        org_id: str, repo_id: str, body: RepoProfileUpdateRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """The customer's free edit (unit D9, ADR 0096 §5, `tasks/04`). **Org membership
        only, deliberately not admin-gated** — ADR 0045 gates *configuration* mutation,
        and the whole point of ADR 0096 §5 is that a wrong build/test command is a
        thirty-second fix by whoever on the team hit it; requiring an admin would turn
        that fix into a queue item and defeat the reason free editing exists at all. Do
        not "tighten" this to `_require_org_admin` by reflex — it would be a deliberate
        reversal of a Verified Decision, not a hardening.

        **No `approvals` row, no `notify_*` call, ever** (VD9) — every other write
        surface in this codebase is gated, but gating this one directly contradicts the
        decision that makes free editing valuable (a drafted document only becomes a
        human-written one once nothing stands between an edit and it landing).

        Optimistic concurrency only: `body.version` must equal what is currently stored
        (strict equality, `None` included) or the request is refused with `409` and the
        current body/version handed back — never merged, never silently overwritten.
        Identical text re-submitted is a no-op: the content hash (ADR 0047 §2's rule,
        reused verbatim via `baseline_sections.section_content_hash`) doesn't move, so
        neither does the stored version."""
        from agent_monitoring.baseline_sections import section_content_hash

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            current = db.get_repo_connection_repo_profile(conn, org_id, repo_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            current_body = current["repo_profile"] or ""
            current_version = current["repo_profile_version"]
            if body.version != current_version:
                raise HTTPException(
                    status_code=409,
                    detail={"error": "repo profile version is stale", "body": current_body, "version": current_version},
                )
            new_version = section_content_hash(body.body)
            if new_version == current_version:
                return {"body": current_body, "version": current_version}
            db.set_repo_connection_repo_profile(conn, org_id, repo_id, body.body, version=new_version)
            return {"body": body.body, "version": new_version}
        finally:
            conn.close()

    # --- Repo docs: the two read routes (unit U41, ADR 0232 §4, spec phase-b/84 VD13) ---------
    # Every org member reads (reading is not configuration, ADR 0045); there is no write route —
    # the pages are written by the read itself and the Profile is edited through its own routes.

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/repo-docs")
    def api_get_repo_docs(org_id: str, repo_id: str, identity: Identity = Depends(get_identity)):
        """The connection's repo-docs page list (no bodies), the Profile entry, the `repo_docs`
        onboarding step and what the reader needs to link a line to its file. `read` is false
        until the connection has been read once, so an empty list is never shown as "no docs"
        for a repo that has not been read."""
        from agent_core.git_redaction import redact_git_output

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            try:
                state = json.loads(repo["onboarding_state"]) if repo.get("onboarding_state") else {}
            except ValueError:
                state = {}
            step = dict((state.get("steps") or {}).get("repo_docs") or {})
            step.pop("calls", None)
            profile = db.get_repo_connection_repo_profile(conn, org_id, repo_id) or {}
            return {
                "repo_id": repo_id,
                "remote_url": redact_git_output(repo.get("remote_url")),
                "provider": repo.get("provider"),
                "read": bool(repo.get("last_reindexed_at")),
                "status": state.get("status", "not_started"),
                "step": step or None,
                "pages": db.list_repo_docs_pages(conn, org_id, repo_id),
                "profile": (
                    {"version": profile.get("repo_profile_version")} if profile.get("repo_profile") else None
                ),
            }
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/repo-docs/pages/{page_key:path}")
    def api_get_repo_docs_page(
        org_id: str, repo_id: str, page_key: str, identity: Identity = Depends(get_identity)
    ):
        """One page's markdown body and its links (VD13); `404` for another org's connection or
        a page that does not exist."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            page = db.get_repo_docs_page(conn, org_id, repo_id, page_key)
            if page is None:
                raise HTTPException(status_code=404, detail="Page not found")
            return page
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
    def api_create_token(body: ApiTokenCreateRequest, identity: Identity = Depends(require_org_csrf_header)):
        plaintext, prefix, token_hash = auth.generate_api_token()
        expires_at = None
        if body.expires_in_days:
            from datetime import datetime, timedelta, timezone

            expires_at = (datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)).isoformat()

        conn = db.get_connection(app.state.db_path)
        try:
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

    # --- Notification preferences (Phase D spec 08, task 02, D4/D5) -------
    # Thin wrappers over task 01's db_sqlite.py/db_postgres.py functions — no new
    # approval logic per the spec's API Contract section. An empty list from GET is
    # valid: it means "all defaults" (D4: immediate for approvals, digest otherwise).

    @app.get("/api/me/notification-preferences")
    def api_list_notification_preferences(identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_notification_preferences(conn, identity.user_id, identity.org_id)
        finally:
            conn.close()

    @app.put("/api/me/notification-preferences")
    def api_update_notification_preference(
        body: NotificationPreferenceUpdateRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            db.upsert_notification_preference(
                conn, identity.user_id, identity.org_id, body.event_type, body.channel, body.frequency
            )
            return db.list_notification_preferences(conn, identity.user_id, identity.org_id)
        finally:
            conn.close()

    # --- JSON API -----------------------------------------------------

    @app.post("/api/runs", status_code=201)
    def api_ingest_run(body: RunIngestRequest, identity: Identity = Depends(require_org_identity)):
        """Ingest an already-completed native-skill run (phase-b/13, ADR 0044).

        `initiated_by` and `tenant_id` are stamped from the authenticated Identity — never
        read from the body (Review Note 1). Only terminal `status` values create a run
        record; `status="started"` (unit U23, ADR 0210 §4) is a non-terminal, best-effort
        signal handled below and creates no run row, no history-engine record, and no
        context-snapshot save.
        """
        if body.status == "started":
            conn = db.get_connection(app.state.db_path)
            try:
                dossier_id = body.dossier_id
                if dossier_id is not None and db.get_dossier(conn, identity.org_id, dossier_id) is None:
                    raise HTTPException(status_code=404, detail="Dossier not found")
                if body.packet_id is not None:
                    packet = db.get_packet(conn, identity.org_id, body.packet_id)
                    if packet is None:
                        raise HTTPException(status_code=404, detail="Packet not found")
                    if dossier_id is None and packet.get("subject_type") == "dossier":
                        dossier_id = packet.get("subject_id")
                if dossier_id is not None:
                    try:
                        text = (
                            f"Build started for PR #{body.pr_number}." if body.pr_number else "Build started."
                        )
                        db.append_dossier_feature_brief(
                            conn, identity.org_id, dossier_id, {"gate": "build_started", "text": text},
                        )
                    except Exception:  # noqa: BLE001 - best-effort, must never block the report
                        _helpers.logger.warning("build-started brief append failed", exc_info=True)
            finally:
                conn.close()
            return JSONResponse({"acknowledged": True}, status_code=202)

        if body.status not in _TERMINAL_RUN_STATES:
            raise HTTPException(
                status_code=422,
                detail=f"status must be one of {sorted(_TERMINAL_RUN_STATES)}, not {body.status!r}",
            )

        # unit D14 (ADR 0107 §1, Review Note 5): a caller-supplied dossier_id/packet_id is
        # a join key, not a trusted value — verify each belongs to the authenticated org
        # before it is stored, same 404 shape the dossier/packet read routes already use
        # for a cross-org reference. `db.get_dossier`/`get_packet` are already org-scoped
        # (`WHERE tenant_id = ?`), so a wrong-org id is indistinguishable from a missing one.
        if body.dossier_id is not None or body.packet_id is not None:
            conn = db.get_connection(app.state.db_path)
            try:
                if body.dossier_id is not None and db.get_dossier(conn, identity.org_id, body.dossier_id) is None:
                    raise HTTPException(status_code=404, detail="Dossier not found")
                if body.packet_id is not None and db.get_packet(conn, identity.org_id, body.packet_id) is None:
                    raise HTTPException(status_code=404, detail="Packet not found")
            finally:
                conn.close()

        from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=identity.org_id,
            repo=body.repo,
            pr_number=body.pr_number,
            action=body.action,
            deployment_model="native",
            status=body.status,
            started_at=body.started_at,
            completed_at=body.completed_at,
            error=body.error,
            report_chars=len(body.report) if body.report else None,
            initiated_by=identity.email or identity.user_id,
            cost_usd=body.cost_usd,
            input_tokens=body.input_tokens,
            output_tokens=body.output_tokens,
            dossier_id=body.dossier_id,
            packet_id=body.packet_id,
        )

        engine = AgentHistoryEngine(sqlite_path=app.state.db_path)
        engine.record_terminal_run(record)

        snapshot = body.context_snapshot
        # ADR 0216 correction 2026-09-30 (c): a build's report is kept whole, where the
        # Verification card's `_build_run_report_text` reads it — never only counted.
        if body.action in _helpers.FEATURE_BUILD_ACTIONS and body.report:
            snapshot = dict(snapshot or {})
            snapshot["feature_build"] = dict(
                snapshot.get("feature_build") or {}, status=body.status, self_check_report=body.report,
            )
        # spec phase-b/93 VD3: the build record is kept whole next to the report. A report
        # (ADR 0227) — only the digest's decision record reads it, nothing gates on it.
        if body.action in _helpers.FEATURE_BUILD_ACTIONS and body.build_record is not None:
            snapshot = dict(snapshot or {})
            snapshot["feature_build"] = dict(
                snapshot.get("feature_build") or {}, build_record=body.build_record.model_dump(),
            )
        if snapshot is not None:
            conn = db.get_connection(app.state.db_path)
            try:
                db.save_context_snapshot(conn, record.run_id, json.dumps(snapshot))
            finally:
                conn.close()

        response: dict = {"run_id": record.run_id}

        # unit U23 (ADR 0210 §4, VD5): a terminal build/feature-build report writes its
        # own "build finished" line, independent of whether it also ratifies
        # qa_test_owner or the qe-draft enqueue below fires. Best-effort, no LLM call —
        # composed from the report body already on hand, mirrors `_append_gate_question_brief`.
        if body.action in _helpers.FEATURE_BUILD_ACTIONS and body.status in ("succeeded", "failed"):
            conn = db.get_connection(app.state.db_path)
            try:
                dossier_id = body.dossier_id
                if dossier_id is None and body.packet_id is not None:
                    packet = db.get_packet(conn, identity.org_id, body.packet_id)
                    if packet and packet.get("subject_type") == "dossier":
                        dossier_id = packet.get("subject_id")
                if dossier_id is not None:
                    text = (
                        f"Build {body.status} for PR #{body.pr_number}."
                        if body.pr_number
                        else f"Build {body.status}."
                    )
                    db.append_dossier_feature_brief(
                        conn, identity.org_id, dossier_id, {"gate": "build_finished", "text": text},
                    )
                    # The request's PR link comes from this report (ADR 0216 correction
                    # 2026-09-30) — best-effort, never fails the ingest; the request page
                    # asks for the link by hand when it stays empty.
                    if body.status == "succeeded" and body.pr_number:
                        try:
                            pr_link = _helpers.derive_pr_url(
                                conn, identity.org_id, body.repo, body.pr_number,
                                db.get_packet(conn, identity.org_id, body.packet_id) if body.packet_id else None,
                            )
                            # ADR 0229 §1: appended to the request's links, never replacing one
                            if pr_link and _helpers.set_request_pr_links(
                                conn, identity.org_id, dossier_id, add=pr_link, source="build_report",
                            ) is not None:
                                response["pr_link"] = "set"
                                # The PR now exists, so Implementation has passed — open
                                # Verification's turn, as the hosted `cmd_build` does (ADR 0216
                                # correction 2026-09-30 (b)). Idempotent; never a double-open.
                                try:
                                    _helpers._open_next_sequence_step(conn, identity.org_id, dossier_id)
                                except Exception as exc:  # noqa: BLE001 - the link stays set
                                    _helpers.logger.warning(
                                        "next sign-off open failed for run %s: %s", record.run_id, exc,
                                    )
                            else:
                                response["pr_link"] = "could not work out the pull request link — add it on the request page"
                        except Exception as exc:  # noqa: BLE001
                            _helpers.logger.warning("pr link set failed for run %s: %s", record.run_id, exc)
                            response["pr_link"] = "could not set the pull request link — add it on the request page"
            except Exception:  # noqa: BLE001 - the brief append never fails the ingest
                _helpers.logger.warning("build-finished brief append failed for run %s", record.run_id, exc_info=True)
            finally:
                conn.close()

        # unit U18 (ADR 0202 §1, VD1): a succeeded feature-build report with a PR and a
        # dossier that ratifies qa_test_owner queues the hosted QE draft. Enqueue only —
        # no GitHub call, no clone, no model call in this request (ADR 0059).
        if body.action in _helpers.FEATURE_BUILD_ACTIONS and body.status == "succeeded" and body.pr_number:
            conn = db.get_connection(app.state.db_path)
            try:
                dossier_id = body.dossier_id
                if dossier_id is None and body.packet_id is not None:
                    packet = db.get_packet(conn, identity.org_id, body.packet_id)
                    if packet and packet.get("subject_type") == "dossier":
                        dossier_id = packet.get("subject_id")
                dossier = db.get_dossier(conn, identity.org_id, dossier_id) if dossier_id else None
                if dossier is None:
                    response["qe_draft"] = "no dossier named on this report"
                elif "qa_test_owner" not in (_helpers.dossier_required_personas(dossier)["ratified"] or []):
                    response["qe_draft"] = "this dossier does not ratify qa_test_owner"
                else:
                    try:
                        response["qe_draft_job_id"] = _helpers.enqueue_qe_draft_job(
                            conn, identity.org_id, dossier_id, record.run_id,
                            identity.email or identity.user_id,
                        )
                    except Exception as exc:  # noqa: BLE001 - never fail the ingest on an enqueue error
                        _helpers.logger.warning("qe-draft enqueue failed for run %s: %s", record.run_id, exc)
                        response["qe_draft"] = f"enqueue failed: {exc}"
            finally:
                conn.close()

        return response

    @app.post("/api/cloud-proposals", status_code=201)
    def api_ingest_cloud_proposal(
        body: CloudProposalRequest, identity: Identity = Depends(require_org_identity)
    ):
        """Ingest a Track C `ChangeProposal` from the execution runtime (unit R7,
        ADR 0063 §5 / spec phase-b/22 VD5–VD6). Creates one `pending_approval` run + one
        `cloud_change` approval assigned to the org's SRE/Ops slot (or the earliest admin
        as substitute). The hosted app stores and displays — it never runs a `commands[]`
        entry (ADR 0057). `tenant_id` / `initiated_by` come from the Identity, never the body."""
        from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

        now = _now_iso()
        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=identity.org_id,
            repo=body.repo,
            pr_number=0,
            action=body.action,
            deployment_model="native",
            status="pending_approval",
            started_at=now,
            completed_at=now,
            initiated_by=identity.email or identity.user_id,
        )
        AgentHistoryEngine(sqlite_path=app.state.db_path).record_terminal_run(record)

        conn = db.get_connection(app.state.db_path)
        try:
            assignee, is_substitute = _resolve_org_persona_assignee(conn, identity.org_id, "sre_ops")
            approval_id = db.create_approval(
                conn,
                record.run_id,
                CLOUD_CHANGE_GATE_TYPE,
                body.pr_url or "",
                persona="sre_ops",
                assigned_to=assignee,
            )
            db.update_approval_patch_data(
                conn,
                approval_id,
                json.dumps(
                    {
                        "summary": body.summary,
                        "proposal": body.proposal,
                        "pr_url": body.pr_url,
                        "assignee_is_substitute": is_substitute,
                    }
                ),
            )
            return {
                "proposal_id": approval_id,
                "run_id": record.run_id,
                "assigned_to": assignee,
                "assignee_is_substitute": is_substitute,
                "status": "pending",
            }
        finally:
            conn.close()

    @app.post("/api/cloud-proposals/{proposal_id}/verification")
    def api_post_cloud_verification(
        proposal_id: str, body: dict, identity: Identity = Depends(require_org_identity)
    ):
        """Record a read-only `expected_check` result onto a `cloud_change` gate (unit R7
        tasks/02). Merged into the approval's `patch_data` under `verification` — it never
        moves the gate off `pending` (approval is a human act). 404 if not a cloud_change
        approval in this org."""
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, proposal_id)
            if not approval or approval["type"] != CLOUD_CHANGE_GATE_TYPE:
                raise HTTPException(status_code=404, detail="No such cloud-change proposal")
            payload = json.loads(approval["patch_data"] or "{}")
            payload["verification"] = body
            db.update_approval_patch_data(conn, proposal_id, json.dumps(payload))
            return {"proposal_id": proposal_id, "recorded": True, "ok": bool(body.get("ok"))}
        finally:
            conn.close()

    @app.post("/api/baseline/sections", status_code=201)
    def api_ingest_baseline_section(
        body: BaselineSectionIngestRequest, identity: Identity = Depends(require_org_identity)
    ):
        """Ingest one derived arc42 baseline section (unit D1, ADR 0047), or a
        hand-authored vision section (unit D5, ADR 0076 §1).

        Idempotent on content hash: the same text twice yields one row with an unchanged
        `version`; changed text bumps `version` and stays `observed`. `tenant_id` comes
        from the authenticated Identity, never the body.

        A cookie-authenticated call is always a human authoring a section through the
        web app — the server stamps `produced_by="authored:<email>"` itself and ignores
        any `input_digest` the body carries, since no deterministic input document
        exists for hand-typed text (ADR 0076 §1). If the existing row is currently
        agent-derived, the cookie write is rejected with `409` instead — a derived
        section can only be re-derived or (once built) nudged by instruction, never
        hand-overwritten (ADR 0144 §1). A PAT/bearer call (the runtime reporting a real
        derivation) is unchanged and never guarded.
        """
        produced_by = body.produced_by
        input_digest = body.input_digest
        guard_against_derived_overwrite = identity.auth_source == "cookie"
        if identity.auth_source == "cookie":
            produced_by = f"authored:{identity.email or 'unknown'}"
            input_digest = None
        conn = db.get_connection(app.state.db_path)
        try:
            row = ingest_baseline_section(
                conn,
                identity.org_id,
                repo_connection_id=body.repo_connection_id,
                arc42_section=body.arc42_section,
                text=body.text,
                produced_by=produced_by,
                input_digest=input_digest,
                guard_against_derived_overwrite=guard_against_derived_overwrite,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except DerivedSectionOverwriteRejected as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        finally:
            conn.close()
        return {
            "arc42_section": row["arc42_section"],
            "version": row["version"],
            "status": row["status"],
        }

    @app.post("/api/docs-mirror/files", status_code=201)
    def api_ingest_docs_mirror(
        body: DocMirrorIngestRequest, identity: Identity = Depends(require_org_identity)
    ):
        """Ingest the current documentation file set for one repo connection (unit D7,
        ADR 0075). `tenant_id` comes from the authenticated Identity, never the body.

        Reconciles the connection's full mirror row set to `body.files` — upserts every
        listed path by content hash, deletes any existing row for a path not listed (the
        customer removed that file since the last report). No ratification, no
        `arc42_section`, no version history — see ADR 0075 Decision 2/3.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            rows = ingest_doc_mirror_files(
                conn,
                identity.org_id,
                repo_connection_id=body.repo_connection_id,
                files=[{"path": f.path, "text": f.text} for f in body.files],
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        finally:
            conn.close()
        return {
            "repo_connection_id": body.repo_connection_id,
            "files": [{"file_path": r["file_path"], "version": r["version"]} for r in rows],
        }

    @app.get("/api/baseline/sections/digest")
    def api_get_baseline_section_digest(
        repo_connection_id: str,
        arc42_section: str,
        identity: Identity = Depends(require_org_identity),
    ):
        """The runtime's pre-draft input-gate (ADR 0048 §2): return the stored
        `input_digest` for one section so `agent-cli report-baseline` can skip the LLM
        pass when its locally-computed digest matches. `404` when the section has no row
        yet (or the connection is not the caller's — same shape as the ingest handler)."""
        conn = db.get_connection(app.state.db_path)
        try:
            connection = db.get_repo_connection(conn, identity.org_id, repo_connection_id)
            if not connection:
                raise HTTPException(
                    status_code=404,
                    detail=f"repo connection {repo_connection_id!r} not found",
                )
            product_id = _resolve_org_product_id(conn, identity.org_id)
            row = db.get_baseline_section(conn, identity.org_id, product_id, arc42_section)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="baseline section not derived yet")
        return {"input_digest": row["input_digest"], "version": row["version"]}

    @app.post("/api/baseline/sections/{section_id}/ratification", status_code=201, dependencies=[Depends(require_cookie_decider)])
    def api_open_section_ratification(
        section_id: str,
        body: SectionRatificationOpenRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Open a `section_ratification` approval for one baseline section (unit D1,
        ADR 0047 §5). The section's *current* version is recorded as the ratification
        target; resolving the gate through `POST /api/approvals/{id}/approve` denormalizes
        the outcome onto the row and refuses if the version has since moved.

        Unit D4 (ADR 0074): a `persona="sre_ops"` open resolves `assigned_to` server-side
        via `_resolve_org_persona_assignee`, same as `cloud_change`. Unit D4 (ADR 0073):
        opening a gate on section 11 attaches the latest repo-scoped `kind="reliability"`
        digest (id + narrative) into `patch_data` — evidence for the signer, never a write
        to the section's own `text`/`version`/`content_hash`."""
        conn = db.get_connection(app.state.db_path)
        try:
            section = db.get_baseline_section_by_id(conn, identity.org_id, section_id)
            if not section:
                raise HTTPException(status_code=404, detail="baseline section not found")

            # unit D8 (ADR 0092 §5): validate `persona` against the section's accountable
            # persona — the route validated nothing before. Vocabulary only; the resolve
            # path (`_require_section_ratification_approver`) is unchanged.
            accountable = SECTION_ACCOUNTABLE_PERSONA.get(section["arc42_section"])
            if body.persona != accountable:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"section {section['arc42_section']} is ratified by "
                        f"'{accountable}', not {body.persona!r}"
                    ),
                )

            # phase-b/40 VD7: every persona gets an owner — its org slot (`sre_ops`), else the
            # earliest admin as substitute. Decides whose queue it lands in, not who may sign.
            assigned_to, is_substitute = _resolve_org_persona_assignee(
                conn, identity.org_id, body.persona
            )

            # Stored so the SPA can say "standing in" only when it is true — a persona with
            # an org slot (ADR 0151) is signed by its holder, not a substitute.
            extra_patch_data = {"assignee_is_substitute": is_substitute}
            # unit U30 (ADR 0214 §4, spec phase-b/73 `tasks/08`): shared with
            # `staleness.py::recompute_section_staleness`'s reopen path, so a
            # staleness-reopened §11 sign-off carries the same digest a hand-opened one
            # does. `baseline_sections` is product-scoped (unit D8, ADR 0092 §1) — no
            # `repo_connection_id` to filter on any more.
            extra_patch_data.update(
                reliability_digest_patch_data(conn, identity.org_id, section["arc42_section"])
            )

            approval_id = db.create_section_ratification_approval(
                conn,
                identity.org_id,
                baseline_section_id=section_id,
                arc42_section=section["arc42_section"],
                target_version=section["version"],
                persona=body.persona,
                assigned_to=assigned_to,
                extra_patch_data=extra_patch_data,
            )
            return db.get_approval(conn, identity.org_id, approval_id)
        finally:
            conn.close()

    def _baseline_row_public(row: dict) -> dict:
        return {
            "id": row["id"],
            "arc42_section": row["arc42_section"],
            "version": row["version"],
            "status": row["status"],
            "produced_by": row["produced_by"],
            "ratified_against_version": row["ratified_against_version"],
            "updated_at": row["updated_at"],
            "code_checked_at": row.get("code_checked_at"),  # spec phase-b/95 VD7; metadata only
        }

    def _section_has_stale_ratification(row: dict) -> bool:
        """Is the section's *current* signature behind its *current* version — not
        whether it was ever stale historically. `ratify_baseline_section` overwrites
        `ratified_against_version` on every (re-)sign, so comparing it to `version`
        reflects the live state; `list_resolved_section_ratifications` includes old,
        permanently-flagged rows (unit D3, ADR 0039 — monotonic, never cleared) that a
        fresh sign-off has already superseded and must not keep flagging red."""
        return row["status"] == "ratified" and (row["ratified_against_version"] or 0) < row["version"]

    @app.get("/api/products/{product_id}/baseline")
    def api_get_product_baseline(
        product_id: str, identity: Identity = Depends(get_identity)
    ):
        """The Product Architecture Baseline (unit D8, ADR 0092 §1): one row per arc42
        section a built agent has derived, product-scoped. Org-scoped — another org's
        token, or a product id belonging to another org, gets a 404."""
        conn = db.get_connection(app.state.db_path)
        try:
            product = db.get_product_profile(conn, identity.org_id, product_id)
            if not product:
                raise HTTPException(status_code=404, detail="Product profile not found")
            rows = db.get_baseline_sections(conn, identity.org_id, product_id)
            out = [
                {**_baseline_row_public(r), "has_stale_ratification": _section_has_stale_ratification(r)}
                for r in rows
            ]
        finally:
            conn.close()
        return out

    @app.get("/api/products/{product_id}/baseline/{arc42_section}")
    def api_get_product_baseline_section(
        product_id: str, arc42_section: str, identity: Identity = Depends(get_identity)
    ):
        """One baseline section including its current derived `text` (unit D8)."""
        conn = db.get_connection(app.state.db_path)
        try:
            product = db.get_product_profile(conn, identity.org_id, product_id)
            if not product:
                raise HTTPException(status_code=404, detail="Product profile not found")
            row = db.get_baseline_section(conn, identity.org_id, product_id, arc42_section)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="baseline section not derived yet")
        return {**_baseline_row_public(row), "text": row["text"]}

    def _require_product(conn, org_id: str, product_id: str) -> dict:
        product = db.get_product_profile(conn, org_id, product_id)
        if not product:
            raise HTTPException(status_code=404, detail="Product profile not found")
        return product

    @app.get("/api/products/{product_id}/blocks")
    def api_list_product_blocks(product_id: str, identity: Identity = Depends(get_identity)):
        """The product's block roster (unit D8, ADR 0093 §2) — unsigned rows, no
        version, no status."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.list_product_blocks(conn, identity.org_id, product_id)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/blocks", status_code=201)
    def api_upsert_product_block(
        product_id: str,
        body: ProductBlockUpsertRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        if body.kind not in PRODUCT_BLOCK_KINDS:
            raise HTTPException(status_code=422, detail=f"kind must be one of {list(PRODUCT_BLOCK_KINDS)}")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.upsert_product_block(
                conn,
                identity.org_id,
                product_id,
                block_key=body.block_key,
                name=body.name,
                purpose=body.purpose,
                kind=body.kind,
                owner_persona=body.owner_persona,
                describing_section=body.describing_section,
            )
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/seams")
    def api_list_product_seams(product_id: str, identity: Identity = Depends(get_identity)):
        """The product's seam roster, each with its consumer rows joined in (unit D8,
        ADR 0093 §1/§5). A seam whose consumer list carries any `evidence == 'unknown'`
        row reports `consumers_state == 'unknown'` with the literal
        `unknown consumers — human check` — never rendered as "no consumers"."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.list_seams_with_consumers(conn, identity.org_id, product_id)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/seams", status_code=201)
    def api_upsert_product_seam(
        product_id: str,
        body: ProductSeamUpsertRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        if not body.provider_block_key:
            raise HTTPException(status_code=422, detail="provider_block_key is required")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.upsert_product_seam(
                conn,
                identity.org_id,
                product_id,
                seam_key=body.seam_key,
                provider_block_key=body.provider_block_key,
                contract_kind=body.contract_kind,
                identifier=body.identifier,
                owner_persona=body.owner_persona,
                stability=body.stability,
                relationship=body.relationship,
                describing_section=body.describing_section,
            )
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/seams/{seam_key:path}/consumers")
    def api_list_seam_consumers(
        product_id: str, seam_key: str, identity: Identity = Depends(get_identity)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.list_seam_consumers(conn, identity.org_id, product_id, seam_key)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/seams/{seam_key:path}/consumers", status_code=201)
    def api_upsert_seam_consumer(
        product_id: str,
        seam_key: str,
        body: SeamConsumerUpsertRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        if body.evidence not in SEAM_CONSUMER_EVIDENCE_VALUES:
            raise HTTPException(
                status_code=422,
                detail=f"evidence must be one of {list(SEAM_CONSUMER_EVIDENCE_VALUES)}",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.upsert_seam_consumer(
                conn,
                identity.org_id,
                product_id,
                seam_key=seam_key,
                consumer_block_key=body.consumer_block_key,
                evidence=body.evidence,
                replace_unknown=True,  # spec phase-b/91 VD7: a declared caller replaces the `unknown` row
            )
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/realizations")
    def api_list_block_realizations(product_id: str, identity: Identity = Depends(get_identity)):
        """The product's `block_realizations` (unit D8, ADR 0093 §4) — the replacement
        for unit D2's dropped per-connection edge table, a block in the middle so one
        block may span repos."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.list_block_realizations(conn, identity.org_id, product_id)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/realizations", status_code=201)
    def api_upsert_block_realization(
        product_id: str,
        body: BlockRealizationUpsertRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            if not db.get_repo_connection(conn, identity.org_id, body.repo_connection_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return db.upsert_block_realization(
                conn,
                identity.org_id,
                product_id,
                repo_connection_id=body.repo_connection_id,
                block_key=body.block_key,
                path=body.path,
                source=body.source,
            )
        finally:
            conn.close()

    @app.post("/api/seams/{seam_key:path}/changes", status_code=201)
    def api_open_seam_change(
        seam_key: str,
        body: SeamChangeRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Open a `seam_change` gate (unit D8, ADR 0094 §4 — the mid-flight callback). The
        breaking question is a **required human tick**, taken verbatim from the body —
        pydantic already 422s a request that omits it, and no code path here supplies one
        on its own (spec Review Note 6). Ticked ⇒ every connection realizing a consuming
        block is notified through P4's path before the approval resolves."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, body.product_id)
            seam = db.get_product_seam(conn, identity.org_id, body.product_id, seam_key)
            if not seam:
                raise HTTPException(status_code=404, detail="Seam not found")
            if not db.get_dossier(conn, identity.org_id, body.dossier_id):
                raise HTTPException(status_code=404, detail="Dossier not found")
            return _helpers.open_seam_change(conn, identity.org_id, seam_key, body, identity)
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/benchmark")
    def api_get_product_benchmark(product_id: str, identity: Identity = Depends(get_identity)):
        """The callback counter and the predicted-vs-actual comparison (unit D8, ADR 0094
        §5, spec phase-d/17 `tasks/09`). Computed at request time from `approvals` and
        `dossier_touches` — no cache, no stored score, no threshold. **It gates nothing.**"""
        from agent_monitoring import benchmark

        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return benchmark.compute_benchmark(conn, identity.org_id, product_id)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/import")
    def api_import_product(
        product_id: str,
        body: ProductImportRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """The ordered, conflict-stopping first import that populates the roster from
        the org's `repositories` ontology answer (unit D8, ADR 0095 §2, spec
        phase-d/17 `tasks/04`). Runs synchronously — the same real-clone timeout
        caveat `POST .../onboard` job-queues around applies here too; a production
        hardening pass should enqueue this the same way. Resuming past a conflict is
        calling again with `resolutions` filled in; nothing about a prior call is
        remembered server-side."""
        from agent_core.agents.product_import import run_product_import

        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            if db.get_org_role(conn, identity.org_id, identity.user_id) != "admin":  # phase-b/40 VD8
                raise HTTPException(status_code=403, detail="Admin role required")
            try:
                return run_product_import(
                    conn, identity.org_id, product_id,
                    order=body.order, resolutions=body.resolutions,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/questions")
    def api_list_product_questions(
        product_id: str, status: Optional[str] = None, identity: Identity = Depends(get_identity)
    ):
        """The AI-led interview's stored questions (unit U3, ADR 0140 §2/§4, VD9) — any
        org member may read (ADR 0037). `?status=open` is what Product's "Questions for
        you" queue reads; omit it for the full history."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            return db.list_product_questions(conn, identity.org_id, product_id, status=status)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/questions/{qid}/answer", status_code=201)
    def api_answer_product_question(
        product_id: str,
        qid: str,
        body: ProductQuestionAnswerRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Answer or dismiss one open question (unit U3, ADR 0140 §2/§4, VD8/VD9). A
        `fact_key`-bearing question writes through `ingest_profile_answer` first — a
        member answering a question that changes workspace settings (e.g.
        `cloud_provider`) still gets the 403 unit D6 already enforces there, and the
        question is left `open` when that happens."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            try:
                return answer_product_question(
                    conn, identity.org_id, product_id, qid,
                    option=body.option, text=body.text, unknown=body.unknown, dismiss=body.dismiss,
                    answered_by=identity.user_id,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except ProductQuestionResolved as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/notes", status_code=201)
    def api_create_product_note(
        product_id: str,
        body: ProductNoteCreateRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """A note on a derived section (unit U5, ADR 0145 §2, VD5/VD7) — stored as an
        already-answered `product_questions` row, so it reaches drafting unchanged
        through the existing `clarifications` path. Any org member may write one."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            if body.arc42_section not in PRODUCT_NOTE_SECTIONS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Notes are only supported on sections {sorted(PRODUCT_NOTE_SECTIONS)}",
                )
            text = (body.text or "").strip()
            if not text or len(text) > 2000:
                raise HTTPException(status_code=422, detail="Note text must be 1-2000 characters")
            return db.create_product_note(
                conn, identity.org_id, product_id,
                arc42_section=body.arc42_section, text=text, answered_by=identity.user_id,
            )
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/notes/{note_id}/withdraw")
    def api_withdraw_product_note(
        product_id: str,
        note_id: str,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Withdraw one active note (unit U5, VD7) — any org member may withdraw one, as
        any member may write one. `404` when no active note with that id exists for this
        product in the caller's org (Review Note 8)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            rows = db.withdraw_product_notes(
                conn, identity.org_id, product_id, note_id=note_id, withdrawn_by=identity.user_id,
            )
            if not rows:
                raise HTTPException(status_code=404, detail="Note not found")
            return rows[0]
        finally:
            conn.close()

    @app.patch("/api/products/{product_id}")
    def api_rename_product(
        product_id: str,
        body: ProductRenameRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Admin-only rename of the product's own name (ADR 0146, VD14) — touches
        `product_profiles.name` only; mirrors `PATCH /api/orgs/{org_id}`."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            _require_org_admin(conn, identity, identity.org_id)
            name = (body.name or "").strip()
            if not name:
                raise HTTPException(status_code=422, detail="Product name cannot be empty")
            return db.rename_product_profile(conn, identity.org_id, product_id, name)
        finally:
            conn.close()

    @app.post("/api/products/{product_id}/understand")
    def api_understand_product(
        product_id: str,
        body: Optional[ProductUnderstandRequest] = None,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Re-run the cross-repo pass + product derivation on demand (unit U3, ADR 0140
        §2, ADR 0141 §3, VD9/VD12) — admin-only, the same gate `POST .../import` uses.
        Enqueues `agent-cli understand-product` (`tasks/04`) — no read, never the fit
        pass (that only ever runs for a genuinely new repository, from `onboard-repo`
        itself). Spec phase-b/91 VD9: body `{"fresh": true}` is "Start fresh" — without
        `"confirm": true` it enqueues nothing and returns the counts to confirm."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_product(conn, identity.org_id, product_id)
            if db.get_org_role(conn, identity.org_id, identity.user_id) != "admin":
                raise HTTPException(status_code=403, detail="Admin role required")
            argv = ["--org-id", identity.org_id, "--product-id", product_id]
            if body and body.fresh:
                if not body.confirm:
                    from agent_core.agents.product_import import roster_discard_counts

                    return {"needs_confirm": True, **roster_discard_counts(conn, identity.org_id, product_id)}
                argv.append("--fresh")
            job_id = db.create_job(
                conn, identity.org_id, action="understand-product",
                args_json=json.dumps({"argv": argv}),
                # spec phase-b/91 review: a full ticked-folder read of every repo is dozens of
                # high-effort calls — the 1800 s default would kill the first hosted run.
                timeout_seconds=UNDERSTAND_TIMEOUT_SECONDS,
                initiated_by=identity.email or "unknown",
            )
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/baseline")
    def api_get_repo_baseline(
        org_id: str, repo_id: str, identity: Identity = Depends(get_identity)
    ):
        """The Product Architecture Baseline, resolved through the repo connection's org
        (unit D1, ADR 0047; re-scoped to the org's product by unit D8, ADR 0092 §1 — one
        product per org, so no picker is needed). Org-scoped — another org's token gets a
        404."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            product_id = _resolve_org_product_id(conn, org_id)
            rows = db.get_baseline_sections(conn, org_id, product_id)
            out = [
                {**_baseline_row_public(r), "has_stale_ratification": _section_has_stale_ratification(r)}
                for r in rows
            ]
        finally:
            conn.close()
        return out

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}")
    def api_get_repo_baseline_section(
        org_id: str, repo_id: str, arc42_section: str, identity: Identity = Depends(get_identity)
    ):
        """One baseline section including its current derived `text` (unit D1), resolved
        through the repo connection's org product (unit D8)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            product_id = _resolve_org_product_id(conn, org_id)
            row = db.get_baseline_section(conn, org_id, product_id, arc42_section)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="baseline section not derived yet")
        return {**_baseline_row_public(row), "text": row["text"]}

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/docs-mirror")
    def api_get_docs_mirror(
        org_id: str, repo_id: str, identity: Identity = Depends(get_identity)
    ):
        """The documentation mirror for one repo connection (unit D7, ADR 0075): one row
        per verbatim documentation file discovered during onboarding, each with its
        content-hash `version`. List view — no `text` (use the per-file route). Org-scoped;
        another org's token gets a 404."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            rows = db.get_doc_mirror_files(conn, org_id, repo_id)
        finally:
            conn.close()
        return [
            {
                "file_path": r["file_path"],
                "version": r["version"],
                "content_hash": r["content_hash"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/docs-mirror/{file_path:path}")
    def api_get_docs_mirror_file(
        org_id: str, repo_id: str, file_path: str, identity: Identity = Depends(get_identity)
    ):
        """One mirrored documentation file including its current verbatim `text` (unit D7,
        ADR 0075). `404` when the path is not in the mirror."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            row = db.get_doc_mirror_file(conn, org_id, repo_id, file_path)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="file not in the documentation mirror")
        return {
            "file_path": row["file_path"],
            "version": row["version"],
            "content_hash": row["content_hash"],
            "updated_at": row["updated_at"],
            "text": row["text"],
        }

    @app.get("/api/ontology")
    def api_get_ontology(org_id: str, version: Optional[int] = None, identity: Identity = Depends(get_identity)):
        """The authored product ontology (unit D6, ADR 0071 §1/§7) — categories, fields,
        plain-language questions, `required`/`consumed_by`. Any org member may read
        (ADR 0037); `org_id` is required only to gate the read behind membership, the
        artifact itself is not org-scoped."""
        from agent_core.ontology import load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            ontology = load_ontology(version=version)
        finally:
            conn.close()
        return ontology.to_dict()

    @app.get("/api/orgs/{org_id}/products/{product_id}/profile")
    def api_get_product_profile(
        org_id: str, product_id: str, identity: Identity = Depends(get_identity)
    ):
        """The product profile and its answers (unit D6, ADR 0071 §4/§5). `404` when no
        such product profile exists in this org."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            profile = db.get_product_profile(conn, org_id, product_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            answers = db.get_profile_answers(conn, org_id, product_id)
        finally:
            conn.close()
        return {"profile": profile, "answers": answers}

    @app.post("/api/orgs/{org_id}/products/{product_id}/audit", status_code=202)
    def api_run_product_audit(
        org_id: str, product_id: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Run the whole-repo critical-promise audit (phase-b/46, ADR 0171 §7). Admin only;
        one hosted job per repo connection. Nothing is scheduled and nothing is created from
        the report (§9)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if not db.get_product_profile(conn, org_id, product_id):
                raise HTTPException(status_code=404, detail="product profile not found")
            repos = db.list_repo_connections(conn, org_id)
            if not repos:
                raise HTTPException(status_code=409, detail="Connect a repository before running an audit")
            who = identity.email or "unknown"
            return {"job_ids": [_helpers.enqueue_audit_job(conn, org_id, r, product_id, who) for r in repos]}
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/products/{product_id}/read-cloud", status_code=202)
    def api_read_cloud(
        org_id: str, product_id: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Read the cloud and post §07 "How it is deployed" (unit R20, ADR 0173 §2). The org
        admin or the `sre_ops` holder — §07's accountable persona — may start it; the job
        binds every read from the org's stored grants and repo connections. Nothing is
        automatic and nothing is triggered."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            slot = db.get_org_persona(conn, org_id, _helpers.SECTION_ACCOUNTABLE_PERSONA["07"])
            if not (slot and slot.get("user_id") == identity.user_id) and (
                db.get_org_role(conn, org_id, identity.user_id) != "admin"
            ):
                raise HTTPException(
                    status_code=403, detail="Reading the cloud is for the org admin or the ops owner (sre_ops)"
                )
            if not db.get_product_profile(conn, org_id, product_id):
                raise HTTPException(status_code=404, detail="product profile not found")
            if not db.list_repo_connections(conn, org_id):
                raise HTTPException(status_code=409, detail="Connect a repository before reading the cloud")
            return {"job_id": _helpers.enqueue_read_cloud_job(conn, org_id, product_id, identity.email or "unknown")}
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/check-deployment", status_code=202)
    def api_check_deployment(
        org_id: str, body: _helpers.CheckDeploymentRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """The Activity row's **Check deployment** button (unit R20, VD6/VD7). Any org member
        may press — it only reads. The shared eligibility helper is the gate; the job is
        created server-side and reused while one is still queued for the same run."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            run = db.get_run(conn, org_id, body.run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="run not found")
            if not _helpers.deploy_check_eligible(conn, org_id, run):
                raise HTTPException(
                    status_code=409,
                    detail="This run can't be checked: it needs a succeeded build with a PR, and a signed "
                    "'How it is deployed' with a pipeline that runs on merge or tag",
                )
            job_id = _helpers.enqueue_pipeline_status_job(conn, org_id, body.run_id, identity.email or "unknown")
            return {"job_id": job_id, **_helpers.deployment_check_view(conn, org_id, body.run_id)}
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/check-deployment")
    def api_get_check_deployment(org_id: str, run_id: str, identity: Identity = Depends(get_identity)):
        """The latest stored `pipeline_status` result for a build run and whether a check is
        still pending. Reads only."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if db.get_run(conn, org_id, run_id) is None:
                raise HTTPException(status_code=404, detail="run not found")
            return _helpers.deployment_check_view(conn, org_id, run_id)
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/products/{product_id}/audit/reports")
    def api_list_product_audit_reports(
        org_id: str, product_id: str, identity: Identity = Depends(get_identity)
    ):
        """Recent reports, newest first, each with its delta. Any org member may read (VD7)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            rows = db.list_audit_reports(conn, "critical_promises", tenant_id=org_id, limit=20)
            return [_helpers.audit_report_view(conn, org_id, r) for r in rows]
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/products/{product_id}/audit/reports/{report_id}")
    def api_get_product_audit_report(
        org_id: str, product_id: str, report_id: str, format: Optional[str] = None,
        identity: Identity = Depends(get_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            row = db.get_audit_report(conn, org_id, report_id)
            if not row or row.get("kind") != "critical_promises":
                raise HTTPException(status_code=404, detail="audit report not found")
            view = _helpers.audit_report_view(conn, org_id, row)
        finally:
            conn.close()
        if format == "markdown":
            return Response(content=_helpers.audit_report_markdown(view), media_type="text/markdown")
        return view

    @app.get("/api/orgs/{org_id}/products/{product_id}/profile/completeness")
    def api_get_product_profile_completeness(
        org_id: str, product_id: str, identity: Identity = Depends(get_identity)
    ):
        """Completeness computed from the schema and the stored answers (unit D6, ADR
        0071 §7) — `{overall, by_category, missing_required, unresolved_critical}`
        (ADR 0155 added `unresolved_critical`), never stored (`A8`)."""
        from agent_core.ontology import compute_completeness, load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            profile = db.get_product_profile(conn, org_id, product_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            answers = db.get_profile_answers(conn, org_id, product_id)
            ontology = load_ontology(version=profile["ontology_version"])
        finally:
            conn.close()
        return compute_completeness(ontology, answers)

    @app.post("/api/orgs/{org_id}/products/{product_id}/profile/clarify-critical")
    def api_clarify_critical_fields(
        org_id: str,
        product_id: str,
        body: CriticalClarificationRequest,
        identity: Identity = Depends(get_identity),
    ):
        """Propose answers for the product's still-unresolved critical fields from one
        free-text note (ADR 0155) — never writes. The person reviews and confirms
        (each accepted `{field_key, value}` is then posted through the existing
        `POST /api/profile/answers`, unchanged from any other answer)."""
        from agent_core.critical_field_clarification import (
            ClarificationExtractionUnavailable,
            extract_field_clarifications,
        )
        from agent_core.ontology import compute_completeness, load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            profile = db.get_product_profile(conn, org_id, product_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            answers = db.get_profile_answers(conn, org_id, product_id)
            ontology = load_ontology(version=profile["ontology_version"])
            completeness = compute_completeness(ontology, answers)
            unresolved = completeness["unresolved_critical"]
            if not unresolved:
                return {"proposals": [], "unavailable": False}
            fields = {f.key: f for f in ontology.all_fields()}
            candidates = [
                {"field_key": key, "label": fields[key].label, "question": fields[key].question}
                for key in unresolved
                if key in fields
            ]
        finally:
            conn.close()

        try:
            resolutions = extract_field_clarifications(candidates, body.text)
        except ClarificationExtractionUnavailable as exc:
            logger.warning("critical field clarification unavailable: %s", exc)
            return {"proposals": [], "unavailable": True}

        by_key = {c["field_key"]: c for c in candidates}
        proposals = [
            {"field_key": key, "label": by_key[key]["label"], "value": value}
            for key, value in resolutions.items()
            if key in by_key
        ]
        return {"proposals": proposals, "unavailable": False}

    @app.post("/api/orgs/{org_id}/product-profile", status_code=200)
    def api_ensure_org_product_profile(
        org_id: str, identity: Identity = Depends(get_identity)
    ):
        """Get-or-create the org's single product profile (unit D6, ADR 0077 — one
        profile per org; org ≡ tenant, ADR 0067). Idempotent. Any org member or the
        org's scoped PAT (a live `cmd_onboard_repo` run resolves the
        `product_profile_id` for the interview here). The profile is named after the
        org; `ontology_version` is pinned to the current authored artifact (unit D8,
        ADR 0095 §4 — new profiles pin v2; an existing profile is returned as-is,
        never re-pinned)."""
        from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            org = db.get_org(conn, org_id)
            profile = db.get_or_create_org_product_profile(
                conn,
                org_id,
                name=(org or {}).get("name") or "Product",
                ontology_version=CURRENT_ONTOLOGY_VERSION,
            )
        finally:
            conn.close()
        return profile

    @app.post("/api/profile/answers", status_code=201)
    def api_ingest_profile_answer(
        body: ProfileAnswerIngestRequest, identity: Identity = Depends(require_org_identity)
    ):
        """Ingest one onboarding-interview answer (unit D6, ADR 0071 §2/§4, tasks/02) —
        the `POST /api/baseline/sections` sibling. An unknown `field_key` is rejected,
        never stored (VD1, Review Note 2). A field declaring `writes_through_to` is
        written through to its authoritative surface with that surface's own validation
        (Step 4) — the profile row only records that it was asked and answered."""
        conn = db.get_connection(app.state.db_path)
        try:
            row = ingest_profile_answer(
                conn,
                identity.org_id,
                product_profile_id=body.product_profile_id,
                field_key=body.field_key,
                value=body.value,
                produced_by=body.produced_by,
                unknown=body.unknown,
                updated_by=identity.user_id,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except PermissionError as exc:  # phase-b/40 VD6
            raise HTTPException(status_code=403, detail=str(exc))
        finally:
            conn.close()
        return {"field_key": row["field_key"], "version": row["version"], "status": row["status"]}

    @app.get("/api/runs")
    def api_list_runs(
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        actor: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_runs(conn, identity.org_id, status=status, limit=limit, offset=offset, actor=actor)
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
            if not run:
                raise HTTPException(status_code=404, detail="Run not found")
            # unit D10 (ADR 0099 §4): the yellow label for this run's feature, if it has
            # a dossier — derived, carried in the response, gating nothing (ADR 0039).
            from agent_monitoring import yellow
            dossier = db.get_dossier_by_run_id(conn, identity.org_id, run_id)
            run["yellow"] = (
                yellow.compute_yellow(conn, identity.org_id, ("dossier", dossier["id"])).as_dict()
                if dossier else {"yellow": False, "reasons": []}
            )
            return run
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}/context")
    def api_get_run_context(run_id: str, identity: Identity = Depends(require_org_identity)):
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
    def api_stats(identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            stats = db.get_stats(conn, identity.org_id)
            # ADR 0211 §1: the top level counts requests, not gates — one per request with
            # anything pending, plus each pending gate tied to no request. `pending_approvals`
            # stays the raw gate count for any other reader.
            lines: dict = {}
            items = set()
            for row in db.list_approvals(conn, identity.org_id, status="pending"):
                line = _helpers.approval_request_line(conn, identity.org_id, row, lines)
                items.add(("request", line["dossier_id"]) if line else ("gate", row["id"]))
            stats["pending_items"] = len(items)
            return stats
        finally:
            conn.close()

    # --- The product wiki (unit D18, ADR 0112 §6/§7/§8, spec phase-d/27 tasks/02) --
    # Routes live in their own module so the VD10 property is checkable at a glance:
    # nothing there creates an approval or is reachable from an approvals queue.
    from agent_monitoring.api._wiki import register_wiki_routes

    register_wiki_routes(app)

    from agent_monitoring.api._signals import register_signal_routes

    register_signal_routes(app)

    # --- Sessions & digests (Phase D spec 09, task 02) --------------------

    class SessionDigestUpdateRequest(BaseModel):
        digest_markdown: str

    def _with_request(conn, org_id: str, sessions: list) -> list:
        """Spec phase-b/55 (ADR 0184 §1): join each session's request (heading, kind, stage,
        who it waits on) through `dossier_id` — every read is filtered to `org_id`."""
        approvals = db.list_approvals(conn, org_id)
        out = []
        for s in sessions:
            dossier = db.get_dossier(conn, org_id, s["dossier_id"]) if s.get("dossier_id") else None
            out.append({**s, "request": _helpers.request_summary(dossier, approvals) if dossier else None})
        return out

    @app.get("/api/sessions")
    def api_list_sessions(
        file: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            sessions = _with_request(conn, identity.org_id, db.list_sessions(conn, identity.org_id))
        finally:
            conn.close()

        if file:
            from agent_core.context import docs_bridge

            repo_root = _require_session_repo_root(app)
            relevant = docs_bridge.docs_relevant_to_files(repo_root, {file}) or set()
            sessions = [
                s for s in sessions
                if f"{docs_bridge.SESSION_DIGESTS_ROOT}/{s['id']}.md" in relevant
            ]

        return sessions

    @app.get("/api/sessions/{session_id}")
    def api_get_session(session_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            session = db.get_session(conn, identity.org_id, session_id)
            runs = db.list_session_runs(conn, session_id) if session else []
        finally:
            conn.close()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        # Participants (spec-plan.md step 3): the opener plus every linked run's
        # attributed initiator (03-actor-chain-and-attribution's `initiated_by`).
        participants = sorted({
            p for p in ([session.get("opened_by")] + [r.get("initiated_by") for r in runs]) if p
        })
        return {**session, "runs": runs, "participants": participants}

    @app.post("/api/sessions/{session_id}/close")
    def api_close_session(session_id: str, identity: Identity = Depends(require_org_csrf_header)):
        repo_root = _require_session_repo_root(app)
        conn = db.get_connection(app.state.db_path)
        try:
            existing = db.get_session(conn, identity.org_id, session_id)
            if not existing:
                raise HTTPException(status_code=404, detail="Session not found")
            closed_at = _now_iso()
            db.close_session(conn, session_id, identity.org_id, closed_at)
            # Stage 1 — the exact deterministic sequence the dossier-close hook runs
            # (spec 09 task 03, step 5: one helper, not a copy-paste).
            session, sessions_with_digests = _write_session_digest_stage1(
                conn, identity.org_id, session_id, closed_at
            )
        finally:
            conn.close()

        # Re-materialize+re-index every session in the org, not just this one — matches
        # materialize_session_digests's own idempotent-replace contract and picks up any
        # newly-expired sessions (D6) in the same pass.
        _materialize_and_index_session_digests(repo_root, sessions_with_digests)
        return session

    @app.patch("/api/sessions/{session_id}/digest")
    def api_update_session_digest(
        session_id: str,
        body: SessionDigestUpdateRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        repo_root = _require_session_repo_root(app)
        conn = db.get_connection(app.state.db_path)
        try:
            existing = db.get_session(conn, identity.org_id, session_id)
            if not existing:
                raise HTTPException(status_code=404, detail="Session not found")
            session = db.review_session_digest(
                conn, session_id, identity.org_id, body.digest_markdown,
                reviewed_by=identity.email or "unknown", reviewed_at=_now_iso(),
            )
            sessions_with_digests = db.list_org_sessions_with_digests(conn, identity.org_id)
        finally:
            conn.close()

        # Re-materializing here (not just updating the DB row) is what D3's "correction"
        # actually means: the next run's retrieval must see the edited text, and
        # retrieval only ever reads the projected file (spec-plan.md Contracts — one
        # retrieval path).
        _materialize_and_index_session_digests(repo_root, sessions_with_digests)
        return session

    @app.get("/api/files/context")
    def api_file_context(path: str, identity: Identity = Depends(require_org_identity)):
        from agent_core.context import docs_bridge

        repo_root = _require_session_repo_root(app)
        relevant = docs_bridge.docs_relevant_to_files(repo_root, {path})
        if relevant is None:
            return {"digests": [], "docs": []}

        digest_prefix = f"{docs_bridge.SESSION_DIGESTS_ROOT}/"
        digest_doc_paths = sorted(p for p in relevant if p.startswith(digest_prefix))
        doc_paths = sorted(p for p in relevant if not p.startswith(digest_prefix))

        conn = db.get_connection(app.state.db_path)
        try:
            sessions_by_id = {
                s["id"]: s for s in db.list_org_sessions_with_digests(conn, identity.org_id)
            }
        finally:
            conn.close()

        digests = []
        for doc_path in digest_doc_paths:
            session_id = Path(doc_path).stem
            session = sessions_by_id.get(session_id)
            if not session:
                continue
            digests.append({
                "session_id": session_id,
                "title": session["title"],
                "digest_markdown": session["digest_markdown"],
                "reviewed": bool(session.get("reviewed_by")),
            })

        return {"digests": digests, "docs": doc_paths}

    # --- Agent registry (Phase D spec 02) --------------------------------

    @app.get("/api/agents")
    def api_list_agents(identity: Identity = Depends(require_org_identity)):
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
    def api_get_agent(name: str, identity: Identity = Depends(require_org_identity)):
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
    def api_create_job(job: JobCreateRequest, identity: Identity = Depends(require_org_csrf_header)):
        if job.action not in ALLOWED_HTTP_JOB_ACTIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Action '{job.action}' cannot be queued over the API (allowed: {sorted(ALLOWED_HTTP_JOB_ACTIONS)})",
            )
        # The worker prepends the real `--initiated-by`; argparse's last-wins would
        # let a caller-supplied one impersonate another user.
        if any(a == "--initiated-by" or a.startswith("--initiated-by=") for a in job.argv):
            raise HTTPException(status_code=400, detail="argv may not contain --initiated-by")
        conn = db.get_connection(app.state.db_path)
        try:
            setting = db.get_org_agent_setting(conn, identity.org_id, job.action)
            if setting and not setting["enabled"]:
                raise HTTPException(status_code=403, detail=f"Agent '{job.action}' is disabled for this org")
            if job.action == "plan":
                # ADR 0151 §3 (spec phase-d/30 tasks/07): drafting via a queued job is
                # checked the same way a plan-submission or a CLI pre-flight is — before
                # the job is even created, not just before its output lands.
                from agent_monitoring.plan_submissions import submit_plan

                try:
                    submit_plan(
                        conn, identity.org_id, identity,
                        {"dossier_id": _argv_value(job.argv, "--dossier-id")},
                        check_only=True,
                    )
                except DossierGateForbidden as exc:
                    raise HTTPException(status_code=403, detail=str(exc))
            from agent_core.cli._main import InvalidJobArgv

            try:
                job_id = db.create_job(
                    conn,
                    identity.org_id,
                    action=job.action,
                    args_json=json.dumps({"argv": job.argv}),
                    priority=job.priority,
                    timeout_seconds=job.timeout_seconds,
                    initiated_by=identity.email or "unknown",
                )
            except InvalidJobArgv as exc:
                # ADR 0224: refused before a job row exists, not ~8s into a doomed run.
                raise HTTPException(status_code=422, detail=f"Job refused: {exc}")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.get("/api/activity")
    def api_list_activity(
        repo: Optional[str] = None,
        agent: Optional[str] = None,
        actor: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        identity: Identity = Depends(require_org_identity),
    ):
        """Phase D spec 05: one merged, org-scoped feed of jobs + runs with a unified
        status vocabulary — see db.list_activity's docstring for the merge/filter rules."""
        conn = db.get_connection(app.state.db_path)
        try:
            rows = db.list_activity(
                conn, identity.org_id, repo=repo, agent=agent, actor=actor, status=status,
                limit=limit, offset=offset,
            )
            # unit R20 (VD7): the Check deployment button's flag, from the one shared helper.
            return _helpers.annotate_request(
                conn, identity.org_id, _helpers.annotate_deploy_check(conn, identity.org_id, rows)
            )
        finally:
            conn.close()

    ACTIVITY_STREAM_POLL_SECONDS = 2.5
    ACTIVITY_STREAM_SNAPSHOT_SIZE = 50  # matches GET /api/activity's default (item 3)
    ACTIVITY_STREAM_BUFFER_FRAMES = 100  # a few minutes of history at the poll interval
    ACTIVITY_STREAM_QUEUE_SIZE = 20

    def _read_activity(
        org_id: str,
        repo: Optional[str] = None,
        agent: Optional[str] = None,
        actor: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 200,
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_activity(
                conn, org_id, repo=repo, agent=agent, actor=actor, status=status, limit=limit
            )
        finally:
            conn.close()

    def _annotate_activity(org_id: str, rows: list):
        conn = db.get_connection(app.state.db_path)
        try:
            return _helpers.annotate_request(conn, org_id, _helpers.annotate_deploy_check(conn, org_id, rows))
        finally:
            conn.close()

    class _ActivityStreamLoop:
        """Live-feed session 2, item 1: one poll loop per `(org_id, filters)`, shared by
        every open tab that wants the same rows — not one loop per connection. Still
        poll-and-diff over `db.list_activity` (the change stream below reads `change_log`); this
        only changes who runs the poll. Correct with more than one server process: each
        process holds its own registry and its own loop, so N processes still do at most
        N reads per tick for a given org — never more than the number of open tabs, same
        as before, but never fewer than one poll process wide either.

        Item 2: a monotonically increasing per-loop sequence becomes the SSE `id:`. A
        small ring buffer of recently emitted frames lets a reconnecting client with a
        `Last-Event-ID` still inside the buffer replay only what it missed instead of a
        full snapshot; a Last-Event-ID older than the buffer (or none at all) gets a
        fresh snapshot, capped at `ACTIVITY_STREAM_SNAPSHOT_SIZE` (item 3)."""

        def __init__(self, org_id, repo, agent, actor, status):
            self.org_id = org_id
            self.repo = repo
            self.agent = agent
            self.actor = actor
            self.status = status
            self._subscribers: Dict[int, "asyncio.Queue[str]"] = {}
            self._lock = asyncio.Lock()
            self._task: Optional[asyncio.Task] = None
            self._buffer: "deque[tuple]" = deque(maxlen=ACTIVITY_STREAM_BUFFER_FRAMES)
            self._next_id = 1
            self._last_status: dict = {}

        def _make_frame(self, event_name: Optional[str], payload) -> str:
            frame_id = self._next_id
            self._next_id += 1
            lines = [f"id: {frame_id}"]
            if event_name:
                lines.append(f"event: {event_name}")
            lines.append(f"data: {json.dumps(payload)}")
            text = "\n".join(lines) + "\n\n"
            self._buffer.append((frame_id, text))
            return text

        async def _broadcast(self, frame_text: str) -> None:
            async with self._lock:
                subscribers = list(self._subscribers.values())
            for queue in subscribers:
                try:
                    queue.put_nowait(frame_text)
                except asyncio.QueueFull:
                    # a slow subscriber is dropped from this tick, not the loop — it
                    # falls back to polling on its own `onerror`/staleness handling.
                    pass

        async def _run(self) -> None:
            # A brand-new subscriber gets its own snapshot from `subscribe`, so a loop
            # that has never ticked must not broadcast its first read as if every row
            # just changed. But `self._last_status` outlives a loop that idled out (item
            # 1: the task stops when the last subscriber leaves, the object doesn't) —
            # if it's already populated, this restart's first tick has real prior state
            # to diff against, and skipping it would silently swallow whatever changed
            # while no one was subscribed (including a fold that should emit `removed`).
            primed = bool(self._last_status)
            try:
                while True:
                    async with self._lock:
                        if not self._subscribers:
                            return
                    try:
                        rows = await asyncio.to_thread(
                            _read_activity, self.org_id, self.repo, self.agent, self.actor, self.status
                        )
                    except Exception:
                        logger.exception(
                            "activity stream loop read failed for org=%s", self.org_id
                        )
                        await asyncio.sleep(ACTIVITY_STREAM_POLL_SECONDS)
                        continue
                    changed = []
                    seen_keys = set()
                    for row in rows:
                        key = (row.get("kind"), row.get("id"))
                        seen_keys.add(key)
                        if primed and self._last_status.get(key) != row.get("unified_status"):
                            changed.append(row)
                        self._last_status[key] = row.get("unified_status")
                    removed_keys = (
                        [k for k in self._last_status if k not in seen_keys] if primed else []
                    )
                    self._last_status = {
                        k: v for k, v in self._last_status.items() if k in seen_keys
                    }
                    primed = True
                    if removed_keys:
                        removed = [{"kind": k[0], "id": k[1]} for k in removed_keys]
                        await self._broadcast(self._make_frame("removed", removed))
                    if changed:
                        changed = await asyncio.to_thread(_annotate_activity, self.org_id, changed)
                        await self._broadcast(self._make_frame(None, changed))
                    await asyncio.sleep(ACTIVITY_STREAM_POLL_SECONDS)
            finally:
                async with self._lock:
                    self._task = None

        async def subscribe(self, last_event_id: Optional[int]):
            async with self._lock:
                queue: "asyncio.Queue[str]" = asyncio.Queue(maxsize=ACTIVITY_STREAM_QUEUE_SIZE)
                self._subscribers[id(queue)] = queue
                if self._task is None:
                    self._task = asyncio.create_task(self._run())
                resumable = (
                    last_event_id is not None
                    and self._buffer
                    and last_event_id + 1 >= self._buffer[0][0]
                )
                if resumable:
                    initial_frames = [
                        text for frame_id, text in self._buffer if frame_id > last_event_id
                    ]
                else:
                    initial_frames = None  # built outside the lock below — it hits the DB
            if initial_frames is None:
                rows = await asyncio.to_thread(
                    _read_activity,
                    self.org_id, self.repo, self.agent, self.actor, self.status,
                    ACTIVITY_STREAM_SNAPSHOT_SIZE,
                )
                rows = await asyncio.to_thread(_annotate_activity, self.org_id, rows)
                async with self._lock:
                    initial_frames = [self._make_frame(None, rows)]
            return queue, initial_frames

        async def unsubscribe(self, queue) -> None:
            async with self._lock:
                self._subscribers.pop(id(queue), None)
                if not self._subscribers and self._task is not None:
                    self._task.cancel()
                    self._task = None

    _activity_loops: Dict[tuple, _ActivityStreamLoop] = {}

    def _get_activity_loop(org_id, repo, agent, actor, status) -> _ActivityStreamLoop:
        key = (org_id, repo, agent, actor, status)
        loop = _activity_loops.get(key)
        if loop is None:
            loop = _ActivityStreamLoop(org_id, repo, agent, actor, status)
            _activity_loops[key] = loop
        return loop

    @app.get("/api/activity/stream")
    async def api_activity_stream(
        request: Request,
        repo: Optional[str] = None,
        agent: Optional[str] = None,
        actor: Optional[str] = None,
        status: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        """Phase D spec 05, task 02 step 4 (extended by live-feed session 2): SSE per D2
        — one-way, org-scoped push of `/api/activity` row changes. This feed does not read
        `change_log` (ADR 0266, `/api/changes/stream`), so it is still a poll-and-diff loop over the same
        `db.list_activity` query the plain GET route uses — session 2 only moves who runs
        it, from one loop per connection to one `_ActivityStreamLoop` per
        `(org_id, repo, agent, actor, status)`, shared by every subscriber with the same
        filters (`_get_activity_loop`). Filtering happens in the query, not by fetching
        everything and filtering in the browser (spec-plan's Contracts). A key that
        vanishes between ticks (a job's row folding into the run it produced, a row aging
        out of the poll window, or a row leaving the active filter) is announced on a
        named `removed` event — the plain `data:` message only ever carries current rows.
        Every frame carries a monotonic `id:`; a reconnect with `Last-Event-ID` inside the
        loop's ring buffer replays only the missed frames, otherwise gets a fresh
        snapshot. A dropped/blocked connection has no effect on correctness — the
        frontend falls back to polling the plain GET route, which reads the same source
        of truth."""
        last_event_id_header = request.headers.get("last-event-id")
        try:
            last_event_id = int(last_event_id_header) if last_event_id_header else None
        except ValueError:
            last_event_id = None

        loop = _get_activity_loop(identity.org_id, repo, agent, actor, status)

        async def event_stream():
            queue, initial_frames = await loop.subscribe(last_event_id)
            try:
                yield "retry: 3000\n\n"
                for frame in initial_frames:
                    yield frame
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        frame = await asyncio.wait_for(
                            queue.get(), timeout=ACTIVITY_STREAM_POLL_SECONDS * 4
                        )
                        yield frame
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                await loop.unsubscribe(queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    CHANGE_STREAM_TICK_SECONDS = 1.0
    CHANGE_STREAM_KEEPALIVE_SECONDS = 10.0
    CHANGE_STREAM_BUFFER_FRAMES = 100
    CHANGE_STREAM_QUEUE_SIZE = 100
    CHANGE_LOG_RETENTION = timedelta(hours=1)
    CHANGE_LOG_PRUNE_EVERY_SECONDS = 60.0
    _change_log_last_prune = [0.0]  # per process: any org loop prunes, at most once a minute

    def _read_changes(org_id: str, seq: int) -> List[dict]:
        """ADR 0266 §6 — the org's `change_log` rows after `seq`. Runs in a worker thread."""
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_changes_since(conn, org_id, seq)
        finally:
            conn.close()

    def _prune_changes() -> int:
        """ADR 0266 §5 — drop `change_log` rows older than the retention. Runs in a worker thread."""
        cutoff = (datetime.now(timezone.utc) - CHANGE_LOG_RETENTION).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        conn = db.get_connection(app.state.db_path)
        try:
            return db.prune_changes(conn, cutoff)
        finally:
            conn.close()

    class _ChangeStreamLoop:
        """Spec phase-b/99 (ADR 0265, ADR 0266): one loop per org, shared by every open tab of
        that org. Each tick it reads the org's new `change_log` rows — written by database
        triggers, so a job subprocess's write is seen too — and emits one `change` frame per
        `(kind, key)`, `id` and `version` = the row's `seq`. No row data; the page re-reads
        through its own route. Same lifecycle and ring buffer as the activity loop above; a
        reconnect outside the buffer gets one `reset` frame instead of a snapshot."""

        def __init__(self, org_id):
            self.org_id = org_id
            self._subscribers: Dict[int, "asyncio.Queue[str]"] = {}
            self._lock = asyncio.Lock()
            self._task: Optional[asyncio.Task] = None
            self._buffer: "deque[tuple]" = deque(maxlen=CHANGE_STREAM_BUFFER_FRAMES)
            # `_seq` is the last `change_log.seq` read; `_floor` the seq the buffer starts
            # after. Both outlive a loop that idled out, so a restart emits what it missed.
            self._seq: Optional[int] = None
            self._floor = 0

        def _make_frame(self, kind: str, key: str, seq: int) -> str:
            payload = {"kind": kind, "key": key, "version": seq}
            text = f"id: {seq}\nevent: change\ndata: {json.dumps(payload)}\n\n"
            if len(self._buffer) == self._buffer.maxlen:
                self._floor = self._buffer[0][0]
            self._buffer.append((seq, text))
            return text

        async def _broadcast(self, frame_text: str) -> None:
            async with self._lock:
                subscribers = list(self._subscribers.values())
            for queue in subscribers:
                try:
                    queue.put_nowait(frame_text)
                except asyncio.QueueFull:
                    pass  # the tab falls back to its poll on its own error handling

        async def _prime(self) -> None:
            # First start: skip to the org's newest row; nothing before it is news.
            seq = 0
            while True:
                rows = await asyncio.to_thread(_read_changes, self.org_id, seq)
                if not rows:
                    break
                seq = rows[-1]["seq"]
            self._seq = self._floor = seq

        async def _maybe_prune(self) -> None:
            now = time.monotonic()
            if now - _change_log_last_prune[0] < CHANGE_LOG_PRUNE_EVERY_SECONDS:
                return
            _change_log_last_prune[0] = now
            try:
                await asyncio.to_thread(_prune_changes)
            except Exception:
                logger.exception("change_log prune failed")

        async def _run(self) -> None:
            try:
                while True:
                    async with self._lock:
                        if not self._subscribers:
                            return
                    try:
                        if self._seq is None:
                            await self._prime()
                        rows = await asyncio.to_thread(_read_changes, self.org_id, self._seq)
                    except Exception:
                        logger.exception("change stream loop read failed for org=%s", self.org_id)
                        await asyncio.sleep(CHANGE_STREAM_TICK_SECONDS)
                        continue
                    if rows:
                        # One frame per (kind, key) per tick, at its newest seq.
                        latest: Dict[tuple, int] = {}
                        for row in rows:
                            latest[(row["kind"], row["key"])] = row["seq"]
                        for (kind, key), seq in sorted(latest.items(), key=lambda item: item[1]):
                            await self._broadcast(self._make_frame(kind, key, seq))
                        self._seq = rows[-1]["seq"]
                    await self._maybe_prune()
                    await asyncio.sleep(CHANGE_STREAM_TICK_SECONDS)
            finally:
                async with self._lock:
                    self._task = None

        async def subscribe(self, last_event_id: Optional[int]):
            async with self._lock:
                queue: "asyncio.Queue[str]" = asyncio.Queue(maxsize=CHANGE_STREAM_QUEUE_SIZE)
                self._subscribers[id(queue)] = queue
                if self._task is None:
                    self._task = asyncio.create_task(self._run())
                if last_event_id is None or last_event_id == self._seq:
                    initial_frames: List[str] = []
                elif self._seq is not None and self._floor <= last_event_id < self._seq:
                    initial_frames = [t for frame_id, t in self._buffer if frame_id > last_event_id]
                else:
                    # Older than the buffer — so older than any pruned row (ADR 0266 §5) — or
                    # an id this loop never issued (a restarted server): the tab cannot know
                    # what it missed.
                    initial_frames = ["event: reset\ndata: {}\n\n"]
            return queue, initial_frames

        async def unsubscribe(self, queue) -> None:
            async with self._lock:
                self._subscribers.pop(id(queue), None)
                if not self._subscribers and self._task is not None:
                    self._task.cancel()
                    self._task = None

    _change_loops: Dict[str, _ChangeStreamLoop] = {}

    def _get_change_loop(org_id: str) -> _ChangeStreamLoop:
        loop = _change_loops.get(org_id)
        if loop is None:
            loop = _ChangeStreamLoop(org_id)
            _change_loops[org_id] = loop
        return loop

    @app.get("/api/changes/stream")
    async def api_changes_stream(request: Request, identity: Identity = Depends(require_org_identity)):
        """Spec phase-b/99 (ADR 0265): the org change stream. Frames name what changed
        (`kind` request|repo|job, `key`, `version`), never the row; an open page re-reads
        through its own route. The org comes from the signed-in identity only — never a
        query parameter. A page polls only while this stream is down (ADR 0264 §1)."""
        last_event_id_header = request.headers.get("last-event-id")
        try:
            last_event_id = int(last_event_id_header) if last_event_id_header else None
        except ValueError:
            last_event_id = None

        loop = _get_change_loop(identity.org_id)

        async def event_stream():
            queue, initial_frames = await loop.subscribe(last_event_id)
            try:
                yield "retry: 3000\n\n"
                for frame in initial_frames:
                    yield frame
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        frame = await asyncio.wait_for(queue.get(), timeout=CHANGE_STREAM_KEEPALIVE_SECONDS)
                        yield frame
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                await loop.unsubscribe(queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/jobs")
    def api_list_jobs(status: Optional[str] = None, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_jobs(conn, identity.org_id, status=status)
        finally:
            conn.close()

    @app.get("/api/jobs/{job_id}")
    def api_get_job(job_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            job = db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/pause")
    def api_pause_job(job_id: str, identity: Identity = Depends(require_org_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.pause_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not queued (already running/paused/finished)")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/resume")
    def api_resume_job(job_id: str, identity: Identity = Depends(require_org_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.resume_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not paused")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel_job(job_id: str, identity: Identity = Depends(require_org_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            result = db.cancel_job(conn, identity.org_id, job_id)
            if result is None:
                raise HTTPException(status_code=404, detail="Job not found")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    # --- Schedules (Phase 4 spec 03: Scheduled Audit Runner) -------------

    def _enrich_schedule(conn, schedule: dict) -> dict:
        """Attach the same `next_fire_at` value `SchedulerLoop` itself acts on (Task 04:
        "next-fire time shown in the UI matches what the loop actually does" — computed
        via the same `next_fire_after_last`, not a client-side re-derivation that could
        drift), plus `last_job_status`/`last_run_id` so the SPA can link a scheduled run
        through to the existing run-detail view exactly like a manual one."""
        from agent_core.scheduler import next_fire_after_last

        view = dict(schedule)
        view["next_fire_at"] = next_fire_after_last(schedule).isoformat()
        view["last_job_status"] = None
        view["last_run_id"] = None
        if schedule["last_job_id"]:
            last_job = db.get_job(conn, schedule["tenant_id"], schedule["last_job_id"])
            if last_job:
                view["last_job_status"] = last_job["status"]
                view["last_run_id"] = last_job["run_id"]
        return view

    def _org_schedule_or_404(conn, identity: Identity, schedule_id: str) -> dict:
        """Same 404-not-403 scoping as api_get_job: `get_schedule`/`update_schedule`/
        `delete_schedule` (Task 01) aren't tenant-scoped at the query layer the way
        `get_job` is, so the route layer enforces it here rather than leaking another
        org's schedule by id."""
        schedule = db.get_schedule(conn, schedule_id)
        if not schedule or schedule["tenant_id"] != identity.org_id:
            raise HTTPException(status_code=404, detail="Schedule not found")
        return schedule

    @app.post("/api/schedules", status_code=201)
    def api_create_schedule(schedule: ScheduleCreateRequest, identity: Identity = Depends(require_org_csrf_header)):
        if not croniter.is_valid(schedule.cron):
            raise HTTPException(status_code=400, detail=f"Invalid cron expression: {schedule.cron!r}")
        conn = db.get_connection(app.state.db_path)
        try:
            schedule_id = db.create_schedule(
                conn,
                schedule.name,
                schedule.cron,
                schedule.action,
                json.dumps({"argv": schedule.argv}),
                tenant_id=identity.org_id,
                overlap_policy=schedule.overlap_policy,
                timeout_seconds=schedule.timeout_seconds,
            )
            if not schedule.enabled:
                db.update_schedule(conn, schedule_id, enabled=False)
            return _enrich_schedule(conn, db.get_schedule(conn, schedule_id))
        finally:
            conn.close()

    @app.get("/api/schedules")
    def api_list_schedules(enabled: Optional[bool] = None, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return [_enrich_schedule(conn, s) for s in db.list_schedules(conn, tenant_id=identity.org_id, enabled=enabled)]
        finally:
            conn.close()

    @app.get("/api/schedules/{schedule_id}")
    def api_get_schedule(schedule_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return _enrich_schedule(conn, _org_schedule_or_404(conn, identity, schedule_id))
        finally:
            conn.close()

    @app.patch("/api/schedules/{schedule_id}")
    def api_update_schedule(
        schedule_id: str, body: ScheduleUpdateRequest, identity: Identity = Depends(require_csrf_header)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            _org_schedule_or_404(conn, identity, schedule_id)
            fields = body.model_dump(exclude_unset=True)
            if "cron" in fields and not croniter.is_valid(fields["cron"]):
                raise HTTPException(status_code=400, detail=f"Invalid cron expression: {fields['cron']!r}")
            if "argv" in fields:
                fields["args_json"] = json.dumps({"argv": fields.pop("argv")})
            if fields:
                db.update_schedule(conn, schedule_id, **fields)
            return _enrich_schedule(conn, db.get_schedule(conn, schedule_id))
        finally:
            conn.close()

    @app.delete("/api/schedules/{schedule_id}", status_code=204)
    def api_delete_schedule(schedule_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _org_schedule_or_404(conn, identity, schedule_id)
            db.delete_schedule(conn, schedule_id)
        finally:
            conn.close()
        return None

    @app.post("/api/schedules/{schedule_id}/run-now", status_code=202)
    def api_run_schedule_now(schedule_id: str, identity: Identity = Depends(require_org_csrf_header)):
        from agent_core.orchestrator import enqueue_job

        conn = db.get_connection(app.state.db_path)
        try:
            schedule = _org_schedule_or_404(conn, identity, schedule_id)
            args = json.loads(schedule["args_json"])
            job_id = enqueue_job(
                schedule["action"],
                args.get("argv", []),
                identity.org_id,
                timeout_seconds=schedule["timeout_seconds"],
                db_path=app.state.db_path,
            )
            return {"job_id": job_id}
        finally:
            conn.close()

    @app.get("/api/approvals")
    def api_list_approvals(
        status: Optional[str] = None,
        assigned_to: Optional[str] = None,
        stale: Optional[bool] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        # phase-b/14 / VD3: only the literal "me" is honored, resolved against the
        # caller's own id. Any other value is ignored (falls back to unfiltered),
        # matching this route's existing permissive query-param style — no 422 branch.
        # `stale=true` (unit D3, VD5) surfaces the flagged resolved ratifications — the
        # persona's record that a section moved under a sign-off they gave.
        me = identity.user_id if assigned_to == "me" else None
        conn = db.get_connection(app.state.db_path)
        try:
            lines: dict = {}
            rows = db.list_approvals(conn, identity.org_id, status=status, assigned_to=me, stale=stale)
            # 2026-09-28 (stream `frontend-ux`): which rows the caller's request page would
            # offer a live button on right now — the Inbox's and Home's "waiting on you".
            your_turn = _helpers.approval_your_turn_ids(conn, identity.org_id, identity, rows)
            return [
                {
                    **row,
                    "age_days": _age_days(row["created_at"]),
                    # spec phase-b/56 (ADR 0184 §2): the request this gate belongs to, read
                    # fresh — null for a gate that is not request-bound.
                    "request": _helpers.approval_request_line(conn, identity.org_id, row, lines),
                    # unit U30 (ADR 0214 §3, spec phase-b/73 `tasks/08`): the "changed
                    # since" comparison target — {} for a gate with no `artifact_refs`.
                    "current_artifact_versions": _helpers.current_artifact_versions(conn, identity.org_id, row),
                    "linked_spec": _helpers.gate_linked_spec(conn, identity.org_id, row),
                    "your_turn": row["id"] in your_turn,
                }
                for row in rows
            ]
        finally:
            conn.close()

    @app.get("/api/requests/in-progress")
    def api_requests_in_progress(identity: Identity = Depends(require_org_identity)):
        """Open requests with no pending card — the Inbox's Pending tab lists them after the
        rows that have cards (ADR 0211, 2026-10-04 correction note). Org-scoped; waits on
        nobody's decision, so it feeds neither the badge nor Home's "Needs you"."""
        conn = db.get_connection(app.state.db_path)
        try:
            return _helpers.in_progress_requests(conn, identity.org_id)
        finally:
            conn.close()

    @app.get("/api/approvals/{approval_id}")
    def api_get_approval(approval_id: str, identity: Identity = Depends(require_org_identity)):
        """One approval, org-scoped. Used by `agent-cli infra-verify` to pull a
        `cloud_change` proposal's payload (unit R7 tasks/02)."""
        conn = db.get_connection(app.state.db_path)
        try:
            row = db.get_approval(conn, identity.org_id, approval_id)
            if not row:
                raise HTTPException(status_code=404, detail="Approval not found")
            return {
                **row,
                "age_days": _age_days(row["created_at"]),
                "current_artifact_versions": _helpers.current_artifact_versions(conn, identity.org_id, row),
                "linked_spec": _helpers.gate_linked_spec(conn, identity.org_id, row),
            }
        finally:
            conn.close()

    @app.get("/api/approvals/{approval_id}/delta")
    def api_approval_delta(approval_id: str, identity: Identity = Depends(require_org_identity)):
        """The staleness delta for a `section_ratification` approval (unit D3, VD2): a
        prose diff of the signed snapshot against the section's current text, plus the
        section's current realizing artifacts (unit D8, `block_realizations` — the
        product-scoped replacement for unit D2's dropped per-connection edge table).
        Works for a stale resolved row (its own snapshot), a superseding pending gate (its
        superseded row's snapshot), or any other pending gate on a section signed before
        (that section's latest signed snapshot, 2026-09-19). `404` for any other approval type or when no
        snapshot can be resolved. A **delta**, not a dump — never returns the full
        current text (product-vision §6.1)."""
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval or approval["type"] != SECTION_RATIFICATION_GATE:
                raise HTTPException(status_code=404, detail="no delta for this approval")
            payload = json.loads(approval["patch_data"] or "{}")
            section = db.get_baseline_section_by_id(
                conn, identity.org_id, payload.get("baseline_section_id")
            )
            if not section:
                raise HTTPException(status_code=404, detail="baseline section not found")

            snap_text = approval.get("section_text_snapshot")
            snap_version = approval.get("section_snapshot_version")
            if snap_text is None and payload.get("supersedes"):
                superseded = db.get_approval(conn, identity.org_id, payload["supersedes"])
                if superseded:
                    snap_text = superseded.get("section_text_snapshot")
                    snap_version = superseded.get("section_snapshot_version")
            if snap_text is None and approval["status"] == "pending":
                # A request opened by hand (Re-sign) names no superseded row; the section's
                # latest signature is what "last signed" means (ADR 0113). A section never
                # signed has none, and stays a `404`.
                for signed in db.list_resolved_section_ratifications(conn, identity.org_id, section["id"]):
                    if signed.get("section_text_snapshot") is not None:
                        snap_text = signed["section_text_snapshot"]
                        snap_version = signed.get("section_snapshot_version")
                        break
            if snap_text is None:
                raise HTTPException(status_code=404, detail="no signed snapshot for this ratification")

            current_text = section["text"]
            current_version = section["version"]
            prose_diff = _helpers.prose_diff(snap_text, snap_version, current_text, current_version)
            # `block_realizations` (unit D8, ADR 0093 §4) is the product-scoped
            # replacement for unit D2's dropped per-connection edge table: a block in
            # the middle, so one block may span repos. Join through
            # `product_blocks.describing_section` since realizations are keyed by
            # block, not by section directly.
            product_id = _resolve_org_product_id(conn, identity.org_id)
            describing_block_keys = [
                b["block_key"]
                for b in db.list_product_blocks(conn, identity.org_id, product_id)
                if b["describing_section"] == section["arc42_section"]
            ]
            current_artifacts = [
                {"artifact_path": r["path"], "source": r["source"]}
                for r in db.list_block_realizations(
                    conn, identity.org_id, product_id, block_keys=describing_block_keys
                )
            ]
            return {
                "signed_version": snap_version,
                "current_version": current_version,
                "prose_diff": prose_diff,
                "current_artifacts": current_artifacts,
            }
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/approve", dependencies=[Depends(require_cookie_decider)])
    def api_approve(
        approval_id: str,
        body: Optional[ApproveRequest] = None,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                result = approve_approval(
                    conn, identity.org_id, approval_id, identity.email or "unknown", identity,
                    ratified_personas=body.ratified_personas if body else None,
                    ratified_repos=body.ratified_repos if body else None,
                    ratified_stages=body.ratified_stages if body else None,
                    work_kind=body.work_kind if body else None,
                    answers=body.answers if body else None,
                    artifact_versions_shown=body.artifact_versions_shown if body else None,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
            # Spec 09 task 03 (D7 / ADR 0049): if this approval was the closing go/no-go
            # that closed a dossier, close its bound session and write the Stage-1 digest.
            # A side effect of the gate — never allowed to fail the approval.
            dossier = (
                db.get_dossier_by_run_id(conn, identity.org_id, result["run_id"])
                if result.get("run_id") else None
            )
            if dossier and dossier["status"] == "closed":
                _close_bound_session_for_dossier(
                    conn, app, identity.org_id, dossier, identity.email or "unknown"
                )
            return result
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/reject", dependencies=[Depends(require_cookie_decider)])
    def api_reject(
        approval_id: str,
        reason: str = Form(...),
        identity: Identity = Depends(require_org_identity),
        csrf_token: Optional[str] = Form(None),
    ):
        _check_csrf(identity, csrf_token)
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return reject_approval(
                    conn, identity.org_id, approval_id, reason, identity.email or "unknown", identity
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
        finally:
            conn.close()

    # --- Decision verbs (unit D12, ADR 0102 §1) ---------------------------
    # Kill / hold / recycle / approve-with-conditions, alongside plain approve/reject.
    # `/approve` and `/reject` above are untouched — this is the one route that knows
    # about the new `decision` column; nothing here changes their dispatch.

    @app.post("/api/approvals/{approval_id}/decision", dependencies=[Depends(require_cookie_decider)])
    def api_resolve_decision(
        approval_id: str,
        body: DecisionRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                result = resolve_approval_decision(
                    conn, identity.org_id, approval_id, body.decision,
                    reason=body.reason, resolved_by=identity.email or "unknown", identity=identity,
                    conditions=body.conditions, packet_id=body.packet_id,
                    ratified_personas=body.ratified_personas, answers=body.answers,
                    ratified_repos=body.ratified_repos, ratified_stages=body.ratified_stages,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
            # Same as `/approve` above: a closing go/no-go approved — or killed (ADR 0230
            # 2026-10-03 correction note) — here closed the dossier; close its bound session.
            # A side effect of the gate — never allowed to fail the decision.
            dossier = (
                db.get_dossier_by_run_id(conn, identity.org_id, result["run_id"])
                if result.get("run_id") else None
            )
            if dossier and dossier["status"] == "closed":
                _close_bound_session_for_dossier(
                    conn, app, identity.org_id, dossier, identity.email or "unknown"
                )
            return result
        finally:
            conn.close()

    # --- Recommendations (unit S4, ADR 0037 / ADR 0062) ------------------
    # Advice on a pending decision, from anyone in the org. A recommendation is input,
    # never a signature: it lives in its own `recommendations` table, and no
    # gate-resolution path reads it — attaching one can never move a decision off
    # `pending`.

    @app.get("/api/approvals/{approval_id}/recommendations")
    def api_list_recommendations(approval_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            return db.list_recommendations(conn, approval_id)
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/recommendations")
    def api_create_recommendation(
        approval_id: str,
        body: RecommendationCreateRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Any org member attaches a recommendation to a *pending* decision (ADR 0037:
        "anyone may recommend; one person decides"). `409` if the decision is already
        resolved — advice on a closed call has no effect and only confuses the record."""
        text = body.body.strip()
        if not text:
            raise HTTPException(status_code=422, detail="A recommendation body is required")
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            if approval["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail=f"Approval {approval_id} is not pending (status={approval['status']})",
                )
            rec_id = db.create_recommendation(
                conn,
                approval_id,
                identity.org_id,
                identity.user_id or "unknown",
                identity.email,
                text,
            )
            return {
                "id": rec_id,
                "approval_id": approval_id,
                "author_user_id": identity.user_id or "unknown",
                "author_email": identity.email,
                "body": text,
            }
        finally:
            conn.close()

    # --- Promote a recommendation to the request's learnings (spec phase-b/60, ADR 0189 §2) ---
    # A human verb: the owning persona of the gate the advice is attached to (or the org admin)
    # decides this advice should reach later cards, planning re-runs and the build as context.
    # It COPIES the body into the ledger — the recommendations row is never touched (ADR 0062),
    # and the ledger is never read by a gate. `409` only for a closed request (a `409` on a
    # pending attached decision would be a blocking edge in disguise — ADR 0039).

    @app.post(
        "/api/dossiers/{dossier_id}/recommendations/{recommendation_id}/promote",
        dependencies=[Depends(require_cookie_decider)],
    )
    def api_promote_recommendation(
        dossier_id: str,
        recommendation_id: str,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            gates = _helpers.dossier_gate_approvals(
                conn, identity.org_id, dossier, db.list_approvals(conn, identity.org_id)
            )
            found = None
            for gate in gates:
                found = next(
                    (r for r in db.list_recommendations(conn, gate["id"]) if r["id"] == recommendation_id),
                    None,
                )
                if found:
                    approval = gate
                    break
            if not found:
                raise HTTPException(status_code=404, detail="Recommendation not found on this request")
            persona = approval.get("persona") or _helpers._gate_owner_persona(conn, approval, identity.org_id)
            try:
                _helpers._require_persona_or_admin(conn, identity.org_id, persona, dossier, identity)
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            if dossier["status"] == "closed":
                raise HTTPException(status_code=409, detail="This request is closed")
            learning_id = db.create_dossier_learning(
                conn, identity.org_id, dossier_id,
                origin_kind="recommendation", origin_type=approval["type"], origin_id=recommendation_id,
                event="recommendation_promoted", text=found["body"],
                author_persona=persona, author_user_id=identity.user_id,
            )
            return {"id": learning_id, "event": "recommendation_promoted", "origin_id": recommendation_id}
        finally:
            conn.close()

    # --- Queue urgency (unit S5, ADR 0035 amendment) ---------------------
    # A stakeholder other than the item's assignee marks a pending decision urgent, with a
    # written reason. Not a self-declared priority field: the assignee raising their own
    # item is 403; a missing reason is 400. Deterministic, no LLM (ADR 0006).

    @app.post("/api/approvals/{approval_id}/urgency")
    def api_raise_urgency(
        approval_id: str,
        body: UrgencyRaiseRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        reason = body.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="A reason is required to raise urgency")
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            if approval["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail=f"Approval {approval_id} is not pending (status={approval['status']})",
                )
            if identity.user_id and identity.user_id == approval.get("assigned_to"):
                raise HTTPException(
                    status_code=403,
                    detail="Urgency is raised by another stakeholder, not the item's assignee",
                )
            db.set_approval_urgency(conn, approval_id, identity.user_id or "unknown", reason)
            return {
                "approval_id": approval_id,
                "urgency_raised_by": identity.user_id or "unknown",
                "urgency_reason": reason,
            }
        finally:
            conn.close()

    # --- Feature Dossiers (Phase D spec 06 task 02, D5/ADR 0022) ----------

    @app.post("/api/orgs/{org_id}/dossiers", status_code=201)
    def api_open_dossier(
        org_id: str, body: DossierOpenRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """Opens a dossier and enqueues `agent-cli open-dossier`. **Product-scoped intake
        (spec phase-b/49, ADR 0176):** the request picks no repo. The default job clones
        nothing and reads only stored product rows; a `pr_url` is resolved here to *the PR's
        own connection* (its `owner/repo` matched against `repo_connections.remote_url`) and
        that one repo is cloned for the diff. Feature Build's own entry point is never
        re-invoked (section 10's evidence is looked up from an existing `runs` row).

        Unit D15 (ADR 0104 §1/§2): `request_text` and `work_kind` are required, `pr_url`
        optional. Membership, not admin; `requested_by` is the acting identity, never the
        body."""
        if body.work_kind not in WORK_KINDS:
            raise HTTPException(status_code=422, detail=f"work_kind must be one of {list(WORK_KINDS)}")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            pr_connection_id = None
            if body.pr_url:
                from agent_core.integrations.github_pr import parse_pr_url, resolve_pr_connection_id

                try:
                    pr_ref = parse_pr_url(body.pr_url)
                except ValueError:
                    pr_ref = None  # a malformed url is left to the job, as before
                if pr_ref is not None:
                    pr_connection_id = resolve_pr_connection_id(
                        db.list_repo_connections(conn, org_id), pr_ref.full_name
                    )
                    if not pr_connection_id:
                        raise HTTPException(
                            status_code=404,
                            detail=f"No connected repository matches {pr_ref.full_name}",
                        )
            dossier_id = str(uuid.uuid4())
            product_id = _resolve_org_product_id(conn, org_id)
            product = db.get_product_profile(conn, org_id, product_id)
            db.create_dossier(
                conn, dossier_id, org_id, product_id, body.pr_url,
                work_kind=body.work_kind,
                request_text=body.request_text,
                requested_by=identity.email or identity.user_id,
                # Spec phase-b/55 (ADR 0183 §4): the fallback heading, synchronous, no model call.
                title=request_heading.fallback_heading(body.work_kind, body.request_text),
            )
            # A session binds 1:1 to this dossier (spec 09 task 03, D7 / ADR 0049).
            db.open_session(
                conn,
                session_id=str(uuid.uuid4()),
                org_id=org_id,
                repo=(product or {}).get("name") or "Product",
                title=body.pr_url or f"Dossier {dossier_id[:8]}",
                opened_by=identity.email or identity.user_id,
                opened_at=_now_iso(),
                dossier_id=dossier_id,
            )
            # Spec phase-b/54 (ADR 0182 §1): the human gate opens with the submission, never
            # depending on the job; the job only refreshes its proposed-persona set.
            level_1_approval_id = _helpers.open_level_1_for_dossier(conn, org_id, dossier_id)
            argv = ["--org-id", org_id, "--dossier-id", dossier_id]
            if body.pr_url:
                argv += ["--pr-url", body.pr_url]
            if pr_connection_id:
                argv += ["--pr-connection-id", pr_connection_id]
            job_id = db.create_job(
                conn, org_id, action="open-dossier", args_json=json.dumps({"argv": argv}),
                initiated_by=identity.email or "unknown",
            )
            dossier = db.get_dossier(conn, org_id, dossier_id)
            dossier["job_id"] = job_id
            dossier["level_1_approval_id"] = level_1_approval_id
            return dossier
        finally:
            conn.close()

    @app.post("/api/ping")
    def api_ping(identity: Identity = Depends(require_org_csrf_header)):
        """Auth + org echo (ADR 0227 §1) — no state, no side effects. Proves the write path
        works and names the org the credential is bound to. The internal credential is
        refused upstream in `get_identity` (POST is never in its allow-list)."""
        conn = db.get_connection(app.state.db_path)
        try:
            org = db.get_org(conn, identity.org_id)
        finally:
            conn.close()
        return {
            "org_id": identity.org_id,
            "org_name": (org or {}).get("name"),
            "user_email": identity.email,
            "auth_source": identity.auth_source,
        }

    @app.post("/api/dossiers/{dossier_id}/notes", status_code=201)
    def api_add_dossier_note(
        dossier_id: str, body: DossierNoteRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """Append a session note (ADR 0227 §2). The report channel, never the decision
        channel: any org member, PAT or cookie, and nothing reads a note as a gate."""
        conn = db.get_connection(app.state.db_path)
        try:
            if db.get_dossier(conn, identity.org_id, dossier_id) is None:
                raise HTTPException(status_code=404, detail="Dossier not found")
            return db.create_dossier_note(
                conn, identity.org_id, dossier_id,
                author_user_id=identity.user_id, author_email=identity.email,
                auth_source=identity.auth_source, kind=body.kind, text=body.text,
            )
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}/notes")
    def api_list_dossier_notes(dossier_id: str, identity: Identity = Depends(require_org_identity)):
        """A request's session notes, oldest first (ADR 0227 §2)."""
        conn = db.get_connection(app.state.db_path)
        try:
            if db.get_dossier(conn, identity.org_id, dossier_id) is None:
                raise HTTPException(status_code=404, detail="Dossier not found")
            return db.list_dossier_notes(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}")
    def api_get_dossier(dossier_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            # spec phase-b/56 (ADR 0184 §2): every gate bound to this request, so the page can
            # decide them all — not only the primary run's.
            org_approvals = db.list_approvals(conn, identity.org_id)
            gate_approvals = [
                {**a, "current_artifact_versions": _helpers.current_artifact_versions(conn, identity.org_id, a),
                 "linked_spec": _helpers.gate_linked_spec(conn, identity.org_id, a)}
                for a in _helpers.dossier_gate_approvals(conn, identity.org_id, dossier, org_approvals)
            ]
            # unit D8 (ADR 0094 §2/§3): the level-1 dispatch gate (newest, if re-opened)
            # and — once it resolves — the per-repo hand-offs it cut, each with its §05
            # version stamp. The SPA renders both from here; no extra fetch.
            level_1_gates = db.find_level_1_decisions(conn, identity.org_id, dossier_id)
            from agent_monitoring import feature_score, yellow
            bound_session = db.get_session_by_dossier_id(conn, identity.org_id, dossier_id)
            # unit U40 (ADR 0222): the one item on this request that may ever be clickable,
            # computed once server-side so the SPA carries no rule of its own (statement #64).
            next_action, waiting = _helpers.compute_request_action_state(
                dossier, gate_approvals, conn, identity.org_id,
            )
            return {
                **dossier,
                "sections": _helpers.dossier_display_sections(conn, identity.org_id, dossier),
                # ADR 0229 §2: every PR link on the request, oldest first (`pr_url` = the newest)
                "pr_links": _helpers.request_pr_links(dossier),
                # ADR 0230 §3: the app's goal review of each current PR link (advisory)
                "pr_reviews": _helpers.pr_reviews_view(conn, identity.org_id, dossier),
                # unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the
                # `feature_scope` gate, and the risk score it partly reads Impact from —
                # always two distinct keys (Review Note 8), never blended.
                **feature_score.as_response(
                    db.get_latest_feature_score(conn, identity.org_id, dossier_id)
                ),
                # unit D10 (ADR 0099 §4): a derived label — any required packet absent,
                # unsigned, or a customer upload with a thin/missing shape review. Blocks
                # nothing (ADR 0039); recomputed on every read, never stored.
                "yellow": yellow.compute_yellow(
                    conn, identity.org_id, ("dossier", dossier_id)
                ).as_dict(),
                # unit D10 (ADR 0100 §3): the reserved meta key is stripped from `claims`
                # so the SPA sees only `{persona: user_id}`; the persona set is surfaced
                # as its own field.
                "claims": _helpers.dossier_persona_claims(dossier),
                # Spec phase-b/55 (ADR 0183): the derived heading is never blank; a row that
                # predates 0062 reads through the fallback.
                "heading": request_heading.heading_for(dossier),
                "heading_error": _helpers.dossier_heading_error(dossier),
                # a §11/§12 owner's "sent back" note (reason, who, when), keyed by section
                "section_sent_back": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("section_sent_back") or {},
                # spec phase-b/56 (ADR 0184 §4): the ADR 0049 digest — what was learned.
                "digest_markdown": (bound_session or {}).get("digest_markdown"),
                # spec phase-b/58 (ADR 0187 §4): the bound session's id, for the transcript link.
                "session_id": (bound_session or {}).get("id"),
                # spec phase-b/58 (ADR 0187 §1/§2): where each section card's artifact lives.
                "section_artifacts": _helpers.dossier_section_artifacts(conn, identity.org_id, dossier),
                # spec phase-b/60 (ADR 0189 §3d): the request's learning ledger, newest first — one
                # query per read, absent on older API responses.
                "learnings": [
                    {k: row[k] for k in (
                        "id", "event", "text", "origin_kind", "origin_type", "origin_id",
                        "author_persona", "author_user_id", "created_at",
                    )}
                    for row in db.list_dossier_learnings(conn, identity.org_id, dossier_id)
                ],
                # ADR 0227: the local session's progress/blockers, oldest first — display-only,
                # riding this read so the page's existing 3s poll carries them (no new poller).
                "session_notes": db.list_dossier_notes(conn, identity.org_id, dossier_id),
                "required_personas": _helpers.dossier_required_personas(dossier),
                # ADR 0185 §2 amendment: true while `open-dossier`'s LLM passes are still
                # computing the persona set / sign-off order — the SPA greys out "Approve
                # scope" and says so instead of showing a stale "ask 0 people" as if it were
                # ready to click (the server already refuses the approve itself either way).
                "required_personas_pending": _helpers.required_personas_pending(dossier),
                "signoff_order_pending": _helpers.signoff_order_pending(dossier),
                # unit U40 (ADR 0222): the one clickable item, and why every other one waits —
                # exactly one of the two is non-null, or both null when nothing is pending.
                "next_action": next_action,
                "waiting": waiting,
                # unit U15 (ADR 0194 §1, ADR 0196 §3): the living, dossier-scoped context
                # document — `None` when intake has not drafted one yet or the pass
                # failed (`meta.brief_error` names why). Never signed, never blocking.
                "feature_brief": db.get_dossier_feature_brief(conn, identity.org_id, dossier_id),
                "feature_brief_error": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("brief_error"),
                # spec phase-b/87 VD8 (ADR 0238): a planning run that could not read this
                # request's context — `{phase, reason, at}`, cleared by a later good load.
                "run_inputs_error": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("run_inputs_error"),
                # unit U24 (ADR 0212 §4, spec phase-b/73 VD1/VD3): the intake-layer terms
                # a signer needs defined — the spec-layer terms (once planning has run) come
                # from the admitted `feature_spec` packet payload, read on the §12 card itself.
                "terms": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("terms") or [],
                "terms_error": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("terms_error"),
                # unit U24 (ADR 0212 §4, spec phase-b/73 VD4): who signed each ratifiable
                # section and against which artifact version.
                "section_signatures": _helpers.split_dossier_claims(dossier["claims_json"])[1].get("section_signatures") or {},
                # unit U15 (ADR 0195 §1): the composed "what happened so far" log — read-time
                # join of the brief's appends, the learning ledger, and resolved gate decisions.
                "feature_brief_log": _helpers._compose_feature_brief_log(conn, identity.org_id, dossier),
                "approvals": gate_approvals,
                # spec phase-b/57 (ADR 0185 §8): the one source for which step is live — the page
                # strip, "your turn" and the section controls all read it.
                "request_sequence": _helpers.request_sequence(dossier, org_approvals),
                # spec phase-b/74 (ADR 0216 §1-§2 VD3): the server-owned stage table and its
                # section/persona/direct-ratify grouping — the SPA reads these instead of its
                # own hardcoded `SECTIONS`/`featureStages` copy.
                "stages": _helpers.request_stages_view(dossier, conn, identity.org_id),
                # ADR 0258 §2: `{stage_key, reason, can_restart}` when the live stage has
                # stopped with nothing running and nobody to act, else `null`. Derived here.
                "stall": _helpers.stalled_stage(conn, identity.org_id, dossier, org_approvals),
                "section_signers": _helpers.request_section_signers(),
                "level_1": level_1_gates[0] if level_1_gates else None,
                "handoffs": [
                    _helpers._handoff_view(p)
                    for p in db.list_packets(
                        conn, identity.org_id, subject_type="dossier", subject_id=dossier_id,
                        type="repo_handoff",
                    )
                ],
                # unit S4 (ADR 0037 / ADR 0062): recommendations attached to each gate,
                # keyed by approval id. Advice, never a signature — rendered distinctly
                # from a sign-off and ignored by every gate-resolution path.
                "recommendations": {
                    a["id"]: db.list_recommendations(conn, a["id"]) for a in gate_approvals
                },
                # unit S6 (ADR 0053 §2): the standing auto delegations for this dossier.
                # Member-open, same as `claims` (Review Note 10) — a non-admin sees the
                # state read-only; only an admin can mutate it via the routes below.
                "auto_delegations": {
                    d["persona"]: {
                        "enabled_by": d["enabled_by"],
                        "enabled_at": d["enabled_at"],
                        "model_ref": d["model_ref"],
                    }
                    for d in db.list_persona_delegations(conn, dossier_id)
                },
            }
        finally:
            conn.close()

    # --- Advisory feature score (unit D12 tasks/03/04, ADR 0102 §4/§5) -----
    # RICE at the `feature_scope` gate — the Business Stakeholder's worth-it question,
    # never `level_1_decision` (VD7). Always two objects in the response
    # (`feature_score` / `risk_score`, Review Note 8) and never a gate: nothing here
    # returns a 4xx because a score is "too low".

    @app.get("/api/dossiers/{dossier_id}/feature-score")
    def api_get_feature_score(dossier_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.get_dossier(conn, identity.org_id, dossier_id):
                raise HTTPException(status_code=404, detail="Dossier not found")
            from agent_monitoring import feature_score

            latest = db.get_latest_feature_score(conn, identity.org_id, dossier_id)
            return feature_score.as_response(latest)
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/feature-score/rescore")
    def api_rescore_feature_score(
        dossier_id: str, identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _helpers._require_assigned_or_substitute(conn, dossier, "business_stakeholder", identity)
            except _helpers.DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            from agent_monitoring import feature_score

            updated = feature_score.rescore(conn, identity.org_id, dossier_id, created_by=identity.email or "unknown")
            return feature_score.as_response(updated)
        finally:
            conn.close()

    @app.patch("/api/dossiers/{dossier_id}/feature-score")
    def api_edit_feature_score(
        dossier_id: str,
        body: _helpers.FeatureScoreEditRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _helpers._require_assigned_or_substitute(conn, dossier, "business_stakeholder", identity)
            except _helpers.DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            from agent_monitoring import feature_score

            try:
                updated = feature_score.edit_feature_score(
                    conn, identity.org_id, dossier_id, created_by=identity.email or "unknown",
                    reach=body.reach, impact=body.impact, confidence=body.confidence, effort=body.effort,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            return feature_score.as_response(updated)
        finally:
            conn.close()

    @app.put("/api/dossiers/{dossier_id}/pr-url")
    def api_set_dossier_pr_url(
        dossier_id: str,
        body: _helpers.PrUrlRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Add, change or remove one of a request's pull request links by hand (ADR 0216
        correction 2026-09-30, ADR 0229 §1). Assigned Tech Lead or org admin; GitHub PR links
        only. `action`: `add` (default), `remove`, or `replace` (`old_url` → `pr_url`). A
        request may carry any number of links; none is ever required."""
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _helpers._require_assigned_or_substitute(conn, dossier, "tech_lead", identity)
            except _helpers.DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            if body.action == "replace" and not body.old_url:
                raise HTTPException(status_code=422, detail="Say which link to change (old_url).")
            remove = body.pr_url if body.action == "remove" else body.old_url if body.action == "replace" else None
            add = None if body.action == "remove" else body.pr_url
            try:
                _helpers.set_request_pr_links(conn, identity.org_id, dossier_id, add=add, remove=remove)
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail="That doesn't look like a GitHub pull request link. "
                    "It should look like https://github.com/owner/repo/pull/123.",
                )
            # same as the report's link write: a PR moves the request on (ADR 0216 correction
            # 2026-09-30 (b)) — idempotent, opens only a live step that has no gate yet
            if add:
                _helpers._open_next_sequence_step(conn, identity.org_id, dossier_id)
            return db.get_dossier(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/pr-reviews")
    def api_review_pr_again(
        dossier_id: str,
        body: _helpers.PrReviewAgainRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Review one of the request's PR links again and re-post the comment (ADR 0230 §5).
        Changes no link, reopens no sign-off, re-drafts no test plan. Assigned Tech Lead or
        org admin — the same people who may set the link; not a decision, so a PAT may call
        it. 409 while a review of that link is queued or running."""
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _helpers._require_assigned_or_substitute(conn, dossier, "tech_lead", identity)
            except _helpers.DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            if dossier["status"] != "open":
                raise HTTPException(status_code=409, detail="This request is closed.")
            url = body.pr_url.strip()
            if all(l["url"] != url for l in _helpers.request_pr_links(dossier)):
                raise HTTPException(status_code=404, detail="That pull request isn't linked to this request.")
            job_id = _helpers.enqueue_pr_goal_review(
                conn, identity.org_id, dossier_id, url, trigger="review_again", initiated_by=identity.user_id,
            )
            if job_id is None:
                raise HTTPException(status_code=409, detail="A review of this pull request is already running.")
            return {"job_id": job_id, "pr_reviews": _helpers.pr_reviews_view(
                conn, identity.org_id, db.get_dossier(conn, identity.org_id, dossier_id))}
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}/touches")
    def api_list_dossier_touches(
        dossier_id: str,
        kind: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        """The blocks / seams / sections this dossier touches (unit D8, ADR 0094 §2).
        `?kind=predicted｜actual` filters; without it, both are returned. `predicted` is
        written by the level-1 gate (`tasks/07`), `actual` at close (`tasks/09`) — this
        route only reads. `404` if the dossier is not the caller's."""
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.get_dossier(conn, identity.org_id, dossier_id):
                raise HTTPException(status_code=404, detail="Dossier not found")
            if kind is not None and kind not in ("predicted", "actual"):
                raise HTTPException(status_code=422, detail="kind must be 'predicted' or 'actual'")
            return {
                "dossier_id": dossier_id,
                "touches": db.list_dossier_touches(conn, identity.org_id, dossier_id, kind=kind),
            }
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/level-1", status_code=201, dependencies=[Depends(require_cookie_decider)])
    def api_open_level_1_decision(
        dossier_id: str,
        body: Optional[Level1DecisionRequest] = None,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Open the **level-1 decision gate** on the front of the dossier flow (unit D8,
        ADR 0094 §1/§2 — the first of the two mandatory human touchpoints).

        The dispatch is a pure join over the product roster (`agent_monitoring.level_1`):
        which blocks and seams this feature touches, which repos execute what, the seam
        contracts each must honour, and the accountable persona per touched section. It
        reads **no** codebase map and **no** repo file path (spec Review Notes 8/9).

        The gate is **always opened** — no confidence branch, no auto-approve. A dossier
        may not proceed to hand-offs until it resolves; on approval,
        `POST /api/approvals/{id}/approve` writes the `predicted` touches and cuts the
        stored, §05-version-stamped per-repo hand-offs."""
        conn = db.get_connection(app.state.db_path)
        try:
            _dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not _dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            if _dossier["status"] != "open":  # ADR 0269 §6: a closed request's sections stay as signed
                raise HTTPException(status_code=409, detail="This request is closed — its scope cannot be re-opened.")
            # Spec phase-b/54 (ADR 0182 §1/§2): two pending gates on one dossier is a
            # double-click bug. A resolved gate does not trip this — that is the
            # superseding re-decision (ADR 0100 §6).
            for gate in db.find_level_1_decisions(conn, identity.org_id, dossier_id):
                if gate["status"] == "pending":
                    raise HTTPException(
                        status_code=409,
                        detail=f"A level-1 decision is already pending for this dossier (approval {gate['id']})",
                    )
            approval_id = _helpers.open_level_1_for_dossier(conn, identity.org_id, dossier_id)
            return db.get_approval(conn, identity.org_id, approval_id)
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/close", dependencies=[Depends(require_cookie_decider)])
    def api_close_dossier(
        dossier_id: str,
        body: _helpers.CloseDossierRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Close a request by hand without shipping it (an old or stuck one). Org admin only,
        a reason is required, and it is recorded as a `kill` — the same terminal outcome as
        killing its gate. Every still-pending gate on the request is withdrawn with it."""
        reason = body.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="A reason is required to close a request")
        # ADR 0188 §3: the dialog requires the tick; the API only refuses a close that claims
        # an acknowledgment it was not given. Nothing here blocks a close on missing evidence.
        if body.owed_evidence and not body.acknowledged_missing_evidence:
            raise HTTPException(
                status_code=400,
                detail="Acknowledge that the listed documents are missing to close this request",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            _helpers._require_org_admin(conn, identity, identity.org_id)
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            if dossier["status"] == "closed":
                raise HTTPException(status_code=409, detail="This request is already closed")
            pending = {
                a["id"]: a
                for a in _helpers.dossier_gate_approvals(
                    conn, identity.org_id, dossier, db.list_approvals(conn, identity.org_id)
                ) + db.find_level_1_decisions(conn, identity.org_id, dossier_id)
                if a["status"] == "pending"
            }
            for approval_id in pending:
                db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=identity.user_id)
                db.set_approval_decision(conn, approval_id, "kill")
            db.close_dossier(conn, identity.org_id, dossier_id)
            _helpers._record_experience_entry(
                conn, identity.org_id, db.get_dossier(conn, identity.org_id, dossier_id) or dossier,
                event="killed", decision="kill", reason=reason,
                extra=(
                    {
                        "owed_evidence": body.owed_evidence,
                        "acknowledged_missing_evidence": body.acknowledged_missing_evidence,
                    }
                    if body.owed_evidence else None
                ),
            )
            # ADR 0188 §2: a hand-close is a dossier close — the session/digest half is the
            # approved path's own helper (Stage 1 + materialise + Stage-2 job), never a copy.
            _helpers._close_bound_session_for_dossier(conn, app, identity.org_id, dossier, identity.user_id)
            return db.get_dossier(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}/handoffs/{connection_id}")
    def api_get_dossier_handoff(
        dossier_id: str, connection_id: str, identity: Identity = Depends(require_org_identity)
    ):
        """The stored per-repo hand-off document, returned **verbatim** including its §05
        version stamp (unit D8, ADR 0094 §3). Written once at level-1 approval and read
        thereafter — never regenerated here. `404` until the level-1 gate resolves, or if
        this repo is not in the dispatch."""
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.get_dossier(conn, identity.org_id, dossier_id):
                raise HTTPException(status_code=404, detail="Dossier not found")
            packets = db.list_packets(
                conn, identity.org_id, subject_type="dossier", subject_id=dossier_id,
                type="repo_handoff", repo_connection_id=connection_id,
            )
            if not packets:
                raise HTTPException(status_code=404, detail="No hand-off for that connection")
            return _helpers._handoff_view(packets[0])
        finally:
            conn.close()

    @app.get("/api/packet-types")
    def api_list_packet_types(identity: Identity = Depends(require_org_identity)):
        """The six frozen packet-type shapes (unit D10, ADR 0099 §3, spec phase-d/19
        `tasks/02`) — what we publish to a customer producing a document themselves."""
        return [spec.as_dict() for spec in packet_types.PACKET_TYPES.values()]

    @app.get("/api/packet-types/{type}")
    def api_get_packet_type(type: str, identity: Identity = Depends(require_org_identity)):
        try:
            spec = packet_types.get_packet_type_spec(type)
        except ValueError:
            raise HTTPException(status_code=404, detail="Unknown packet type")
        return spec.as_dict()

    @app.post("/api/packets", status_code=201)
    def api_create_packet(body: PacketCreateRequest, identity: Identity = Depends(require_org_csrf_header)):
        """Create a `draft` packet of one of the six registered types (unit D10, ADR
        0099 §1/§3). `subject_type` is fixed per `type` by the registry, never
        client-supplied. An unregistered type is `400`, naming the six legal values —
        there is no fallback branch that accepts an unknown type."""
        try:
            spec = packet_types.get_packet_type_spec(body.type)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        conn = db.get_connection(app.state.db_path)
        try:
            packet = db.create_packet(
                conn, identity.org_id,
                type=body.type,
                producer=body.producer,
                produced_by=body.produced_by,
                subject_type=spec.subject_type,
                subject_id=body.subject_id,
                repo_connection_ids=body.repo_connection_ids,
                payload_json=body.payload_json,
                status="draft",
            )
            return packet
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    @app.get("/api/packets/{packet_id}")
    def api_get_packet(packet_id: str, identity: Identity = Depends(require_org_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            packet = db.get_packet(conn, identity.org_id, packet_id)
            if not packet:
                raise HTTPException(status_code=404, detail="Packet not found")
            return packet
        finally:
            conn.close()

    @app.get("/api/packets")
    def api_list_packets(
        subject_type: Optional[str] = None,
        subject_id: Optional[str] = None,
        type: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_packets(
                conn, identity.org_id, subject_type=subject_type, subject_id=subject_id, type=type
            )
        finally:
            conn.close()

    @app.post("/api/packets/{packet_id}/sign", dependencies=[Depends(require_cookie_decider)])
    def api_sign_packet(
        packet_id: str, body: PacketSignRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """The **only** way a packet becomes `signed` — always a human action (ADR 0035,
        ADR 0099 §5). `signed_by` is always the calling identity; there is no service
        path to this route and no agent key may reach it."""
        conn = db.get_connection(app.state.db_path)
        try:
            packet = db.get_packet(conn, identity.org_id, packet_id)
            if not packet:
                raise HTTPException(status_code=404, detail="Packet not found")
            # ADR 0151 §1: the packet type's producer persona or the org admin signs.
            try:
                _require_packet_owner(
                    conn, identity.org_id, packet["type"], packet["subject_type"],
                    packet["subject_id"], identity,
                )
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            # ADR 0243: a dossier's spec (Analysis or Design) can't be signed while any of the
            # spec's own open decisions on the request waits on an answer.
            if packet["type"] == "feature_spec" and packet["subject_type"] == "dossier":
                open_q = [
                    q for stage in ("analysis", "design")
                    for q in _helpers.open_spec_decisions(conn, identity.org_id, packet["subject_id"], stage)
                ]
                if open_q:
                    raise HTTPException(status_code=409, detail=_helpers.open_decisions_refusal(open_q, None))
            result = db.sign_packet(
                conn, identity.org_id, packet_id,
                signed_by=identity.email or identity.user_id,
                signed_against=body.signed_against,
            )
            # unit U20 (ADR 0207 §1/§5, VD5): signing a dossier's `test_plan` closes the
            # 'VyomGrid · QA sign-off' check — enqueue only, never a GitHub call here
            # (ADR 0059). Best-effort: a failure here never fails the sign.
            if packet["type"] == "test_plan" and packet["subject_type"] == "dossier":
                try:
                    _helpers.enqueue_qa_check_job(
                        conn, identity.org_id, packet["subject_id"], "success", None,
                        identity.email or identity.user_id,
                    )
                except Exception:
                    logger.exception("qa-check enqueue failed for signed test_plan %s", packet_id)
            # ADR 0258 §1: signing an Analysis spec here queues its Design run, the same as the
            # §12 ratify — a request whose §12 is not required can only be signed here.
            # Best-effort, the same shape as the QA-check block above.
            if packet["type"] == "feature_spec" and packet["subject_type"] == "dossier":
                try:
                    _helpers.queue_design_after_analysis_sign(
                        conn, identity.org_id, db.get_packet(conn, identity.org_id, packet_id),
                        identity.email or identity.user_id,
                    )
                    # ADR 0267: open the Design question a held run waits on.
                    _helpers.advance_live_stage(
                        conn, identity.org_id, packet["subject_id"], identity.email or identity.user_id,
                    )
                except Exception:
                    logger.exception("Design run enqueue failed for signed feature_spec %s", packet_id)
            return result
        finally:
            conn.close()

    @app.post("/api/packets/absent", status_code=201, dependencies=[Depends(require_cookie_decider)])
    def api_declare_packet_absent(
        body: PacketAbsentRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """Declare a required packet **absent** (unit D10, ADR 0099 §4, spec phase-d/19
        `tasks/03` Step 2). `absent` is a first-class `producer` value, never a missing
        row: it records that a human at the customer declined to produce this document.

        The row is written `producer='absent'`, `produced_by=NULL`, `payload_json` an
        object carrying only the `reason`, and `status='signed'` — the declaration
        itself is the signature, `signed_by` is the caller. A blank or whitespace-only
        reason is a `400`. This is a legitimate resolution: it makes the feature
        **yellow** (a derived label, `agent_monitoring.yellow`) and does nothing else —
        no run is failed, nothing is blocked (ADR 0039)."""
        if not (body.reason or "").strip():
            raise HTTPException(
                status_code=400,
                detail="reason is required — an unexplained absence is exactly what this route prevents",
            )
        try:
            spec = packet_types.get_packet_type_spec(body.type)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        conn = db.get_connection(app.state.db_path)
        try:
            # ADR 0151 §1: marking a packet absent is its producer persona's step too.
            _require_packet_owner(
                conn, identity.org_id, body.type, spec.subject_type, body.subject_id, identity
            )
            return db.create_packet(
                conn, identity.org_id,
                type=body.type,
                producer="absent",
                produced_by=None,
                subject_type=spec.subject_type,
                subject_id=body.subject_id,
                repo_connection_ids=body.repo_connection_ids,
                payload_json={"reason": body.reason.strip()},
                status="signed",
                signed_by=identity.email or identity.user_id,
            )
        except DossierGateForbidden as e:
            raise HTTPException(status_code=403, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    #: The size bound on an uploaded document's JSON serialisation (unit D10, spec
    #: phase-d/19 `tasks/07` Step 1). Comfortably larger than any of the six declared
    #: shapes plus a full document; a document past this is rejected and nothing stored.
    PACKET_UPLOAD_MAX_BYTES = 256 * 1024

    @app.post("/api/packets/upload", status_code=201)
    def api_upload_packet(
        body: PacketUploadRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """Customer upload of a packet the customer produced themselves (unit D10, ADR
        0099 §5, spec phase-d/19 `tasks/07`). Creates `producer='customer_upload'`,
        `produced_by=<caller>`, `status='draft'`.

        A **bounded class-C hosted pass** (`agent_core.packet_shape_review`) checks the
        document against the type's declared shape and returns exactly one of
        `usable｜thin｜missing_fields` plus the field list, stored under the reserved
        `shape_review` key on the payload. **It informs; it never signs** — a `usable`
        verdict leaves the packet `draft`; only `POST /api/packets/{id}/sign`, a human
        action, moves it to `signed` (ADR 0035, VD9). **Failure is safe:** if the pass
        raises or times out, the document is still stored with no verdict and the feature
        reads yellow for an unreviewed upload (Step 6). A `document` whose JSON exceeds
        `PACKET_UPLOAD_MAX_BYTES` is a `413` and nothing is stored."""
        try:
            serialised = json.dumps(body.document)
        except (TypeError, ValueError) as e:
            raise HTTPException(status_code=400, detail=f"document is not JSON: {e}")
        if len(serialised.encode("utf-8")) > PACKET_UPLOAD_MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"uploaded document exceeds {PACKET_UPLOAD_MAX_BYTES} bytes — "
                    "nothing was stored"
                ),
            )
        try:
            spec = packet_types.get_packet_type_spec(body.type)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        from agent_core import packet_shape_review

        # The shape review runs BEFORE the row is written, so storing the document can
        # never depend on the review succeeding (Step 6 / Criterion 5). Any failure
        # leaves `payload` without the reserved key.
        payload = dict(body.document)
        payload.pop(packet_shape_review.SHAPE_REVIEW_PAYLOAD_KEY, None)
        try:
            verdict = packet_shape_review.review_shape(
                packet_shape_review.ShapeReviewInput(
                    packet_type=body.type,
                    declared_shape=spec.as_dict(),
                    document=body.document,
                )
            )
            payload[packet_shape_review.SHAPE_REVIEW_PAYLOAD_KEY] = verdict.as_dict()
        except packet_shape_review.ShapeReviewUnavailable as e:
            logger.warning("packet shape review unavailable for %s upload: %s", body.type, e)

        conn = db.get_connection(app.state.db_path)
        try:
            return db.create_packet(
                conn, identity.org_id,
                type=body.type,
                producer="customer_upload",
                produced_by=identity.user_id,
                subject_type=spec.subject_type,
                subject_id=body.subject_id,
                repo_connection_ids=body.repo_connection_ids,
                payload_json=payload,
                status="draft",
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}/required-packets")
    def api_dossier_required_packets(
        dossier_id: str, identity: Identity = Depends(require_org_identity)
    ):
        """"Here is what we need from you" (unit D10, ADR 0099 §4; **narrowed to the
        ratified set** by unit D13, ADR 0103 §1, spec phase-d/22 `tasks/01`). For each
        packet type the dossier's **ratified** required-persona set owes: its declared
        shape, the persona who owes it, that persona's assignee on this dossier, and the
        current packet (or `null` if none has been produced or declared absent).

        `required_set_state` is the field a caller branches on, and its three values are
        **distinct** (VD3, Review Note 3):

        - `no_ratified_set` — the level-1 decision gate has not been approved, so nobody
          has decided which personas must sign. `entries` is `[]`; a consumer refuses.
        - `empty_ratified_set` — level 1 approved with no personas required
          (ADR 0100 §3's dependency-bump path). `entries` is `[]`; a consumer proceeds,
          nothing to admit.
        - `ratified` — `entries` holds one row per owed type.

        This is a **read**: it narrows what it returns, it grows no refusal (Review
        Note 11 — a gate here would be enforcement in the hosted app, which ADR 0101
        rejected and ADR 0015 forbids). `yellow` is carried here too, computed fresh
        (ADR 0039 — a label, never a gate)."""
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            claims = json.loads(dossier["claims_json"] or "{}")
            ratified = _helpers.dossier_required_personas(dossier)["ratified"]
            if ratified is None:
                state = "no_ratified_set"
                required_types = []
            elif not ratified:
                state = "empty_ratified_set"
                required_types = []
            else:
                state = "ratified"
                required_types = _helpers.required_packet_types_for_personas(ratified)
            entries = []
            for ptype in required_types:
                spec = packet_types.PACKET_TYPES[ptype]
                rows = db.list_packets(
                    conn, identity.org_id, subject_type=spec.subject_type,
                    subject_id=dossier_id, type=ptype,
                )
                persona = spec.producer_persona_or_agent
                entries.append({
                    "type": ptype,
                    "shape": spec.as_dict(),
                    "owing_persona": persona,
                    "assignee": claims.get(persona),
                    "packet": rows[-1] if rows else None,
                })
            from agent_monitoring import yellow

            # unit U36 (ADR 0218 §5/VD6): the same channel `cmd_build`'s admission check
            # already reads — a pending `planning_question` tagged to a stage strictly
            # before "implementation" is named here so the client-side Implementation-line
            # refusal has something to read without a second, hosted-only enforcement
            # point (Review Notes: do not build one speculatively).
            implementation_index = list(_helpers.REQUEST_STAGES).index("implementation")
            blocking_target_stages = sorted(
                stage for stage in _helpers._pending_planning_question_target_stages(
                    conn, identity.org_id, dossier_id,
                )
                if stage in _helpers.REQUEST_STAGES
                and list(_helpers.REQUEST_STAGES).index(stage) < implementation_index
            )
            return {
                "dossier_id": dossier_id,
                "required_set_state": state,
                "required_set_source": "ratified persona set (unit D13, ADR 0103 §1)",
                "ratified_personas": list(ratified) if ratified is not None else None,
                "required_types": required_types,
                "entries": entries,
                # ADR 0225 §4: who holds each ratified persona — Build's `ui_review`
                # assignee lived on the `ux_intent` entry, which is no longer owed.
                "persona_assignees": {p: claims.get(p) for p in (ratified or [])},
                "blocking_target_stages": blocking_target_stages,
                "yellow": yellow.compute_yellow(
                    conn, identity.org_id, ("dossier", dossier_id)
                ).as_dict(),
            }
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/assignments")
    def api_assign_dossier_persona(
        dossier_id: str, body: AssignPersonaRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """phase-b/15 unit S3 / ADR 0037 / ADR 0050 §1: an org admin assigns a persona
        slot on a dossier to one of the org's members — per feature, from the roster, not
        a standing role. Replaces ADR 0022's self-service claim. Reassigning an
        already-assigned persona is a legitimate admin act, not a conflict — it overwrites
        and re-backfills the persona's pending approvals (Review Notes 4–5). Resolved
        approvals keep their historical assignee (`set_pending_approvals_assignee` filters
        `status = 'pending'`)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            if body.persona not in DOSSIER_PERSONAS:
                raise HTTPException(status_code=422, detail=f"Unknown persona '{body.persona}'")
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            members = {m["user_id"] for m in db.list_org_members(conn, identity.org_id)}
            if body.user_id not in members:
                raise HTTPException(status_code=422, detail="user_id is not a member of this org")
            claims = json.loads(dossier["claims_json"] or "{}")
            claims[body.persona] = body.user_id
            db.update_dossier_claims(conn, identity.org_id, dossier_id, claims)
            if dossier["primary_run_id"]:
                db.set_pending_approvals_assignee(
                    conn, identity.org_id, dossier["primary_run_id"], body.persona, body.user_id
                )
            return {"dossier_id": dossier_id, "persona": body.persona, "assigned_to": body.user_id}
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/auto-delegations")
    def api_enable_auto_delegation(
        dossier_id: str, body: AutoDelegationRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        """unit S6 / ADR 0038 tier 3 / ADR 0053 §2: an org admin turns a persona slot to
        *auto* for this feature — a standing delegation, recorded, revocable, attributed
        to the admin. No precondition (ADR 0053 §6). Covers the three approvals-backed
        gates only; `tech_lead` / `domain_expert` are 422 (ADR 0053 §3). Re-enabling an
        already-auto persona overwrites `enabled_by` / `enabled_at` / `model_ref` (200).

        On enable, any covered gate for that persona that is already pending is picked up
        now — one `auto-persona-decision` job each (trigger 1)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            if body.persona == "qa_test_owner":  # ADR 0229 §4
                raise HTTPException(status_code=422, detail=_helpers.AUTO_QA_REFUSED)
            if body.persona not in COVERED_AUTO_PERSONAS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Auto is not available for persona '{body.persona}' in this unit",
                )
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            now = _now_iso()
            db.set_persona_delegation(
                conn, dossier_id, body.persona,
                enabled_by=identity.user_id, enabled_at=now, model_ref=body.model_ref,
            )
            if dossier["primary_run_id"]:
                for a in db.list_approvals(conn, identity.org_id):
                    if (
                        a["run_id"] == dossier["primary_run_id"]
                        and a["type"] in DOSSIER_GATE_TYPES
                        and a["persona"] == body.persona
                        and a["status"] == "pending"
                    ):
                        _enqueue_auto_persona_decision(
                            conn, identity.org_id, dossier_id, body.persona, a["id"],
                            initiated_by=identity.email or "auto-delegation",
                        )
            return {
                "dossier_id": dossier_id, "persona": body.persona,
                "enabled_by": identity.user_id, "enabled_at": now, "model_ref": body.model_ref,
            }
        finally:
            conn.close()

    @app.delete("/api/dossiers/{dossier_id}/auto-delegations/{persona}")
    def api_disable_auto_delegation(
        dossier_id: str, persona: str, identity: Identity = Depends(require_org_csrf_header)
    ):
        """Remove the standing auto delegation (unit S6, ADR 0053 §5–6). Admin-only. Does
        **not** touch any already-resolved approval — a past auto decision keeps its
        `patch_data` payload and stands."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            if not db.delete_persona_delegation(conn, dossier_id, persona):
                raise HTTPException(status_code=404, detail="No auto delegation for that persona")
            return {"dossier_id": dossier_id, "persona": persona, "disabled": True}
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/sections/{section}/ratify", dependencies=[Depends(require_cookie_decider)])
    def api_ratify_dossier_section(dossier_id: str, section: str, identity: Identity = Depends(require_org_csrf_header)):
        """Sections 11 (Tech Lead) and 12 (Domain Expert) are ratified as a plain status
        flip, not a blocking `approvals` row (D5's ratification-without-a-gate for
        lower-stakes sections) — still persona-claim-gated (ADR 0022), same as the three
        `approvals`-backed gates."""
        if section not in DOSSIER_RATIFIABLE_SECTIONS:
            raise HTTPException(status_code=422, detail=f"Section '{section}' has no direct ratify action")
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _require_assigned_or_substitute(conn, dossier, DOSSIER_SECTION_PERSONA[section], identity)
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            sections = json.loads(dossier["sections_json"])
            # unit U14 (ADR 0192 §4, Review Note 3): only a live section can be signed —
            # §11 alone also accepts `waiting_for_pr` (the no-PR-lifecycle leftover status on
            # an in-flight dossier opened before this unit); every other ratifiable section
            # keeps `pending_review`-only, so §12's "sign before the content exists" hole
            # never reopens.
            current_status = sections.get(section)
            if current_status != "pending_review" and not (section == "11" and current_status == "waiting_for_pr"):
                raise HTTPException(
                    status_code=409,
                    detail=personas.refusal_text("not_ready_to_sign", DOSSIER_SECTION_PERSONA[section]),
                )
            # unit U32 (ADR 0216 §3, spec phase-b/75): §11/§12 have no approvals row to
            # withhold, so the ratify route itself refuses before the section's must-exist
            # artifact (spec + task file for §11, requirements + acceptance criteria for §12)
            # is present — the same readiness check an approvals-backed gate's Approve runs.
            stage_key = _helpers.STAGE_OF_PERSONA.get(DOSSIER_SECTION_PERSONA[section])
            if stage_key and not _helpers.section_artifact_ready(stage_key, section, dossier, conn, identity.org_id):
                raise HTTPException(
                    status_code=409,
                    detail=personas.refusal_text(f"artifact_missing_{section}", DOSSIER_SECTION_PERSONA[section]),
                )
            # ADR 0243: the spec's own open decisions (§12 Analysis, §11 Design) hold the sign
            # until their owners answer — on every request, sequenced or not.
            open_q = _helpers.open_spec_decisions(conn, identity.org_id, dossier_id, stage_key) if stage_key else []
            if open_q:
                raise HTTPException(
                    status_code=409,
                    detail=_helpers.open_decisions_refusal(open_q, DOSSIER_SECTION_PERSONA[section]),
                )
            # spec phase-b/57 (ADR 0185 §1): §11/§12 have no approvals row, so absence cannot protect
            # them — a sequenced request refuses the flip until it is that step's turn.
            seq = _helpers.request_sequence(dossier, db.list_approvals(conn, identity.org_id))
            if seq["sequenced"]:
                step = next((x for x in seq["steps"] if x["key"] == DOSSIER_SECTION_PERSONA[section]), None)
                if not step or step["state"] not in ("live", "resolved"):
                    raise HTTPException(
                        status_code=409,
                        detail=personas.refusal_text("not_live_yet", DOSSIER_SECTION_PERSONA[section]),
                    )
            # unit U40 (ADR 0222): the one remaining gap the sequence check above misses —
            # a queued/running job that would still change this request (statement #64).
            running_job = _helpers._running_job_for_dossier(conn, identity.org_id, dossier_id)
            if running_job:
                raise HTTPException(
                    status_code=409,
                    detail=personas.refusal_text("out_of_turn", DOSSIER_SECTION_PERSONA[section]),
                )
            sections[section] = "ratified"
            db.update_dossier_sections(conn, identity.org_id, dossier_id, sections)
            # unit U24 (ADR 0212 §4, spec phase-b/73 VD4): the signature is written in the
            # SAME call as the "ratified" flip above — a signature recorded without the
            # section flipping (or the reverse) is exactly the bug this closes.
            from datetime import datetime, timezone

            baseline_section = (
                db.get_baseline_section(conn, identity.org_id, dossier["product_id"], section)
                if dossier.get("product_id") else None
            )
            version = baseline_section["version"] if baseline_section else datetime.now(timezone.utc).isoformat()
            _, existing_meta = _helpers.split_dossier_claims(dossier.get("claims_json"))
            signatures = dict(existing_meta.get("section_signatures") or {})
            signatures[section] = {
                "artifact_kind": "baseline_section",
                "artifact_id": dossier_id,
                "version": version,
                "signed_by": identity.email or "unknown",
                "signed_at": datetime.now(timezone.utc).isoformat(),
            }
            _helpers.merge_dossier_meta(conn, identity.org_id, dossier_id, {"section_signatures": signatures})
            _helpers._open_next_sequence_step(conn, identity.org_id, dossier_id)
            _maybe_open_closing_gate(conn, identity.org_id, dossier_id)
            if section == "11":
                # ADR 0245 (D1): signing the design is the "mark ready to build" act too —
                # best-effort like §12's block below; the sign above already landed.
                try:
                    _helpers.sign_build_gate_with_design(
                        conn, identity.org_id, dossier_id, identity.email or identity.user_id,
                    )
                except Exception:
                    logger.exception("sign-with-design failed for dossier %s section 11", dossier_id)
            if section == "12":
                # unit U34 (ADR 0217 §3, spec phase-b/77 VD5): ratifying §12 signs the
                # Analysis packet and enqueues the Design-phase run, in this same call,
                # once — best-effort, mirroring `api_sign_packet`'s own QA-check-enqueue
                # shape: a failure here must never turn this ratify's 200 into an error,
                # only be logged, since the signer's sign-off already landed above.
                try:
                    packet = _helpers._dossier_feature_spec_packet(conn, identity.org_id, dossier)
                    if packet and packet["status"] != "signed":
                        db.sign_packet(
                            conn, identity.org_id, packet["id"],
                            signed_by=identity.email or identity.user_id, signed_against=None,
                        )
                        # ADR 0258 §1: the one shared step the packet Sign route also runs —
                        # the Design run reads the Analysis packet's repo through its per-run
                        # clone (unit U40, ADR 0015/0149), queued now or held (ADR 0246 D2).
                        _helpers.queue_design_after_analysis_sign(
                            conn, identity.org_id, db.get_packet(conn, identity.org_id, packet["id"]),
                            identity.email or identity.user_id,
                        )
                        # ADR 0267: the step opened above ran before this sign — open again.
                        _helpers.advance_live_stage(
                            conn, identity.org_id, dossier_id, identity.email or identity.user_id,
                        )
                except Exception:
                    logger.exception(
                        "sign-and-enqueue Design run failed for dossier %s section 12", dossier_id,
                    )
            return db.get_dossier(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/restart-stage", dependencies=[Depends(require_cookie_decider)])
    def api_restart_stalled_stage(dossier_id: str, identity: Identity = Depends(require_org_csrf_header)):
        """ADR 0258 §3: "Restart this step" — re-run the starter the last passed gate already
        uses, only while the stall check says the live stage is stalled (nothing queued or
        running, nothing to answer or sign). Design: the current signed Analysis spec's Design
        run; Analysis: one `level-2` per signed hand-off whose repo has no spec yet. The signer
        of that gate's packet or an org admin (ADR 0151). Never signs, withdraws, edits or
        answers anything (ADR 0035)."""
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            stall = _helpers.stalled_stage(conn, identity.org_id, dossier)
            if not stall:
                raise HTTPException(status_code=409, detail="This step is not stalled — nothing to restart.")
            if not stall["can_restart"]:
                raise HTTPException(status_code=409, detail=f"{stall['reason']}, and it cannot be restarted from here.")
            gate_packet_type = "feature_spec" if stall["stage_key"] == "design" else "repo_handoff"
            try:
                _require_packet_owner(conn, identity.org_id, gate_packet_type, "dossier", dossier_id, identity)
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            actor = identity.email or identity.user_id
            if stall.get("cause") == "unopened":
                # ADR 0267: open the step's queued questions and release what nothing holds now —
                # never start a held run past its question.
                before = len(db.list_jobs(conn, identity.org_id))
                _helpers.advance_live_stage(conn, identity.org_id, dossier_id, actor)
                return {"stage_key": stall["stage_key"], "queued": len(db.list_jobs(conn, identity.org_id)) - before}
            queued = 0
            for kind, packet_id, repo in _helpers._restart_plan(conn, identity.org_id, dossier, stall["stage_key"]):
                if kind == "design":
                    # queued now, or held if a Design question opened meanwhile (ADR 0246 D2)
                    queued += int(_helpers.start_or_hold_design_run(
                        conn, identity.org_id, dossier_id, packet_id, repo, actor,
                    ))
                else:
                    _helpers._enqueue_level_2(identity.org_id, packet_id, repo, actor)
                    queued += 1
            return {"stage_key": stall["stage_key"], "queued": queued}
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/sections/{section}/send-back", dependencies=[Depends(require_cookie_decider)])
    def api_send_back_dossier_section(
        dossier_id: str,
        section: str,
        body: _helpers.SectionSendBackRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """The other half of a §11/§12 decision: the owner declines to sign and says why. The section
        stays `pending_review` (nothing advances) and the reason is recorded on the request for
        whoever owns the content — a sign-off you cannot refuse is not a decision (ADR 0162)."""
        if section not in DOSSIER_RATIFIABLE_SECTIONS:
            raise HTTPException(status_code=422, detail=f"Section '{section}' has no direct sign-off")
        reason = body.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="A reason is required to send a sign-off back")
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _require_assigned_or_substitute(conn, dossier, DOSSIER_SECTION_PERSONA[section], identity)
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            if json.loads(dossier["sections_json"]).get(section) != "pending_review":
                raise HTTPException(
                    status_code=409,
                    detail=personas.refusal_text("not_waiting", DOSSIER_SECTION_PERSONA[section]),
                )
            seq = _helpers.request_sequence(dossier, db.list_approvals(conn, identity.org_id))
            if seq["sequenced"]:
                step = next((x for x in seq["steps"] if x["key"] == DOSSIER_SECTION_PERSONA[section]), None)
                if not step or step["state"] != "live":
                    raise HTTPException(
                        status_code=409,
                        detail=personas.refusal_text("not_live_yet", DOSSIER_SECTION_PERSONA[section]),
                    )
            claims, meta = _helpers.split_dossier_claims(dossier["claims_json"])
            meta.setdefault("section_sent_back", {})[section] = {
                "reason": reason, "by": identity.user_id, "at": _now_iso(),
            }
            claims[_helpers.DOSSIER_META_CLAIMS_KEY] = meta
            db.update_dossier_claims(conn, identity.org_id, dossier_id, claims)
            # spec phase-b/60 (ADR 0189 §2): the same reason, written beside the meta as a ledger
            # entry — from the same string, never copied out of the meta later. The section stays
            # pending_review (ADR 0093).
            _helpers._record_dossier_learning(
                conn, identity.org_id, dossier_id,
                origin_kind="section", origin_type=section, origin_id=dossier_id,
                event="sent_back", text=reason,
                author_persona=DOSSIER_SECTION_PERSONA[section], author_user_id=identity.user_id,
            )
            return db.get_dossier(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    # --- Web UI ----------------------------------------------------------
    # The server-rendered Jinja2 pages (phase-b/06) are retired (phase-d/04 D1,
    # ADR 0021) — the SPA mounted below is the only web UI. `/` redirects there.

    @app.get("/")
    def root_redirect():
        return RedirectResponse(url="/app")

    @app.get("/healthz")
    def healthz():
        # No auth/DB dependency — this is the deploy platform's health probe target;
        # "/" 302s and 404s if the SPA isn't built, which a probe can't use.
        # `cli_version` is the newest `agent-cli` this deployment knows (it ships from the same
        # tag); `agent-cli doctor` compares the installed CLI against it (ADR 0257).
        from agent_core import __version__ as cli_version

        return {"status": "ok", "cli_version": cli_version}

    # --- React/Vite SPA (Phase B v1.5) ----------------------------------
    # Mounted at /app, not at "/" — see the `basename="/app"` BrowserRouter contract in
    # frontend/src/App.tsx and vite.config.ts's `base` option (phase-d/04 D1 kept the
    # mount point unchanged when it retired the Jinja2 UI, to avoid also moving the
    # asset-path contract in the same pass). Serves the built static bundle only if
    # `npm run build` has been run (agent_monitoring/frontend/dist exists) — absent in a
    # fresh checkout, so this mount is skipped rather than erroring. See
    # agent_monitoring/frontend/README.md for the dev-mode (Vite dev server + this API's
    # CORS) vs. build-and-mount workflow.
    if SPA_DIST_DIR.is_dir():
        from fastapi.responses import HTMLResponse
        from fastapi.staticfiles import StaticFiles

        # Hashed assets (JS/CSS) get their own mount, served as real static files.
        # Vite content-hashes every filename here (index-BivPMQIn.js), so a given URL's
        # bytes can never change — the file is replaced, not edited. Without an explicit
        # Cache-Control the browser only got an ETag, so every reload still paid a
        # revalidation round trip for each asset. `immutable` removes even that.
        class _ImmutableAssets(StaticFiles):
            def file_response(self, *args, **kwargs):
                resp = super().file_response(*args, **kwargs)
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return resp

        assets_dir = SPA_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/app/assets", _ImmutableAssets(directory=str(assets_dir)), name="spa-assets")

        # Everything else under /app/* (including deep client-side routes like
        # /app/runs/<id> on a hard refresh) serves the same index.html and lets
        # react-router-dom's client-side routing take over — StaticFiles(html=True)'s
        # index-serving only covers the mount root, not arbitrary sub-paths, so a plain
        # mount alone would 404 on refresh of any route but "/app/".
        index_html = (SPA_DIST_DIR / "index.html").read_text(encoding="utf-8")

        @app.get("/app")
        @app.get("/app/{full_path:path}")
        def spa_fallback(full_path: str = ""):
            # The one file that must NOT be cached: it names the current hashed bundle,
            # so a cached copy would pin the browser to a bundle a deploy has deleted.
            return HTMLResponse(index_html, headers={"Cache-Control": "no-cache"})

    return app
