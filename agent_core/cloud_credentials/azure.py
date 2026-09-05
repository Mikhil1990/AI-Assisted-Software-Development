"""Azure: the role tables, the consent artifact, the adapter and the validator.

Split out of the former single-file `agent_core/cloud_credentials.py` (ADR 0080).
Read-only by construction — see `tests/agent_core/test_cloud_query_readonly.py`.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from agent_core import connector_failures as _failures
from agent_core.cloud_credentials.classify import classify_cloud_failure
from agent_core.connector_failures import FailureClass as _FC
from agent_core.cloud_credentials.types import (
    CloudCredential,
    CloudCredentialError,
    _AdapterContext,
    _as_list,
    _grant_id,
    _int_or_none,
)

logger = logging.getLogger(__name__)


#: The **closed** Azure role list, one entry per feature scope (ADR 0078 §5). Azure's
#: built-in `Reader` is `*/read` at whatever scope it is assigned, so least privilege on
#: this cloud is expressed in the **scope**, not the role name — which is why the template
#: never emits a subscription scope when a resource group is what the reads need, and why
#: the validator checks the scope string rather than only the role (Review Note 6, VD5(d)).
#: There is no `pipeline_read` row: Azure Pipelines is ADO + a PAT and is not on this plane
#: (ADR 0078 §5, Review Note 7).
AZURE_SCOPE_ROLES: Dict[str, tuple] = {
    # agent_core/integrations/azure_resource_query.py -> resources.list_by_resource_group
    "infra_read": ("Reader",),
    # agent_core/integrations/observability/azure_monitor.py -> query_workspace
    "observability_read": ("Log Analytics Reader",),
}

#: Roles that can change the customer's cloud. Their presence is reported **prominently**,
#: not merely warned about: the whole read-and-propose boundary (ADR 0057, ADR 0078 §7)
#: rests on our principal being unable to apply anything, so a grant that quietly carries
#: `Contributor` has voided the guarantee the product makes. The grant still activates —
#: the customer's own IAM is the authority (VD5(d)) — but the admin is told plainly.
AZURE_WRITE_CAPABLE_ROLES = ("Contributor", "Owner", "User Access Administrator")

#: `Reader` at subscription scope is over-broad rather than write-capable: it reads every
#: resource group in the subscription when the platform calls one. A warning that still
#: activates, exactly like AWS's `ReadOnlyAccess` (VD5(d)).
AZURE_OVERBROAD_SCOPE_HINT = "/resourceGroups/"

#: Fixed by Entra and not ours to choose (ADR 0080 §2): a managed-identity federated
#: credential accepts exactly one of three audiences, and this is the global-cloud value.
#: Wildcards are rejected in every FIC field, which is why an azure grant carries no
#: per-org claim and stores NULL for `audience` (VD6a).
AZURE_TOKEN_EXCHANGE_AUDIENCE = "api://AzureADTokenExchange"
AZURE_TOKEN_EXCHANGE_SCOPE = AZURE_TOKEN_EXCHANGE_AUDIENCE + "/.default"

#: The two resources a granted scope reads against.
AZURE_ARM_SCOPE = "https://management.azure.com/.default"
AZURE_ARM_BASE = "https://management.azure.com"
AZURE_LOGS_SCOPE = "https://api.loganalytics.io/.default"

#: Both are **references, not secrets** (ADR 0080 §*Consequences*): a client id identifies
#: an app, it does not authenticate as one. They are env bindings rather than grant columns
#: because they are ours and org-independent — one managed identity and one multi-tenant
#: app registration serve every customer, so the 20-FIC cap is never approached.
AZURE_GRANT_UAMI_CLIENT_ID_ENV = "AGENT_AZURE_GRANT_UAMI_CLIENT_ID"
AZURE_GRANT_APP_CLIENT_ID_ENV = "AGENT_AZURE_GRANT_APP_CLIENT_ID"

#: An Entra app-only token lives an hour.
AZURE_TOKEN_LIFETIME_SECONDS = 3600


def azure_grant_scope(grant: dict) -> str:
    """The ARM scope this grant's `infra_read` runs against, or `""` if the admin has not
    pasted the subscription and resource group back yet.

    Always a **resource group** scope. There is deliberately no subscription-scope branch
    here: if one existed, a half-configured grant would silently widen to the whole
    subscription, which is the exact outcome Review Note 6 exists to prevent."""
    subscription = (grant.get("azure_subscription_id") or "").strip()
    resource_group = (grant.get("azure_resource_group") or "").strip()
    if not subscription or not resource_group:
        return ""
    return f"/subscriptions/{subscription}/resourceGroups/{resource_group}"


def azure_role_assignments(feature_scopes) -> List[str]:
    """The role names the granted scopes need, de-duplicated and ordered. Never `Owner`,
    never `Contributor`, and never `Reader` at subscription scope — see `AZURE_SCOPE_ROLES`."""
    out: List[str] = []
    for scope in _as_list(feature_scopes):
        for role in AZURE_SCOPE_ROLES.get(scope, ()):
            if role not in out:
                out.append(role)
    return out


def _azure_managed_identity_assertion(uami_client_id: str):
    """A callable returning a fresh managed-identity token for the token-exchange audience.

    Called once eagerly by the adapter — so the off-Azure-compute case surfaces as `None`
    at resolve time rather than as an opaque failure three frames later inside an SDK — and
    then again by `ClientAssertionCredential` whenever it needs to refresh."""
    from azure.identity import ManagedIdentityCredential

    identity = ManagedIdentityCredential(client_id=uami_client_id)

    def _assertion() -> str:
        return identity.get_token(AZURE_TOKEN_EXCHANGE_SCOPE).token

    return _assertion


def _azure_adapter(ctx: _AdapterContext) -> Optional[CloudCredential]:
    """A multi-tenant Entra app authenticating with a **managed-identity assertion**, for an
    app-only token in the customer's tenant (ADR 0080 §2). Our own OIDC issuer has no part
    in this exchange — it serves AWS and GCP only, and was rejected here as unattested
    rather than as broken (ADR 0080 §5).

    Three `None` cases, all supported and none an error (Review Note 4, ADR 0080 §4):
    this deployment carries no Azure grant bindings, or no managed identity is reachable
    (a laptop, CI, or any non-Azure host), or the identity is configured but refuses a
    token. Every one of them logs a reason and falls through to the existing
    `ClientSecretCredential` path — an org may hold an `active` azure grant on a `local`
    runtime and that combination must keep working.
    """
    import os

    grant = ctx.grant
    customer_tenant = (grant.get("azure_tenant_id") or "").strip()
    if not customer_tenant:
        raise CloudCredentialError(
            "This org has an active Azure cloud grant but it is half-configured — no "
            "directory (tenant) ID has been pasted back. Finish connecting it in "
            "Settings -> Connect cloud, or delete the grant to fall back to the secret store."
        )

    uami_client_id = (os.environ.get(AZURE_GRANT_UAMI_CLIENT_ID_ENV) or "").strip()
    app_client_id = (os.environ.get(AZURE_GRANT_APP_CLIENT_ID_ENV) or "").strip()
    if not uami_client_id or not app_client_id:
        logger.info(
            "Org %s has an active azure cloud grant, but this deployment has no Azure "
            "federated bindings (%s / %s are unset) — falling back to the existing "
            "credential path. This is expected off Azure compute (ADR 0080 §4).",
            ctx.org_id, AZURE_GRANT_UAMI_CLIENT_ID_ENV, AZURE_GRANT_APP_CLIENT_ID_ENV,
        )
        return None

    try:
        from azure.identity import ClientAssertionCredential
    except ImportError as exc:
        raise ImportError(
            "azure-identity isn't installed — run `uv sync --extra azure-mgmt`"
        ) from exc

    # Eager, so "no managed identity here" is a clean `None` rather than a late SDK error.
    try:
        assertion = _azure_managed_identity_assertion(uami_client_id)
        assertion()
    except Exception as exc:  # noqa: BLE001 — every SDK error shape means the same thing
        logger.info(
            "Org %s has an active azure cloud grant, but no managed-identity token could "
            "be obtained here (%s) — falling back to the existing credential path. A "
            "managed-identity token is unobtainable off Azure compute (ADR 0080 §4).",
            ctx.org_id, exc,
        )
        return None

    credential = ClientAssertionCredential(customer_tenant, app_client_id, assertion)
    try:
        token = credential.get_token(AZURE_ARM_SCOPE)
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever Entra raised
        raise CloudCredentialError(
            f"The Azure cloud grant for this org could not be exercised: {exc}. Check that "
            f"a Global Admin in tenant {customer_tenant} has consented to this platform's "
            "application (the enterprise application must exist in their tenant), and that "
            "the consent has not been revoked."
        ) from exc

    expiry = datetime.fromtimestamp(getattr(token, "expires_on", 0) or 0, tz=timezone.utc)
    if expiry <= datetime.now(timezone.utc):
        expiry = datetime.now(timezone.utc) + timedelta(seconds=AZURE_TOKEN_LIFETIME_SECONDS)
    return CloudCredential(
        cloud="azure",
        grant_id=_grant_id(ctx.org_id, "azure"),
        # The `TokenCredential` itself: both Azure call sites already accept one, so
        # neither changes shape (ADR 0080 §2).
        credential=credential,
        expires_at=expiry,
    )


# --- The Azure consent artifact (VD2, ADR 0080) -----------------------------------------


AZURE_SUBSCRIPTION_PLACEHOLDER = "YOUR_SUBSCRIPTION_ID"
AZURE_RESOURCE_GROUP_PLACEHOLDER = "YOUR_RESOURCE_GROUP"
AZURE_WORKSPACE_PLACEHOLDER = "YOUR_LOG_ANALYTICS_WORKSPACE_NAME"


def _azure_admin_consent_url(app_client_id: str, tenant_id: str) -> str:
    """The browser admin-consent URL — **recorded, but not the provisioning path we hand a
    customer**, because for this application it does not work.

    Verified live 2026-09-03 against a real second tenant: this endpoint returns
    **`AADSTS1003031: Misconfigured required resource access in client application
    registration`** and never renders a consent screen. The cause is not a misconfiguration
    we can fix by editing a value — `/adminconsent` exists to consent to *API permissions*,
    and our application deliberately requests **none**. It needs no Microsoft Graph access
    whatsoever: all it needs is a service principal object in the customer's tenant that
    their own Azure RBAC role assignments can then name.

    Making this URL render would mean declaring a Graph permission we never exercise, which
    the customer would see in their own consent prompt as a claim on their directory that we
    do not need — precisely the over-privilege ADR 0078 §5 exists to prevent. So the artifact
    provisions the service principal with `az ad sp create` instead (proven working in that
    same tenant), and this URL is kept only as a documented dead end so a later session does
    not "fix" the artifact back into it.
    """
    authority = (tenant_id or "").strip() or "organizations"
    return (
        f"https://login.microsoftonline.com/{authority}/adminconsent"
        f"?client_id={app_client_id}"
    )


def render_azure_grant_template(
    *,
    app_client_id: str,
    tenant_id: Optional[str] = None,
    feature_scopes=(),
    subscription_id: Optional[str] = None,
    resource_group: Optional[str] = None,
    workspace_name: Optional[str] = None,
) -> dict:
    """The admin-consent URL plus the exact role assignments the customer's admin then
    makes, as both portal steps and `az` command lines (Step 3).

    Unlike AWS and GCP this artifact carries **no minted value**: an Entra managed-identity
    federated credential has no field a per-org claim could live in, so an azure grant's
    `audience` is NULL and nothing here interpolates one (VD6a, ADR 0080 §3). What isolates
    one customer from another is their tenant boundary, their admin's consent, and the role
    assignments below — not a secret we hand them.

    Every emitted `--scope` is a **resource group** (or a workspace inside one), never a
    subscription: `Reader` is `*/read` at whatever scope it lands on, so on Azure the scope
    *is* the least-privilege control (Review Note 6, VD5(d)).
    """
    app_client_id = (app_client_id or "").strip()
    if not app_client_id:
        raise CloudCredentialError(
            "This deployment has no Azure grant application configured "
            f"({AZURE_GRANT_APP_CLIENT_ID_ENV} is unset), so the connect artifact cannot be "
            "rendered. The Azure leg needs the multi-tenant app registration and the "
            "managed identity described in ADR 0080 §2."
        )
    scopes = [s for s in _as_list(feature_scopes) if s]
    subscription = (subscription_id or "").strip() or AZURE_SUBSCRIPTION_PLACEHOLDER
    group = (resource_group or "").strip() or AZURE_RESOURCE_GROUP_PLACEHOLDER
    workspace = (workspace_name or "").strip() or AZURE_WORKSPACE_PLACEHOLDER

    group_scope = f"/subscriptions/{subscription}/resourceGroups/{group}"
    workspace_scope = (
        f"{group_scope}/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
    )
    scope_for_role = {
        "Reader": group_scope,
        "Log Analytics Reader": workspace_scope,
    }

    consent_url = _azure_admin_consent_url(app_client_id, tenant_id or "")
    roles = azure_role_assignments(scopes)

    assignments = [
        {
            "role": role,
            "scope": scope_for_role[role],
            "why": (
                "lists the resources in that one resource group"
                if role == "Reader"
                else "runs one bounded KQL query against that one workspace"
            ),
        }
        for role in roles
    ]

    commands = [
        "# Run this as a Global Admin of the Microsoft Entra tenant you want to connect —",
        "# Azure Cloud Shell works, and needs nothing installed.",
        "#",
        "# 1. Provision our application in YOUR tenant. This creates the enterprise",
        "#    application; deleting it later revokes our access instantly, and only you",
        "#    can do that. It grants no access to anything by itself.",
        f'az ad sp create --id {app_client_id} 2>/dev/null || '
        f'echo "already provisioned — continuing"',
        f'SP_OBJECT_ID=$(az ad sp show --id {app_client_id} --query id -o tsv)',
        'echo "Service principal in your tenant: $SP_OBJECT_ID"',
        "",
        "# 2. Assign it exactly these read roles, at exactly these scopes:",
    ]
    for assignment in assignments:
        commands.append(
            f'az role assignment create --assignee-object-id "$SP_OBJECT_ID" '
            f'--assignee-principal-type ServicePrincipal '
            f'--role "{assignment["role"]}" --scope "{assignment["scope"]}"'
        )

    instructions = [
        "Open Azure Cloud Shell signed in as a Global Admin of the Microsoft Entra tenant "
        "you want to connect, and run the commands above in order.",
        "Step 1 provisions this platform's application in your tenant as an enterprise "
        "application. That step grants no access to anything — it only creates the identity "
        "your role assignments in step 2 can name. Deleting that enterprise application "
        "revokes our access instantly, and only you can do it.",
        "Step 2 is where access is actually granted, and it is scoped to the one resource "
        "group (and workspace) you name — never to the whole subscription.",
        "In the portal instead of the CLI: Resource group -> Access control (IAM) -> Add "
        "role assignment, picking the role and this application, once per row. The "
        "enterprise application must exist first, which is what step 1 does.",
        "Paste your directory (tenant) ID, subscription ID and resource group back here to "
        "finish connecting. We store them as references; we never hold a credential.",
    ]
    if any(a["role"] == "Log Analytics Reader" for a in assignments):
        instructions.append(
            "For the observability scope, assign Log Analytics Reader on the workspace "
            "itself, not on the subscription, and paste the workspace ID back as well."
        )

    return {
        "consent_url": consent_url,
        "app_client_id": app_client_id,
        "roles": roles,
        "assignments": assignments,
        "commands": commands,
        "instructions": instructions,
    }


# --- Azure org-scoped revocation (VD5/VD6, unit R17 tasks/03) --------------------------


def azure_role_removal_commands(grant: dict, *, app_client_id: Optional[str] = None) -> List[str]:
    """The `az role assignment delete` commands that remove exactly this org's own access,
    mirroring `render_azure_grant_template`'s `assignments` construction for removal
    instead of creation (ADR 0090 §3). Never touches the shared enterprise application —
    that stays a separate, demoted, last-resort action (VD6).

    `app_client_id` is ours and org-independent, exactly as `render_azure_grant_template`
    takes it — read from `AZURE_GRANT_APP_CLIENT_ID_ENV` when not passed explicitly, never
    stored on the grant row.

    `[]` for a grant with no resolvable scope (an empty `azure_subscription_id` /
    `azure_resource_group`, or no `feature_scopes` yet) rather than a guessed or
    hardcoded set — a half-configured grant has nothing here to remove yet."""
    import os

    app_client_id = (app_client_id or os.environ.get(AZURE_GRANT_APP_CLIENT_ID_ENV) or "").strip()
    scope = azure_grant_scope(grant)
    scopes_raw = grant.get("feature_scopes")
    # The stored grant row carries `feature_scopes` as a comma-joined string; a caller
    # that already split it into a list (mirroring how `render_azure_grant_template`'s
    # caller passes the request body's list) works the same way either way.
    scopes = scopes_raw.split(",") if isinstance(scopes_raw, str) else _as_list(scopes_raw)
    roles = azure_role_assignments([s for s in scopes if s])
    if not scope or not roles:
        return []

    workspace = (grant.get("azure_log_analytics_workspace_id") or "").strip()
    workspace_scope = f"{scope}/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
    scope_for_role = {
        "Reader": scope,
        "Log Analytics Reader": workspace_scope if workspace else "",
    }

    commands = [
        "# Run this as a Global Admin (or Owner/User Access Administrator) of the "
        "Microsoft Entra tenant — this removes ONLY this org's own access, and leaves the "
        "shared enterprise application (and any other org's role assignments) untouched.",
        f'SP_OBJECT_ID=$(az ad sp show --id {app_client_id} --query id -o tsv)'
        if app_client_id
        else "# app_client_id is not configured on this deployment — "
        '"SP_OBJECT_ID=$(az ad sp show --id <app_client_id> --query id -o tsv)"',
    ]
    for role in roles:
        role_scope = scope_for_role.get(role) or ""
        if not role_scope:
            continue
        commands.append(
            f'az role assignment delete --assignee-object-id "$SP_OBJECT_ID" '
            f'--role "{role}" --scope "{role_scope}"'
        )
    return commands


# --- The Azure validator (VD5, Step 4) --------------------------------------------------


def _azure_token_object_id(credential) -> str:
    """Our service principal's object id **in the customer's tenant**, read from the `oid`
    claim of a token we just obtained. Decoded without verifying the signature on purpose:
    this is our own freshly-acquired token, used only to address a role-assignment query,
    and nothing is authorized on the strength of the claim."""
    import base64
    import json

    token = credential.get_token(AZURE_ARM_SCOPE).token
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload))
    return str(claims.get("oid") or "")


def _azure_arm_get(credential, path: str, api_version: str) -> dict:
    """One authenticated ARM **GET**. stdlib `urllib` rather than an SDK so the check runs
    on whatever the image contains, and a GET so read-only holds by construction."""
    import json
    import urllib.request

    token = credential.get_token(AZURE_ARM_SCOPE).token
    separator = "&" if "?" in path else "?"
    url = f"{AZURE_ARM_BASE}{path}{separator}api-version={api_version}"
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}"}, method="GET"
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _azure_probe_infra_read(credential, grant: dict) -> str:
    """One representative `infra_read`: list the resources in the granted resource group.
    Exactly the call `agent_core/integrations/azure_resource_query.py` makes."""
    scope = azure_grant_scope(grant)
    if not scope:
        raise CloudCredentialError(
            "the grant names no subscription and resource group — paste both back to "
            "finish connecting"
        )
    # `.credential` is the inner `TokenCredential`; a probe is handed the `CloudCredential`
    # wrapper, exactly as the observability probe and every GCP probe are. Passing the
    # wrapper here shipped once and failed live with
    # "'CloudCredential' object has no attribute 'get_token'" — the unit tests stubbed
    # `probe=` wholesale, so the default probes were never exercised until production.
    document = _azure_arm_get(credential.credential, f"{scope}/resources", "2021-04-01")
    return f"listed {len(document.get('value') or [])} resource(s) in {scope}"


def _azure_probe_observability_read(credential, grant: dict) -> str:
    """One representative `observability_read`: a bounded KQL query against the granted
    workspace, mirroring `observability/azure_monitor.py::query_azure_monitor`."""
    workspace = (grant.get("azure_log_analytics_workspace_id") or "").strip()
    if not workspace:
        raise CloudCredentialError(
            "the grant names no Log Analytics workspace — paste the workspace ID back to "
            "finish connecting"
        )
    try:
        from azure.monitor.query import LogsQueryClient
    except ImportError as exc:
        raise ImportError(
            "azure-monitor-query isn't installed — run `uv sync --extra azure-observability`"
        ) from exc

    client = LogsQueryClient(credential.credential)
    client.query_workspace(workspace_id=workspace, query="AppExceptions | limit 1", timespan=None)
    return f"ran one bounded KQL query against workspace {workspace}"


_AZURE_PROBES = {
    "infra_read": _azure_probe_infra_read,
    "observability_read": _azure_probe_observability_read,
}


def _azure_default_role_assignment_reader(credential, grant: dict, object_id: str) -> List[dict]:
    """Every role assignment our principal holds at or above the granted resource group,
    with role names resolved. `Reader` is `*/read` at its scope, which includes
    `Microsoft.Authorization/roleAssignments/read`, so a correctly-scoped grant can read
    this about itself — and one that cannot simply reports `checked: false`."""
    scope = azure_grant_scope(grant)
    if not scope or not object_id:
        raise CloudCredentialError("no scope or principal id to query role assignments for")
    document = _azure_arm_get(
        credential,
        f"{scope}/providers/Microsoft.Authorization/roleAssignments"
        f"?$filter=assignedTo('{object_id}')",
        "2022-04-01",
    )
    out: List[dict] = []
    for entry in document.get("value") or []:
        properties = entry.get("properties") or {}
        definition_id = str(properties.get("roleDefinitionId") or "")
        role_name = ""
        if definition_id:
            try:
                definition = _azure_arm_get(credential, definition_id, "2022-04-01")
                role_name = str(((definition.get("properties") or {}).get("roleName")) or "")
            except Exception:  # noqa: BLE001 — an unresolvable name is not a verdict
                role_name = ""
        out.append({"role": role_name, "scope": str(properties.get("scope") or "")})
    return out


def validate_azure_grant(
    grant: dict,
    org_id: str,
    *,
    tenant_env=None,
    exchange=None,
    probe=None,
    role_assignment_reader=None,
    object_id_reader=None,
) -> dict:
    """Run VD5's four assertions against a real Azure grant and report what was found.

    (a) the managed-identity assertion is exchanged for an app-only token in the customer's
    tenant, expiring within the hour; (b) one representative read per granted scope
    succeeds; (c) each role assignment is scoped to the granted resource group or a
    workspace inside it, never the subscription; and (d) the principal holds no
    write-capable role.

    (a) and (b) are hard — either fails and the grant is `invalid`, with `last_error` naming
    the scope. (c) and (d) follow the AWS and GCP precedent: when the permission they need
    is not one the granted roles carry, they report `checked: false` **with the reason**
    rather than inventing a verdict, and no role is added to make them pass.

    Over-privilege still activates (VD5(d)), but a **write-capable** role is reported
    prominently rather than as one warning among several: read-and-propose (ADR 0057,
    ADR 0078 §7) depends on our principal being unable to apply anything (Review Note 9).
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    result: dict = {
        "cloud": "azure",
        "status": "invalid",
        "checks": [],
        "warnings": [],
        "last_error": None,
        "failure_class": None,
    }

    def _check(name: str, ok, detail: str, checked: bool = True, *, failure_class=None, remediation=None):
        entry = {"check": name, "ok": ok, "checked": checked, "detail": detail}
        if failure_class:
            entry["failure_class"] = failure_class
        if remediation:
            entry["remediation"] = remediation
        result["checks"].append(entry)

    def _finalize() -> dict:
        over = bool(result.pop("_over_privileged", False)) or bool(result.get("write_capable_roles"))
        result["failure_class"] = _failures.outcome_failure_class(
            result["checks"], over_privileged=over, active=(result["status"] == "active")
        )
        return result

    # (a) the exchange
    exchange = exchange or (
        lambda: _azure_adapter(
            _AdapterContext(
                cloud="azure", org_id=org_id, feature="", grant=grant, tenant_env=tenant_env
            )
        )
    )
    try:
        credential = exchange()
    except ImportError:
        # See validate_aws_grant's twin: a missing optional SDK is our failure, raised
        # before any exchange with the customer's cloud, and must propagate to
        # `check_failed` rather than be swallowed into `invalid` (ADR 0081 §2).
        raise
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever the SDK raised
        result["last_error"] = f"exchange: {exc}"
        _check("exchange", False, str(exc), failure_class=classify_cloud_failure("azure", "exchange", exc))
        return _finalize()
    if credential is None:
        # The one `None` that IS a validation failure. `resolve_cloud_credential` returning
        # `None` at run time is supported and silent (ADR 0080 §4); a validate that cannot
        # exchange has proved nothing, and must not leave the grant `active`.
        result["last_error"] = (
            "exchange: no federated credential could be obtained. The hosted API must run "
            "on Azure compute with the user-assigned managed identity attached, and both "
            f"{AZURE_GRANT_UAMI_CLIENT_ID_ENV} and {AZURE_GRANT_APP_CLIENT_ID_ENV} must be "
            "set (ADR 0080 §4)."
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > AZURE_TOKEN_LIFETIME_SECONDS + 300:
        result["last_error"] = (
            f"exchange: the app-only token expires in {int(remaining)}s, which is outside "
            "the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    _check(
        "exchange",
        True,
        f"federated into tenant {grant.get('azure_tenant_id')} via the managed-identity "
        f"assertion; token expires in {int(remaining)}s",
    )

    # (b) one representative read per granted scope
    probe = probe or (lambda scope, cred, g: _AZURE_PROBES[scope](cred, g))
    for scope in scopes:
        if scope not in _AZURE_PROBES:
            continue
        try:
            _check(f"read:{scope}", True, probe(scope, credential, grant))
        except ImportError:
            raise
        except Exception as exc:  # noqa: BLE001
            result["last_error"] = f"read:{scope}: {exc}"
            _check(
                f"read:{scope}", False, str(exc),
                failure_class=classify_cloud_failure("azure", f"read:{scope}", exc),
            )
            return _finalize()

    # (c) + (d) what the principal actually holds, and where
    granted_scope = azure_grant_scope(grant)
    try:
        object_id = (object_id_reader or _azure_token_object_id)(credential.credential)
        assignments = (role_assignment_reader or _azure_default_role_assignment_reader)(
            credential.credential, grant, object_id
        )
    except Exception as exc:  # noqa: BLE001
        reason = (
            f"not verifiable from here: {exc}. Reading role assignments needs "
            "Microsoft.Authorization/roleAssignments/read at the granted scope, which a "
            "workspace-only grant does not carry, and no role is added to make this check "
            "pass (ADR 0078 §5)."
        )
        _check("scoped_to_resource_group", None, reason, checked=False)
        _check("least_privilege", None, reason, checked=False)
        result["status"] = "active"
        return _finalize()

    # (c) scope, which on Azure is the least-privilege control
    too_wide = [
        a for a in assignments if AZURE_OVERBROAD_SCOPE_HINT not in (a.get("scope") or "")
    ]
    _check(
        "scoped_to_resource_group",
        not too_wide,
        f"assignments: {[(a.get('role') or '?', a.get('scope') or '?') for a in assignments] or 'none'}",
    )
    if too_wide:
        result["_over_privileged"] = True
        result["warnings"].append(
            "This platform's principal holds "
            + ", ".join(
                f"{a.get('role') or 'a role'} at {a.get('scope') or 'an unknown scope'}"
                for a in too_wide
            )
            + " — a subscription-scope assignment reads every resource group in the "
            f"subscription when the platform calls only {granted_scope or 'one resource group'}. "
            "The grant is active, but the generated artifact's resource-group scope is what "
            "it was designed to run on (ADR 0078 §5)."
        )

    # (d) write-capable roles — reported prominently, and still activating (VD5(d))
    write_capable = [a for a in assignments if (a.get("role") or "") in AZURE_WRITE_CAPABLE_ROLES]
    _check(
        "least_privilege",
        not write_capable,
        f"roles held: {[a.get('role') or '?' for a in assignments] or 'none'}",
    )
    if write_capable:
        names = ", ".join(sorted({a.get("role") or "?" for a in write_capable}))
        result["write_capable_roles"] = sorted({a.get("role") or "?" for a in write_capable})
        result["warnings"].insert(
            0,
            f"WRITE ACCESS GRANTED — this platform's principal holds {names} in your "
            "tenant. This platform only ever reads and proposes: it never applies a change "
            "to your cloud (ADR 0057). A write-capable role grants far more than it will "
            "ever use, and removing it costs you nothing. The grant is active because your "
            "own IAM is the authority on what you choose to grant, but please reduce this "
            f"to {', '.join(azure_role_assignments(scopes)) or 'Reader'} at "
            f"{granted_scope or 'the resource group'}.",
        )

    result["status"] = "active"
    return _finalize()
