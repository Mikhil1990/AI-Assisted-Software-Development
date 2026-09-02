"""Federated cloud credentials — unit R12 / spec phase-b/30 `tasks/02`
([ADR 0079](../docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)).

A customer grants read access by creating a trust relationship in their **own** account
against an identity anchor we operate; we present a short-lived assertion at their cloud's
STS and receive a short-lived credential. We hold nothing
([ADR 0078](../docs/decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)).

Built to the frozen-dispatch shape `agent_core/git_credentials.py` proved and
[ADR 0068](../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
froze: a module-level `cloud → adapter` mapping, one thin function per cloud, and no cloud
branching anywhere else. Adding a cloud is one dict entry plus one function.

Three properties this module exists to protect:

- **`None` is a supported outcome, never an error** (spec Review Note 4). It means "no
  federated grant covers this org, cloud and feature — use the existing path", which is the
  `execution_mode=local` and self-hosted case and every deployment that exists today. An
  adapter that raised here would silently break every current user.
- **`SecretResolver` is untouched** (VD3). It stays the path for everything outside customer
  cloud IAM, and it is what resolves *our own* issuer signing key underneath this module.
- **Importing this module pulls in no cloud SDK.** Every SDK import is lazy, inside an
  adapter function, exactly as the A6 observability adapters do.

The grant is a **per-org axis independent of `repo_connections.execution_mode`**
(ADR 0078 §7, Review Note 10). An org may run its code locally and still hold a hosted
cloud grant; nothing here reads `execution_mode`.

Read-only by construction: the only mutation-shaped API named anywhere in this file is
`AssumeRoleWithWebIdentity`, which mints a token and reads nothing (VD8). The file is in
the grep list of `tests/agent_core/test_cloud_query_readonly.py`.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "CloudCredential",
    "CloudCredentialError",
    "FEATURE_SCOPES",
    "AWS_SCOPE_ACTIONS",
    "aws_policy_actions",
    "render_aws_cloudformation_template",
    "resolve_cloud_credential",
    "validate_aws_grant",
    "missing_cloud_credential_message",
]

#: The feature scopes a grant may carry (ADR 0078 §5). `pipeline_read` is AWS-only and that
#: asymmetry is deliberate — Azure Pipelines is an ADO PAT and GitHub Actions a GitHub App
#: token, so neither is on a cloud IAM plane (Review Note 7).
FEATURE_SCOPES = ("infra_read", "observability_read", "pipeline_read")

#: The **closed** AWS action list, one entry per feature scope, derived from the actual call
#: sites in the built code (ADR 0078 §5). `ReadOnlyAccess` and `ViewOnlyAccess` are
#: **rejected**, not merely discouraged: they grant data-plane reads across every service in
#: the account, which is not what any adapter calls and is exactly what a security review
#: objects to. If a generated template ever carries one "to get the read working", this unit
#: has failed its purpose even with every test green (Review Note 6).
AWS_SCOPE_ACTIONS: Dict[str, tuple] = {
    # agent_core/integrations/aws_resource_query.py -> resourcegroupstaggingapi get_resources
    "infra_read": ("tag:GetResources",),
    # agent_core/integrations/observability/cloudwatch.py -> logs filter_log_events
    "observability_read": ("logs:FilterLogEvents", "logs:DescribeLogGroups"),
    # agent_core/integrations/pipeline_query_aws.py -> the two CodePipeline list calls
    "pipeline_read": ("codepipeline:ListPipelines", "codepipeline:ListPipelineExecutions"),
}

#: Managed policies a grant must never be built on. Presence is a **warning that still
#: activates** the grant (VD5(d)) — the customer's own IAM is the authority on what they
#: choose to grant — never a silent pass and never a hard block.
AWS_OVERBROAD_POLICIES = ("ReadOnlyAccess", "ViewOnlyAccess")

#: An assumed-role credential lives at most an hour (ADR 0078 §2). We ask for the maximum a
#: default role allows and use whatever STS actually returns.
AWS_SESSION_DURATION_SECONDS = 3600


class CloudCredentialError(RuntimeError):
    """A grant is configured but cannot be exercised — half-configured, or the exchange was
    refused. Raised with a message naming what to fix, so a broken grant fails legibly here
    rather than as an opaque SDK error three frames later.

    **Not** raised when no grant exists: that is `None`, the supported fallback."""


@dataclass(frozen=True)
class CloudCredential:
    """One short-lived, federated credential for one cloud.

    `credential` is the per-cloud object the adapter's client wants — for AWS a mapping of
    the key/secret/session-token triple `boto3.client(...)` accepts. It lives in memory for
    the duration of one run and is never persisted (ADR 0079 §3)."""

    cloud: str
    grant_id: str
    credential: Any
    expires_at: datetime

    @property
    def seconds_remaining(self) -> float:
        return (self.expires_at - datetime.now(timezone.utc)).total_seconds()


@dataclass(frozen=True)
class _AdapterContext:
    cloud: str
    org_id: str
    feature: str
    grant: dict
    tenant_env: object  # agent_core.models.tenant.TenantEnvironment | None


def _grant_id(org_id: str, cloud: str) -> str:
    """`org_cloud_grants` is keyed `(org_id, cloud)`; this is that key as one string, for
    the `CloudCredential` and for logs."""
    return f"{org_id}:{cloud}"


def aws_policy_actions(feature_scopes) -> List[str]:
    """The exact IAM actions for a set of granted scopes — sorted, de-duplicated, and
    nothing else. An unknown scope is ignored rather than widened into a broader action."""
    actions: List[str] = []
    for scope in feature_scopes or []:
        for action in AWS_SCOPE_ACTIONS.get(str(scope).strip().lower(), ()):
            if action not in actions:
                actions.append(action)
    return sorted(actions)


# --- Template generation (VD2) ---------------------------------------------------------


def _issuer_host(issuer_url: str) -> str:
    """`https://app.vyomgrid.com` -> `app.vyomgrid.com`. IAM's OIDC condition keys are
    prefixed with the provider's host, without a scheme and without a trailing slash."""
    return (issuer_url or "").split("://", 1)[-1].strip().rstrip("/")


