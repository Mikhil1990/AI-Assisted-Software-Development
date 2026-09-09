"""unit R12 / spec phase-b/30 `tasks/05` — the *Connect cloud* panel's structural claims.

**What this is, and what it is not.** This repo has no frontend test runner (no vitest, no
React Testing Library, nothing under `tests/` that touches a `.tsx`), so these are
source-level assertions in the same shape as `tests/agent_core/test_cloud_query_readonly.py`:
they prove a required string or a required asymmetry is *present in the built source*, not
that a rendered tree contains it. That distinction is recorded honestly in the
implementation log rather than papered over — a rendered-tree assertion would be stronger
and is not what these are.

They still catch the regressions that matter, because every one of the claims below is a
property a well-meaning edit silently deletes:

- the customer-side revocation text, which VD7 makes a **UI obligation** — a confirm dialog
  that says "disconnected" while a live trust relationship stands has misinformed the admin;
- `pipeline_read` rendering on AWS **and nowhere else** (ADR 0078 §5 / Review Note 7) —
  "fixing the asymmetry" for visual symmetry is the exact regression the Review Note names;
- the three-state validate rendering, since collapsing `checked: false` into pass or fail is
  the naive rendering both the AWS (F6) and GCP (§6.6) field records predict;
- `write_capable_roles` being read from its own field rather than by parsing warning prose,
  which is why the validator emits that field at all (VD5(d));
- the admin/member read-write split (ADR 0045).

The last test is the important one, and it exists because of what `tasks/04` shipped past
496 green tests: an injectable seam that every test injects is untested. The frontend
analogue is a client type that no test ever compares against the shape the API actually
returns. So `test_cloud_grant_typescript_type_matches_the_live_api_body` builds a real
grant through the real route and compares the real response's keys against the real
`CloudGrant` interface — no stubbing on either side.
"""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_monitoring import api

from .test_cloud_grants import _app, _h, _mint_pat

# `api` is a package since the ADR 0088 split (agent_monitoring/api/__init__.py), so the
# frontend tree is one level further up than when api was a single module.
_SRC = Path(api.__file__).resolve().parent.parent / "frontend" / "src"
_CONNECT = sorted((_SRC / "components" / "ConnectCloud").glob("*.ts*"))
_TYPES = _SRC / "types.ts"
_API_TS = _SRC / "api.ts"


@pytest.fixture(scope="module")
def settings_src() -> str:
    """The Connect-cloud module.

    Unit R14 `tasks/01` extracted the connect flow out of `Settings.tsx` (which had grown
    past 2,100 lines with eight unrelated panels) into its own file, a behaviour-preserving
    move verified with `tsc -b && npm run build` before any change. That file was later
    split again into `components/ConnectCloud/`, so the panel is now the *folder*: this
    concatenates every module in it, which is the same text corpus the single file was, and
    covers any module added to the panel later without anyone updating this fixture.
    """
    assert _CONNECT, "ConnectCloud panel folder not found — every assertion below would vacuously pass"
    return "\n".join(p.read_text(encoding="utf-8") for p in _CONNECT)


@pytest.fixture(scope="module")
def panel_modules() -> dict:
    """The same sources keyed by module name, for the assertions that slice *between* two
    components. Concatenation order is alphabetical and therefore arbitrary, so a slice like
    "everything from OverPrivilegeBanner to EvidencePanel" is only meaningful inside the one
    module that declares both ends."""
    assert _CONNECT, "ConnectCloud panel folder not found"
    return {p.name: p.read_text(encoding="utf-8") for p in _CONNECT}


def test_disconnect_dialog_names_the_customer_side_revocation_per_cloud(settings_src):
    """VD7 as a UI obligation: the text must be on the confirm dialog, not only in the
    DELETE response body, and it must name the action that is still theirs *per cloud*."""
    assert "CLOUD_REVOCATION_STEP" in settings_src
    for cloud, needle in {
        "aws": "IAM OIDC identity provider",
        "gcp": "Workload Identity Pool provider",
        "azure": "enterprise application",
    }.items():
        assert needle in settings_src, f"the {cloud} revocation step is not named"

    # The dialog body — not the response body — has to carry "does NOT revoke access".
    dialog = settings_src[settings_src.index("<ConfirmDialog") :]
    assert "does NOT revoke access" in dialog
    assert "CLOUD_REVOCATION_STEP[cloud]" in dialog


