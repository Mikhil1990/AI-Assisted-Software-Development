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


def test_resolve_returns_none_for_a_cloud_with_no_adapter_yet(monkeypatch):
    """GCP is `tasks/03` and Azure `tasks/04`; until then they fall back, they do not fail."""
    _store(monkeypatch, _grant(cloud="gcp"))
    for cloud in ("gcp", "azure"):
        assert (
            cloud_credentials.resolve_cloud_credential(cloud, "org-1", "infra_read", conn=object())
            is None
        )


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
    return cloud_credentials.render_aws_cloudformation_template(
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
        region="us-east-1",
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
        region="us-east-1",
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
