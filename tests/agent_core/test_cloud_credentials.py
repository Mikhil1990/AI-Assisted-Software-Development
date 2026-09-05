"""unit R12 / spec phase-b/30 `tasks/02` — the federated credential seam and the AWS grant.

Only the tests this task's Evaluation Criteria name (K7). The two properties they exist to
hold, both of which pass a naive reading and fail in reality:

- **`None` is a supported outcome, not an error** (Review Note 4). Every deployment that
  exists today has no grant; if resolution raised, all of them would break at once and no
  pre-existing test would notice, because no pre-existing test has a grant.
- **Least privilege is the deliverable** (Review Note 6). A template that carries
  `ReadOnlyAccess` "to get the read working" fails this unit's purpose with every test
  green, so the action list is asserted for **set equality**, not membership.
"""

import importlib.util
import json
import re
import types
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from agent_core import cloud_credentials, cloud_issuer

ISSUER = "https://issuer.test"
AUDIENCE = "aud-" + "f0" * 12
ROLE_ARN = "arn:aws:iam::733267416156:role/VyomGridFederatedReadRole"


def _pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def issuer_key(monkeypatch):
    monkeypatch.setenv(cloud_issuer.KIDS_ENV_VAR, "k1")
    monkeypatch.setenv("AGENT_CLOUD_ISSUER_KEY_K1", _pem())
    monkeypatch.setenv(cloud_issuer.ISSUER_URL_ENV_VAR, ISSUER)


def _grant(**overrides) -> dict:
    grant = {
        "org_id": "org-1",
        "cloud": "aws",
        "audience": AUDIENCE,
        "external_id": "ext-" + "9a" * 12,
        "feature_scopes": "infra_read",
        "aws_role_arn": ROLE_ARN,
        "status": "active",
    }
    grant.update(overrides)
    return grant


# --- The module imports without a cloud SDK -----------------------------------------


def test_import_succeeds_without_boto3():
    """`boto3` is deliberately not in the base venv; every SDK import is lazy, inside an
    adapter function. Asserted in a **subprocess** so an SDK another test imported cannot
    make this pass by accident."""
    assert importlib.util.find_spec("boto3") is None, "this asserts the no-boto3 case"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, agent_core.cloud_credentials as m; "
            "assert 'boto3' not in sys.modules; print(m.FEATURE_SCOPES)",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "infra_read" in result.stdout


# --- `None` is a supported outcome (Review Note 4) ----------------------------------


def _store(monkeypatch, grant, runtime_config=None):
    """Stand in for the two store reads so resolution never touches a real database.

    Patched as attributes on the real module rather than by swapping `sys.modules`:
    `from agent_monitoring import db` binds the package attribute, so a `sys.modules`
    substitution would silently not apply once anything else had imported it.
    """
    from agent_monitoring import db as monitoring_db

    monkeypatch.setattr(
        monitoring_db, "get_org_cloud_grant", lambda conn, org_id, cloud: grant
    )
    monkeypatch.setattr(
        monitoring_db, "get_org_runtime_config", lambda conn, org_id: runtime_config or {}
    )
    monkeypatch.setattr(
        monitoring_db,
        "get_connection",
        lambda *a, **k: pytest.fail("a conn was supplied; none should be opened"),
    )
    return monitoring_db


def test_resolve_returns_none_when_the_org_has_no_grant(monkeypatch):
    """The `execution_mode=local` and self-hosted path. NOT an exception — raising here
    would silently break every deployment that exists today (Review Note 4)."""
    _store(monkeypatch, None)
    assert (
        cloud_credentials.resolve_cloud_credential("aws", "org-1", "infra_read", conn=object())
        is None
    )


@pytest.mark.parametrize(
    "grant, why",
    [
        (_grant(status="pending"), "a grant that has not passed validation"),
        (_grant(status="invalid"), "a grant whose last validation failed"),
        (_grant(status="revoked"), "a revoked grant"),
        (_grant(feature_scopes="infra_read"), "a scope the admin did not tick"),
    ],
)
def test_resolve_returns_none_rather_than_raising(monkeypatch, grant, why):
    _store(monkeypatch, grant)
    feature = "observability_read" if grant["status"] == "active" else "infra_read"
    assert (
        cloud_credentials.resolve_cloud_credential("aws", "org-1", feature, conn=object())
        is None
    ), why


def test_every_cloud_has_an_adapter(monkeypatch):
    """All three clouds are first-class (ADR 0036) and all three now dispatch. This
    replaces `tasks/02`'s "azure has no adapter yet" test, which `tasks/04` made obsolete
    by building it — the fallback that test proved is now covered per-cloud by the
    grant-state tests above and by the Azure no-managed-identity test below."""
    assert set(cloud_credentials._ADAPTERS) == {"aws", "gcp", "azure"}


# --- The exchange, against a stubbed STS --------------------------------------------


class _StubSts:
    """Records the assertion it was handed, so the test can assert on the JWT's claims —
    "check what the adapter presented", not merely that a credential came back
    (Review Note 1)."""

    def __init__(self, expiry=None):
        self.seen = {}
        self._expiry = expiry or datetime.now(timezone.utc) + timedelta(seconds=3600)

    def assume_role_with_web_identity(self, **kwargs):
        self.seen = kwargs
        return {
            "Credentials": {
                "AccessKeyId": "ASIA-STUB",
                "SecretAccessKey": "stub-secret",
                "SessionToken": "stub-token",
                "Expiration": self._expiry,
            }
        }


@pytest.fixture
def stub_boto3(monkeypatch):
    sts = _StubSts()

    class _Boto3:
        @staticmethod
        def client(service, **kwargs):
            assert service == "sts"
            # Credential-free by construction: nothing of the customer's is presented.
            assert kwargs.get("aws_access_key_id") is None
            assert kwargs.get("aws_secret_access_key") is None
            return sts

    monkeypatch.setitem(sys.modules, "boto3", _Boto3)
    return sts


def test_exchange_returns_a_short_lived_credential_bound_to_the_grant(
    monkeypatch, issuer_key, stub_boto3
):
    _store(monkeypatch, _grant())
    credential = cloud_credentials.resolve_cloud_credential(
        "aws", "org-1", "infra_read", conn=object()
    )

    assert isinstance(credential, cloud_credentials.CloudCredential)
    assert credential.cloud == "aws"
    assert credential.grant_id == "org-1:aws"
    assert 0 < credential.seconds_remaining <= 3600
    assert credential.credential["aws_access_key_id"] == "ASIA-STUB"
    assert credential.credential["aws_session_token"] == "stub-token"

    claims = cloud_issuer.decode_without_verification(stub_boto3.seen["WebIdentityToken"])
    assert claims["aud"] == AUDIENCE
    assert claims["sub"] == "org:org-1"
    assert claims["iss"] == ISSUER
    assert stub_boto3.seen["RoleArn"] == ROLE_ARN


def test_a_half_configured_grant_fails_legibly_rather_than_silently(monkeypatch, issuer_key):
    """An *active* grant that cannot be exercised is an error — distinct from no grant at
    all, which is `None`."""
    _store(monkeypatch, _grant(aws_role_arn=None))
    with pytest.raises(cloud_credentials.CloudCredentialError, match="half-configured"):
        cloud_credentials.resolve_cloud_credential("aws", "org-1", "infra_read", conn=object())


# --- The generated template (Review Note 6) -----------------------------------------


def _template(scopes):
    return cloud_credentials.render_aws_combined_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=scopes,
    )


def _role(template):
    return template["Resources"]["VyomGridReadRole"]["Properties"]


def test_template_carries_no_broad_read_all_and_no_action_wildcard():
    import json

    rendered = json.dumps(_template(["infra_read", "observability_read", "pipeline_read"]))
    assert "ReadOnlyAccess" not in rendered
    assert "ViewOnlyAccess" not in rendered
    assert '"Action": "*"' not in rendered
    assert '"*"' not in json.dumps(_role(_template(["infra_read"]))["Policies"][0]
                                   ["PolicyDocument"]["Statement"][0]["Action"])
    # No managed policy can be attached at all — that is how ReadOnlyAccess gets in.
    assert "ManagedPolicyArns" not in _role(_template(["infra_read"]))


def test_trust_policy_pins_both_aud_and_sub_with_stringequals():
    statement = _role(_template(["infra_read"]))["AssumeRolePolicyDocument"]["Statement"][0]
    condition = statement["Condition"]
    assert list(condition) == ["StringEquals"], "StringLike / wildcards are never emitted"
    assert condition["StringEquals"] == {
        "issuer.test:aud": AUDIENCE,
        "issuer.test:sub": "org:org-1",
    }
    assert statement["Action"] == "sts:AssumeRoleWithWebIdentity"