def render_aws_cloudformation_template(
    *,
    issuer_url: str,
    audience: str,
    subject: str,
    feature_scopes,
    role_name: str = "VyomGridFederatedReadRole",
) -> dict:
    """The CloudFormation template a customer runs in their **own** AWS account.

    It builds two things and nothing else: an IAM OIDC identity provider trusting our
    issuer with this grant's audience as its one client id, and an IAM role whose trust
    policy admits **only** that provider under `StringEquals` conditions on **both** `aud`
    and `sub`. `StringLike` and wildcards are never emitted on either — a wildcard on
    `aud` would let any org's token assume this role, which is the confused-deputy problem
    the opaque audience exists to close (VD6).

    The inline policy carries exactly `aws_policy_actions(feature_scopes)`. No managed
    policy is attached, so `ReadOnlyAccess` cannot arrive by the back door.
    """
    actions = aws_policy_actions(feature_scopes)
    if not actions:
        raise CloudCredentialError(
            "Cannot render an AWS template for a grant with no feature scopes — a role "
            "with no permitted action is not useful, and a role with a broad managed "
            "policy is rejected (ADR 0078 §5)."
        )
    host = _issuer_host(issuer_url)
    if not host:
        raise CloudCredentialError(
            "Cannot render an AWS template without the issuer URL — it is baked into the "
            "trust the customer will hold. Set AGENT_CLOUD_ISSUER_URL."
        )
    if not audience:
        raise CloudCredentialError(
            "Cannot render an AWS template for a grant with no audience — the audience is "
            "the per-grant isolation control (VD6)."
        )
    scope_list = ", ".join(sorted({str(s).strip().lower() for s in feature_scopes if s}))
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "Grants VyomGrid short-lived, read-only access to this AWS account by "
            f"federation. Scopes granted: {scope_list}. No access key is minted and no "
            "credential leaves this account: VyomGrid presents a signed assertion from "
            f"https://{host} and receives temporary credentials valid for at most one "
            "hour. Revoke at any time, alone and immediately, by deleting these two "
            "resources."
        ),
        "Resources": {
            "VyomGridOidcProvider": {
                "Type": "AWS::IAM::OIDCProvider",
                "Properties": {
                    "Url": f"https://{host}",
                    # Exactly this grant's opaque audience. Never a wildcard, never a
                    # second entry — one grant, one client id.
                    "ClientIdList": [audience],
                },
            },
            "VyomGridReadRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": role_name,
                    "Description": (
                        "Read-only, federated, least-privilege access for VyomGrid. "
                        "Carries only the actions for the scopes the admin granted."
                    ),
                    "MaxSessionDuration": AWS_SESSION_DURATION_SECONDS,
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {
                                    "Federated": {"Ref": "VyomGridOidcProvider"}
                                },
                                "Action": "sts:AssumeRoleWithWebIdentity",
                                # BOTH claims, both StringEquals. `aud` alone would admit
                                # any org whose token carried this audience; `sub` alone
                                # would admit a token minted for a different audience.
                                "Condition": {
                                    "StringEquals": {
                                        f"{host}:aud": audience,
                                        f"{host}:sub": subject,
                                    }
                                },
                            }
                        ],
                    },
                    # Inline only. Attaching a managed policy here is how ReadOnlyAccess
                    # gets in; there is deliberately no ManagedPolicyArns key.
                    "Policies": [
                        {
                            "PolicyName": "VyomGridLeastPrivilegeRead",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Sid": "VyomGridScopedRead",
                                        "Effect": "Allow",
                                        "Action": actions,
                                        "Resource": "*",
                                    }
                                ],
                            },
                        }
                    ],
                },
            },
        },
        "Outputs": {
            "RoleArn": {
                "Description": (
                    "Paste this Role ARN back into VyomGrid Settings to finish connecting."
                ),
                "Value": {"Fn::GetAtt": ["VyomGridReadRole", "Arn"]},
            }
        },
    }