def test_pipeline_read_renders_on_aws_and_is_absent_from_azure_and_gcp(settings_src):
    """ADR 0078 §5 / Review Note 7. Rendering it *disabled* on the other two would promise
    a capability that cannot exist — Azure Pipelines is ADO+PAT and GitHub Actions is a
    GitHub App token, so neither is on a cloud IAM plane. Absent, not greyed out."""
    block = settings_src[
        settings_src.index("const CLOUD_SCOPES") : settings_src.index("const CLOUD_LABEL")
    ]
    per_cloud = {
        cloud: block[block.index(f"  {cloud}: [") : block.index("],", block.index(f"  {cloud}: ["))]
        for cloud in ("aws", "gcp", "azure")
    }
    assert "pipeline_read" in per_cloud["aws"]
    assert "pipeline_read" not in per_cloud["gcp"]
    assert "pipeline_read" not in per_cloud["azure"]
    # And nothing anywhere renders a disabled scope checkbox.
    assert not re.search(r"<input[^>]*type=\"checkbox\"[^>]*disabled", settings_src)


def test_validate_report_renders_three_states_not_two(settings_src):
    """AWS field record F6 / GCP §6.6 / Azure §6.5: `checked: false` is neither a pass nor
    a failure. It is the EXPECTED answer on a correctly least-privileged grant, because the
    check needs a permission the closed role list deliberately does not ask for."""
    # Anchored on the check-rendering region rather than on `function ValidationReport`:
    # the three-state derivation now lives in the `checkState`/`CheckRow` helpers that sit
    # ABOVE the report component, so a slice starting at the component would miss the very
    # thing this test exists to guard and go green on a two-state rewrite.
    report = settings_src[settings_src.index("const CHECK_STATE_BADGE") :]
    assert '!c.checked ? "unverified"' in report
    assert "could not verify" in report
    assert "CLOUD_UNVERIFIABLE_COPY" in report
    assert "we did not ask " in settings_src  # the one sentence the middle state needs


def test_over_privilege_warning_is_beside_the_badge_and_never_collapsible(panel_modules):
    """VD5(d) / Azure §6.6 / ADR 0081 §1 / spec `tasks/03` Criteria 6, 7.

    unit R14 `tasks/03` moved the over-privilege warning out of `ValidationReport` (which is
    only on screen mid-flow) into `OverPrivilegeBanner`, rendered right after
    `cloud-grant-head` on every load — "beside the green badge, until the customer narrows
    the grant". Two regressions this guards:

    - **the Azure-only-field trap (Criterion 6):** keying only on `write_capable_roles`
      (which the validator populates on Azure alone) silently shows nothing for an AWS role
      carrying `ReadOnlyAccess` or a GCP SA carrying `roles/viewer`. The banner must also
      key on the stored top-level class `over_privileged`, which both prose and structured
      paths drive (playbook §3).
    - **burying it (Criterion 7):** it must be a plain block, never a `<details>` or inside
      one — the one grant where the read-and-propose guarantee is void.
    """
    # `ValidationReport.tsx` declares the report and then the banner; the banner runs to the
    # end of that module (ADR 0081 §1 keeps the two together on purpose).
    validation_src = panel_modules["ValidationReport.tsx"]
    banner = validation_src[validation_src.index("function OverPrivilegeBanner") :]
    # Both signals — the Azure structured field AND the connector-generic stored class.
    assert "grant.write_capable_roles" in banner
    assert 'grant.validation_failure_class === "over_privileged"' in banner
    # A plain <div>, not a disclosure widget.
    assert "<details" not in banner
    assert '<div className="urgency-banner cloud-overprivilege">' in banner

    # Rendered beside the badge: after the head, before the editor branch — and for a
    # member too (state, not a mutation).
    card = panel_modules["CloudGrantCard.tsx"]
    head = card.index('className="cloud-grant-head"')
    mount = card.index("<OverPrivilegeBanner")
    editor = card.index("{!canEdit ? (")
    assert head < mount < editor, "the over-privilege banner is not beside the badge"

    # ValidationReport must NOT re-render the write-capable roles as its own banner — the
    # one place that judgement is rendered is the badge-adjacent banner. (It may still read
    # the field to decide whether to suppress a duplicate warnings block.)
    report = validation_src[
        validation_src.index("function ValidationReport") : validation_src.index(
            "function OverPrivilegeBanner"
        )
    ]
    assert "cloud-overprivilege" not in report
    assert "Write access granted" not in report


