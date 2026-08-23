"""Auth boundary for the Agent Monitoring API (Phase D spec 01, task 02).

Two postures in one codebase, made explicit rather than inferred (D11,
spec-plan.md § "The two auth modes"):

- `local` (default): no OIDC configuration required, `/api/*` never 401s, every
  request resolves a synthetic local identity in the pre-existing default org
  (`id="local"`, created by migration 0003). This preserves today's no-login
  behaviour for `agent-cli` on a developer machine (ADR 0016).
- `hosted`: OIDC issuer/client id/client secret are required at process start —
  the app refuses to boot without them, rather than silently behaving like
  `local`. Every `/api/*` route requires a session cookie or bearer PAT.

`load_auth_config()` reads `AGENT_MONITORING_AUTH_MODE` once, through the same
layered config (`config/local.json` -> env var) `agent_core/cli_config.py`
uses for the LLM engine, and is cached for the lifetime of the process — the
auth dependency in `agent_monitoring/api.py` always consults this cached
value, never re-reads config, and never infers the mode from whether OIDC
settings happen to be present.

The client secret and the session-signing secret resolve through the existing
`agent_core/secrets.py::SecretResolver` (`default_resolver()`), never a new
secret mechanism.
"""

import hashlib
import json
import os
import secrets as _secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

import jwt

from agent_core.secrets import default_resolver

REPO_ROOT = Path(__file__).resolve().parent.parent

SESSION_COOKIE_NAME = "agent_platform_session"
CSRF_COOKIE_NAME = "agent_platform_csrf"
SESSION_TTL_SECONDS = 8 * 3600
API_TOKEN_PREFIX = "agtp_"

# The synthetic identity every request resolves to in `local` mode. `LOCAL_ORG_ID`
# matches the default org migration 0003 always creates (`orgs.id = "local"`,
# the pre-existing `tenant_id` value); `LOCAL_USER_ID` is a `users` row created
# lazily on first use so api_tokens' `user_id` foreign key stays satisfiable even
# in local mode (see `ensure_local_identity`).
LOCAL_ORG_ID = "local"
LOCAL_USER_ID = "local"


class AuthConfigError(RuntimeError):
    """Raised at startup when `hosted` mode is selected without complete OIDC config."""


@dataclass
class AuthConfig:
    mode: str  # "local" | "hosted"
    oidc_issuer: Optional[str] = None
    oidc_client_id: Optional[str] = None
    oidc_client_secret: Optional[str] = None
    session_secret: str = ""


@dataclass
class Identity:
    """What the auth dependency resolves every request to. `auth_source`
    distinguishes how it was resolved so CSRF enforcement (cookie only,
    never bearer/local) and `/api/me` can report accurately."""

    org_id: str
    user_id: Optional[str]
    email: Optional[str]
    auth_source: str  # "local" | "cookie" | "bearer"
    csrf: Optional[str] = None


def _load_layered_config(repo_root: Path) -> dict:
    """Mirrors agent_core/cli_config.py::load_config's config-file resolution
    order, reading the "auth" key instead of "llm"."""
    for path in (repo_root / "config" / "local.json", repo_root / "config" / "config.example.json"):
        if path.is_file():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f).get("auth", {}) or {}
            except Exception:
                pass
    return {}


