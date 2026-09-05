"""AWS: the scope tables, the CloudFormation template, the adapter and the validator.

Split out of the former single-file `agent_core/cloud_credentials.py` (ADR 0078 §3,
ADR 0084 §1). Read-only by construction — see `tests/agent_core/test_cloud_query_readonly.py`,
which greps every module in this package for a mutation verb.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from agent_core import connector_failures as _failures
from agent_core.cloud_credentials.classify import classify_cloud_failure
from agent_core.connector_failures import FailureClass as _FC
from agent_core.cloud_credentials.types import (
    FEATURE_SCOPES,
    CloudCredential,
    CloudCredentialError,
    _AdapterContext,
    _as_list,
    _grant_id,
    _int_or_none,
    _issuer_host,
    grant_name_suffix,
)

logger = logging.getLogger(__name__)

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


def aws_policy_actions(feature_scopes) -> List[str]:
    """The exact IAM actions for a set of granted scopes — sorted, de-duplicated, and
    nothing else. An unknown scope is ignored rather than widened into a broader action."""
    actions: List[str] = []
    for scope in feature_scopes or []:
        for action in AWS_SCOPE_ACTIONS.get(str(scope).strip().lower(), ()):
            if action not in actions:
                actions.append(action)
    return sorted(actions)


# --- The customer-facing AWS artifact names (ADR 0084 §1) -----------------------------

#: The base of the rendered role name and CloudFormation stack name. Per grant, both are
#: suffixed with the first 8 characters of the grant's opaque `external_id`, so two orgs
#: connecting the same AWS account do not collide on `AlreadyExists`, and the name in the
#: customer's IAM console tells the same story as the `external_id`-qualified STS session
#: their CloudTrail records. These strings are part of the security story — the role was
#: very nearly shipped as `VyomGridReadOnlyAccessRole`, the exact string a security
#: reviewer greps for, describing a permission set we deliberately never request — so any
#: change here is an ADR (ADR 0084).
AWS_ROLE_NAME_BASE = "VyomGridFederatedReadRole"
AWS_STACK_NAME_BASE = "vyomgrid-federated-read"


def aws_grant_name_suffix(external_id: str) -> str:
    """Thin wrapper over the shared `types.grant_name_suffix` (ADR 0090 §2 lifted the
    derivation so GCP's per-grant IDs use the identical slice) — kept under this name so
    AWS's own call sites and tests are untouched. Safe verbatim in an IAM `RoleName`
    (`[\\w+=,.@-]{1,64}`) and a CloudFormation stack name (`[a-zA-Z][-a-zA-Z0-9]{0,127}`)
    alike. An empty `external_id` yields no suffix — the pre-ADR-0084 name — which is only
    reachable for a grant minted before `external_id` existed; those are never re-rendered
    (spec Review Note 7)."""
    return grant_name_suffix(external_id)


def aws_grant_role_name(external_id: str) -> str:
    """The IAM role name the rendered template creates. Suffixed per grant and **never used
    as a lookup key** — `validate_aws_grant` reads the ARN the customer pasted back,
    whatever it is called, so an existing deployed grant with the pre-suffix name keeps
    validating untouched (ADR 0084 §1, VD9, spec Review Note 7)."""
    suffix = aws_grant_name_suffix(external_id)
    return f"{AWS_ROLE_NAME_BASE}-{suffix}" if suffix else AWS_ROLE_NAME_BASE


def aws_grant_stack_name(external_id: str) -> str:
    """The CloudFormation stack name offered in the quick-create link, suffixed the same
    way and for the same collision reason (ADR 0084 §1)."""
    suffix = aws_grant_name_suffix(external_id)
    return f"{AWS_STACK_NAME_BASE}-{suffix}" if suffix else AWS_STACK_NAME_BASE


def _aws_provider_resource(host: str, audience: str) -> dict:
    """The `AWS::IAM::OIDCProvider` resource body — the one place this shape is defined
    (ADR 0090 §1). Shared by `render_aws_issuer_trust_template` and
    `render_aws_combined_template` so there are never two copies to drift apart."""
    return {
        "Type": "AWS::IAM::OIDCProvider",
        "Properties": {
            "Url": f"https://{host}",
            # Exactly this grant's opaque audience. Never a wildcard, never a second
            # entry — one grant, one client id.
            "ClientIdList": [audience],
        },
    }


def _aws_role_resource(
    *, host: str, audience: str, subject: str, role_name: str, actions: List[str], federated_ref: dict
) -> dict:
    """The `AWS::IAM::Role` resource body — the one place this shape is defined (ADR 0090
    §1). `federated_ref` is `{"Ref": "VyomGridOidcProvider"}` for a same-stack provider
    (the combined, first-connection template) or `{"Ref": "OidcProviderArn"}` for a
    template `Parameter` pointing at an existing account-level provider (the role-only
    template) — the only place the two templates' role resource differs."""
    return {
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
                        "Principal": {"Federated": federated_ref},
                        "Action": "sts:AssumeRoleWithWebIdentity",
                        # BOTH claims, both StringEquals. `aud` alone would admit any
                        # org whose token carried this audience; `sub` alone would
                        # admit a token minted for a different audience.
                        "Condition": {
                            "StringEquals": {
                                f"{host}:aud": audience,
                                f"{host}:sub": subject,
                            }
                        },
                    }
                ],
            },
            # Inline only. Attaching a managed policy here is how ReadOnlyAccess gets
            # in; there is deliberately no ManagedPolicyArns key.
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
    }


