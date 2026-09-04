"""Per-cloud *input* to the deterministic failure classifier.

Split out of the former single-file `agent_core/cloud_credentials.py`. This module is a
leaf: it imports no per-cloud module, so `aws`/`gcp`/`azure` can all depend on it without
a cycle. `gcp_service_disabled_remediation` deliberately lives in `gcp.py` instead — it
reads the GCP scope/API tables, and importing them here would close that cycle.
"""

from typing import Dict

from agent_core.cloud_credentials.types import _int_or_none

# --- Failure classification input (unit R13, spec phase-b/31 tasks/02, ADR 0081 §3) ----
#
# The deterministic classifier lives in `agent_core/connector_failures.py` and names no
# cloud. This section is only the per-cloud *input* to it: the code tables it dispatches
# on, and three adapters that turn whatever exception shape an SDK raised into the generic
# `FailureObservation`. No classification branching lives in `validate_*_grant` — each
# validator calls `classify_<cloud>_failure(operation, exc)` at its existing failure sites
# and records the class alongside the provider's unedited text (Step 3, Step 4).

from agent_core import connector_failures as _failures
from agent_core.connector_failures import FailureClass as _FC
from agent_core.connector_failures import FailureObservation as _Obs

#: AWS — botocore `ClientError.response["Error"]["Code"]`, or an STS/IAM error code. Matched
#: case-insensitively and exactly before any message text.
_AWS_FAILURE_CODES: Dict[str, "_FC"] = {
    "accessdenied": _FC.PERMISSION_DENIED,
    "accessdeniedexception": _FC.PERMISSION_DENIED,
    "idprejectedclaim": _FC.PERMISSION_DENIED,
    "unauthorizedoperation": _FC.PERMISSION_DENIED,
    # The web-identity token could not be validated — most often the IAM OIDC provider is
    # not visible to STS yet (ADR 0081 §3 `not_propagated`; ~45–90s per Review Note 9).
    "invalididentitytoken": _FC.NOT_PROPAGATED,
    "idpcommunicationerror": _FC.NOT_PROPAGATED,
    "nosuchentity": _FC.PRINCIPAL_NOT_FOUND,
    "alreadyexistsexception": _FC.RESOURCE_CONFLICT,
    "entityalreadyexists": _FC.RESOURCE_CONFLICT,
    "validationerror": _FC.INPUT_INVALID,
    "invalidparametervalue": _FC.INPUT_INVALID,
    "malformedpolicydocument": _FC.INPUT_INVALID,
}
_AWS_FAILURE_TEXT = [
    # observed 2026-09-03 (AWS field record F5 / §3.4): STS during the propagation window
    # returns AccessDenied "Not authorized to perform sts:AssumeRoleWithWebIdentity" — but
    # so does a genuinely broken trust policy, so text alone is read as permission_denied
    # (the safe reading) and the panel's "try again" copy covers the propagation case.
    (r"is not authorized to perform", _FC.PERMISSION_DENIED),
    # observed: this module's own VD5(d) warning prose, so an over-grant surfaced as a
    # warning string still classifies as over_privileged (Step 5, Review Note 2).
    (r"grants data-plane reads across every service", _FC.OVER_PRIVILEGED),
    (r"already exists", _FC.RESOURCE_CONFLICT),
]

#: GCP — the `reason` field of a Google API error (`google.api_core` `ErrorInfo`, or the
#: `error.status` / `error.details[].reason` of a REST body). This is the pair the whole
#: task turns on: `SERVICE_DISABLED` and `PERMISSION_DENIED` are the **same** HTTP 403 and
#: must classify differently (ADR 0081 §5, GCP field report §4.2 / §6.5).
_GCP_FAILURE_CODES: Dict[str, "_FC"] = {
    "service_disabled": _FC.SERVICE_DISABLED,
    "permission_denied": _FC.PERMISSION_DENIED,
    "iam_permission_denied": _FC.PERMISSION_DENIED,
    "forbidden": _FC.PERMISSION_DENIED,
    "not_found": _FC.PRINCIPAL_NOT_FOUND,
    "already_exists": _FC.RESOURCE_CONFLICT,
    "alreadyexists": _FC.RESOURCE_CONFLICT,
    "failed_precondition": _FC.NOT_PROPAGATED,
    "invalid_argument": _FC.INPUT_INVALID,
}
_GCP_FAILURE_TEXT = [
    # observed 2026-09-03 (GCP field report §2.5 exchange failure, and §2.6 control [5]):
    # "IAM Service Account Credentials API has not been used in project 542514671937
    #  before or it is disabled." — a SERVICE_DISABLED with no structured reason on the
    # google.auth RefreshError path.
    (r"has not been used in project .* before or it is disabled", _FC.SERVICE_DISABLED),
    (r"\bit is disabled\b", _FC.SERVICE_DISABLED),
    # observed (GCP field report §2.6 control [4]): "Permission denied for all log views"
    # / status "PERMISSION_DENIED".
    (r"permission denied", _FC.PERMISSION_DENIED),
    (r"the service account .* does not exist", _FC.PRINCIPAL_NOT_FOUND),
]