@pytest.mark.parametrize(
    "scopes, expected",
    [
        (["infra_read"], {"tag:GetResources"}),
        (
            ["observability_read"],
            {"logs:FilterLogEvents", "logs:DescribeLogGroups"},
        ),
        (
            ["pipeline_read"],
            {"codepipeline:ListPipelines", "codepipeline:ListPipelineExecutions"},
        ),
        (
            ["infra_read", "observability_read", "pipeline_read"],
            {
                "tag:GetResources",
                "logs:FilterLogEvents",
                "logs:DescribeLogGroups",
                "codepipeline:ListPipelines",
                "codepipeline:ListPipelineExecutions",
            },
        ),
    ],
)
def test_inline_policy_actions_are_exactly_the_granted_set(scopes, expected):
    """Set equality, not membership: an extra action is exactly the failure Review Note 6
    describes, and a membership assertion would pass straight through it."""
    actions = _role(_template(scopes))["Policies"][0]["PolicyDocument"]["Statement"][0]["Action"]
    assert set(actions) == expected


def test_infra_read_only_template_mentions_no_logs_or_codepipeline_action():
    import json

    rendered = json.dumps(_template(["infra_read"])["Resources"])
    assert "logs:" not in rendered
    assert "codepipeline:" not in rendered


# --- unit R17 / ADR 0090 §1 — the issuer-trust / role split (spec phase-b/35 tasks/01) ---


