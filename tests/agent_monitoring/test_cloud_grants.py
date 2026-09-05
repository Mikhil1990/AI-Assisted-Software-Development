"""unit R12 / spec phase-b/30 `tasks/01` (ADR 0078 + ADR 0080) — the cloud-grant OIDC
issuer, the `org_cloud_grants` record, and the admin-gated grant routes.

Mints real PATs and goes through `get_identity` end to end, like
`test_org_runtime_config.py` — the dependency override used elsewhere would mask the
admin-role check these routes depend on.

The two properties worth stating outright, because both pass a naive test and fail in
production (spec Review Notes 2 and 3):

- `/.well-known/*` must answer with **no credential at all**. The requests here send
  neither a cookie nor an `Authorization` header, deliberately.
- The JWKS must publish **every** configured key, not only the signing one, so a rotation
  can overlap.
"""

from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from agent_core import cloud_issuer
from agent_monitoring import api, auth, db

ISSUER = "https://issuer.test"


def _pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def two_keys(monkeypatch):
    """Two configured keys, `k1` signing and `k2` published — the mid-rotation state."""
    k1, k2 = _pem(), _pem()
    monkeypatch.setenv(cloud_issuer.KIDS_ENV_VAR, "k1,k2")
    monkeypatch.setenv("AGENT_CLOUD_ISSUER_KEY_K1", k1)
    monkeypatch.setenv("AGENT_CLOUD_ISSUER_KEY_K2", k2)
    monkeypatch.setenv(cloud_issuer.ISSUER_URL_ENV_VAR, ISSUER)
    return {"k1": k1, "k2": k2}


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_pat(db_path: Path, org_id: str, user_id: str, role: str = "member") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(
                conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id
            )
        db.add_org_member(conn, org_id, user_id, role=role)
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(
            conn, f"tok-{org_id}-{user_id}", user_id, org_id, "test", token_hash, prefix, None
        )
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


# --- The issuer's two public routes (Review Note 2) ---------------------------------


def test_wellknown_routes_are_public_and_unauthenticated(tmp_path, two_keys):
    """Both return 200 with NEITHER a session cookie NOR an Authorization header. A
    401/403/redirect here is a production failure, not a config issue: AWS STS and GCP STS
    fetch these anonymously at every exchange."""
    app, _ = _app(tmp_path)
    client = TestClient(app)

    for path in ("/.well-known/openid-configuration", "/.well-known/jwks.json"):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} -> {resp.status_code} {resp.text}"
        assert not resp.request.headers.get("authorization")
        assert not resp.request.headers.get("cookie")

    disco = client.get("/.well-known/openid-configuration").json()
    assert disco["issuer"] == ISSUER
    assert disco["jwks_uri"] == f"{ISSUER}/.well-known/jwks.json"
    assert disco["id_token_signing_alg_values_supported"] == ["RS256"]


def test_jwks_publishes_every_key_and_both_kids_verify(tmp_path, two_keys):
    """The overlap property (Review Note 3), tested directly: two keys configured, both
    published, and a token signed by *either* verifies against the published JWKS."""
    app, _ = _app(tmp_path)
    client = TestClient(app)

    jwks = client.get("/.well-known/jwks.json").json()
    assert [k["kid"] for k in jwks["keys"]] == ["k1", "k2"]
    assert all(k["kty"] == "RSA" and k["alg"] == "RS256" for k in jwks["keys"])
    assert not any("d" in k or "p" in k for k in jwks["keys"]), "JWKS must be public-only"

    by_kid = {k["kid"]: k for k in jwks["keys"]}
    for kid, pem in (("k1", two_keys["k1"]), ("k2", two_keys["k2"])):
        token = jwt.encode(
            {"iss": ISSUER, "sub": "org:o1", "aud": "aud-x"},
            pem,
            algorithm="RS256",
            headers={"kid": kid},
        )
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(by_kid[kid])
        claims = jwt.decode(token, public_key, algorithms=["RS256"], audience="aud-x")
        assert claims["sub"] == "org:o1"


def test_jwks_is_200_and_empty_when_issuer_unconfigured(tmp_path, monkeypatch):
    """A 200 with nothing to offer is honest; a 500 on an unauthenticated public route is
    not, and would be indistinguishable from an outage to a customer's STS."""
    monkeypatch.delenv(cloud_issuer.KIDS_ENV_VAR, raising=False)
    app, _ = _app(tmp_path)
    resp = TestClient(app).get("/.well-known/jwks.json")
    assert resp.status_code == 200 and resp.json() == {"keys": []}


# --- Minting (Step 3) ----------------------------------------------------------------


def test_minted_assertion_claims(two_keys):
    """`sub == org:<org_id>`, `aud ==` the grant's stored audience, and a lifetime well
    inside the 900s ceiling."""
    token = cloud_issuer.mint_grant_assertion("org-42", "opaque-audience-value")
    claims = cloud_issuer.decode_without_verification(token)
    assert claims["sub"] == "org:org-42"
    assert claims["aud"] == "opaque-audience-value"
    assert claims["exp"] - claims["iat"] <= 900
    assert claims["iss"] == ISSUER
    assert jwt.get_unverified_header(token)["kid"] == "k1", "signs with the first kid"


def test_minting_refuses_an_azure_grant(two_keys):
    """VD6a / ADR 0080 §3: azure grants carry no audience and never use this issuer."""
    with pytest.raises(cloud_issuer.CloudIssuerError, match="Azure"):
        cloud_issuer.mint_grant_assertion("org-42", "")


# --- The grant record and its routes -------------------------------------------------


