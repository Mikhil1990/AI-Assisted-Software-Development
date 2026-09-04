"""Auth boundary for the Agent Monitoring API.

There is exactly one posture: every `/api/*` request authenticates through the
hosted identity boundary ([ADR 0032](../docs/decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)).
The former `AGENT_MONITORING_AUTH_MODE=local` no-login path — where every request
silently resolved a synthetic identity in a pre-existing default org — was retired
outright (phase-b/12, VD1). It was **not** renamed: there is no configuration value
that serves `/api/*` without a credential. Tests inject a synthetic `Identity`
through `app.dependency_overrides`, which is test scaffolding, not a runtime mode.

OIDC issuer/client id/client secret and a session-signing secret are required at
process start — the app refuses to boot without them rather than serving
unauthenticated. `load_auth_config()` reads them once, through the same layered
config (`config/local.json` -> env var) `agent_core/cli_config.py` uses for the
LLM engine, and is cached for the lifetime of the process.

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


class AuthConfigError(RuntimeError):
    """Raised at startup when the OIDC / session-secret configuration is incomplete."""


@dataclass
class AuthConfig:
    oidc_issuer: str
    oidc_client_id: str
    oidc_client_secret: str
    session_secret: str


@dataclass
class Identity:
    """What the auth dependency resolves every request to. `auth_source`
    distinguishes how it was resolved so CSRF enforcement (cookie only,
    never bearer/local) and `/api/me` can report accurately."""

    org_id: str
    user_id: Optional[str]
    email: Optional[str]
    auth_source: str  # "cookie" | "bearer"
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

    oidc_data = config_data.get("oidc", {}) or {}
    oidc_issuer = os.environ.get("AGENT_MONITORING_OIDC_ISSUER") or oidc_data.get("issuer")
    oidc_client_id = os.environ.get("AGENT_MONITORING_OIDC_CLIENT_ID") or oidc_data.get("client_id")
    oidc_client_secret = resolver.resolve("oidc_client_secret", env_var="AGENT_MONITORING_OIDC_CLIENT_SECRET")
    session_secret = resolver.resolve("session_secret", env_var="AGENT_MONITORING_SESSION_SECRET")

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
            "The monitoring API authenticates every /api/* request through the hosted "
            "identity boundary (ADR 0032). It requires an OIDC issuer/client id/client "
            f"secret and a session-signing secret. Missing: {', '.join(missing)}. "
            "Refusing to boot rather than serving unauthenticated."
        )
    if len(session_secret) < 32:
        raise AuthConfigError(
            "AGENT_MONITORING_SESSION_SECRET is shorter than the 32-byte minimum "
            "recommended for HMAC-SHA256 (RFC 7518 § 3.2) — generate one with e.g. "
            "`openssl rand -base64 32` rather than boot with a weak signing key."
        )

    return AuthConfig(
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


# --- Cloud-grant template link (unit R13, spec phase-b/31 tasks/03, ADR 0084 §3) --------

#: Long enough to sign in to a cloud console and start a stack; short enough that a stale
#: link left in a browser history or a CloudFormation fetch log cannot be replayed later.
CLOUD_TEMPLATE_TOKEN_TTL_SECONDS = 30 * 60
CLOUD_TEMPLATE_TOKEN_PURPOSE = "cloud-grant-template"


def create_cloud_template_token(config: AuthConfig, org_id: str, cloud: str) -> str:
    """A short-lived bearer for exactly one grant's connect artifact (ADR 0084 §3).

    Signed with the deployment's session secret (HS256): unguessable, tamper-evident, and
    not a derivable path. A `purpose` claim scopes it to the template route and nothing
    else — it is not a session and grants no other capability. It deliberately carries
    **no audience**: that value is the per-grant isolation control and must not sit in a
    URL (spec Evaluation Criterion 8); the route re-reads it from the grant row when it
    renders. Re-issuing is just minting another one — the grant, its `audience` and its
    `external_id` are untouched (ADR 0082 §1).
    """
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": CLOUD_TEMPLATE_TOKEN_PURPOSE,
        "org_id": org_id,
        "cloud": cloud,
        "iat": now,
        "exp": now + timedelta(seconds=CLOUD_TEMPLATE_TOKEN_TTL_SECONDS),
    }
    return jwt.encode(payload, config.session_secret, algorithm="HS256")


def decode_cloud_template_token(config: AuthConfig, token: str) -> Optional[dict]:
    """Claims of a valid, unexpired, correctly-purposed template token, else `None`.

    `None` covers every rejection the route turns into one `403`: a bad signature, a
    tampered payload, an expired `exp`, or a token minted for some other purpose."""
    try:
        claims = jwt.decode(token, config.session_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if claims.get("purpose") != CLOUD_TEMPLATE_TOKEN_PURPOSE:
        return None
    return claims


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