def test_combined_template_is_structurally_identical_to_the_pre_task_renderer():
    """Review Note 1: the split must not change the first-connection (combined) artifact
    at all. This is `render_aws_cloudformation_template`'s exact pre-task output for these
    inputs, captured before `tasks/01` replaced it — diffed against the new renderer's
    output for the same inputs, not merely spot-checked."""
    pre_task_output = {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": (
            "Grants VyomGrid short-lived, read-only access to this AWS account by "
            "federation. Scopes granted: infra_read. No access key is minted and no "
            "credential leaves this account: VyomGrid presents a signed assertion from "
            "https://issuer.test and receives temporary credentials valid for at most one "
            "hour. Revoke at any time, alone and immediately, by deleting these two "
            "resources."
        ),
        "Resources": {
            "VyomGridOidcProvider": {
                "Type": "AWS::IAM::OIDCProvider",
                "Properties": {
                    "Url": "https://issuer.test",
                    "ClientIdList": [AUDIENCE],
                },
            },
            "VyomGridReadRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": "VyomGridFederatedReadRole",
                    "Description": (
                        "Read-only, federated, least-privilege access for VyomGrid. "
                        "Carries only the actions for the scopes the admin granted."
                    ),
                    "MaxSessionDuration": 3600,
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {"Federated": {"Ref": "VyomGridOidcProvider"}},
                                "Action": "sts:AssumeRoleWithWebIdentity",
                                "Condition": {
                                    "StringEquals": {
                                        "issuer.test:aud": AUDIENCE,
                                        "issuer.test:sub": "org:org-1",
                                    }
                                },
                            }
                        ],
                    },
                    "Policies": [
                        {
                            "PolicyName": "VyomGridLeastPrivilegeRead",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Sid": "VyomGridScopedRead",
                                        "Effect": "Allow",
                                        "Action": ["tag:GetResources"],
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
    assert _template(["infra_read"]) == pre_task_output


def test_issuer_trust_template_contains_only_the_provider():
    template = cloud_credentials.render_aws_issuer_trust_template(
        issuer_url=ISSUER, audience=AUDIENCE
    )
    assert list(template["Resources"]) == ["VyomGridOidcProvider"]
    assert template["Resources"]["VyomGridOidcProvider"]["Properties"]["ClientIdList"] == [
        AUDIENCE
    ]


def test_role_template_contains_only_the_role_and_takes_the_provider_arn_as_a_parameter():
    template = cloud_credentials.render_aws_role_template(
        issuer_url=ISSUER, audience=AUDIENCE, subject="org:org-1", feature_scopes=["infra_read"]
    )
    assert list(template["Resources"]) == ["VyomGridReadRole"]
    assert template["Parameters"]["OidcProviderArn"]["Type"] == "String"
    statement = template["Resources"]["VyomGridReadRole"]["Properties"][
        "AssumeRolePolicyDocument"
    ]["Statement"][0]
    assert statement["Principal"]["Federated"] == {"Ref": "OidcProviderArn"}


def test_aws_grant_role_and_stack_names_are_unchanged():
    """Eval criterion: `aws_grant_role_name`/`aws_grant_stack_name` were not touched by the
    split (VD7-adjacent — the task edits only the renderers)."""
    external_id = "9a" * 12
    assert cloud_credentials.aws_grant_role_name(external_id) == "VyomGridFederatedReadRole-9a9a9a9a"
    assert cloud_credentials.aws_grant_stack_name(external_id) == "vyomgrid-federated-read-9a9a9a9a"
    assert cloud_credentials.aws_grant_role_name("") == "VyomGridFederatedReadRole"
    assert cloud_credentials.aws_grant_stack_name("") == "vyomgrid-federated-read"


def test_aws_add_client_id_and_list_providers_commands():
    command = cloud_credentials.aws_add_client_id_command("arn:aws:iam::1:oidc-provider/x", AUDIENCE)
    assert command == (
        "aws iam add-client-id-to-open-id-connect-provider "
        f"--open-id-connect-provider-arn arn:aws:iam::1:oidc-provider/x --client-id {AUDIENCE}"
    )
    assert cloud_credentials.aws_list_providers_command() == "aws iam list-open-id-connect-providers"


# --- The connect-time validator (VD5) -----------------------------------------------


def _credential():
    return cloud_credentials.CloudCredential(
        cloud="aws",
        grant_id="org-1:aws",
        credential={"aws_access_key_id": "k", "aws_secret_access_key": "s", "aws_session_token": "t"},
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )


class _StubAwsClients:
    """A minimal AWS surface for the validator: the reads its granted scopes permit, plus
    the two IAM reads a grant does **not** get in production."""

    def __init__(self, *, fail=None, attached=(), trust_wildcard=False):
        self.fail = fail
        self.attached = attached
        self.trust_wildcard = trust_wildcard

    def __call__(self, service, credential, region):
        return {"resourcegroupstaggingapi": self, "logs": self, "codepipeline": self, "iam": self}[
            service
        ]

    def _maybe_fail(self, scope):
        if self.fail == scope:
            raise RuntimeError("AccessDeniedException: not authorized")

    def get_resources(self, **kwargs):
        self._maybe_fail("infra_read")
        return {"ResourceTagMappingList": [{"ResourceARN": "arn:aws:s3:::b"}]}

    def describe_log_groups(self, **kwargs):
        self._maybe_fail("observability_read")
        return {"logGroups": [{"logGroupName": "/aws/lambda/x"}]}

    def filter_log_events(self, **kwargs):
        self._maybe_fail("observability_read")
        return {"events": []}

    def list_pipelines(self, **kwargs):
        self._maybe_fail("pipeline_read")
        return {"pipelines": [{"name": "p"}]}

    def get_role(self, **kwargs):
        condition = (
            {"StringLike": {"issuer.test:aud": "*"}}
            if self.trust_wildcard
            else {"StringEquals": {"issuer.test:aud": AUDIENCE, "issuer.test:sub": "org:org-1"}}
        )
        return {
            "Role": {
                "AssumeRolePolicyDocument": {
                    "Statement": [{"Effect": "Allow", "Condition": condition}]
                }
            }
        }

    def list_attached_role_policies(self, **kwargs):
        return {"AttachedPolicies": [{"PolicyName": n} for n in self.attached]}


def _validate(clients, scopes="infra_read,observability_read,pipeline_read"):
    return cloud_credentials.validate_aws_grant(
        _grant(feature_scopes=scopes),
        "org-1",
        regions=["us-east-1"],
        exchange=_credential,
        client_factory=clients,
    )


def test_validate_marks_a_working_grant_active():
    outcome = _validate(_StubAwsClients())
    assert outcome["status"] == "active"
    assert outcome["last_error"] is None
    assert outcome["warnings"] == []
    assert {c["check"] for c in outcome["checks"]} >= {
        "exchange",
        "read:infra_read",
        "read:observability_read",
        "read:pipeline_read",
        "least_privilege",
    }


@pytest.mark.parametrize("scope", ["infra_read", "observability_read", "pipeline_read"])
def test_validate_marks_a_failed_read_invalid_and_names_the_scope(scope):
    outcome = _validate(_StubAwsClients(fail=scope))
    assert outcome["status"] == "invalid"
    assert scope in outcome["last_error"]
    assert "AccessDenied" in outcome["last_error"]


def test_validate_warns_on_readonlyaccess_but_still_activates():
    """VD5(d): over-privilege is a **warning that still activates** — never a silent pass,
    and never a hard block. The customer's own IAM is the authority on what they grant."""
    outcome = _validate(_StubAwsClients(attached=["ReadOnlyAccess"]))
    assert outcome["status"] == "active"
    assert any("ReadOnlyAccess" in w for w in outcome["warnings"])
    assert [c for c in outcome["checks"] if c["check"] == "least_privilege"][0]["ok"] is False


def test_validate_flags_a_wildcard_trust_policy():
    outcome = _validate(_StubAwsClients(trust_wildcard=True))
    check = [c for c in outcome["checks"] if c["check"] == "trust_policy_bound_to_this_grant"][0]
    assert check["ok"] is False
    assert any("StringEquals" in w for w in outcome["warnings"])


def test_a_pre_task_unsuffixed_grant_still_validates_active():
    """Spec phase-b/35 `tasks/01` Evaluation Criteria / Review Note 2: a grant fixture
    carrying pre-task (unsuffixed) `aws_role_arn` still validates `active` against a
    stubbed exchange. `validate_aws_grant` is untouched by the issuer-trust/role split
    (VD7) — this is a regression check, not new behavior."""
    grant = _grant(
        feature_scopes="infra_read",
        aws_role_arn="arn:aws:iam::733267416156:role/VyomGridFederatedReadRole",
    )
    outcome = cloud_credentials.validate_aws_grant(
        grant,
        "org-1",
        regions=["us-east-1"],
        exchange=_credential,
        client_factory=_StubAwsClients(),
    )
    assert outcome["status"] == "active"
    assert outcome["last_error"] is None


def test_validate_fails_when_the_exchange_expiry_is_out_of_bounds():
    def _long_lived():
        return cloud_credentials.CloudCredential(
            cloud="aws",
            grant_id="org-1:aws",
            credential={},
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )

    outcome = cloud_credentials.validate_aws_grant(
        _grant(),
        "org-1",
        regions=["us-east-1"],
        exchange=_long_lived,
        client_factory=_StubAwsClients(),
    )
    assert outcome["status"] == "invalid"
    assert "one-hour bound" in outcome["last_error"]


# --- The two-deep fallback message (Review Note 5) ----------------------------------


def test_failure_message_names_both_remediations():
    """An admin sent to the wrong screen is the regression here: the old text named only
    the secret store, so a hosted org that meant to federate would hunt for env vars."""
    from agent_core.integrations import aws_resource_query
    from agent_core.models.tenant import AwsEnvironment, TenantEnvironment

    class _NullResolver:
        def resolve(self, name, env_var=None, tenant_env=None):
            return None

    with pytest.raises(ValueError) as excinfo:
        aws_resource_query.query_live_resources_aws(
            TenantEnvironment(
                tenant_id="org-1", cloud_provider="aws", aws=AwsEnvironment(region="us-east-1")
            ),
            resolver=_NullResolver(),
        )
    message = str(excinfo.value)
    assert "cloud grant" in message and "Connect cloud" in message
    assert "AGENT_AWS_ACCESS_KEY_ID" in message and "secrets_manager_arn" in message


# =====================================================================================
# unit R12 / `tasks/03` — the GCP grant (Workload Identity Federation)
#
# The property that makes GCP stricter than AWS: both GCP call sites construct their client
# with **no credentials argument at all** today, so `None` must reproduce that exactly. A
# test that only checks "a credential was used" would pass while every existing ambient-ADC
# deployment broke (Review Note 4) — so these assert on the **constructor kwargs**.
# =====================================================================================


GCP_PROVIDER = (
    "projects/123456789/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc"
)
GCP_SA = "vyomgrid-federated-read@example-project.iam.gserviceaccount.com"


def _gcp_grant(**overrides) -> dict:
    grant = {
        "org_id": "org-1",
        "cloud": "gcp",
        "audience": AUDIENCE,
        "external_id": "ext-" + "9a" * 12,
        "feature_scopes": "infra_read",
        "gcp_workload_identity_provider": GCP_PROVIDER,
        "gcp_service_account_email": GCP_SA,
        "status": "active",
    }
    grant.update(overrides)
    return grant


def _install_google_auth(monkeypatch, *, expiry=None, refuse=None):
    """A stand-in `google.auth` that records exactly what the adapter handed STS.

    Registered through `sys.modules` because the adapter imports it lazily *inside* the
    function — which is the property that keeps `import agent_core.cloud_credentials` free
    of every cloud SDK."""
    seen: dict = {}

    google = types.ModuleType("google")
    auth = types.ModuleType("google.auth")
    identity_pool = types.ModuleType("google.auth.identity_pool")
    transport = types.ModuleType("google.auth.transport")
    treq = types.ModuleType("google.auth.transport.requests")

    class SubjectTokenSupplier:
        pass

    class Credentials:
        def __init__(self, **kwargs):
            seen.update(kwargs)
            self.expiry = None

        def refresh(self, request):
            if refuse:
                raise RuntimeError(refuse)
            self.expiry = expiry or (
                datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=3600)
            )

    identity_pool.SubjectTokenSupplier = SubjectTokenSupplier
    identity_pool.Credentials = Credentials
    treq.Request = type("Request", (), {})
    treq.AuthorizedSession = type("AuthorizedSession", (), {})
    auth.identity_pool = identity_pool
    auth.transport = transport
    transport.requests = treq
    google.auth = auth

    for name, module in [
        ("google", google),
        ("google.auth", auth),
        ("google.auth.identity_pool", identity_pool),
        ("google.auth.transport", transport),
        ("google.auth.transport.requests", treq),
    ]:
        monkeypatch.setitem(sys.modules, name, module)
    return seen


# --- The module still imports with no Google SDK -------------------------------------


def test_import_succeeds_without_the_google_sdk():
    """Asserted in a **subprocess** so an SDK another test imported cannot make it pass by
    accident. The dev venv carries neither `boto3` nor `google-*`; the hosted image carries
    both, and the point is that importing this module pulls in neither either way."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, agent_core.cloud_credentials as m; "
            "assert not [k for k in sys.modules if k.split('.')[0] == 'google'], "
            "sorted(k for k in sys.modules if k.split('.')[0] == 'google'); "
            "print(m.gcp_role_bindings(['infra_read']))",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "roles/cloudasset.viewer" in result.stdout


# --- `None` is a supported outcome for GCP too (Review Note 4) -----------------------


def test_resolve_gcp_returns_none_when_the_org_has_no_grant(monkeypatch):
    """The ambient-ADC path, which is where **every** current GCP user is."""
    _store(monkeypatch, None)
    assert (
        cloud_credentials.resolve_cloud_credential("gcp", "org-1", "infra_read", conn=object())
        is None
    )


@pytest.mark.parametrize(
    "grant, why",
    [
        (_gcp_grant(status="pending"), "not validated yet"),
        (_gcp_grant(status="invalid"), "validation failed"),
        (_gcp_grant(status="revoked"), "revoked"),
        (_gcp_grant(feature_scopes="observability_read"), "the scope was not ticked"),
    ],
)
def test_resolve_gcp_returns_none_rather_than_raising(monkeypatch, grant, why):
    _store(monkeypatch, grant)
    assert (
        cloud_credentials.resolve_cloud_credential("gcp", "org-1", "infra_read", conn=object())
        is None
    ), why


# --- The exchange, against a stubbed STS ---------------------------------------------


def test_gcp_exchange_presents_this_grants_assertion_and_impersonates_the_account(
    monkeypatch, issuer_key
):
    """Checks **what was handed over** — the audience STS was addressed with, the
    impersonation target, and the claims inside the assertion itself (Review Note 1)."""
    seen = _install_google_auth(monkeypatch)
    _store(monkeypatch, _gcp_grant())

    credential = cloud_credentials.resolve_cloud_credential(
        "gcp", "org-1", "infra_read", conn=object()
    )

    assert isinstance(credential, cloud_credentials.CloudCredential)
    assert credential.cloud == "gcp"
    assert credential.grant_id == "org-1:gcp"
    assert 0 < credential.seconds_remaining <= 3600
    assert seen["audience"] == "//iam.googleapis.com/" + GCP_PROVIDER
    assert seen["service_account_impersonation_url"].endswith(
        f"/serviceAccounts/{GCP_SA}:generateAccessToken"
    )
    assertion = seen["subject_token_supplier"].get_subject_token(None, None)
    claims = cloud_issuer.decode_without_verification(assertion)
    assert claims["aud"] == AUDIENCE
    assert claims["sub"] == "org:org-1"
    assert claims["iss"] == ISSUER


def test_gcp_exchange_accepts_a_provider_name_already_carrying_the_iam_prefix(
    monkeypatch, issuer_key
):
    """Admins paste back whichever form gcloud showed them; both are normalized."""
    seen = _install_google_auth(monkeypatch)
    _store(
        monkeypatch,
        _gcp_grant(gcp_workload_identity_provider="//iam.googleapis.com/" + GCP_PROVIDER),
    )
    cloud_credentials.resolve_cloud_credential("gcp", "org-1", "infra_read", conn=object())
    assert seen["audience"] == "//iam.googleapis.com/" + GCP_PROVIDER


@pytest.mark.parametrize(
    "grant, expected",
    [
        (_gcp_grant(gcp_workload_identity_provider=""), "provider resource name"),
        (_gcp_grant(gcp_service_account_email=""), "service-account email"),
    ],
)
def test_a_half_configured_gcp_grant_fails_legibly(monkeypatch, issuer_key, grant, expected):
    """An `active` grant that cannot be exercised raises — silently falling back would hide
    a broken grant behind whatever ambient ADC happened to be lying around."""
    _store(monkeypatch, grant)
    with pytest.raises(cloud_credentials.CloudCredentialError) as excinfo:
        cloud_credentials.resolve_cloud_credential("gcp", "org-1", "infra_read", conn=object())
    assert expected in str(excinfo.value)


# --- The template (VD2, Review Note 6) -----------------------------------------------


def _render(scopes):
    return cloud_credentials.render_gcp_grant_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=scopes,
        project_id="example-project",
    )


@pytest.mark.parametrize(
    "scopes, expected",
    [
        (["infra_read"], {"roles/cloudasset.viewer"}),
        (
            ["observability_read"],
            {"roles/errorreporting.viewer", "roles/logging.viewer"},
        ),
        (
            ["infra_read", "observability_read"],
            {
                "roles/cloudasset.viewer",
                "roles/errorreporting.viewer",
                "roles/logging.viewer",
            },
        ),
    ],
)
def test_gcp_template_binds_exactly_the_roles_for_the_granted_scopes(scopes, expected):
    """**Set equality**, not membership — a template that quietly carried an extra role
    would pass a membership check (Review Note 6)."""
    rendered = _render(scopes)
    assert set(rendered["roles"]) == expected

    for text in (rendered["terraform"], "\n".join(rendered["gcloud"])):
        found = {
            token.strip("\"'")
            for token in re.findall(r"roles/[A-Za-z.]+", text)
            if not token.startswith("roles/iam.workloadIdentityUser")
        }
        assert found == expected, text


@pytest.mark.parametrize("scopes", [["infra_read"], ["observability_read"], ["infra_read", "observability_read"]])
def test_gcp_template_carries_no_broad_read_all_role(scopes):
    """`roles/viewer` is rejected exactly as `ReadOnlyAccess` is (ADR 0078 §5)."""
    rendered = _render(scopes)
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    for role in cloud_credentials.GCP_OVERBROAD_ROLES:
        assert role not in both, role


@pytest.mark.parametrize("scopes", [["infra_read"], ["observability_read"]])
def test_gcp_template_never_admits_the_whole_pool(scopes):
    """`principalSet://…/*` would let **every** identity in the pool impersonate the
    service account — the confused-deputy hole the per-grant subject exists to close."""
    rendered = _render(scopes)
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    assert "principalSet://" not in both
    assert not re.search(r"principal[Ss]et://[^\"'\s]*/\*", both)
    assert "principal://iam.googleapis.com/" in both
    assert both.count("/subject/org:org-1") >= 2


def test_gcp_template_pins_both_aud_and_sub_with_equality():
    rendered = _render(["infra_read"])
    condition = rendered["attribute_condition"]
    assert condition == f"assertion.aud == '{AUDIENCE}' && assertion.sub == 'org:org-1'"
    assert "*" not in condition
    assert f'--allowed-audiences="{AUDIENCE}"' in "\n".join(rendered["gcloud"])
    assert f'allowed_audiences = ["{AUDIENCE}"]' in rendered["terraform"]


def test_an_observability_only_gcp_template_mentions_no_cloudasset():
    """The scope the admin did not tick must leave no trace — neither a role nor an API
    enablement, since a stray `gcloud services enable` is a permission to nothing but is
    still a change to their project."""
    rendered = _render(["observability_read"])
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    assert "cloudasset" not in both
    assert rendered["apis"] == [
        "clouderrorreporting.googleapis.com",
        "iamcredentials.googleapis.com",
        "logging.googleapis.com",
    ]


def test_an_infra_only_gcp_template_enables_only_the_cloud_asset_api():
    rendered = _render(["infra_read"])
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    assert rendered["apis"] == ["cloudasset.googleapis.com", "iamcredentials.googleapis.com"]
    assert "clouderrorreporting" not in both and "logging.googleapis.com" not in both


@pytest.mark.parametrize(
    "scopes", [["infra_read"], ["observability_read"], ["infra_read", "observability_read"]]
)
def test_every_gcp_template_enables_iam_credentials_whatever_the_scope(scopes):
    """Regression, found on the first live run (2026-09-03): the STS exchange returned
    `200` and impersonation then failed `403 … IAM Service Account Credentials API has not
    been used in project … or it is disabled`.

    `iamcredentials` belongs to the **exchange**, not to any feature scope, so a purely
    scope-derived API list can never imply it — which is why it is a separate constant and
    why this test is parameterized over every scope combination rather than one."""
    rendered = _render(scopes)
    assert "iamcredentials.googleapis.com" in rendered["apis"]
    assert (
        'gcloud services enable iamcredentials.googleapis.com --project="$PROJECT_ID"'
        in rendered["gcloud"]
    )
    assert "iamcredentials" in rendered["terraform"]


def test_a_scopeless_gcp_template_is_refused_rather_than_widened():
    with pytest.raises(cloud_credentials.CloudCredentialError, match="roles/viewer"):
        _render([])


# --- unit R17 / ADR 0090 §2 — per-grant GCP resource names (spec phase-b/35 tasks/02) ----

GCP_EXTERNAL_ID = "abcd1234efgh"
GCP_ACCOUNT_ID_RE = re.compile(r"^[a-z](?:[-a-z0-9]{4,28}[a-z0-9])$")


def test_grant_name_suffix_is_byte_for_byte_the_same_as_the_aws_suffix():
    """The suffix derivation was lifted to a shared helper (`types.grant_name_suffix`);
    `aws_grant_name_suffix` is now a thin wrapper over it, and AWS's own behavior must be
    untouched."""
    assert cloud_credentials.grant_name_suffix(GCP_EXTERNAL_ID) == cloud_credentials.aws_grant_name_suffix(
        GCP_EXTERNAL_ID
    )
    assert cloud_credentials.grant_name_suffix(GCP_EXTERNAL_ID) == "abcd1234"


def test_gcp_template_ids_are_suffixed_with_the_grants_external_id():
    rendered = cloud_credentials.render_gcp_grant_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=["infra_read"],
        project_id="example-project",
        external_id=GCP_EXTERNAL_ID,
    )
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    suffix = cloud_credentials.grant_name_suffix(GCP_EXTERNAL_ID)
    assert f'POOL_ID="{cloud_credentials.GCP_DEFAULT_POOL_ID}-{suffix}"' in both
    assert f'PROVIDER_ID="{cloud_credentials.GCP_DEFAULT_PROVIDER_ID}-{suffix}"' in both
    assert f'SA_ID="{cloud_credentials.GCP_DEFAULT_SERVICE_ACCOUNT_ID}-{suffix}"' in both
    # None of the three collides with the unsuffixed pre-task defaults.
    assert f'POOL_ID="{cloud_credentials.GCP_DEFAULT_POOL_ID}"' not in both
    assert f'PROVIDER_ID="{cloud_credentials.GCP_DEFAULT_PROVIDER_ID}"' not in both
    assert f'SA_ID="{cloud_credentials.GCP_DEFAULT_SERVICE_ACCOUNT_ID}"' not in both


def test_gcp_service_account_id_stays_within_the_thirty_character_limit():
    """Review Note 3: the limit is a hard constraint, asserted by length and regex, not
    eyeballed."""
    suffix = cloud_credentials.grant_name_suffix(GCP_EXTERNAL_ID)
    service_account_id = f"{cloud_credentials.GCP_DEFAULT_SERVICE_ACCOUNT_ID}-{suffix}"
    assert len(service_account_id) <= 30
    assert GCP_ACCOUNT_ID_RE.match(service_account_id)


def test_gcp_template_with_no_external_id_reproduces_the_pre_task_unsuffixed_defaults():
    """An existing grant's re-render path, were it ever exercised, would not silently
    rename resources out from under it (VD4)."""
    rendered = cloud_credentials.render_gcp_grant_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=["infra_read"],
        project_id="example-project",
    )
    both = rendered["terraform"] + "\n".join(rendered["gcloud"])
    assert f'POOL_ID="{cloud_credentials.GCP_DEFAULT_POOL_ID}"' in both
    assert f'PROVIDER_ID="{cloud_credentials.GCP_DEFAULT_PROVIDER_ID}"' in both
    assert f'SA_ID="{cloud_credentials.GCP_DEFAULT_SERVICE_ACCOUNT_ID}"' in both


def test_a_pre_task_unsuffixed_gcp_grant_still_validates_active(monkeypatch):
    """Regression (Review Note 2): a grant deployed before per-grant naming, carrying the
    bare `gcp_workload_identity_provider`/`gcp_service_account_email` it always did, still
    validates — `_gcp_adapter` and `validate_gcp_grant`'s assertions are untouched (VD7)."""
    outcome = _validate_gcp(roles=["roles/cloudasset.viewer"])
    assert outcome["status"] == "active"
    assert outcome["last_error"] is None


def test_two_different_external_ids_never_collide():
    """The direct test of the bug this task fixes."""
    one = cloud_credentials.render_gcp_grant_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=["infra_read"],
        project_id="example-project",
        external_id="1111111111",
    )
    two = cloud_credentials.render_gcp_grant_template(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        subject="org:org-1",
        feature_scopes=["infra_read"],
        project_id="example-project",
        external_id="2222222222",
    )

    def _ids(rendered):
        text = "\n".join(rendered["gcloud"])
        pool = re.search(r'POOL_ID="([^"]+)"', text).group(1)
        provider = re.search(r'PROVIDER_ID="([^"]+)"', text).group(1)
        sa = re.search(r'SA_ID="([^"]+)"', text).group(1)
        return pool, provider, sa

    assert _ids(one) != _ids(two)


