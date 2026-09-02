"""The OIDC issuer a customer's cloud trusts — unit R12 / spec phase-b/30 `tasks/01`
([ADR 0078](../docs/decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) §1).

A customer federates read-only access to their cloud by creating a trust relationship in
their *own* account against this issuer. We then mint a short-lived assertion per call and
exchange it at their cloud's STS. Nothing long-lived is held on either side.

**AWS and GCP only.** The Azure leg does not use this issuer at all — it federates through
a user-assigned managed identity in our own tenant
([ADR 0080](../docs/decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)),
whose federated identity credential takes Entra's own issuer and the fixed audience
`api://AzureADTokenExchange`. No token is ever minted here for an azure grant.

Two properties this module exists to protect, both of which fail in production while
passing every test if they are got wrong (spec Review Notes 2 and 3):

- **The discovery and JWKS documents are public.** AWS STS and GCP STS fetch them
  anonymously, from outside, at exchange time. `agent_monitoring/api.py` mounts them with
  no auth dependency; this module produces their content and nothing else.
- **Rotation overlaps.** More than one key is publishable at once. `AGENT_CLOUD_ISSUER_KIDS`
  is an ordered list: the **first** is the active signing key, *all* of them are published.
  So the safe rotation is three deploys — append the new kid (published, not yet signing),
  move it to the front (signing, old one still published and still verifying its
  outstanding tokens), then drop the old one once those have expired. Rotating in one step
  breaks every connected customer at once, and the failure surfaces at their STS rather
  than in our logs.

Keys are resolved through `agent_core/secrets.py::SecretResolver` like every other
credential in the tree (env var first, then the org's managed store). **A key is never
generated at request time** — an issuer that mints its own key on a cold start silently
invalidates every trust a customer has already created.
"""

import base64
import json
import logging
import os
import secrets as _secrets
import time
import uuid
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger(__name__)

#: Ordered signing-key ids. First = the key we sign with; all = the keys we publish.
KIDS_ENV_VAR = "AGENT_CLOUD_ISSUER_KIDS"
#: The issuer URL customers' clouds are pointed at, e.g. `https://app.vyomgrid.com`.
ISSUER_URL_ENV_VAR = "AGENT_CLOUD_ISSUER_URL"

SIGNING_ALG = "RS256"

DISCOVERY_PATH = "/.well-known/openid-configuration"
JWKS_PATH = "/.well-known/jwks.json"

#: Assertions are handed straight to a cloud STS and exchanged immediately. Minutes, not
#: hours — the exchanged cloud credential (up to an hour) is the thing with a real
#: lifetime, not this.
DEFAULT_TOKEN_LIFETIME_SECONDS = 600


class CloudIssuerError(RuntimeError):
    """The issuer is asked to sign but has no usable signing key. Raised with a message
    naming what to configure, so a misconfigured deployment fails legibly here rather than
    as an opaque `InvalidIdentityToken` from a customer's STS."""


@dataclass(frozen=True)
class SigningKey:
    kid: str
    private_pem: str


def _secret_name_for(kid: str) -> str:
    return f"cloud-issuer-key-{kid}"


def _env_var_for(kid: str) -> str:
    """`k1` → `AGENT_CLOUD_ISSUER_KEY_K1`. Non-alphanumerics become underscores so a kid
    with a dash or a date in it still maps to a legal env var name."""
    safe = "".join(c if c.isalnum() else "_" for c in kid).upper()
    return f"AGENT_CLOUD_ISSUER_KEY_{safe}"


def configured_kids() -> List[str]:
    """The ordered kid list, or `[]` when the issuer is not configured. Order is the
    rotation contract: index 0 signs, every entry is published."""
    raw = os.environ.get(KIDS_ENV_VAR) or ""
    return [k.strip() for k in raw.split(",") if k.strip()]


def issuer_url(default: Optional[str] = None) -> Optional[str]:
    """The `iss` value. Configured explicitly, because it is baked into the trust the
    customer created in their own console and must not drift with a request's Host header.
    `default` lets a caller supply the request's own base URL when nothing is configured."""
    return (os.environ.get(ISSUER_URL_ENV_VAR) or "").strip().rstrip("/") or default


def load_signing_keys(tenant_env=None) -> List[SigningKey]:
    """Every configured key, in publish order. A kid whose PEM cannot be resolved is
    skipped with a warning rather than raising — one unresolvable key must not take the
    JWKS document (and therefore every other customer's exchange) down with it."""
    from agent_core.secrets import default_resolver

    resolver = default_resolver()
    keys: List[SigningKey] = []
    for kid in configured_kids():
        pem = resolver.resolve(_secret_name_for(kid), env_var=_env_var_for(kid), tenant_env=tenant_env)
        if not pem:
            logger.warning(
                "Cloud issuer key '%s' is listed in %s but its PEM could not be resolved "
                "(env %s, or secret '%s' in the store) — skipping it.",
                kid, KIDS_ENV_VAR, _env_var_for(kid), _secret_name_for(kid),
            )
            continue
        keys.append(SigningKey(kid=kid, private_pem=pem))
    return keys