def test_opaque_identifiers_are_unguessable_and_unique(tmp_path):
    """Two grants back to back get different opaque values, and neither leaks the org id
    (VD6 — a predictable external id reopens the confused-deputy problem)."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin_a = _mint_pat(db_path, "org-aud-a", "admin-a", role="admin")
    admin_b = _mint_pat(db_path, "org-aud-b", "admin-b", role="admin")

    a = client.post(
        "/api/orgs/org-aud-a/cloud-grants",
        json={"cloud": "aws", "feature_scopes": ["infra_read"]},
        headers=_h(admin_a),
    ).json()
    b = client.post(
        "/api/orgs/org-aud-b/cloud-grants",
        json={"cloud": "gcp", "feature_scopes": ["infra_read"]},
        headers=_h(admin_b),
    ).json()

    assert a["audience"] != b["audience"]
    assert a["external_id"] != b["external_id"]
    assert "org-aud-a" not in a["audience"] and "org-aud-a" not in a["external_id"]
    assert "org-aud-b" not in b["audience"] and "org-aud-b" not in b["external_id"]


def test_azure_grant_stores_null_identifiers_and_never_mints(tmp_path, monkeypatch):
    """VD6a: an Entra managed-identity FIC takes the fixed audience
    `api://AzureADTokenExchange` and can carry no per-org claim, so the columns are NULL
    rather than minted-and-inert. The minting helper must not even be reached."""
    def _boom(*a, **k):  # pragma: no cover - the assertion is that this never runs
        raise AssertionError("mint_opaque_identifier must not be called for an azure grant")

    monkeypatch.setattr(cloud_issuer, "mint_opaque_identifier", _boom)

    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-az", "admin-az", role="admin")

    body = client.post(
        "/api/orgs/org-az/cloud-grants",
        json={"cloud": "azure", "feature_scopes": ["infra_read", "observability_read"]},
        headers=_h(admin),
    ).json()
    assert body["audience"] is None and body["external_id"] is None

    conn = db.get_connection(db_path)
    try:
        row = db.get_org_cloud_grant(conn, "org-az", "azure")
    finally:
        conn.close()
    assert row["audience"] is None and row["external_id"] is None


def test_create_is_admin_only_and_starts_pending(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-g", "admin-g", role="admin")
    member = _mint_pat(db_path, "org-g", "member-g", role="member")
    payload = {"cloud": "aws", "feature_scopes": ["infra_read"]}

    assert client.post("/api/orgs/org-g/cloud-grants", json=payload, headers=_h(member)).status_code == 403
    resp = client.post("/api/orgs/org-g/cloud-grants", json=payload, headers=_h(admin))
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "pending"


def test_pipeline_read_is_aws_only(tmp_path):
    """ADR 0078 §5 / Review Note 7 — the asymmetry is deliberate and is refused, not
    silently dropped."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-p", "admin-p", role="admin")

    for cloud in ("gcp", "azure"):
        resp = client.post(
            "/api/orgs/org-p/cloud-grants",
            json={"cloud": cloud, "feature_scopes": ["infra_read", "pipeline_read"]},
            headers=_h(admin),
        )
        assert resp.status_code == 400, resp.text
        assert "aws-only" in resp.json()["detail"].lower()

    ok = client.post(
        "/api/orgs/org-p/cloud-grants",
        json={"cloud": "aws", "feature_scopes": ["pipeline_read"]},
        headers=_h(admin),
    )
    assert ok.status_code == 201 and ok.json()["feature_scopes"] == ["pipeline_read"]