# --- The validator (VD5) --------------------------------------------------------------


def _gcp_credential(seconds=3600):
    return cloud_credentials.CloudCredential(
        cloud="gcp",
        grant_id="org-1:gcp",
        credential=object(),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=seconds),
    )


def _validate_gcp(*, scopes="infra_read,observability_read", fail=None, roles=(), **kw):
    def _probe(scope, credential, project):
        if fail == scope:
            raise RuntimeError("PermissionDenied: caller lacks permission")
        return f"{scope} read ok on {project}"

    defaults = {
        "exchange": _gcp_credential,
        "probe": _probe,
        "provider_reader": lambda credential, provider: {
            "attributeCondition": f"assertion.aud == '{AUDIENCE}' && assertion.sub == 'org:org-1'",
            "oidc": {"allowedAudiences": [AUDIENCE]},
        },
        "iam_policy_reader": lambda credential, project, sa: list(roles),
    }
    defaults.update(kw)
    return cloud_credentials.validate_gcp_grant(
        _gcp_grant(feature_scopes=scopes), "org-1", **defaults
    )


def test_validate_gcp_marks_a_working_grant_active():
    outcome = _validate_gcp(roles=["roles/cloudasset.viewer"])
    assert outcome["status"] == "active"
    assert outcome["last_error"] is None
    assert outcome["warnings"] == []
    assert {c["check"] for c in outcome["checks"]} >= {
        "exchange",
        "read:infra_read",
        "read:observability_read",
        "provider_bound_to_this_grant",
        "least_privilege",
    }