# --- per-cloud adapters ----------------------------------------------------------------
# Each takes an `_AdapterContext` and returns `CloudCredential | None`. `None` = no usable
# federated grant for this org/cloud/feature -> fall back to the existing SecretResolver
# path (Review Note 4). `gcp` lands in tasks/03 and `azure` in tasks/04.


def _aws_session_name(external_id: str) -> str:
    """The STS session name, qualified by the grant's own opaque external id so the
    customer's CloudTrail shows which grant a call ran under. `RoleSessionName` allows
    `[\\w+=,.@-]` and at most 64 characters."""
    qualifier = "".join(c for c in (external_id or "") if c.isalnum())[:24]
    return f"vyomgrid-{qualifier}" if qualifier else "vyomgrid"


def _aws_adapter(ctx: _AdapterContext) -> Optional[CloudCredential]:
    """`sts:AssumeRoleWithWebIdentity` against the role the customer's CloudFormation
    template built (ADR 0078 §2). The classic cross-account role + external ID is
    **rejected**, not deferred — it is never attempted as a fallback."""
    grant = ctx.grant
    role_arn = (grant.get("aws_role_arn") or "").strip()
    audience = (grant.get("audience") or "").strip()
    if not role_arn or not audience:
        raise CloudCredentialError(
            "This org has an active AWS cloud grant but it is half-configured — "
            f"{'no role ARN has been pasted back' if not role_arn else 'it carries no audience'}. "
            "Finish connecting it in Settings -> Connect cloud, or delete the grant to fall "
            "back to the secret store."
        )

    from agent_core import cloud_issuer

    assertion = cloud_issuer.mint_grant_assertion(
        ctx.org_id, audience, tenant_env=ctx.tenant_env
    )

    try:
        import boto3
    except ImportError as exc:
        raise ImportError("boto3 isn't installed — run `uv sync --extra aws-mgmt`") from exc

    # Unauthenticated by design: presenting the assertion IS the authentication, which is
    # the whole point of the unit. No key, no secret, nothing of the customer's.
    sts = boto3.client("sts", aws_access_key_id=None, aws_secret_access_key=None)
    try:
        response = sts.assume_role_with_web_identity(
            RoleArn=role_arn,
            RoleSessionName=_aws_session_name(grant.get("external_id") or ""),
            WebIdentityToken=assertion,
            DurationSeconds=AWS_SESSION_DURATION_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 — every boto error shape becomes one legible failure
        raise CloudCredentialError(
            f"The AWS cloud grant for this org could not be exercised: {exc}. Check that "
            f"the IAM role {role_arn} still exists, that its trust policy names this "
            "platform's OIDC provider, and that its conditions match this grant's "
            "audience and subject."
        ) from exc

    creds = response.get("Credentials") or {}
    expiry = creds.get("Expiration")
    if not isinstance(expiry, datetime):
        expiry = datetime.now(timezone.utc) + timedelta(seconds=AWS_SESSION_DURATION_SECONDS)
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return CloudCredential(
        cloud="aws",
        grant_id=_grant_id(ctx.org_id, "aws"),
        credential={
            "aws_access_key_id": creds.get("AccessKeyId"),
            "aws_secret_access_key": creds.get("SecretAccessKey"),
            "aws_session_token": creds.get("SessionToken"),
        },
        expires_at=expiry,
    )


_ADAPTERS = {
    "aws": _aws_adapter,
}


def _grant_store_exists(monitoring_db) -> bool:
    """Whether there is a hosted store to hold a grant at all, decided **without** opening
    a connection.

    `db.get_connection()` brings the schema to head on first use, so calling it
    speculatively from an adapter would materialize a monitoring database inside any local
    runtime that has never had one — a side effect for a lookup that was always going to
    answer "no grants here". On the SQLite backend (the default) absence of the file is
    that answer. Any other backend is a hosted deployment, where the store does exist.
    """
    resolve = getattr(monitoring_db, "resolve_db_path", None)
    if resolve is None:  # postgres backend — hosted, the store is there
        return True
    try:
        return resolve().exists()
    except Exception:  # noqa: BLE001 — an unreadable path is "no grant", not a hard failure
        return False


def resolve_cloud_credential(
    cloud: str, org_id: str, feature: str, conn=None
) -> Optional[CloudCredential]:
    """A short-lived federated credential for `(org, cloud)`, or `None`.

    **`None` is a supported outcome and never an error** (Review Note 4). It is returned
    when the org has no grant for this cloud, when the grant is not `active`, when the
    grant does not carry the requested `feature` scope, or when the cloud has no adapter
    yet. Every caller falls back to its existing `SecretResolver` path on `None`, which is
    how `execution_mode=local` and every self-hosted deployment keep working unchanged.

    `conn` is the monitoring-DB connection used to read the grant record. `None` opens one
    on the default path and closes it — the same lazy `agent_monitoring.db` import
    `git_credentials.py` makes, sanctioned by ADR 0070 §2.

    Raises `CloudCredentialError` only when a grant *is* active and cannot be exercised.
    """
    cloud = (cloud or "").strip().lower()
    feature = (feature or "").strip().lower()
    adapter = _ADAPTERS.get(cloud)
    if adapter is None or not org_id:
        return None

    from agent_monitoring import db as monitoring_db

    owned_conn = None
    if conn is None:
        if not _grant_store_exists(monitoring_db):
            return None
        owned_conn = conn = monitoring_db.get_connection()
    try:
        grant = monitoring_db.get_org_cloud_grant(conn, org_id, cloud)
        if not grant:
            return None
        if grant.get("status") != "active":
            logger.debug(
                "Org %s has a %s cloud grant in state '%s', not 'active' — falling back "
                "to the existing credential path.",
                org_id, cloud, grant.get("status"),
            )
            return None
        granted = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
        if feature and feature not in granted:
            logger.info(
                "Org %s's %s cloud grant does not carry the '%s' scope (it has %s) — "
                "falling back to the existing credential path. Re-connect the cloud with "
                "that scope ticked to use the grant for it.",
                org_id, cloud, feature, granted or "none",
            )
            return None
        runtime_config = monitoring_db.get_org_runtime_config(conn, org_id) or {}
    finally:
        if owned_conn is not None:
            owned_conn.close()

    # Same builder git_credentials.py uses, imported rather than re-implemented (N10): it
    # carries only the org's secret-store binding reference, so `SecretResolver` can reach
    # the managed store for OUR issuer signing key. No customer credential is involved.
    from agent_core.git_credentials import _tenant_env_from_runtime_config

    return adapter(
        _AdapterContext(
            cloud=cloud,
            org_id=org_id,
            feature=feature,
            grant=grant,
            tenant_env=_tenant_env_from_runtime_config(runtime_config),
        )
    )


# --- The connect-time validator (VD5) ---------------------------------------------------
#
# Connect-time and first-use-per-run ONLY. There is deliberately no scheduled sweep, no
# drift cron and no "re-check daily" convenience: a periodic pass across every connected
# org is exactly the poller ADR 0068 forbids, and it burns STS quota to learn nothing on
# almost every pass (VD4, Review Note 8).


def _default_aws_client_factory(service: str, credential: CloudCredential, region: str):
    import boto3

    return boto3.client(service, region_name=region, **dict(credential.credential))


#: `scope -> (label, probe)`. Each probe issues ONE representative read using exactly the
#: actions that scope grants, and returns a short human-readable note.
def _probe_infra_read(clients, region):
    page = clients("resourcegroupstaggingapi").get_resources(ResourcesPerPage=1)
    return f"tag:GetResources returned {len(page.get('ResourceTagMappingList', []))} resource(s)"


def _probe_observability_read(clients, region):
    logs = clients("logs")
    groups = (logs.describe_log_groups(limit=1) or {}).get("logGroups", [])
    if not groups:
        return "logs:DescribeLogGroups succeeded; the account has no log group to sample"
    name = groups[0].get("logGroupName")
    events = (logs.filter_log_events(logGroupName=name, limit=1) or {}).get("events", [])
    return f"logs:FilterLogEvents on '{name}' returned {len(events)} event(s)"


def _probe_pipeline_read(clients, region):
    page = clients("codepipeline").list_pipelines(maxResults=1)
    return f"codepipeline:ListPipelines returned {len(page.get('pipelines', []))} pipeline(s)"


_AWS_PROBES = {
    "infra_read": _probe_infra_read,
    "observability_read": _probe_observability_read,
    "pipeline_read": _probe_pipeline_read,
}


def validate_aws_grant(
    grant: dict,
    org_id: str,
    *,
    region: str,
    tenant_env=None,
    exchange=None,
    client_factory=None,
) -> dict:
    """Run VD5's four assertions against a real AWS grant and report what was found.

    (a) the exchange succeeds and the credential expires within an hour; (b) one
    representative read per granted scope succeeds; (c) the role's trust policy is bound to
    **this grant's** audience and subject with `StringEquals`, not a wildcard; (d) the role
    carries no broad managed read-all policy.

    (a) and (b) are hard: either fails and the grant is `invalid`, with `last_error` naming
    the scope that failed. (c) and (d) need `iam:GetRole` / `iam:ListAttachedRolePolicies`,
    which are **not** in the closed action list a grant gets (ADR 0078 §5) — so when IAM
    read is denied they report `checked: false` with the reason rather than inventing a
    verdict, and the closed list is not widened to make them pass. Over-privilege, when it
    *is* observable, is a **warning that still activates** the grant (VD5(d)): the
    customer's own IAM is the authority on what they choose to grant.
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    result: dict = {
        "cloud": "aws",
        "status": "invalid",
        "checks": [],
        "warnings": [],
        "last_error": None,
    }

    def _check(name: str, ok, detail: str, checked: bool = True):
        result["checks"].append(
            {"check": name, "ok": ok, "checked": checked, "detail": detail}
        )

    # (a) the exchange
    exchange = exchange or (
        lambda: _aws_adapter(
            _AdapterContext(
                cloud="aws", org_id=org_id, feature="", grant=grant, tenant_env=tenant_env
            )
        )
    )
    try:
        credential = exchange()
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever the SDK raised
        result["last_error"] = f"exchange: {exc}"
        _check("exchange", False, str(exc))
        return result
    if credential is None:
        result["last_error"] = "exchange: no credential was returned for this grant"
        _check("exchange", False, "no credential was returned")
        return result
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > AWS_SESSION_DURATION_SECONDS + 60:
        result["last_error"] = (
            f"exchange: the assumed-role credential expires in {int(remaining)}s, which is "
            "outside the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"])
        return result
    _check("exchange", True, f"assumed the role; credential expires in {int(remaining)}s")

    factory = client_factory or _default_aws_client_factory

    def _clients(service: str):
        return factory(service, credential, region)

    # (b) one representative read per granted scope
    for scope in scopes:
        probe = _AWS_PROBES.get(scope)
        if probe is None:
            continue
        try:
            _check(f"read:{scope}", True, probe(_clients, region))
        except Exception as exc:  # noqa: BLE001
            result["last_error"] = f"read:{scope}: {exc}"
            _check(f"read:{scope}", False, str(exc))
            return result

    role_arn = (grant.get("aws_role_arn") or "").strip()
    role_name = role_arn.rsplit("/", 1)[-1] if role_arn else ""

    # (c) the trust policy is bound to THIS grant, not a wildcard
    audience = (grant.get("audience") or "").strip()
    try:
        role = (_clients("iam").get_role(RoleName=role_name) or {}).get("Role") or {}
        document = role.get("AssumeRolePolicyDocument") or {}
        conditions = [
            st.get("Condition") or {} for st in (document.get("Statement") or [])
        ]
        equals = {}
        loose = False
        for condition in conditions:
            for operator, mapping in condition.items():
                if operator == "StringEquals":
                    equals.update(mapping or {})
                else:
                    loose = True
        aud_values = [v for k, v in equals.items() if k.endswith(":aud")]
        sub_values = [v for k, v in equals.items() if k.endswith(":sub")]
        bound = (
            not loose
            and audience in [v for value in aud_values for v in _as_list(value)]
            and bool(sub_values)
        )
        _check(
            "trust_policy_bound_to_this_grant",
            bound,
            "StringEquals on both aud and sub, matching this grant"
            if bound
            else (
                "the role's trust policy does not pin BOTH this grant's audience and its "
                "subject with StringEquals — anyone else trusting this issuer could assume "
                "the role. Re-run the generated template."
            ),
        )
        if not bound:
            result["warnings"].append(
                "The IAM role's trust policy is not pinned to this grant's audience and "
                "subject with StringEquals. Re-run the generated CloudFormation template."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "trust_policy_bound_to_this_grant",
            None,
            f"not verifiable from here: {exc}. A grant carries no IAM read permission by "
            "design (ADR 0078 §5), so this is expected unless the role was given one.",
            checked=False,
        )

    # (d) no broad managed read-all policy (VD5(d): a warning that STILL activates)
    try:
        attached = (
            _clients("iam").list_attached_role_policies(RoleName=role_name) or {}
        ).get("AttachedPolicies") or []
        names = [str(p.get("PolicyName") or "") for p in attached]
        overbroad = [n for n in names if n in AWS_OVERBROAD_POLICIES]
        _check(
            "least_privilege",
            not overbroad,
            f"attached managed policies: {names or 'none'}",
        )
        if overbroad:
            result["warnings"].append(
                f"The IAM role carries {', '.join(overbroad)}, which grants data-plane "
                "reads across every service in the account — far more than this platform "
                "calls. The grant is active, but the generated template's inline "
                "least-privilege policy is what it was designed to run on (ADR 0078 §5)."
            )
    except Exception as exc:  # noqa: BLE001
        _check(
            "least_privilege",
            None,
            f"not verifiable from here: {exc}. A grant carries no IAM read permission by "
            "design (ADR 0078 §5).",
            checked=False,
        )

    result["status"] = "active"
    return result


def _as_list(value) -> list:
    return list(value) if isinstance(value, (list, tuple)) else [value]


def missing_cloud_credential_message(cloud: str, detail: str) -> str:
    """The failure text when **neither** path resolved.

    The fallback chain is two-deep now (federated grant -> secret store -> env -> nothing),
    so the message must name **both** remediations. Reusing the old single-remediation text
    sends an admin to the wrong screen — they connect a cloud grant when the deployment
    actually wants a secret store, or hunt for env vars when the org was meant to federate
    (ADR 0079 *Consequences*, Review Note 5).
    """
    return (
        f"No {cloud.upper()} read credentials could be resolved. Either (1) connect a "
        f"{cloud} cloud grant in Settings -> Connect cloud — federated, credential-free, "
        "read-only, and revocable by you alone — or (2) configure the secret store: "
        f"{detail}"
    )
