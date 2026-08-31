"""Secret-reference shape validation, generalized for `product_profile_answers`
(unit D6, tasks/01 Step 5) from `api.py::_validate_binding_reference` (unit P7,
ADR 0015 / ADR 0065 §4): a `secret_ref` value is a pointer into a secret store, never a
credential. Importable by the DB layer without a dependency on `api.py`.
"""

from __future__ import annotations

import re

from fastapi import HTTPException

_GCP_PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_KNOWN_REFERENCE_PREFIXES = (
    "https://",
    "arn:aws:secretsmanager:",
    "vault:",
    "secret:",
    "projects/",
)


def is_known_reference_shape(value: str) -> bool:
    v = value.strip()
    if v.startswith(_KNOWN_REFERENCE_PREFIXES):
        return True
    return bool(_GCP_PROJECT_RE.match(v))


def reject_if_credential_shaped(field_key: str, value: str) -> None:
    """Raise `HTTPException(422)` — same exception type and message class as
    `api.py::_validate_binding_reference` — when `value` looks like a raw credential
    rather than a secret-store reference."""
    if is_known_reference_shape(value):
        return
    raise HTTPException(
        status_code=422,
        detail=(
            f"{field_key} must be a secret-store reference "
            "(a Key Vault URI, a Secrets Manager ARN, a GCP project id, or a vault/secret "
            "path) — not a credential value (ADR 0015)."
        ),
    )