@pytest.mark.parametrize("scope", ["infra_read", "observability_read"])
def test_validate_gcp_marks_a_failed_read_invalid_and_names_the_scope(scope):
    outcome = _validate_gcp(fail=scope)
    assert outcome["status"] == "invalid"
    assert scope in outcome["last_error"]


@pytest.mark.parametrize("role", ["roles/viewer", "roles/editor", "roles/owner"])
def test_validate_gcp_warns_on_a_broad_role_but_still_activates(role):
    """VD5(d): the customer's own IAM is the authority on what they choose to grant."""
    outcome = _validate_gcp(roles=[role])
    assert outcome["status"] == "active"
    assert any(role in w for w in outcome["warnings"])


def test_validate_gcp_flags_a_wildcard_provider_condition():
    outcome = _validate_gcp(
        provider_reader=lambda credential, provider: {
            "attributeCondition": "assertion.aud == '*'",
            "oidc": {"allowedAudiences": ["*"]},
        },
    )
    assert outcome["status"] == "active"
    assert any("audience" in w for w in outcome["warnings"])


def test_validate_gcp_reports_not_verifiable_rather_than_widening_the_role_list():
    """The AWS precedent: when a check needs a permission the closed role list does not
    grant, it reports `checked: false` **with the reason** — the list is not widened to
    make our own validator pass."""

    def _denied(*args, **kwargs):
        raise RuntimeError("PermissionDenied: cloudasset.assets.searchAllIamPolicies")

    outcome = _validate_gcp(provider_reader=_denied, iam_policy_reader=_denied)
    assert outcome["status"] == "active"
    unchecked = {c["check"] for c in outcome["checks"] if not c["checked"]}
    assert unchecked == {"provider_bound_to_this_grant", "least_privilege"}
    for check in outcome["checks"]:
        if not check["checked"]:
            assert "not verifiable from here" in check["detail"]


def test_validate_gcp_rejects_an_out_of_bounds_expiry():
    outcome = _validate_gcp(exchange=lambda: _gcp_credential(seconds=24 * 3600))
    assert outcome["status"] == "invalid"
    assert "one-hour bound" in outcome["last_error"]


def test_validate_gcp_derives_the_project_from_the_service_account_email():
    seen = {}

    def _probe(scope, credential, project):
        seen["project"] = project
        return "ok"

    _validate_gcp(scopes="infra_read", probe=_probe, project=None)
    assert seen["project"] == "example-project"


# --- The two GCP call sites are *widened*, not merely handed a different credential ----
#
# This is the GCP-specific regression. Both clients took NO credentials argument until R12,
# so the no-grant path must construct them with the kwarg **absent** — not `credentials=
# None`, which is not the same thing to every google-cloud client. These assert on the
# constructor call itself, because that is the only place the difference shows (Review
# Note 4).


class _RecordingGcpClient:
    """Records the kwargs it was constructed with and answers the one read its module makes."""

    seen: list = []

    def __init__(self, **kwargs):
        type(self).seen.append(kwargs)

    def list_assets(self, request=None):
        return []

    def list_events(self, request=None):
        return []


def _install_google_cloud(monkeypatch):
    _RecordingGcpClient.seen = []

    google = sys.modules.get("google") or types.ModuleType("google")
    cloud = types.ModuleType("google.cloud")
    asset_v1 = types.ModuleType("google.cloud.asset_v1")
    errorreporting = types.ModuleType("google.cloud.errorreporting_v1beta1")

    asset_v1.AssetServiceClient = _RecordingGcpClient
    asset_v1.ContentType = types.SimpleNamespace(RESOURCE="RESOURCE")
    errorreporting.ErrorStatsServiceClient = _RecordingGcpClient
    cloud.asset_v1 = asset_v1
    cloud.errorreporting_v1beta1 = errorreporting
    google.cloud = cloud

    for name, module in [
        ("google", google),
        ("google.cloud", cloud),
        ("google.cloud.asset_v1", asset_v1),
        ("google.cloud.errorreporting_v1beta1", errorreporting),
    ]:
        monkeypatch.setitem(sys.modules, name, module)
    return _RecordingGcpClient


def _gcp_tenant_env():
    from agent_core.models.tenant import GcpEnvironment, TenantEnvironment

    return TenantEnvironment(
        tenant_id="org-1",
        cloud_provider="gcp",
        gcp=GcpEnvironment(secret_manager_project="example-project"),
    )