#: Azure — an ARM error `code`, or an Entra `AADSTS` code from the token exchange.
_AZURE_FAILURE_CODES: Dict[str, "_FC"] = {
    "authorizationfailed": _FC.PERMISSION_DENIED,
    "invalidauthenticationtoken": _FC.NOT_PROPAGATED,
    "invalidauthenticationtokentenant": _FC.NOT_PROPAGATED,
    "subscriptionnotfound": _FC.INPUT_INVALID,
    "resourcegroupnotfound": _FC.INPUT_INVALID,
    "roleassignmentexists": _FC.RESOURCE_CONFLICT,
    "roledefinitiondoesnotexist": _FC.INPUT_INVALID,
    "principalnotfound": _FC.PRINCIPAL_NOT_FOUND,
}
_AZURE_FAILURE_TEXT = [
    # observed (Azure field report §2.2): AADSTS1003031 on /adminconsent for a
    # permission-free app — the app has no service principal in the tenant yet.
    (r"aadsts700016", _FC.PRINCIPAL_NOT_FOUND),
    (r"aadsts50020|aadsts90002", _FC.PRINCIPAL_NOT_FOUND),
    # observed (Azure field report §2.7): a fresh role assignment takes ~45–90s to be
    # honoured — until then ARM answers as if the principal has no access.
    (r"does not have authorization to perform action", _FC.PERMISSION_DENIED),
    (r"consent", _FC.PERMISSION_DENIED),
]

_failures.register_provider_failures("aws", codes=_AWS_FAILURE_CODES, text_patterns=_AWS_FAILURE_TEXT)
_failures.register_provider_failures("gcp", codes=_GCP_FAILURE_CODES, text_patterns=_GCP_FAILURE_TEXT)
_failures.register_provider_failures(
    "azure", codes=_AZURE_FAILURE_CODES, text_patterns=_AZURE_FAILURE_TEXT
)


def _unwrap(exc: BaseException) -> BaseException:
    """The deepest `__cause__` — the adapters raise `CloudCredentialError(...) from exc`,
    so the SDK's own exception (and its structured fields) is one or two frames down."""
    original = exc
    seen = {id(exc)}
    while getattr(original, "__cause__", None) is not None and id(original.__cause__) not in seen:
        original = original.__cause__
        seen.add(id(original))
    return original


def _json_body(obj) -> dict:
    """The JSON error body hanging off a `requests.Response`, an `HTTPResponseError`, or a
    `urllib` `HTTPError` — `{}` when there is none to be had."""
    import json as _json

    response = getattr(obj, "response", None)
    for candidate in (response, obj):
        if candidate is None:
            continue
        getter = getattr(candidate, "json", None)
        if callable(getter):
            try:
                parsed = getter()
                if isinstance(parsed, dict):
                    return parsed
            except Exception:  # noqa: BLE001 — a non-JSON body is just "no structure"
                pass
        reader = getattr(candidate, "read", None)
        if callable(reader):
            try:
                return _json.loads(reader().decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                pass
    return {}


def _observe_aws_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    response = getattr(original, "response", None) or {}
    error = response.get("Error", {}) if isinstance(response, dict) else {}
    meta = response.get("ResponseMetadata", {}) if isinstance(response, dict) else {}
    return _Obs(
        provider="aws",
        operation=operation,
        provider_code=str(error.get("Code") or getattr(original, "code", "") or ""),
        http_status=_int_or_none(meta.get("HTTPStatusCode")),
        message=str(error.get("Message") or getattr(original, "message", "") or exc),
    )


def _observe_gcp_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    code = str(getattr(original, "reason", "") or "")
    metadata: Dict[str, str] = {}
    # google.api_core errors expose ErrorInfo entries via `.details` / `.errors`.
    for detail in list(getattr(original, "details", []) or []) + list(getattr(original, "errors", []) or []):
        reason = getattr(detail, "reason", None)
        if not reason and isinstance(detail, dict):
            reason = detail.get("reason")
            metadata.update({k: str(v) for k, v in (detail.get("metadata") or {}).items()})
        if reason:
            code = str(reason)
    body_error = _json_body(original).get("error", {})
    if not code:
        code = str(body_error.get("status") or "")
        for detail in body_error.get("details", []) or []:
            if isinstance(detail, dict) and detail.get("reason"):
                code = str(detail["reason"])
                metadata.update({k: str(v) for k, v in (detail.get("metadata") or {}).items()})
    http_status = _int_or_none(
        getattr(getattr(original, "response", None), "status_code", None)
        or getattr(original, "code", None)
        or body_error.get("code")
    )
    return _Obs(
        provider="gcp",
        operation=operation,
        provider_code=code,
        http_status=http_status,
        message=str(getattr(original, "message", "") or body_error.get("message") or original or exc),
        metadata=metadata,
    )


def _observe_azure_failure(operation: str, exc: BaseException) -> "_Obs":
    original = _unwrap(exc)
    code = ""
    error_obj = getattr(original, "error", None)
    if error_obj is not None:
        code = str(getattr(error_obj, "code", "") or "")
    body_error = _json_body(original).get("error", {})
    if not code:
        code = str(body_error.get("code") or "")
    http_status = _int_or_none(
        getattr(original, "status_code", None)
        or getattr(original, "code", None) if isinstance(getattr(original, "code", None), int) else None
    )
    message = str(
        getattr(original, "message", "") or body_error.get("message") or original or exc
    )
    return _Obs(provider="azure", operation=operation, provider_code=code, http_status=http_status, message=message)


_FAILURE_OBSERVERS = {
    "aws": _observe_aws_failure,
    "gcp": _observe_gcp_failure,
    "azure": _observe_azure_failure,
}


def classify_cloud_failure(cloud: str, operation: str, exc: BaseException) -> str:
    """The class (a `FailureClass` string value) for one failed exchange or read.

    `validate_*_grant` calls this at each failure site; the per-cloud branch here is
    *observation building*, not classification — the single classifier in
    `connector_failures` does the mapping, from the per-cloud tables registered above.
    A missing optional SDK never reaches here: the validators re-raise `ImportError`
    structurally so it becomes `check_failed`, not a connector class (ADR 0081 §2)."""
    observer = _FAILURE_OBSERVERS.get(cloud)
    if observer is None:
        return _FC.UNCLASSIFIED.value
    return _failures.classify(observer(operation, exc)).value