def test_member_sees_state_only_and_every_control_is_admin_gated(settings_src):
    """ADR 0045: the admin role gates configuration *mutation*. A member sees the grant's
    state; every editable control sits behind the editor branch.

    unit R14 (ADR 0082 §3) widened the editor branch from `isAdmin` to `canEdit`
    (`isAdmin || isDelegate`) so a delegation-link holder can run the paste-back and
    validate steps — but `canManage` (`isAdmin && !isDelegate`) still gates the
    config/destructive actions: create, disconnect, change the pre-flight answer, and
    issue a delegation link. A plain member has neither, so still sees the readonly
    branch."""
    card = settings_src[
        settings_src.index("function CloudGrantCard") : settings_src.index("function ConnectCloudSection")
    ]
    assert "{!canEdit ? (" in card
    assert "const canEdit = isAdmin || isDelegate;" in card
    assert "const canManage = isAdmin && !isDelegate;" in card
    editor_branch = card[card.index("{!canEdit ? (") :]
    # paste-back and validate are reachable by a delegate — inside the editor branch.
    for control in ("updateCloudGrant", "validateCloudGrant"):
        assert control in editor_branch, f"{control} is not inside the editor branch"
    # create / disconnect / delegate-link are admin-only: gated on canManage.
    assert "canManage && step === \"none\"" in card
    assert "canManage && grant && (" in card  # the disconnect button
    assert "canManage && grant && step !== \"connected\" && (" in card  # the DelegationPanel
    # An admin's own org role decides it, and only that.
    assert 'identity.role === "admin"' in settings_src


def test_the_panel_never_claims_to_run_the_artifact(settings_src):
    """Step 3 of the task file. This is the panel where the product's central security
    claim is either made legible or lost, so the claim is a named constant rather than
    prose someone trims to make a card shorter."""
    assert "CLOUD_NEVER_RUN_COPY" in settings_src
    assert "never executes it, never asks for a " in settings_src
    assert "never holds one" in settings_src


def test_a_first_failing_validate_is_presented_as_provisional(settings_src):
    """Azure §6.1: ARM takes ~45-90s to propagate role assignments, and an admin shown
    `invalid` inside that window goes looking for a mistake that does not exist."""
    assert "CLOUD_PROPAGATION_COPY" in settings_src
    assert "up to about 90 seconds" in settings_src
    assert "attempts <= 1" in settings_src, "the propagation note is not gated on the FIRST attempt"


def test_azure_offers_no_consent_link_and_explains_having_no_audience(settings_src):
    """VD11 / Azure §3.1 + §6.4. `/adminconsent` returns AADSTS1003031 for an app that
    requests no API permissions, and declaring one to make the page render is explicitly
    rejected. Azure's step 1 is a shell block; and with `audience` NULL (VD6a) the panel
    must state what *does* isolate the customer rather than showing an empty field."""
    assert "consent_url" not in settings_src.split("function CloudGrantCard")[1]
    assert "AZURE_ISOLATION_COPY" in settings_src
    assert "no audience for you to pin" in settings_src
    # The audience block is guarded so it renders only where one was actually minted.
    assert 'cloud === "azure" ? (' in settings_src


def test_the_client_schedules_no_revalidation(settings_src):
    """Review Note 8 / VD4 / ADR 0068. A "re-check daily" convenience looks reasonable in a
    diff and is the exact poller ADR 0068 rules out. Validation is on demand only."""
    api_ts = _API_TS.read_text(encoding="utf-8")
    cloud_api = api_ts[api_ts.index("// --- Customer-granted cloud access") : api_ts.index("// --- Onboarding")]
    src = settings_src + cloud_api
    assert not re.search(r"setInterval|setTimeout\([^)]*validate", src)