def _call_both_gcp_sites(monkeypatch, federated):
    """Drive both call sites with `resolve_cloud_credential` pinned to one answer."""
    from agent_core.integrations import gcp_resource_query
    from agent_core.integrations.observability import gcp_errors

    monkeypatch.setattr(
        cloud_credentials, "resolve_cloud_credential", lambda *a, **k: federated
    )
    recorder = _install_google_cloud(monkeypatch)
    tenant_env = _gcp_tenant_env()
    gcp_resource_query.query_live_resources_gcp(tenant_env)
    gcp_errors.query_gcp_errors("group-1", tenant_env=tenant_env)
    return recorder.seen


def test_with_no_grant_both_gcp_call_sites_omit_the_credentials_kwarg(monkeypatch):
    """The ambient-ADC path every current GCP user is on. `credentials` must be **absent**,
    not `None` — passing `None` explicitly is not equivalent for every google-cloud client,
    and this is the assertion that would have caught it."""
    seen = _call_both_gcp_sites(monkeypatch, None)
    assert len(seen) == 2
    for kwargs in seen:
        assert kwargs == {}, kwargs
        assert "credentials" not in kwargs


def test_with_an_active_grant_both_gcp_call_sites_pass_the_resolved_credentials(monkeypatch):
    sentinel = object()
    federated = cloud_credentials.CloudCredential(
        cloud="gcp",
        grant_id="org-1:gcp",
        credential=sentinel,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )
    seen = _call_both_gcp_sites(monkeypatch, federated)
    assert len(seen) == 2
    for kwargs in seen:
        assert kwargs["credentials"] is sentinel


@pytest.mark.parametrize("site", ["infra", "observability"])
def test_both_gcp_failure_messages_name_both_remediations(monkeypatch, site):
    """An admin sent to the wrong screen is the regression (Review Note 5). The old text
    named only ADC — and recommended `roles/viewer`, which is now rejected outright."""
    from agent_core.integrations import gcp_resource_query
    from agent_core.integrations.observability import gcp_errors
    from agent_core.models.tenant import GcpEnvironment, TenantEnvironment

    class _NullResolver:
        def resolve(self, name, env_var=None, tenant_env=None):
            return None

    monkeypatch.setattr(cloud_credentials, "resolve_cloud_credential", lambda *a, **k: None)
    tenant_env = TenantEnvironment(
        tenant_id="org-1", cloud_provider="gcp", gcp=GcpEnvironment()
    )

    with pytest.raises(ValueError) as excinfo:
        if site == "infra":
            gcp_resource_query.query_live_resources_gcp(tenant_env, resolver=_NullResolver())
        else:
            gcp_errors.query_gcp_errors(
                "group-1", resolver=_NullResolver(), tenant_env=tenant_env
            )
    message = str(excinfo.value)
    assert "cloud grant" in message and "Connect cloud" in message
    assert "AGENT_GCP_PROJECT_ID" in message
    assert "Application Default Credentials" in message
    assert "roles/viewer is no longer the recommended grant" in message


# --- The Azure grant (`tasks/04`, ADR 0080) ---------------------------------------------
#
# Azure is the one cloud where `None` has a cause the others do not: a managed-identity
# token is unobtainable off Azure compute (ADR 0080 §4), so an org may hold an `active`
# grant on a laptop or in CI and MUST still fall through to `ClientSecretCredential`. Every
# `None` test below is that case, not a "not built yet" placeholder.

AZURE_TENANT = "11111111-2222-3333-4444-555555555555"
AZURE_SUBSCRIPTION = "99999999-8888-7777-6666-555555555555"
AZURE_RESOURCE_GROUP = "rg-customer-app"
AZURE_WORKSPACE = "abcdabcd-1234-5678-9012-abcdabcdabcd"
UAMI_CLIENT_ID = "aaaaaaaa-0000-1111-2222-333333333333"
APP_CLIENT_ID = "bbbbbbbb-0000-1111-2222-444444444444"


def _azure_grant(**overrides) -> dict:
    grant = {
        "org_id": "org-1",
        "cloud": "azure",
        # VD6a / ADR 0080 §3: an azure grant carries NO minted claim, on purpose.
        "audience": None,
        "external_id": None,
        "feature_scopes": "infra_read",
        "azure_tenant_id": AZURE_TENANT,
        "azure_consent_status": "granted",
        "azure_subscription_id": AZURE_SUBSCRIPTION,
        "azure_resource_group": AZURE_RESOURCE_GROUP,
        "azure_log_analytics_workspace_id": AZURE_WORKSPACE,
        "status": "active",
    }
    grant.update(overrides)
    return grant


class _StubToken:
    def __init__(self, token="stub.eyJvaWQiOiAic3Atb2JqZWN0LWlkIn0.sig", expires_on=None):
        self.token = token
        self.expires_on = expires_on or int(
            (datetime.now(timezone.utc) + timedelta(seconds=3600)).timestamp()
        )


@pytest.fixture
def stub_azure_identity(monkeypatch):
    """Stand in for `azure.identity` so these tests run whether or not the azure extras are
    installed, and so the managed-identity leg can be made to fail on demand — which is the
    off-Azure-compute case the whole `None` contract exists for."""
    state = {"mi_raises": None, "assertion_calls": 0, "built": []}

    class _ManagedIdentityCredential:
        def __init__(self, client_id=None):
            state["uami_client_id"] = client_id

        def get_token(self, scope):
            state["mi_scope"] = scope
            state["assertion_calls"] += 1
            if state["mi_raises"] is not None:
                raise state["mi_raises"]
            return _StubToken("managed-identity-assertion")

    class _ClientAssertionCredential:
        def __init__(self, tenant_id, client_id, func):
            self.tenant_id = tenant_id
            self.client_id = client_id
            self.func = func
            state["built"].append(self)

        def get_token(self, scope):
            # The real credential calls the assertion callable to authenticate; calling it
            # here is what proves the adapter wired a *callable*, not a captured string.
            self.func()
            return _StubToken()

    module = types.ModuleType("azure.identity")
    module.ManagedIdentityCredential = _ManagedIdentityCredential
    module.ClientAssertionCredential = _ClientAssertionCredential
    module.ClientSecretCredential = object
    monkeypatch.setitem(sys.modules, "azure.identity", module)
    monkeypatch.setenv(cloud_credentials.AZURE_GRANT_UAMI_CLIENT_ID_ENV, UAMI_CLIENT_ID)
    monkeypatch.setenv(cloud_credentials.AZURE_GRANT_APP_CLIENT_ID_ENV, APP_CLIENT_ID)
    return state


def test_azure_resolve_returns_none_when_the_org_has_no_grant(monkeypatch):
    _store(monkeypatch, None)
    assert (
        cloud_credentials.resolve_cloud_credential("azure", "org-1", "infra_read", conn=object())
        is None
    )


def test_azure_resolve_returns_none_when_the_deployment_has_no_bindings(monkeypatch):
    """The self-hosted and `execution_mode=local` case: an `active` grant, but this runtime
    was never given the managed identity or the app registration. `None`, never an
    exception (ADR 0080 §4)."""
    monkeypatch.delenv(cloud_credentials.AZURE_GRANT_UAMI_CLIENT_ID_ENV, raising=False)
    monkeypatch.delenv(cloud_credentials.AZURE_GRANT_APP_CLIENT_ID_ENV, raising=False)
    _store(monkeypatch, _azure_grant())
    assert (
        cloud_credentials.resolve_cloud_credential("azure", "org-1", "infra_read", conn=object())
        is None
    )


def test_azure_resolve_returns_none_when_no_managed_identity_is_reachable(
    monkeypatch, stub_azure_identity
):
    """Off Azure compute the IMDS endpoint is simply not there. The adapter acquires the
    assertion **eagerly** precisely so this surfaces as a clean `None` at resolve time
    rather than as an opaque SDK error three frames later."""
    stub_azure_identity["mi_raises"] = RuntimeError("no managed identity endpoint found")
    _store(monkeypatch, _azure_grant())
    assert (
        cloud_credentials.resolve_cloud_credential("azure", "org-1", "infra_read", conn=object())
        is None
    )


def test_azure_resolve_raises_only_when_the_grant_is_half_configured(
    monkeypatch, stub_azure_identity
):
    """A missing tenant id is a broken grant, not a fallback: it can never work, so it
    fails legibly here rather than silently reading nothing."""
    _store(monkeypatch, _azure_grant(azure_tenant_id=None))
    with pytest.raises(cloud_credentials.CloudCredentialError, match="directory .tenant. ID"):
        cloud_credentials.resolve_cloud_credential(
            "azure", "org-1", "infra_read", conn=object()
        )