@lru_cache(maxsize=1)
def load_auth_config() -> AuthConfig:
    """Resolved once per process and cached — the auth dependency always
    consults this cached value rather than re-reading config per request."""
    config_data = _load_layered_config(REPO_ROOT)
    resolver = default_resolver()

    mode = (os.environ.get("AGENT_MONITORING_AUTH_MODE") or config_data.get("mode") or "local").strip().lower()
    if mode not in ("local", "hosted"):
        raise AuthConfigError(f"Unknown AGENT_MONITORING_AUTH_MODE={mode!r} (expected 'local' or 'hosted')")

    oidc_data = config_data.get("oidc", {}) or {}
    oidc_issuer = os.environ.get("AGENT_MONITORING_OIDC_ISSUER") or oidc_data.get("issuer")
    oidc_client_id = os.environ.get("AGENT_MONITORING_OIDC_CLIENT_ID") or oidc_data.get("client_id")
    oidc_client_secret = resolver.resolve("oidc_client_secret", env_var="AGENT_MONITORING_OIDC_CLIENT_SECRET")
    session_secret = resolver.resolve("session_secret", env_var="AGENT_MONITORING_SESSION_SECRET")

    if mode == "hosted":
        missing = [
            name
            for name, value in (
                ("AGENT_MONITORING_OIDC_ISSUER", oidc_issuer),
                ("AGENT_MONITORING_OIDC_CLIENT_ID", oidc_client_id),
                ("AGENT_MONITORING_OIDC_CLIENT_SECRET", oidc_client_secret),
                ("AGENT_MONITORING_SESSION_SECRET", session_secret),
            )
            if not value
        ]
        if missing:
            raise AuthConfigError(
                "AGENT_MONITORING_AUTH_MODE=hosted requires OIDC issuer/client id/client "
                f"secret and a session-signing secret. Missing: {', '.join(missing)}. "
                "Refusing to boot rather than falling back to local mode (ADR 0016/D11)."
            )
        if len(session_secret) < 32:
            raise AuthConfigError(
                "AGENT_MONITORING_SESSION_SECRET is shorter than the 32-byte minimum "
                "recommended for HMAC-SHA256 (RFC 7518 § 3.2) — generate one with e.g. "
                "`openssl rand -base64 32` rather than boot with a weak signing key."
            )
    else:
        # local mode never issues a real session, but generating a per-process
        # placeholder means jwt.encode/decode never see an empty key if exercised.
        session_secret = session_secret or _secrets.token_urlsafe(32)

    return AuthConfig(
        mode=mode,
        oidc_issuer=oidc_issuer,
        oidc_client_id=oidc_client_id,
        oidc_client_secret=oidc_client_secret,
        session_secret=session_secret,
    )


def reset_auth_config_cache() -> None:
    """Test/tooling escape hatch — the auth dependency itself never calls this;
    `load_auth_config` is meant to be read once per process (D11)."""
    load_auth_config.cache_clear()


# --- Session cookie (D9, ADR 0020) ------------------------------------------

def create_session_token(config: AuthConfig, user_id: str, org_id: str, csrf: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "org_id": org_id,
        "csrf": csrf,
        "iat": now,
        "exp": now + timedelta(seconds=SESSION_TTL_SECONDS),
    }
    return jwt.encode(payload, config.session_secret, algorithm="HS256")


def decode_session_token(config: AuthConfig, token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, config.session_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


# --- Bearer PAT (D9, ADR 0020) -----------------------------------------------

def hash_api_token(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def generate_api_token() -> "tuple[str, str, str]":
    """Returns (plaintext, prefix, token_hash). The plaintext is returned to
    the caller exactly once, at mint time; only `prefix`/`token_hash` persist."""
    plaintext = API_TOKEN_PREFIX + _secrets.token_urlsafe(32)
    prefix = plaintext[: len(API_TOKEN_PREFIX) + 8]
    return plaintext, prefix, hash_api_token(plaintext)


def new_csrf_token() -> str:
    return _secrets.token_urlsafe(24)


# --- Local-mode bootstrap ----------------------------------------------------

def ensure_local_identity(conn) -> None:
    """Idempotently ensure the synthetic local user exists and is a member of
    the default org. The default org itself (`id="local"`) is guaranteed to
    exist at Alembic head — migration 0003 creates it unconditionally — so
    only the user row and membership are created here, lazily, the first time
    `local` mode needs to satisfy `api_tokens.user_id`'s foreign key (e.g.
    minting a PAT locally). Every other local-mode request never touches this."""
    from agent_monitoring import db

    if db.get_user(conn, LOCAL_USER_ID) is None:
        db.create_user(conn, LOCAL_USER_ID, email="local@localhost", oidc_subject=None, display_name="Local")
    db.add_org_member(conn, LOCAL_ORG_ID, LOCAL_USER_ID)