def test_cloud_grant_typescript_type_matches_the_live_api_body(tmp_path):
    """The one test that exercises the REAL response shape against the REAL client type.

    `tasks/04` shipped a defect past 496 green tests because every validator test injected
    `probe=`, so the real probes were never called by anything in the suite. The frontend
    form of that mistake is a hand-written client type that no test ever compares against
    what the deployed API actually returns. So: build a grant through the real route, take
    the real JSON, and require the `CloudGrant` interface to name exactly those keys —
    no more (a field the UI reads that does not exist) and no fewer (a field the API sends
    that the UI silently drops).
    """
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-shape", "admin-shape", role="admin")
    created = client.post(
        "/api/orgs/org-shape/cloud-grants",
        json={"cloud": "aws", "feature_scopes": ["infra_read", "pipeline_read"]},
        headers=_h(admin),
    )
    assert created.status_code == 201
    body = created.json()

    types_src = _TYPES.read_text(encoding="utf-8")
    iface = types_src[types_src.index("export interface CloudGrant {") :]
    iface = iface[: iface.index("\n}")]
    declared = set(re.findall(r"^\s{2}([a-z_]+)\??:", iface, re.MULTILINE))

    assert declared == set(body), (
        "the CloudGrant client type has drifted from what GET/POST .../cloud-grants "
        f"actually returns — API-only: {sorted(set(body) - declared)}; "
        f"type-only: {sorted(declared - set(body))}"
    )
    # And the listing the panel actually renders from returns the same shape.
    listed = client.get("/api/orgs/org-shape/cloud-grants", headers=_h(admin)).json()
    assert set(listed["grants"][0]) == declared


def test_validation_type_matches_a_real_over_privileged_azure_response():
    """A real payload, not a fixture invented to match the type.

    Captured from the live Azure validate against tenant B on 2026-09-03 (Azure field
    report §2.7): a `Contributor` assignment came back **`active`** — VD5(d)'s whole point
    — with `WRITE ACCESS GRANTED` ranked first in `warnings`, the roles repeated in
    `write_capable_roles`, and two checks carrying `checked: false`. Every one of those
    three is a shape a naive UI gets wrong, so the client type is asserted against them.

    `failure_class` was added by unit R13 `tasks/02` (ADR 0081 §3): this exact outcome —
    active, write-capable — now also carries the top-level class `over_privileged`, from
    the `write_capable_roles` signal. The fixture tracks that contract change.
    """
    live = json.loads(
        """
        {"cloud": "azure", "status": "active",
         "checks": [
           {"check": "exchange", "ok": true, "checked": true, "detail": "app-only token acquired"},
           {"check": "infra_read", "ok": true, "checked": true, "detail": "read 3 resources"},
           {"check": "scoped_to_resource_group", "ok": null, "checked": false,
            "detail": "not verifiable from here"},
           {"check": "least_privilege", "ok": false, "checked": true,
            "detail": "roles held: ['Contributor']"}],
         "warnings": ["WRITE ACCESS GRANTED - this platform's principal holds Contributor"],
         "write_capable_roles": ["Contributor"],
         "failure_class": "over_privileged",
         "last_error": null}
        """
    )
    types_src = _TYPES.read_text(encoding="utf-8")
    iface = types_src[types_src.index("export interface CloudGrantValidation {") :]
    iface = iface[: iface.index("\n}")]
    declared = set(re.findall(r"^\s{2}([a-z_]+)\??:", iface, re.MULTILINE))
    optional = set(re.findall(r"^\s{2}([a-z_]+)\?:", iface, re.MULTILINE))

    # `grant` and `remediation` are attached by the route, not by the validator, so they
    # are the declared fields a raw validator payload does not carry (`remediation` added
    # by unit R15 `tasks/01` — the T1 Guide, `null` on this `active` outcome).
    assert set(live) <= declared, f"the live payload carries fields the type omits: {sorted(set(live) - declared)}"
    assert declared - set(live) == {"grant", "remediation"}
    assert "write_capable_roles" in optional, (
        "write_capable_roles is Azure-only and absent on AWS/GCP responses — it must be "
        "optional in the type or every AWS validate breaks at runtime"
    )
    # The three shapes the UI must handle, present in one real payload.
    assert any(c["checked"] is False for c in live["checks"])
    assert any(c["ok"] is False and c["checked"] for c in live["checks"])
    assert live["status"] == "active" and live["write_capable_roles"]