def test_azure_exchange_binds_the_customer_tenant_and_our_app(monkeypatch, stub_azure_identity):
    """Check what the adapter *presented*, not merely that a credential came back (Review
    Note 1). Isolation on Azure is the tenant boundary (ADR 0080 §3), so the tenant the
    credential is constructed with is the security-relevant value."""
    _store(monkeypatch, _azure_grant())
    credential = cloud_credentials.resolve_cloud_credential(
        "azure", "org-1", "infra_read", conn=object()
    )

    assert isinstance(credential, cloud_credentials.CloudCredential)
    assert credential.cloud == "azure"
    assert credential.grant_id == "org-1:azure"
    assert 0 < credential.seconds_remaining <= 3600
    built = stub_azure_identity["built"][-1]
    assert built.tenant_id == AZURE_TENANT, "the token must be scoped to the customer tenant"
    assert built.client_id == APP_CLIENT_ID
    assert stub_azure_identity["uami_client_id"] == UAMI_CLIENT_ID
    assert stub_azure_identity["mi_scope"] == cloud_credentials.AZURE_TOKEN_EXCHANGE_SCOPE
    # The assertion is a callable the SDK re-invokes on refresh, never a captured string.
    before = stub_azure_identity["assertion_calls"]
    built.func()
    assert stub_azure_identity["assertion_calls"] == before + 1


def test_azure_grant_never_mints_or_presents_a_claim(monkeypatch, stub_azure_identity):
    """VD6a: there is no field in an Entra managed-identity federated credential a per-org
    claim could live in, so an azure grant stores NULL and `mint_grant_assertion` is never
    reached. A minted-but-inert value would read as a control that does not exist."""
    grant = _azure_grant()
    assert grant["audience"] is None and grant["external_id"] is None

    def _explode(*a, **k):
        raise AssertionError("an azure grant must never reach mint_grant_assertion")

    monkeypatch.setattr(cloud_issuer, "mint_grant_assertion", _explode)
    _store(monkeypatch, grant)
    assert (
        cloud_credentials.resolve_cloud_credential("azure", "org-1", "infra_read", conn=object())
        is not None
    )


# --- The Azure consent artifact (Step 3, Review Note 6) ---------------------------------


def test_azure_template_scopes_reader_to_the_resource_group_never_the_subscription():
    """The criterion that catches the cheap branch: `Reader` at subscription scope reads
    every resource group in the subscription, and on Azure the SCOPE is the least-privilege
    control because `Reader` is `*/read` wherever it lands."""
    rendered = cloud_credentials.render_azure_grant_template(
        app_client_id=APP_CLIENT_ID,
        tenant_id=AZURE_TENANT,
        feature_scopes=["infra_read", "observability_read"],
        subscription_id=AZURE_SUBSCRIPTION,
        resource_group=AZURE_RESOURCE_GROUP,
    )
    assert rendered["roles"] == ["Reader", "Log Analytics Reader"]

    scopes = re.findall(r'--scope "([^"]+)"', "\n".join(rendered["commands"]))
    assert scopes, "the artifact must emit at least one role assignment"
    for scope in scopes:
        assert "/resourceGroups/" in scope, scope
        assert not re.fullmatch(r"/subscriptions/[^/]+", scope), (
            f"{scope} is a subscription-scope assignment — Review Note 6 forbids it"
        )

    reader = next(a for a in rendered["assignments"] if a["role"] == "Reader")
    assert reader["scope"] == (
        f"/subscriptions/{AZURE_SUBSCRIPTION}/resourceGroups/{AZURE_RESOURCE_GROUP}"
    )
    workspace = next(a for a in rendered["assignments"] if a["role"] == "Log Analytics Reader")
    assert workspace["scope"].startswith(reader["scope"] + "/providers/")
    assert "Microsoft.OperationalInsights/workspaces/" in workspace["scope"]


def test_azure_template_emits_only_the_roles_the_granted_scopes_need():
    """An `infra_read`-only grant must carry no observability role — asserted as set
    equality, not membership, so a widened list cannot pass."""
    rendered = cloud_credentials.render_azure_grant_template(
        app_client_id=APP_CLIENT_ID, tenant_id=AZURE_TENANT, feature_scopes=["infra_read"]
    )
    assert rendered["roles"] == ["Reader"]
    body = "\n".join(rendered["commands"])
    assert "Log Analytics Reader" not in body
    for forbidden in cloud_credentials.AZURE_WRITE_CAPABLE_ROLES:
        assert forbidden not in body, f"the artifact must never emit {forbidden}"


def test_azure_template_contains_no_minted_value_and_names_the_consent_url():
    """VD6a again, from the artifact side: nothing the customer runs carries an audience or
    external id, because an azure grant has neither."""
    rendered = cloud_credentials.render_azure_grant_template(
        app_client_id=APP_CLIENT_ID,
        tenant_id=AZURE_TENANT,
        feature_scopes=["infra_read", "observability_read"],
    )
    body = json.dumps(rendered)
    assert AUDIENCE not in body
    assert "audience" not in body.lower()
    assert rendered["consent_url"] == (
        f"https://login.microsoftonline.com/{AZURE_TENANT}/adminconsent"
        f"?client_id={APP_CLIENT_ID}"
    )


def test_azure_template_refuses_to_render_without_an_app_registration():
    with pytest.raises(cloud_credentials.CloudCredentialError, match="AGENT_AZURE_GRANT_APP"):
        cloud_credentials.render_azure_grant_template(
            app_client_id="", feature_scopes=["infra_read"]
        )


# --- unit R17 tasks/03 — org-scoped revocation (ADR 0090 §3, VD5/VD6) -------------------


def test_azure_role_removal_commands_mirror_the_create_assignments_exactly():
    """Review Note 5: the `delete` commands must name the exact role+scope pairs the
    `create` commands (`render_azure_grant_template`) already derived — set equality, not
    a guessed or hardcoded pair."""
    grant = _azure_grant(feature_scopes="infra_read,observability_read")
    rendered = cloud_credentials.render_azure_grant_template(
        app_client_id=APP_CLIENT_ID,
        tenant_id=AZURE_TENANT,
        feature_scopes=["infra_read", "observability_read"],
        subscription_id=AZURE_SUBSCRIPTION,
        resource_group=AZURE_RESOURCE_GROUP,
        workspace_name=AZURE_WORKSPACE,
    )
    create_pairs = {(a["role"], a["scope"]) for a in rendered["assignments"]}

    commands = cloud_credentials.azure_role_removal_commands(
        grant, app_client_id=APP_CLIENT_ID
    )
    delete_pairs = {
        (m.group(1), m.group(2))
        for line in commands
        for m in [re.search(r'--role "([^"]+)" --scope "([^"]+)"', line)]
        if m
    }
    assert delete_pairs == create_pairs
    assert any("az role assignment delete" in c for c in commands)
    assert not any("az ad sp delete" in c for c in commands), (
        "revocation of this org's own access must never delete the shared enterprise "
        "application (VD6)"
    )


def test_azure_role_removal_commands_empty_for_a_half_configured_grant():
    """A grant with no subscription/resource group yet has nothing to remove — an empty
    list, never a guessed scope and never an unhandled exception."""
    grant = _azure_grant(azure_subscription_id="", azure_resource_group="")
    assert cloud_credentials.azure_role_removal_commands(grant, app_client_id=APP_CLIENT_ID) == []


# --- The Azure validator (Step 4, VD5, Review Note 9) -----------------------------------


def _azure_validate(grant=None, *, probe=None, assignments=None, exchange=None):
    grant = grant or _azure_grant()
    credential = cloud_credentials.CloudCredential(
        cloud="azure",
        grant_id="org-1:azure",
        credential=object(),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )
    return cloud_credentials.validate_azure_grant(
        grant,
        "org-1",
        exchange=exchange or (lambda: credential),
        probe=probe or (lambda scope, cred, g: f"read {scope} ok"),
        object_id_reader=lambda cred: "sp-object-id",
        role_assignment_reader=lambda cred, g, oid: (
            assignments
            if assignments is not None
            else [{"role": "Reader", "scope": cloud_credentials.azure_grant_scope(g)}]
        ),
    )


def test_azure_validate_activates_on_a_passing_read():
    outcome = _azure_validate()
    assert outcome["status"] == "active"
    assert outcome["warnings"] == []
    assert [c["check"] for c in outcome["checks"]] == [
        "exchange",
        "read:infra_read",
        "scoped_to_resource_group",
        "least_privilege",
    ]


