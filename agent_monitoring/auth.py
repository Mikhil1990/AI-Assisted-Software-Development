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
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

import jwt
from cryptography.fernet import Fernet

from agent_core.secrets import default_resolver

REPO_ROOT = Path(__file__).resolve().parent.parent

SESSION_COOKIE_NAME = "agent_platform_session"
CSRF_COOKIE_NAME = "agent_platform_csrf"
SESSION_TTL_SECONDS = 8 * 3600
API_TOKEN_PREFIX = "agtp_"

# Internal service credential (ADR 0191, unit R21) — a platform-owned, per-org bearer
# credential, distinct from a human's PAT. Prefix chosen so logs and prefixes never
# collide with API_TOKEN_PREFIX above.
INTERNAL_CREDENTIAL_PREFIX = "vgi_"
INTERNAL_CREDENTIAL_LIFETIME_SECONDS = 90 * 24 * 3600
INTERNAL_CREDENTIAL_ROTATION_WINDOW_SECONDS = 7 * 24 * 3600


class AuthConfigError(RuntimeError):
    """Raised at startup when the OIDC / session-secret configuration is incomplete."""


@dataclass
class AuthConfig:
    oidc_issuer: str
    oidc_client_id: str
    oidc_client_secret: str
    session_secret: str
    # The founder-link mint gate (unit P8, ADR 0091 VD1) — a static allowlist, not a
    # role or the ADR 0017 platform-admin boundary. Empty by default: nobody can mint
    # until a deployment sets AGENT_MONITORING_FOUNDER_EMAILS, which fails safe.
    founder_emails: frozenset = frozenset()


@dataclass
class Identity:
    """What the auth dependency resolves every request to. `auth_source`
    distinguishes how it was resolved so CSRF enforcement (cookie only,
    never bearer/local) and `/api/me` can report accurately."""

    org_id: Optional[str]
    user_id: Optional[str]
    email: Optional[str]
    auth_source: str  # "cookie" | "bearer" | "internal" (ADR 0191 — never decides, no user)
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

    founder_emails = frozenset(
        e.strip().lower()
        for e in (os.environ.get("AGENT_MONITORING_FOUNDER_EMAILS") or "").split(",")
        if e.strip()
    )

    return AuthConfig(
        oidc_issuer=oidc_issuer,
        oidc_client_id=oidc_client_id,
        oidc_client_secret=oidc_client_secret,
        session_secret=session_secret,
        founder_emails=founder_emails,
    )


def reset_auth_config_cache() -> None:
    """Test/tooling escape hatch — the auth dependency itself never calls this;
    `load_auth_config` is meant to be read once per process (D11)."""
    load_auth_config.cache_clear()


# --- Session cookie (D9, ADR 0020) ------------------------------------------

def create_session_token(config: AuthConfig, user_id: str, org_id: Optional[str], csrf: str) -> str:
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


# --- Cloud-grant delegation capability (unit R14, spec phase-b/32 tasks/02, ADR 0082 §3) --

#: The enterprise hand-off ADR 0082 §3 describes is "measured in days" — cloud access sits
#: with a separate infrastructure team, sometimes behind a change ticket. 14 days covers
#: that cycle without a stale link lingering for weeks. The issuing admin can revoke or
#: re-issue at any time regardless: revocation is a DB read on every request (the `jti`
#: match below), never cached, so the token's own `exp` is only the outer bound.
CLOUD_DELEGATION_TOKEN_TTL_SECONDS = 14 * 24 * 3600
CLOUD_DELEGATION_TOKEN_PURPOSE = "cloud-grant-delegation"


def new_delegation_jti() -> str:
    """The id written to `org_cloud_grants.delegation_jti` and embedded in the token, so a
    re-issue (new jti) or a revoke (cleared jti) kills the previous link at the row."""
    return _secrets.token_urlsafe(16)