def active_signing_key(tenant_env=None) -> SigningKey:
    """The key we sign with — the first resolvable entry. Raises rather than falling back
    to generating one (see the module docstring)."""
    keys = load_signing_keys(tenant_env=tenant_env)
    if not keys:
        raise CloudIssuerError(
            "No cloud-issuer signing key is configured — set "
            f"{KIDS_ENV_VAR} to an ordered list of key ids and provide each key's PEM "
            f"(env {_env_var_for('<kid>')}, or secret '{_secret_name_for('<kid>')}' in the "
            "org's secret store). Keys are never generated at request time."
        )
    return keys[0]


def _b64u(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _public_jwk(key: SigningKey) -> Optional[dict]:
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    try:
        private = load_pem_private_key(key.private_pem.encode("utf-8"), password=None)
    except Exception as exc:  # noqa: BLE001 — a bad PEM must not take the whole JWKS down
        logger.warning("Cloud issuer key '%s' could not be parsed: %s", key.kid, exc)
        return None
    if not isinstance(private, rsa.RSAPrivateKey):
        logger.warning("Cloud issuer key '%s' is not RSA; only %s is published.", key.kid, SIGNING_ALG)
        return None
    numbers = private.public_key().public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": SIGNING_ALG,
        "kid": key.kid,
        "n": _b64u(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": _b64u(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")),
    }


def jwks_document(tenant_env=None) -> dict:
    """The public JWKS. **Every** configured key appears, not just the signing one — that
    is the whole of the overlap property (Review Note 3). `{"keys": []}` when the issuer is
    not configured: a 200 with nothing to offer is honest, and a 500 on an unauthenticated
    public route is not."""
    return {"keys": [jwk for jwk in (_public_jwk(k) for k in load_signing_keys(tenant_env)) if jwk]}


def discovery_document(issuer: Optional[str] = None) -> dict:
    """The OIDC discovery document. It advertises what is true and nothing else — this
    issuer mints assertions for cloud STS exchanges; it has no authorization endpoint, no
    userinfo, and no interactive flow, so none are claimed."""
    iss = (issuer or issuer_url() or "").rstrip("/")
    return {
        "issuer": iss,
        "jwks_uri": f"{iss}{JWKS_PATH}",
        "id_token_signing_alg_values_supported": [SIGNING_ALG],
        "response_types_supported": ["id_token"],
        "subject_types_supported": ["public"],
        "claims_supported": ["iss", "sub", "aud", "iat", "exp", "jti"],
    }


def subject_for_org(org_id: str) -> str:
    """The `sub` a customer's trust policy conditions on. `org:<org_id>` — AWS role trust
    policies can condition only on `aud`, `sub` and `amr`, which is why ADR 0078 §1 chose
    an issuer we control over Auth0's `<client_id>@clients`."""
    return f"org:{org_id}"


def mint_grant_assertion(
    org_id: str,
    audience: str,
    *,
    lifetime_seconds: int = DEFAULT_TOKEN_LIFETIME_SECONDS,
    tenant_env=None,
    issuer: Optional[str] = None,
) -> str:
    """One short-lived signed assertion for one grant, to be exchanged immediately at a
    cloud STS by `tasks/02`'s `resolve_cloud_credential`.

    **Not a route.** Nothing outside the platform ever asks us for one of these; there is
    no endpoint that emits one, deliberately.

    `audience` is the grant's own opaque, server-minted value — never `org_id` or anything
    else guessable (VD6). Azure grants have no audience (VD6a) and never reach here.
    """
    import jwt  # PyJWT[crypto] is a core dependency

    if not audience:
        raise CloudIssuerError(
            "Cannot mint an assertion for a grant with no audience. Azure grants carry "
            "none by design (VD6a, ADR 0080 §3) and do not use this issuer — the Azure "
            "leg federates through a managed identity in our own tenant."
        )
    iss = issuer or issuer_url()
    if not iss:
        raise CloudIssuerError(
            f"No issuer URL is configured — set {ISSUER_URL_ENV_VAR} to the public base "
            "URL a customer's cloud trusts (it is baked into the trust they created and "
            "must not drift with a request's Host header)."
        )
    key = active_signing_key(tenant_env=tenant_env)
    now = int(time.time())
    claims = {
        "iss": iss.rstrip("/"),
        "sub": subject_for_org(org_id),
        "aud": audience,
        "iat": now,
        "exp": now + int(lifetime_seconds),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, key.private_pem, algorithm=SIGNING_ALG, headers={"kid": key.kid})


# --- Opaque per-grant identifiers (VD6) --------------------------------------------

#: Enough entropy that guessing is not a threat model. Hex, so it is safe in an AWS trust
#: policy condition, a GCP attribute mapping, and a URL alike.
_OPAQUE_BYTES = 24


def mint_opaque_identifier(prefix: str = "") -> str:
    """A CSPRNG-derived audience or external id. **Never** derived from `org_id`, an org
    slug, a timestamp, or anything else guessable — a predictable external id reopens the
    confused-deputy problem the value exists to close (VD6)."""
    value = _secrets.token_hex(_OPAQUE_BYTES)
    return f"{prefix}{value}" if prefix else value


def decode_without_verification(token: str) -> dict:
    """Claims of a minted assertion, for tests and for logging what we sent. Verification
    is a cloud STS's job, against the published JWKS — never ours."""
    payload = token.split(".")[1]
    padded = payload + "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))