def test_azure_validate_marks_invalid_and_names_the_scope_that_failed():
    def _failing(scope, cred, grant):
        raise RuntimeError("AuthorizationFailed")

    outcome = _azure_validate(
        _azure_grant(feature_scopes="infra_read,observability_read"), probe=_failing
    )
    assert outcome["status"] == "invalid"
    assert outcome["last_error"].startswith("read:infra_read:")
    assert "AuthorizationFailed" in outcome["last_error"]


def test_azure_validate_is_invalid_when_no_credential_could_be_obtained():
    """The one `None` that IS a failure. At run time `None` means "fall back"; at validate
    time it means the exchange proved nothing, and the grant must not go `active`."""
    outcome = _azure_validate(exchange=lambda: None)
    assert outcome["status"] == "invalid"
    assert "must run on Azure compute" in outcome["last_error"]


def test_azure_validate_reports_a_write_capable_role_prominently_and_still_activates():
    """Review Note 9: read-and-propose (ADR 0057) rests on our principal being unable to
    apply anything, so `Contributor` is the first thing the admin reads — but the grant
    still activates, because their IAM is the authority (VD5(d))."""
    outcome = _azure_validate(
        assignments=[
            {"role": "Reader", "scope": f"/subscriptions/{AZURE_SUBSCRIPTION}/resourceGroups/{AZURE_RESOURCE_GROUP}"},
            {"role": "Contributor", "scope": f"/subscriptions/{AZURE_SUBSCRIPTION}/resourceGroups/{AZURE_RESOURCE_GROUP}"},
        ]
    )
    assert outcome["status"] == "active"
    assert outcome["write_capable_roles"] == ["Contributor"]
    assert outcome["warnings"][0].startswith("WRITE ACCESS GRANTED")
    assert "never applies a change" in outcome["warnings"][0]
    least_privilege = next(c for c in outcome["checks"] if c["check"] == "least_privilege")
    assert least_privilege["ok"] is False


def test_azure_validate_warns_on_a_subscription_scope_assignment_and_still_activates():
    outcome = _azure_validate(
        assignments=[{"role": "Reader", "scope": f"/subscriptions/{AZURE_SUBSCRIPTION}"}]
    )
    assert outcome["status"] == "active"
    assert any("subscription-scope assignment" in w for w in outcome["warnings"])
    scoped = next(c for c in outcome["checks"] if c["check"] == "scoped_to_resource_group")
    assert scoped["ok"] is False


def test_azure_validate_reports_unverifiable_checks_rather_than_inventing_a_verdict():
    """A grant carries no IAM read permission by design, so the role-assignment read can
    legitimately fail. That is `checked: false` with the reason — never a silent pass and
    never a fabricated `ok`."""
    grant = _azure_grant()
    credential = cloud_credentials.CloudCredential(
        cloud="azure",
        grant_id="org-1:azure",
        credential=object(),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )

    def _denied(cred, g, oid):
        raise RuntimeError("AuthorizationFailed: roleAssignments/read")

    outcome = cloud_credentials.validate_azure_grant(
        grant,
        "org-1",
        exchange=lambda: credential,
        probe=lambda scope, cred, g: "ok",
        object_id_reader=lambda cred: "sp-object-id",
        role_assignment_reader=_denied,
    )
    assert outcome["status"] == "active"
    unverified = [c for c in outcome["checks"] if c["checked"] is False]
    assert {c["check"] for c in unverified} == {
        "scoped_to_resource_group",
        "least_privilege",
    }
    assert all(c["ok"] is None for c in unverified)
    assert all("not verifiable from here" in c["detail"] for c in unverified)


def test_azure_grant_scope_is_empty_until_both_halves_are_pasted_back():
    """No subscription-scope fallback exists, deliberately: a half-configured grant must
    fail closed rather than silently widen to the whole subscription."""
    assert cloud_credentials.azure_grant_scope(_azure_grant(azure_resource_group=None)) == ""
    assert cloud_credentials.azure_grant_scope(_azure_grant(azure_subscription_id=None)) == ""


def test_azure_template_provisions_the_service_principal_without_any_api_permission():
    """Verified live 2026-09-03 against a real second tenant: the browser
    `/adminconsent` endpoint returns `AADSTS1003031` for this application and never renders
    a consent screen, because it consents to *API permissions* and this application requests
    none — it needs no Microsoft Graph access at all, only a service principal its customer's
    own RBAC assignments can name.

    So the artifact provisions with `az ad sp create`, which was proven to work in that same
    tenant. This test is the guard against a later session "fixing" the artifact back to the
    consent URL, which would require declaring a Graph permission we never exercise and would
    show up in the customer's own consent prompt (ADR 0078 §5)."""
    rendered = cloud_credentials.render_azure_grant_template(
        app_client_id=APP_CLIENT_ID,
        tenant_id=AZURE_TENANT,
        feature_scopes=["infra_read"],
        subscription_id=AZURE_SUBSCRIPTION,
        resource_group=AZURE_RESOURCE_GROUP,
    )
    body = "\n".join(rendered["commands"])
    assert f"az ad sp create --id {APP_CLIENT_ID}" in body
    # The role assignment must name the principal that step produced, not a hardcoded id.
    assert '--assignee-object-id "$SP_OBJECT_ID"' in body
    assert body.index("az ad sp create") < body.index("az role assignment create"), (
        "the principal must exist before a role can be assigned to it"
    )
    # No instruction may send the admin to the consent URL, which does not work here.
    assert not any("consent URL" in i for i in rendered["instructions"])
    # It is still reported, as a documented dead end for whoever asks why.
    assert rendered["consent_url"].endswith(f"adminconsent?client_id={APP_CLIENT_ID}")


# --- The DEFAULT probes, which the validator tests above stub past ------------------------
#
# `validate_azure_grant`'s tests inject `probe=`, so until these existed the real
# `_AZURE_PROBES` entries were never called by anything. That gap shipped a defect: the
# infra probe passed the `CloudCredential` **wrapper** into an ARM call that needs the inner
# `TokenCredential`, and the first hosted validate returned `invalid` with
# "'CloudCredential' object has no attribute 'get_token'". Both probes are handed the
# wrapper and both must unwrap it.


def _wrapped(inner):
    return cloud_credentials.CloudCredential(
        cloud="azure",
        grant_id="org-1:azure",
        credential=inner,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    )


def test_default_infra_probe_hands_arm_the_inner_token_credential(monkeypatch):
    inner = object()
    seen = {}

    def _fake_arm_get(credential, path, api_version):
        seen["credential"] = credential
        seen["path"] = path
        return {"value": [{"name": "one"}]}

    # Patch the module that *owns* the function, not the package: `_azure_probe_infra_read`
    # resolves `_azure_arm_get` in `cloud_credentials.azure`'s namespace, so a re-export on
    # the package `__init__` is not the name it looks up.
    monkeypatch.setattr(cloud_credentials.azure, "_azure_arm_get", _fake_arm_get)
    detail = cloud_credentials._AZURE_PROBES["infra_read"](_wrapped(inner), _azure_grant())

    assert seen["credential"] is inner, "the wrapper must be unwrapped before the ARM call"
    assert seen["path"] == (
        f"/subscriptions/{AZURE_SUBSCRIPTION}/resourceGroups/{AZURE_RESOURCE_GROUP}/resources"
    )
    assert "1 resource(s)" in detail


def test_default_observability_probe_hands_the_client_the_inner_credential(monkeypatch):
    inner = object()
    seen = {}

    class _LogsQueryClient:
        def __init__(self, credential):
            seen["credential"] = credential

        @staticmethod
        def query_workspace(workspace_id, query, timespan):
            seen["workspace_id"] = workspace_id
            return object()

    module = types.ModuleType("azure.monitor.query")
    module.LogsQueryClient = _LogsQueryClient
    monkeypatch.setitem(sys.modules, "azure.monitor.query", module)

    detail = cloud_credentials._AZURE_PROBES["observability_read"](
        _wrapped(inner), _azure_grant()
    )
    assert seen["credential"] is inner
    assert seen["workspace_id"] == AZURE_WORKSPACE
    assert AZURE_WORKSPACE in detail


@pytest.mark.parametrize("scope", ["infra_read", "observability_read"])
def test_default_probes_refuse_a_grant_with_no_scope_to_read(scope):
    """A half-configured grant must fail legibly, naming what to paste back — not raise an
    AttributeError three frames inside an SDK."""
    grant = _azure_grant(
        azure_resource_group=None, azure_log_analytics_workspace_id=None
    )
    with pytest.raises(cloud_credentials.CloudCredentialError, match="paste"):
        cloud_credentials._AZURE_PROBES[scope](_wrapped(object()), grant)