def create_cloud_delegation_token(
    config: AuthConfig, org_id: str, cloud: str, jti: str
) -> str:
    """A signed, single-purpose, expiring capability for exactly one `(org, cloud)` grant
    (ADR 0082 §3) — the first capability in the product that is not an org session.

    It authorizes a **closed, exhaustive** list: read this grant, read this grant's
    template (including the ADR 0084 signed URL), submit this grant's paste-back values,
    run this grant's validate. Nothing else — not the org, its members, repos, runs,
    approvals or other grants; not a scope change; not grant deletion.

    Signed with the deployment's session secret (HS256), exactly like the template token:
    unguessable, tamper-evident, not a derivable path. It is **not an OIDC identity and
    not a session** — [ADR 0032](../docs/decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
    keeps the hosted app the sole issuer; this narrows *reach*, not *issuance*. The `jti`
    is matched against `org_cloud_grants.delegation_jti` on every request, so re-issuing
    invalidates the previous link and a revocation takes effect within the same request
    cycle. It carries **no audience**: that is the per-grant isolation control and must
    never sit in a URL (spec Evaluation Criterion 9); the route re-reads it from the row.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": CLOUD_DELEGATION_TOKEN_PURPOSE,
        "org_id": org_id,
        "cloud": cloud,
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(seconds=CLOUD_DELEGATION_TOKEN_TTL_SECONDS),
    }
    return jwt.encode(payload, config.session_secret, algorithm="HS256")


def decode_cloud_delegation_token(config: AuthConfig, token: str) -> Optional[dict]:
    """Claims of a structurally-valid, unexpired, correctly-purposed delegation token,
    else `None` — covering a bad signature, a tampered payload, an expired `exp`, or a
    token minted for another purpose.

    **`None` here is not the whole check.** The caller still matches `jti` against the
    grant row and checks the row's revoked / expiry state — that second half is what makes
    a revocation immediate rather than bounded by the token's `exp`."""
    try:
        claims = jwt.decode(token, config.session_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if claims.get("purpose") != CLOUD_DELEGATION_TOKEN_PURPOSE:
        return None
    return claims


# --- GitHub App install state (unit X1, spec phase-b/38 tasks/03, ADR 0127 §4 + ADR 0128) --

#: A redirect round-trip — choose repositories on GitHub, authorize, come back — not a
#: delegation. Minutes, not days.
GITHUB_INSTALL_STATE_TTL_SECONDS = 15 * 60
GITHUB_INSTALL_STATE_PURPOSE = "github-app-install"


def create_github_install_state(config: AuthConfig, org_id: str, connection_id: str) -> str:
    """The `state` carried through GitHub's install flow, binding the callback to exactly
    one `(org, connection)`. Same primitive as the two cloud tokens above (VD5).

    Claims are the minimum the callback needs: `org_id` (whose admin must be the caller),
    `connection_id` (which row receives the id), `purpose` and `exp`. **No `jti`:** there
    is no row to match it against, and replaying a still-valid state cannot do harm — the
    installation must still be one the caller can see on GitHub (ADR 0128 §1), so a replay
    can only re-write the admin's own id onto their own connection. **No user id:** any
    admin of the bound org may finish the flow; the callback checks that, not who started it.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": GITHUB_INSTALL_STATE_PURPOSE,
        "org_id": org_id,
        "connection_id": connection_id,
        "iat": now,
        "exp": now + timedelta(seconds=GITHUB_INSTALL_STATE_TTL_SECONDS),
    }
    return jwt.encode(payload, config.session_secret, algorithm="HS256")


def decode_github_install_state(config: AuthConfig, token: Optional[str]) -> "tuple[Optional[dict], Optional[str]]":
    """`(claims, None)` for a usable state, else `(None, reason)`.

    Unlike the cloud decoders this names **why** it failed — the callback must refuse a
    missing, expired, wrongly-purposed and forged state each with its own reason
    (spec Review Note 4). PyJWT checks the signature before `exp`, so `state_expired`
    is only ever reported for a token we really issued."""
    if not token:
        return None, "state_missing"
    try:
        claims = jwt.decode(token, config.session_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return None, "state_expired"
    except jwt.PyJWTError:
        return None, "state_invalid"
    if claims.get("purpose") != GITHUB_INSTALL_STATE_PURPOSE:
        return None, "state_wrong_purpose"
    if not claims.get("org_id") or not claims.get("connection_id"):
        return None, "state_invalid"
    return claims, None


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


# --- Internal service credential (ADR 0191, unit R21) ------------------------

def _internal_credential_fernet() -> Fernet:
    key = default_resolver().resolve(
        "internal-credential-encryption-key", env_var="INTERNAL_CREDENTIAL_ENCRYPTION_KEY"
    )
    if not key:
        raise AuthConfigError(
            "INTERNAL_CREDENTIAL_ENCRYPTION_KEY is not set — the hosted worker's internal "
            "admission credential cannot be minted or decrypted without it (ADR 0191 §2)."
        )
    return Fernet(key.encode("utf-8") if isinstance(key, str) else key)


def generate_internal_credential(org_id: str) -> "tuple[str, str, str, str]":
    """Mint a new platform-owned internal credential for `org_id` (ADR 0191 §1-§2).

    Returns `(plaintext, prefix, token_hash, token_encrypted)`. Unlike an external PAT
    (`generate_api_token`, hash-only), the platform must be able to present this
    credential's plaintext again later — `token_encrypted` (Fernet) is what makes that
    possible, at the accepted risk ADR 0191 §2 names."""
    plaintext = INTERNAL_CREDENTIAL_PREFIX + _secrets.token_urlsafe(32)
    prefix = plaintext[: len(INTERNAL_CREDENTIAL_PREFIX) + 8]
    token_hash = hash_api_token(plaintext)
    token_encrypted = _internal_credential_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return plaintext, prefix, token_hash, token_encrypted


def resolve_internal_credential(conn, org_id: str) -> str:
    """The orchestrator's one call at dispatch (ADR 0191 §3-§5): lazy mint (the backfill
    for an org that predates this change) and lazy, proactive rotation (missing, expired,
    or within 7 days of the 90-day expiry) are the same code path — there is no separate
    backfill mechanism. Revokes the old row (if any) **before** inserting the new one, so
    a crash between the two leaves zero live rows (self-heals at the next call) rather
    than two — immediate cutover, no grace window (VD3)."""
    from agent_monitoring import db

    now = datetime.now(timezone.utc)
    existing = db.get_internal_service_credential_by_org(conn, org_id)
    if existing:
        expires_at = datetime.fromisoformat(existing["expires_at"])
        if expires_at - now > timedelta(seconds=INTERNAL_CREDENTIAL_ROTATION_WINDOW_SECONDS):
            return _internal_credential_fernet().decrypt(
                existing["token_encrypted"].encode("utf-8")
            ).decode("utf-8")
        db.revoke_internal_service_credential(conn, existing["id"])

    plaintext, prefix, token_hash, token_encrypted = generate_internal_credential(org_id)
    expires_at_str = (now + timedelta(seconds=INTERNAL_CREDENTIAL_LIFETIME_SECONDS)).isoformat()
    db.create_internal_service_credential(
        conn, str(uuid.uuid4()), org_id, "hosted-worker", token_hash, token_encrypted, prefix, expires_at_str,
    )
    return plaintext


# --- Founder link (unit P8, ADR 0091, spec phase-b/36 tasks/02) -------------

def new_founder_token() -> str:
    """Opaque, CSPRNG-minted, unguessable — never derived from the target email
    (VD2: a predictable token would reopen the same confused-deputy risk an
    email-bound link exists to close)."""
    return _secrets.token_urlsafe(32)