def _aws_role_inputs(*, issuer_url: str, audience: str, feature_scopes, external_id: str):
    """Shared validation + derivation for `render_aws_role_template` and
    `render_aws_combined_template` — the same four checks the single renderer used to run,
    now needed in two call sites instead of one."""
    role_name = aws_grant_role_name(external_id)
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
    return role_name, actions, host


def render_aws_issuer_trust_template(*, issuer_url: str, audience: str) -> dict:
    """The **per-account** stack (ADR 0090 §1): the one `AWS::IAM::OIDCProvider` an AWS
    account may hold for our issuer URL, and nothing else. Deployed once; a second org
    sharing the account extends its `ClientIdList` with `aws_add_client_id_command`
    instead of deploying a second provider, which IAM rejects outright."""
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
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "Creates the one OIDC identity provider VyomGrid's issuer needs in this AWS "
            "account. Deploy this once per account — a second grant in the same account "
            "extends this provider's trust instead of deploying a second one."
        ),
        "Resources": {"VyomGridOidcProvider": _aws_provider_resource(host, audience)},
        "Outputs": {
            "OidcProviderArn": {
                "Description": (
                    "The ARN of the OIDC provider this stack created. Needed to extend "
                    "its trust for another grant, via "
                    "`aws iam add-client-id-to-open-id-connect-provider`."
                ),
                "Value": {"Fn::GetAtt": ["VyomGridOidcProvider", "Arn"]},
            }
        },
    }