def test_list_is_empty_not_404_for_an_org_with_no_grants(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-empty", "admin-e", role="admin")

    resp = client.get("/api/orgs/org-empty/cloud-grants", headers=_h(admin))
    assert resp.status_code == 200 and resp.json() == {"grants": []}


def test_list_needs_membership_not_admin_but_every_mutation_stays_admin(tmp_path):
    """`tasks/05`: a member sees the grant's STATE; only an admin may change it.

    Amended from admin-only in `tasks/01`. [ADR 0045](../../docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
    gates configuration *mutation*, and a read is not a mutation — "which clouds are we
    connected to, and are they healthy?" is state every member should be able to see, and
    under ADR 0078 the row holds no credential to withhold. The panel's read/write split
    is unbuildable without this: a member would get a 403 and see nothing at all.

    Asserted as a pair on purpose — loosening the read must not have loosened a write.
    """
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-mr", "admin-mr", role="admin")
    member = _mint_pat(db_path, "org-mr", "member-mr", role="member")
    outsider = _mint_pat(db_path, "org-other-mr", "outsider-mr", role="admin")

    payload = {"cloud": "aws", "feature_scopes": ["infra_read"]}
    assert client.post("/api/orgs/org-mr/cloud-grants", json=payload, headers=_h(admin)).status_code == 201

    listed = client.get("/api/orgs/org-mr/cloud-grants", headers=_h(member))
    assert listed.status_code == 200
    assert [g["cloud"] for g in listed.json()["grants"]] == ["aws"]
    assert listed.json()["grants"][0]["status"] == "pending"

    # A member of a DIFFERENT org still gets nothing — membership, not "any logged-in user".
    assert client.get("/api/orgs/org-mr/cloud-grants", headers=_h(outsider)).status_code == 403

    # Every mutation is unchanged: still admin-only.
    assert client.patch(
        "/api/orgs/org-mr/cloud-grants/aws",
        json={"aws_role_arn": "arn:aws:iam::123456789012:role/R"},
        headers=_h(member),
    ).status_code == 403
    assert client.post("/api/orgs/org-mr/cloud-grants/aws/validate", headers=_h(member)).status_code == 403
    assert client.delete("/api/orgs/org-mr/cloud-grants/aws", headers=_h(member)).status_code == 403


def test_delete_removes_the_row_and_names_the_customer_side_revocation(tmp_path):
    """VD7: our delete revokes nothing in the customer's account, and the response has to
    say which action is still theirs — asserted on the message text, not just the code."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-d", "admin-d", role="admin")
    client.post(
        "/api/orgs/org-d/cloud-grants",
        json={"cloud": "aws", "feature_scopes": ["infra_read"]},
        headers=_h(admin),
    )

    resp = client.delete("/api/orgs/org-d/cloud-grants/aws", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["revocation_required"] is True
    assert "IAM role" in body["message"] and "NOT revoked" in body["message"]

    # Disconnecting leaves no row for that cloud.
    assert client.get("/api/orgs/org-d/cloud-grants", headers=_h(admin)).json() == {"grants": []}
    conn = db.get_connection(db_path)
    try:
        assert db.get_org_cloud_grant(conn, "org-d", "aws") is None
    finally:
        conn.close()


def test_patch_merges_and_never_activates(tmp_path):
    """A partial PATCH must not clobber an unmentioned field (the failure VD1 cited), and
    an admin's consent claim must not set `active` — only a passing validate does (VD4)."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-m", "admin-m", role="admin")
    client.post(
        "/api/orgs/org-m/cloud-grants",
        json={"cloud": "azure", "feature_scopes": ["infra_read"]},
        headers=_h(admin),
    )

    after = client.patch(
        "/api/orgs/org-m/cloud-grants/azure",
        json={"azure_tenant_id": "749804a2-0e3b-4948-9a96-f692566fc8cb"},
        headers=_h(admin),
    ).json()
    assert after["azure_tenant_id"] == "749804a2-0e3b-4948-9a96-f692566fc8cb"
    assert after["feature_scopes"] == ["infra_read"], "an unmentioned field survives"
    assert after["status"] == "pending"

    consented = client.patch(
        "/api/orgs/org-m/cloud-grants/azure",
        json={"azure_consent_status": "granted"},
        headers=_h(admin),
    ).json()
    assert consented["azure_consent_status"] == "granted"
    assert consented["status"] == "pending", "consent is a claim, not an activation"
    assert consented["azure_tenant_id"] == "749804a2-0e3b-4948-9a96-f692566fc8cb"


def test_grant_row_holds_no_credential_column(tmp_path):
    """ADR 0078's actual property: there is no credential in existence to store, so no
    column may be able to hold one."""
    app, db_path = _app(tmp_path)
    TestClient(app)
    conn = db.get_connection(db_path)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(org_cloud_grants)")}
    finally:
        conn.close()
    forbidden = {"secret", "password", "client_secret", "access_key", "private_key", "token", "credential"}
    assert not {c for c in cols if any(f in c for f in forbidden)}


# ============ spec phase-b/30 `tasks/02` — the template and the validator ============
#
# End-to-end through the routes, with only `boto3` stubbed: the assertion is minted by the
# real issuer, the real adapter presents it, and the real validator reads the response —
# so what is under test is what the adapter *presented*, not merely that a value came back
# (Review Note 1).

from datetime import datetime, timedelta, timezone  # noqa: E402
import sys  # noqa: E402


def _grant_for(client, db_path, org: str, scopes, role_arn: str):
    admin = _mint_pat(db_path, org, f"admin-{org}", role="admin")
    resp = client.post(
        f"/api/orgs/{org}/cloud-grants",
        json={"cloud": "aws", "feature_scopes": scopes},
        headers=_h(admin),
    )
    assert resp.status_code == 201, resp.text
    # unit R16 (ADR 0087 VD2): validate blocks with no region configured, so every
    # existing caller of this helper needs one to keep reaching `active` as before.
    patched = client.patch(
        f"/api/orgs/{org}/cloud-grants/aws",
        json={"aws_role_arn": role_arn, "aws_regions": ["us-east-1"]},
        headers=_h(admin),
    )
    assert patched.status_code == 200, patched.text
    return admin, resp.json()["audience"]


class _StubAws:
    """One object standing in for every AWS client the flow touches."""

    def __init__(self, *, fail=None, attached=()):
        self.fail = fail
        self.attached = attached
        self.presented = {}

    # boto3 module surface
    def client(self, service, **kwargs):
        if service == "sts":
            assert kwargs.get("aws_access_key_id") is None
        return self

    def assume_role_with_web_identity(self, **kwargs):
        self.presented = kwargs
        return {
            "Credentials": {
                "AccessKeyId": "ASIA-STUB",
                "SecretAccessKey": "s",
                "SessionToken": "t",
                "Expiration": datetime.now(timezone.utc) + timedelta(seconds=3600),
            }
        }

    def get_resources(self, **kwargs):
        if self.fail == "infra_read":
            raise RuntimeError("AccessDeniedException: not authorized")
        return {"ResourceTagMappingList": []}

    def get_role(self, **kwargs):
        return {"Role": {"AssumeRolePolicyDocument": {"Statement": []}}}

    def list_attached_role_policies(self, **kwargs):
        return {"AttachedPolicies": [{"PolicyName": n} for n in self.attached]}


@pytest.fixture
def stub_boto3(monkeypatch):
    stub = _StubAws()
    monkeypatch.setitem(sys.modules, "boto3", stub)
    return stub


def test_template_route_is_admin_only_and_carries_least_privilege(tmp_path, two_keys):
    """VD2 + Review Note 6: the artifact the admin runs in their own console, carrying
    exactly the granted actions and no broad managed read-all."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, audience = _grant_for(
        client, db_path, "org-t", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )
    member = _mint_pat(db_path, "org-t", "member-t", role="member")

    assert (
        client.get(
            "/api/orgs/org-t/cloud-grants/aws/template?account_state=new", headers=_h(member)
        ).status_code
        == 403
    )

    resp = client.get(
        "/api/orgs/org-t/cloud-grants/aws/template?account_state=new", headers=_h(admin)
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["format"] == "cloudformation"
    role = body["template"]["Resources"]["VyomGridReadRole"]["Properties"]
    condition = role["AssumeRolePolicyDocument"]["Statement"][0]["Condition"]
    assert list(condition) == ["StringEquals"]
    assert condition["StringEquals"] == {
        "issuer.test:aud": audience,
        "issuer.test:sub": "org:org-t",
    }
    assert set(role["Policies"][0]["PolicyDocument"]["Statement"][0]["Action"]) == {
        "tag:GetResources"
    }
    assert "ReadOnlyAccess" not in resp.text and "ViewOnlyAccess" not in resp.text


def test_aws_template_route_requires_account_state_with_no_silent_default(tmp_path, two_keys):
    """Spec phase-b/35 `tasks/01` Evaluation Criteria (ADR 0090 §1, VD2): the panel's
    branching question has no silent default — omitting it is a 400, never a guess."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, _ = _grant_for(
        client, db_path, "org-nd", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    resp = client.get("/api/orgs/org-nd/cloud-grants/aws/template", headers=_h(admin))
    assert resp.status_code == 400

    resp = client.get(
        "/api/orgs/org-nd/cloud-grants/aws/template?account_state=maybe", headers=_h(admin)
    )
    assert resp.status_code == 400


def test_aws_template_route_existing_account_returns_role_only_template_and_commands(
    tmp_path, two_keys
):
    """`account_state=existing` returns the role-only stack — no `VyomGridOidcProvider`
    resource, taking the provider's ARN as a parameter — plus both new commands in the
    body (ADR 0090 §1)."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, audience = _grant_for(
        client, db_path, "org-ex", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    resp = client.get(
        "/api/orgs/org-ex/cloud-grants/aws/template?account_state=existing", headers=_h(admin)
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert list(body["template"]["Resources"]) == ["VyomGridReadRole"]
    assert body["template"]["Parameters"]["OidcProviderArn"]["Type"] == "String"
    assert audience in body["add_client_id_command"]
    assert body["list_providers_command"] == "aws iam list-open-id-connect-providers"
    # No quick-create for the existing-account branch — the provider ARN is not ours to
    # know in advance.
    assert "quick_create" not in body


def test_aws_template_route_new_account_still_renders_the_combined_stack_unchanged(
    tmp_path, two_keys
):
    """Review Note 1: an admin answering "no" to the branching question sees the same
    combined, single-stack artifact as before this task — no new step, no change to the
    common first-connection case."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, _ = _grant_for(
        client, db_path, "org-new", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    resp = client.get(
        "/api/orgs/org-new/cloud-grants/aws/template?account_state=new", headers=_h(admin)
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body["template"]["Resources"]) == {"VyomGridOidcProvider", "VyomGridReadRole"}
    assert "quick_create" in body


def test_validate_activates_a_working_grant_and_presents_this_grants_audience(
    tmp_path, two_keys, stub_boto3
):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, audience = _grant_for(
        client, db_path, "org-v", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    resp = client.post("/api/orgs/org-v/cloud-grants/aws/validate", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "active"
    assert body["grant"]["status"] == "active"
    assert body["last_error"] is None

    claims = cloud_issuer.decode_without_verification(stub_boto3.presented["WebIdentityToken"])
    assert claims["aud"] == audience
    assert claims["sub"] == "org:org-v"


def test_validate_marks_a_failing_read_invalid_and_names_the_scope(
    tmp_path, two_keys, monkeypatch
):
    monkeypatch.setitem(sys.modules, "boto3", _StubAws(fail="infra_read"))
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, _ = _grant_for(
        client, db_path, "org-x", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    body = client.post("/api/orgs/org-x/cloud-grants/aws/validate", headers=_h(admin)).json()
    assert body["status"] == "invalid"
    assert "infra_read" in body["last_error"]
    assert body["grant"]["status"] == "invalid"
    assert "infra_read" in body["grant"]["last_error"]


def test_validate_warns_on_readonlyaccess_but_still_activates(tmp_path, two_keys, monkeypatch):
    """VD5(d) — the customer's own IAM is the authority on what they choose to grant, so
    over-privilege is surfaced and the grant still becomes usable."""
    monkeypatch.setitem(sys.modules, "boto3", _StubAws(attached=["ReadOnlyAccess"]))
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, _ = _grant_for(
        client, db_path, "org-w", ["infra_read"], "arn:aws:iam::733267416156:role/R"
    )

    body = client.post("/api/orgs/org-w/cloud-grants/aws/validate", headers=_h(admin)).json()
    assert body["status"] == "active"
    assert any("ReadOnlyAccess" in w for w in body["warnings"])


# =====================================================================================
# unit R12 / `tasks/03` — the GCP grant through the routes
#
# The whole Google stack is stubbed through `sys.modules` rather than the adapter being
# monkeypatched, so these exercise the real `_gcp_adapter`, the real probes and the real
# VD5 checks — only the SDK boundary is fake.
# =====================================================================================

import types  # noqa: E402

GCP_PROVIDER = (
    "projects/123456789/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc"
)
GCP_SA = "vyomgrid-federated-read@example-project.iam.gserviceaccount.com"


def _gcp_grant_for(client, db_path, org: str, scopes):
    admin = _mint_pat(db_path, org, f"admin-{org}", role="admin")
    resp = client.post(
        f"/api/orgs/{org}/cloud-grants",
        json={"cloud": "gcp", "feature_scopes": scopes},
        headers=_h(admin),
    )
    assert resp.status_code == 201, resp.text
    patched = client.patch(
        f"/api/orgs/{org}/cloud-grants/gcp",
        json={
            "gcp_workload_identity_provider": GCP_PROVIDER,
            "gcp_service_account_email": GCP_SA,
        },
        headers=_h(admin),
    )
    assert patched.status_code == 200, patched.text
    return admin, resp.json()["audience"]


def _install_google(monkeypatch, *, audience, fail=None, sa_roles=("roles/cloudasset.viewer",)):
    """A stand-in for every Google module the GCP grant path touches."""
    presented: dict = {}

    class _Credentials:
        def __init__(self, **kwargs):
            presented.update(kwargs)
            self.expiry = None

        def refresh(self, request):
            self.expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
                seconds=3600
            )

    class _Response:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _AuthorizedSession:
        def __init__(self, credentials):
            self.credentials = credentials

        def get(self, url, params=None, timeout=None):
            if "searchAllIamPolicies" in url:
                return _Response(
                    {
                        "results": [
                            {
                                "policy": {
                                    "bindings": [
                                        {"role": role, "members": [f"serviceAccount:{GCP_SA}"]}
                                        for role in sa_roles
                                    ]
                                }
                            }
                        ]
                    }
                )
            return _Response(
                {
                    "attributeCondition": (
                        f"assertion.aud == '{audience}' && assertion.sub == 'org:{ORG_FOR_SUB[0]}'"
                    ),
                    "oidc": {"allowedAudiences": [audience]},
                }
            )

    class _Reader:
        def __init__(self, scope):
            self.scope = scope

        def _guard(self):
            if fail == self.scope:
                raise RuntimeError("PermissionDenied: caller lacks permission")

    class _AssetClient(_Reader):
        def __init__(self, **kwargs):
            super().__init__("infra_read")

        def list_assets(self, request=None):
            self._guard()
            return []

    class _ErrorStatsClient(_Reader):
        def __init__(self, **kwargs):
            super().__init__("observability_read")

        def list_group_stats(self, request=None):
            self._guard()
            return []

    class _LoggingClient(_Reader):
        def __init__(self, **kwargs):
            super().__init__("observability_read")

        def list_entries(self, **kwargs):
            self._guard()
            return []

    modules = {}
    google = types.ModuleType("google")
    auth = types.ModuleType("google.auth")
    identity_pool = types.ModuleType("google.auth.identity_pool")
    transport = types.ModuleType("google.auth.transport")
    treq = types.ModuleType("google.auth.transport.requests")
    cloud = types.ModuleType("google.cloud")
    asset_v1 = types.ModuleType("google.cloud.asset_v1")
    errorreporting = types.ModuleType("google.cloud.errorreporting_v1beta1")
    logging_v2 = types.ModuleType("google.cloud.logging_v2")

    identity_pool.SubjectTokenSupplier = type("SubjectTokenSupplier", (), {})
    identity_pool.Credentials = _Credentials
    treq.Request = type("Request", (), {})
    treq.AuthorizedSession = _AuthorizedSession
    asset_v1.AssetServiceClient = _AssetClient
    asset_v1.ContentType = types.SimpleNamespace(RESOURCE="RESOURCE")
    errorreporting.ErrorStatsServiceClient = _ErrorStatsClient
    logging_v2.Client = _LoggingClient

    auth.identity_pool = identity_pool
    auth.transport = transport
    transport.requests = treq
    cloud.asset_v1 = asset_v1
    cloud.errorreporting_v1beta1 = errorreporting
    cloud.logging_v2 = logging_v2
    google.auth = auth
    google.cloud = cloud

    modules.update(
        {
            "google": google,
            "google.auth": auth,
            "google.auth.identity_pool": identity_pool,
            "google.auth.transport": transport,
            "google.auth.transport.requests": treq,
            "google.cloud": cloud,
            "google.cloud.asset_v1": asset_v1,
            "google.cloud.errorreporting_v1beta1": errorreporting,
            "google.cloud.logging_v2": logging_v2,
        }
    )
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    return presented


#: The org the stubbed provider document claims to be pinned to. Set per test so the
#: "bound to THIS grant" check is exercised against the org actually under test.
ORG_FOR_SUB = ["org-g"]


def test_gcp_template_route_is_admin_only_and_carries_least_privilege(tmp_path, two_keys):
    """The GCP half of VD2 + Review Note 6, through the route the Settings panel calls."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin, audience = _gcp_grant_for(client, db_path, "org-gt", ["infra_read"])
    member = _mint_pat(db_path, "org-gt", "member-gt", role="member")

    assert (
        client.get("/api/orgs/org-gt/cloud-grants/gcp/template", headers=_h(member)).status_code
        == 403
    )

    resp = client.get("/api/orgs/org-gt/cloud-grants/gcp/template", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["format"] == "gcloud+terraform"
    assert body["roles"] == ["roles/cloudasset.viewer"]
    assert body["apis"] == ["cloudasset.googleapis.com", "iamcredentials.googleapis.com"]
    assert body["attribute_condition"] == (
        f"assertion.aud == '{audience}' && assertion.sub == 'org:org-gt'"
    )
    both = body["gcloud"] + body["terraform"]
    assert "roles/viewer" not in both
    assert "roles/editor" not in both and "roles/owner" not in both
    assert "principalSet://" not in both
    assert "principal://iam.googleapis.com/" in both


def test_gcp_validate_activates_a_working_grant_and_presents_this_grants_assertion(
    tmp_path, two_keys, monkeypatch
):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    ORG_FOR_SUB[0] = "org-gv"
    admin, audience = _gcp_grant_for(
        client, db_path, "org-gv", ["infra_read", "observability_read"]
    )
    presented = _install_google(monkeypatch, audience=audience)

    resp = client.post("/api/orgs/org-gv/cloud-grants/gcp/validate", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "active"
    assert body["grant"]["status"] == "active"
    assert body["last_error"] is None
    assert body["warnings"] == []

    # What was actually handed over, not merely that a credential came back (Review Note 1).
    assert presented["audience"] == "//iam.googleapis.com/" + GCP_PROVIDER
    assert presented["service_account_impersonation_url"].endswith(
        f"/serviceAccounts/{GCP_SA}:generateAccessToken"
    )
    claims = cloud_issuer.decode_without_verification(
        presented["subject_token_supplier"].get_subject_token(None, None)
    )
    assert claims["aud"] == audience and claims["sub"] == "org:org-gv"


@pytest.mark.parametrize("scope", ["infra_read", "observability_read"])
def test_gcp_validate_marks_a_failing_read_invalid_and_names_the_scope(
    tmp_path, two_keys, monkeypatch, scope
):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    ORG_FOR_SUB[0] = "org-gf"
    admin, audience = _gcp_grant_for(
        client, db_path, "org-gf", ["infra_read", "observability_read"]
    )
    _install_google(monkeypatch, audience=audience, fail=scope)

    body = client.post(
        "/api/orgs/org-gf/cloud-grants/gcp/validate", headers=_h(admin)
    ).json()
    assert body["status"] == "invalid"
    assert scope in body["last_error"]
    assert body["grant"]["status"] == "invalid"
    assert scope in body["grant"]["last_error"]


def test_gcp_validate_warns_on_roles_viewer_but_still_activates(
    tmp_path, two_keys, monkeypatch
):
    """VD5(d) — over-privilege is surfaced, and the grant still becomes usable. The
    customer's own IAM is the authority on what they choose to grant."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    ORG_FOR_SUB[0] = "org-gw"
    admin, audience = _gcp_grant_for(client, db_path, "org-gw", ["infra_read"])
    _install_google(monkeypatch, audience=audience, sa_roles=("roles/viewer",))

    body = client.post(
        "/api/orgs/org-gw/cloud-grants/gcp/validate", headers=_h(admin)
    ).json()
    assert body["status"] == "active"
    assert body["grant"]["status"] == "active"
    assert any("roles/viewer" in w for w in body["warnings"])


# ============ spec phase-b/30 `tasks/04` — the Azure template and validator ============
#
# Azure's artifact carries **no minted value** (VD6a), so unlike AWS and GCP there is no
# audience to assert on. What is security-relevant here is the *scope* of each emitted role
# assignment: `Reader` is `*/read` at whatever scope it lands on, so a subscription-scope
# assignment is the cheap branch Review Note 6 exists to catch.

AZ_TENANT = "11111111-2222-3333-4444-555555555555"
AZ_SUBSCRIPTION = "99999999-8888-7777-6666-555555555555"
AZ_RESOURCE_GROUP = "rg-customer-app"
AZ_APP_CLIENT_ID = "bbbbbbbb-0000-1111-2222-444444444444"


def _azure_grant_for(client, db_path, org: str, scopes, *, bindings=True):
    admin = _mint_pat(db_path, org, f"admin-{org}", role="admin")
    client.post(
        f"/api/orgs/{org}/cloud-grants",
        json={"cloud": "azure", "feature_scopes": scopes},
        headers=_h(admin),
    )
    if bindings:
        client.patch(
            f"/api/orgs/{org}/cloud-grants/azure",
            json={
                "azure_tenant_id": AZ_TENANT,
                "azure_subscription_id": AZ_SUBSCRIPTION,
                "azure_resource_group": AZ_RESOURCE_GROUP,
                "azure_log_analytics_workspace_id": "ws-guid",
                "azure_consent_status": "granted",
            },
            headers=_h(admin),
        )
    return admin


def test_azure_template_route_scopes_reader_to_the_resource_group(tmp_path, monkeypatch):
    """Review Note 6 through the route the Settings panel calls. The emitted `--scope` must
    name a resource group — never the subscription."""
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-t", ["infra_read", "observability_read"])
    member = _mint_pat(db_path, "org-az-t", "member-az-t", role="member")

    assert (
        client.get("/api/orgs/org-az-t/cloud-grants/azure/template", headers=_h(member)).status_code
        == 403
    )

    resp = client.get("/api/orgs/org-az-t/cloud-grants/azure/template", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["format"] == "consent+az"
    assert body["roles"] == ["Reader", "Log Analytics Reader"]
    assert body["consent_url"] == (
        f"https://login.microsoftonline.com/{AZ_TENANT}/adminconsent"
        f"?client_id={AZ_APP_CLIENT_ID}"
    )
    for assignment in body["assignments"]:
        assert "/resourceGroups/" in assignment["scope"], assignment
    assert f"/subscriptions/{AZ_SUBSCRIPTION}/resourceGroups/{AZ_RESOURCE_GROUP}" in body["commands"]
    # Never a write-capable role, and never a minted claim (VD6a).
    for forbidden in ("Contributor", "Owner", "User Access Administrator"):
        assert forbidden not in resp.text
    assert body.get("audience") is None


def test_azure_template_route_emits_only_the_granted_roles(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-i", ["infra_read"])

    body = client.get(
        "/api/orgs/org-az-i/cloud-grants/azure/template", headers=_h(admin)
    ).json()
    assert body["roles"] == ["Reader"]
    assert "Log Analytics Reader" not in body["commands"]


def test_azure_template_route_needs_no_oidc_issuer(tmp_path, monkeypatch):
    """ADR 0080 §1: the Azure leg federates through a managed identity in our own tenant,
    so our OIDC issuer has no part in it. A deployment with no issuer configured must still
    render an Azure artifact — the AWS and GCP branches 503 here, and Azure must not."""
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    monkeypatch.delenv(cloud_issuer.ISSUER_URL_ENV_VAR, raising=False)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-n", ["infra_read"])

    resp = client.get("/api/orgs/org-az-n/cloud-grants/azure/template", headers=_h(admin))
    assert resp.status_code == 200, resp.text


def test_azure_template_route_503s_without_an_app_registration(tmp_path, monkeypatch):
    """The deployment-misconfiguration case, told apart from a customer mistake: 503, not
    400 — there is nothing the admin can do about it."""
    monkeypatch.delenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", raising=False)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-x", ["infra_read"])

    resp = client.get("/api/orgs/org-az-x/cloud-grants/azure/template", headers=_h(admin))
    assert resp.status_code == 503, resp.text


def test_azure_validate_route_activates_and_records_the_result(tmp_path, monkeypatch):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-v", ["infra_read"])

    from agent_core import cloud_credentials

    seen = {}

    def _fake(grant, org_id, **kwargs):
        seen["grant"] = grant
        seen["org_id"] = org_id
        return {"cloud": "azure", "status": "active", "checks": [], "warnings": [], "last_error": None}

    monkeypatch.setattr(cloud_credentials, "validate_azure_grant", _fake)
    resp = client.post("/api/orgs/org-az-v/cloud-grants/azure/validate", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    assert resp.json()["grant"]["status"] == "active"
    # The validator is handed the grant's OWN scope bindings, never the deployment's.
    assert seen["grant"]["azure_subscription_id"] == AZ_SUBSCRIPTION
    assert seen["grant"]["azure_resource_group"] == AZ_RESOURCE_GROUP
    assert seen["org_id"] == "org-az-v"


def test_azure_validate_route_records_invalid_and_the_error(tmp_path, monkeypatch):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-az-f", ["infra_read"])

    from agent_core import cloud_credentials

    monkeypatch.setattr(
        cloud_credentials,
        "validate_azure_grant",
        lambda grant, org_id, **k: {
            "cloud": "azure",
            "status": "invalid",
            "checks": [],
            "warnings": [],
            "last_error": "read:infra_read: AuthorizationFailed",
        },
    )
    body = client.post("/api/orgs/org-az-f/cloud-grants/azure/validate", headers=_h(admin)).json()
    assert body["grant"]["status"] == "invalid"
    assert "AuthorizationFailed" in body["grant"]["last_error"]


def test_azure_scope_bindings_are_references_not_credentials(tmp_path):
    """Migration 0032 widened the row; the no-credential rule must still hold. A
    subscription GUID authorizes nothing without the customer's consent and role
    assignments, both of which live in their tenant."""
    app, db_path = _app(tmp_path)
    TestClient(app)
    conn = db.get_connection(db_path)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(org_cloud_grants)")}
    finally:
        conn.close()
    assert {
        "azure_subscription_id",
        "azure_resource_group",
        "azure_log_analytics_workspace_id",
    } <= cols
    forbidden = {"secret", "password", "client_secret", "access_key", "private_key", "token", "credential"}
    assert not {c for c in cols if any(f in c for f in forbidden)}


# --- unit R17 tasks/03 — Azure org-scoped revocation (ADR 0090 §3, VD5/VD6) -------------


def _activate_azure_grant(client, org: str, admin: str, monkeypatch) -> None:
    from agent_core import cloud_credentials

    monkeypatch.setattr(
        cloud_credentials,
        "validate_azure_grant",
        lambda grant, org_id, **k: {
            "cloud": "azure", "status": "active", "checks": [], "warnings": [], "last_error": None,
        },
    )
    resp = client.post(f"/api/orgs/{org}/cloud-grants/azure/validate", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    assert resp.json()["grant"]["status"] == "active"


def test_count_other_active_cloud_grants_by_tenant_sqlite(tmp_path):
    """The count excludes the requesting org's own row and any non-`active` sibling — the
    two properties Review Note 4 exists to pin down, verified directly against the sqlite
    backend (VD5)."""
    _, db_path = _app(tmp_path)
    conn = db.get_connection(db_path)
    try:
        for org in ("org-sib-a", "org-sib-b", "org-sib-c", "org-sib-d"):
            db.create_org(conn, org, name=org)
        db.upsert_org_cloud_grant(
            conn, "org-sib-a", "azure", feature_scopes="infra_read",
            azure_tenant_id=AZ_TENANT, status="active",
        )
        db.upsert_org_cloud_grant(
            conn, "org-sib-b", "azure", feature_scopes="infra_read",
            azure_tenant_id=AZ_TENANT, status="active",
        )
        # A `pending` sibling in the same tenant must not count (Review Note 4).
        db.upsert_org_cloud_grant(
            conn, "org-sib-c", "azure", feature_scopes="infra_read",
            azure_tenant_id=AZ_TENANT, status="pending",
        )
        # A different tenant entirely must not count.
        db.upsert_org_cloud_grant(
            conn, "org-sib-d", "azure", feature_scopes="infra_read",
            azure_tenant_id="99999999-0000-1111-2222-333333333333", status="active",
        )

        assert db.count_other_active_cloud_grants_by_tenant(
            conn, "org-sib-a", "azure", AZ_TENANT
        ) == 1
        assert db.count_other_active_cloud_grants_by_tenant(
            conn, "org-sib-b", "azure", AZ_TENANT
        ) == 1
        # An org with no grant of its own sees BOTH active siblings.
        assert db.count_other_active_cloud_grants_by_tenant(
            conn, "org-sib-z", "azure", AZ_TENANT
        ) == 2
    finally:
        conn.close()


def test_count_other_active_cloud_grants_by_tenant_postgres_query_shape():
    """The postgres twin is never exercised against a live database in this suite (no PG
    in CI) — mirrored here at the query-shape level (ADR 0007): same predicate, `%s`
    placeholders, and it reads `cursor.fetchone()` through a context-managed cursor."""
    from agent_monitoring import db_postgres

    calls = {}

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params):
            calls["sql"] = sql
            calls["params"] = params

        def fetchone(self):
            return {"n": 2}

    class _FakeConn:
        def cursor(self):
            return _FakeCursor()

    result = db_postgres.count_other_active_cloud_grants_by_tenant(
        _FakeConn(), "org-x", "azure", AZ_TENANT
    )
    assert result == 2
    assert calls["params"] == ("azure", AZ_TENANT, "org-x")
    assert "COUNT(" in calls["sql"] and "status = 'active'" in calls["sql"]
    assert "org_id != %s" in calls["sql"] and "azure_tenant_id = %s" in calls["sql"]


def test_azure_delete_reports_a_sibling_without_leaking_its_identity(tmp_path, monkeypatch):
    """Evaluation Criterion: `DELETE .../cloud-grants/azure` names the boolean, never the
    count or the sibling org's id/name — grepped in the raw JSON, not eyeballed (VD5). The
    delete still succeeds regardless (VD7 from R12, unchanged)."""
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)

    admin_a = _azure_grant_for(client, db_path, "org-del-sib-a", ["infra_read"])
    _activate_azure_grant(client, "org-del-sib-a", admin_a, monkeypatch)
    admin_b = _azure_grant_for(client, db_path, "org-del-sib-b", ["infra_read"])
    _activate_azure_grant(client, "org-del-sib-b", admin_b, monkeypatch)

    resp = client.delete("/api/orgs/org-del-sib-a/cloud-grants/azure", headers=_h(admin_a))
    assert resp.status_code == 200, resp.text
    raw = resp.text
    assert resp.json()["other_orgs_share_tenant"] is True
    assert "org-del-sib-b" not in raw
    assert "admin-org-del-sib-b" not in raw

    # our row is still gone regardless of the sibling (VD7 from R12 is unchanged).
    conn = db.get_connection(db_path)
    try:
        assert db.get_org_cloud_grant(conn, "org-del-sib-a", "azure") is None
    finally:
        conn.close()


def test_azure_delete_reports_no_sibling_when_none_shares_the_tenant(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)

    admin = _azure_grant_for(client, db_path, "org-no-sib", ["infra_read"])
    _activate_azure_grant(client, "org-no-sib", admin, monkeypatch)

    resp = client.delete("/api/orgs/org-no-sib/cloud-grants/azure", headers=_h(admin))
    assert resp.status_code == 200, resp.text
    assert resp.json().get("other_orgs_share_tenant") in (False, None)


def test_azure_get_grant_surfaces_the_sibling_flag_before_the_delete_click(tmp_path, monkeypatch):
    """Step 4: the panel's confirm dialog reads `grant.other_orgs_share_tenant` from the
    already-fetched grant — this is the pre-delete read (mirrors `CLOUD_RECONNECT_COST`),
    not only the DELETE response nobody reads until after the click."""
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)

    admin_a = _azure_grant_for(client, db_path, "org-pre-a", ["infra_read"])
    _activate_azure_grant(client, "org-pre-a", admin_a, monkeypatch)
    admin_b = _azure_grant_for(client, db_path, "org-pre-b", ["infra_read"])
    _activate_azure_grant(client, "org-pre-b", admin_b, monkeypatch)

    body = client.get("/api/orgs/org-pre-a/cloud-grants/azure", headers=_h(admin_a)).json()
    assert body["other_orgs_share_tenant"] is True
    assert "org-pre-b" not in client.get(
        "/api/orgs/org-pre-a/cloud-grants/azure", headers=_h(admin_a)
    ).text


def test_azure_role_removal_commands_are_present_on_the_grant_body(tmp_path, monkeypatch):
    """`azure_role_removal_commands` is derived server-side onto every azure grant body —
    the panel must never rebuild it from a base string (same convention as
    `aws_stack_name`)."""
    monkeypatch.setenv("AGENT_AZURE_GRANT_APP_CLIENT_ID", AZ_APP_CLIENT_ID)
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _azure_grant_for(client, db_path, "org-cmds", ["infra_read", "observability_read"])

    body = client.get("/api/orgs/org-cmds/cloud-grants/azure", headers=_h(admin)).json()
    commands = body["azure_role_removal_commands"]
    assert any("az role assignment delete" in c and '--role "Reader"' in c for c in commands)
    assert any(
        "az role assignment delete" in c and '--role "Log Analytics Reader"' in c
        for c in commands
    )
    assert not any("az ad sp delete" in c for c in commands)


def test_azure_revocation_copy_leads_with_role_removal_not_app_deletion():
    """Both copy tables — the API response string and the panel's — must name
    role-assignment removal as the PRIMARY action and enterprise-application deletion as a
    labeled last resort, asserted on the text (Review Notes / Evaluation Criteria)."""
    from agent_monitoring.api import _helpers

    step = _helpers.CLOUD_GRANT_REVOCATION_STEP["azure"]
    assert "role assignment" in step.lower()
    assert "last resort" in step.lower()
    assert step.lower().index("role assignment") < step.lower().index("last resort")