def render_aws_role_template(
    *,
    issuer_url: str,
    audience: str,
    subject: str,
    feature_scopes,
    external_id: str = "",
) -> dict:
    """The **per-grant** stack (ADR 0090 §1): only the `AWS::IAM::Role`, trusting an OIDC
    provider that already exists in this account — its ARN is a template `Parameter`,
    never a same-stack `{Ref}`, because this stack does not create that provider."""
    role_name, actions, host = _aws_role_inputs(
        issuer_url=issuer_url, audience=audience, feature_scopes=feature_scopes, external_id=external_id
    )
    scope_list = ", ".join(sorted({str(s).strip().lower() for s in feature_scopes if s}))
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "Grants VyomGrid short-lived, read-only access to this AWS account by "
            f"federation. Scopes granted: {scope_list}. Trusts the OIDC provider this "
            "account already has for VyomGrid's issuer — deploy the issuer-trust stack "
            "first if this account has none yet."
        ),
        "Parameters": {
            "OidcProviderArn": {
                "Type": "String",
                "Description": (
                    "The ARN of this account's existing VyomGrid OIDC provider. Find it "
                    "with `aws iam list-open-id-connect-providers`."
                ),
            }
        },
        "Resources": {
            "VyomGridReadRole": _aws_role_resource(
                host=host,
                audience=audience,
                subject=subject,
                role_name=role_name,
                actions=actions,
                federated_ref={"Ref": "OidcProviderArn"},
            )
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


def render_aws_combined_template(
    *,
    issuer_url: str,
    audience: str,
    subject: str,
    feature_scopes,
    external_id: str = "",
) -> dict:
    """The **first-connection** case (ADR 0090 §1): both resources in one stack, byte-
    identical in shape to the single-stack renderer this replaces — an admin connecting
    the first grant in an account sees no new step (spec Review Note 1).

    Built from the same two resource-shape helpers `render_aws_issuer_trust_template` and
    `render_aws_role_template` use, so the three functions never carry three independent
    copies of a resource's properties.
    """
    role_name, actions, host = _aws_role_inputs(
        issuer_url=issuer_url, audience=audience, feature_scopes=feature_scopes, external_id=external_id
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
            "VyomGridOidcProvider": _aws_provider_resource(host, audience),
            "VyomGridReadRole": _aws_role_resource(
                host=host,
                audience=audience,
                subject=subject,
                role_name=role_name,
                actions=actions,
                federated_ref={"Ref": "VyomGridOidcProvider"},
            ),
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


def aws_add_client_id_command(provider_arn: str, audience: str) -> str:
    """The one-line command that does what CloudFormation structurally cannot — extend an
    existing account-level OIDC provider's trust for a second grant (ADR 0090 §1)."""
    return (
        "aws iam add-client-id-to-open-id-connect-provider "
        f"--open-id-connect-provider-arn {provider_arn} --client-id {audience}"
    )


def aws_list_providers_command() -> str:
    """How the admin finds the existing provider's ARN before running
    `aws_add_client_id_command` (ADR 0090 §1)."""
    return "aws iam list-open-id-connect-providers"


# --- per-cloud adapters ----------------------------------------------------------------
# Each takes an `_AdapterContext` and returns `CloudCredential | None`. `None` = no usable
# federated grant for this org/cloud/feature -> fall back to the existing SecretResolver
# path (Review Note 4). `gcp` lands in tasks/03 and `azure` in tasks/04.


def parse_aws_regions(raw: Optional[str]) -> tuple:
    """The grant's comma-separated `aws_regions` column, as a tuple — matching
    `feature_scopes`'s existing storage convention on this table. Empty when the grant has
    no region configured, which is the blocked state VD2 (ADR 0087 §2) exists to name: it
    is never widened here into `AGENT_AWS_REGION` or `"us-east-1"`."""
    return tuple(r.strip() for r in (raw or "").split(",") if r.strip())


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
        regions=parse_aws_regions(grant.get("aws_regions")),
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
    regions: List[str],
    tenant_env=None,
    exchange=None,
    client_factory=None,
) -> dict:
    """Run VD5's four assertions against a real AWS grant and report what was found.

    (a) the exchange succeeds and the credential expires within an hour; (b) one
    representative read per granted scope succeeds **in every configured region, probed
    independently** (unit R16, ADR 0087 §3) — a region's read failing does not abort
    another region's probe or another scope's, and one `read:<scope>` check is appended per
    `(scope, region)` pair, each carrying its `region`; (c) the role's trust policy is bound
    to **this grant's** audience and subject with `StringEquals`, not a wildcard; (d) the
    role carries no broad managed read-all policy. (c) and (d) are properties of the role,
    not of a region, and stay single checks no matter how many regions are configured
    (Review Note 3) — IAM is a global service, so the first configured region reaches it.

    **An empty/unconfigured `regions` blocks outright** (ADR 0087 §2, VD2): no exchange is
    attempted, and no other region is ever substituted in its place — not
    `AGENT_AWS_REGION`, not `"us-east-1"`. That silent default is exactly what this unit
    exists to remove.

    (a) is hard: it fails and the grant is `invalid` immediately. For (b), the grant reaches
    `active` once **every** granted scope has succeeded in **at least one** configured
    region (VD4) — computed only after every `(scope, region)` pair has been probed, never
    fail-fast mid-loop: a scope with zero passing regions is a hard failure (mirrors today's
    behavior for a single-region grant with no working region), while a scope with a mix of
    passing and failing regions still activates, the failing region recorded as `ok: false`
    evidence — the same spirit as VD5(d)'s existing over-privilege-still-activates
    precedent.

    (c) and (d) need `iam:GetRole` / `iam:ListAttachedRolePolicies`, which are **not** in
    the closed action list a grant gets (ADR 0078 §5) — so when IAM read is denied they
    report `checked: false` with the reason rather than inventing a verdict, and the closed
    list is not widened to make them pass. Over-privilege, when it *is* observable, is a
    **warning that still activates** the grant (VD5(d)): the customer's own IAM is the
    authority on what they choose to grant.
    """
    scopes = [s for s in (grant.get("feature_scopes") or "").split(",") if s]
    result: dict = {
        "cloud": "aws",
        "status": "invalid",
        "checks": [],
        "warnings": [],
        "last_error": None,
        # The one top-level connector failure class (ADR 0081 §3). `None` on a clean
        # `active` outcome; a class string otherwise. Filled by `_finalize`.
        "failure_class": None,
    }

    def _check(
        name: str,
        ok,
        detail: str,
        checked: bool = True,
        *,
        failure_class=None,
        remediation=None,
        region: Optional[str] = None,
    ):
        entry = {"check": name, "ok": ok, "checked": checked, "detail": detail}
        if region is not None:
            entry["region"] = region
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

    regions = [r for r in (regions or []) if r]
    if not regions:
        result["last_error"] = "region_configured: no AWS region is configured for this grant"
        _check(
            "region_configured",
            False,
            "No AWS region is configured for this grant. Configure at least one region in "
            "Settings -> Connect cloud before it can validate or be read from.",
        )
        return _finalize()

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
    except ImportError:
        # A missing optional SDK is raised inside OUR process, before any exchange with
        # the customer's cloud was attempted — the platform could not run the check, not
        # the customer's configuration failing it. Let it propagate to `check_failed`
        # (ADR 0081 §2, spec Review Note 4): the discriminator is structural (where the
        # exception originates), never a string match on its message.
        raise
    except Exception as exc:  # noqa: BLE001 — one legible failure, whatever the SDK raised
        result["last_error"] = f"exchange: {exc}"
        _check("exchange", False, str(exc), failure_class=classify_cloud_failure("aws", "exchange", exc))
        return _finalize()
    if credential is None:
        result["last_error"] = "exchange: no credential was returned for this grant"
        _check("exchange", False, "no credential was returned", failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    remaining = credential.seconds_remaining
    if remaining <= 0 or remaining > AWS_SESSION_DURATION_SECONDS + 60:
        result["last_error"] = (
            f"exchange: the assumed-role credential expires in {int(remaining)}s, which is "
            "outside the one-hour bound a federated read credential must respect"
        )
        _check("exchange", False, result["last_error"], failure_class=_FC.PLATFORM_ERROR.value)
        return _finalize()
    _check("exchange", True, f"assumed the role; credential expires in {int(remaining)}s")

    factory = client_factory or _default_aws_client_factory

    def _clients(service: str, region: str):
        return factory(service, credential, region)

    # (b) one representative read per granted scope, probed in every configured region
    # independently. A region's failure never aborts another region's probe or another
    # scope's — every (scope, region) pair gets its own check, and activation (VD4) is
    # decided only after the full loop below.
    scope_has_passing_region: Dict[str, bool] = {}
    # The last per-region failure text for a scope, kept so a scope that fails in every
    # configured region can still report the provider's own words in `last_error` — the
    # same substring a single-region grant's `last_error` has always carried.
    scope_last_error: Dict[str, str] = {}
    for scope in scopes:
        probe = _AWS_PROBES.get(scope)
        if probe is None:
            continue
        scope_has_passing_region[scope] = False
        for probe_region in regions:
            def _region_clients(service: str, _region: str = probe_region):
                return _clients(service, _region)

            try:
                detail = probe(_region_clients, probe_region)
            except ImportError:
                raise
            except Exception as exc:  # noqa: BLE001
                scope_last_error[scope] = str(exc)
                _check(
                    f"read:{scope}",
                    False,
                    str(exc),
                    region=probe_region,
                    failure_class=classify_cloud_failure("aws", f"read:{scope}", exc),
                )
                continue
            _check(f"read:{scope}", True, detail, region=probe_region)
            scope_has_passing_region[scope] = True

    role_arn = (grant.get("aws_role_arn") or "").strip()
    # Parsed straight out of the ARN the customer pasted back — NEVER reconstructed from
    # `AWS_ROLE_NAME_BASE` or the grant's `external_id`. A grant deployed before ADR 0084's
    # per-grant suffix carries the bare `VyomGridFederatedReadRole`, and it must keep
    # validating exactly as it did (ADR 0084 §1 *Consequences*, VD9, spec Review Note 7).
    role_name = role_arn.rsplit("/", 1)[-1] if role_arn else ""

    # (c) the trust policy is bound to THIS grant, not a wildcard. IAM is a global service,
    # so any one configured region reaches the same endpoint — the first is used, and this
    # stays a single check regardless of region count (Review Note 3).
    audience = (grant.get("audience") or "").strip()
    try:
        role = (_clients("iam", regions[0]).get_role(RoleName=role_name) or {}).get("Role") or {}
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
            _clients("iam", regions[0]).list_attached_role_policies(RoleName=role_name) or {}
        ).get("AttachedPolicies") or []
        names = [str(p.get("PolicyName") or "") for p in attached]
        overbroad = [n for n in names if n in AWS_OVERBROAD_POLICIES]
        _check(
            "least_privilege",
            not overbroad,
            f"attached managed policies: {names or 'none'}",
        )
        if overbroad:
            result["_over_privileged"] = True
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

    # Activation (VD4): every granted scope needed at least one passing region, decided
    # only now that the full (scope, region) loop above has run.
    failed_scopes = [s for s, ok in scope_has_passing_region.items() if not ok]
    if failed_scopes:
        first = failed_scopes[0]
        result["last_error"] = (
            f"read:{first}: {scope_last_error.get(first, 'failed in every configured region')}"
        )
        return _finalize()

    result["status"] = "active"
    return _finalize()
