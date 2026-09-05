import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { CloudGrantCard } from "./CloudGrantCard";
import { CLOUD_REVOCATION_STEP } from "./copy";
import type { CloudGrant } from "../../types";

const createCloudGrant = vi.fn();
const deleteCloudGrant = vi.fn();
const fetchCloudGrantTemplate = vi.fn();
const updateCloudGrant = vi.fn();
const validateCloudGrant = vi.fn();

vi.mock("../../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../api")>();
  return {
    ...actual,
    createCloudGrant: (...a: unknown[]) => createCloudGrant(...a),
    deleteCloudGrant: (...a: unknown[]) => deleteCloudGrant(...a),
    fetchCloudGrantTemplate: (...a: unknown[]) => fetchCloudGrantTemplate(...a),
    updateCloudGrant: (...a: unknown[]) => updateCloudGrant(...a),
    validateCloudGrant: (...a: unknown[]) => validateCloudGrant(...a),
  };
});

function makeGrant(overrides: Partial<CloudGrant> = {}): CloudGrant {
  return {
    cloud: "aws",
    audience: "aud-1",
    external_id: "ext-1",
    feature_scopes: ["infra_read"],
    preflight_can_create_identity: "yes",
    aws_role_arn: "arn:aws:iam::123456789012:role/VyomGridFederatedReadRole",
    aws_regions: ["us-east-1"],
    aws_stack_name: "vyomgrid-federated-read-ext1abcd",
    gcp_workload_identity_provider: null,
    gcp_service_account_email: null,
    azure_tenant_id: null,
    azure_consent_status: null,
    azure_subscription_id: null,
    azure_resource_group: null,
    azure_log_analytics_workspace_id: null,
    azure_role_removal_commands: [],
    other_orgs_share_tenant: false,
    status: "pending",
    last_validated_at: null,
    last_error: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    updated_by: null,
    checks: [],
    warnings: [],
    write_capable_roles: [],
    validation_failure_class: null,
    validation_denial_is_evidence: false,
    validation_raw_error: null,
    validated_by: null,
    last_check_attempted_at: null,
    delegation: null,
    ...overrides,
  };
}

afterEach(() => {
  createCloudGrant.mockReset();
  deleteCloudGrant.mockReset();
  fetchCloudGrantTemplate.mockReset();
  updateCloudGrant.mockReset();
  validateCloudGrant.mockReset();
});

describe("CloudGrantCard — creating a grant", () => {
  it("posts the selected scopes and the pre-flight answer", async () => {
    createCloudGrant.mockResolvedValue(makeGrant());
    render(
      <CloudGrantCard
        cloud="aws"
        grant={undefined}
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    fireEvent.click(screen.getByLabelText(/Observability read/));
    fireEvent.click(screen.getByLabelText("Yes, I can"));
    fireEvent.click(screen.getByRole("button", { name: /Connect AWS/ }));

    await waitFor(() =>
      expect(createCloudGrant).toHaveBeenCalledWith(
        "org-1",
        "aws",
        expect.arrayContaining(["infra_read", "observability_read"]),
        "yes"
      )
    );
  });
});

describe("CloudGrantCard — verify is the only path to active", () => {
  it("clicking Verify connection calls validateCloudGrant, and only that control does", async () => {
    const onChanged = vi.fn();
    fetchCloudGrantTemplate.mockResolvedValue({
      cloud: "aws",
      format: "json",
      filename: "template.json",
      instructions: ["do the thing"],
      template: { Resources: {} },
    });
    validateCloudGrant.mockResolvedValue({
      cloud: "aws",
      status: "active",
      checks: [],
      warnings: [],
      last_error: null,
      failure_class: null,
      grant: makeGrant({ status: "active" }),
    });

    render(
      <CloudGrantCard
        cloud="aws"
        grant={makeGrant()} // aws_role_arn + aws_regions set → step "verify"
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={onChanged}
      />
    );

    const verifyButton = await screen.findByRole("button", { name: "Verify connection" });
    fireEvent.click(verifyButton);

    await waitFor(() => expect(validateCloudGrant).toHaveBeenCalledWith("org-1", "aws", undefined));
    expect(createCloudGrant).not.toHaveBeenCalled();
    expect(updateCloudGrant).not.toHaveBeenCalled();
  });
});

describe("CloudGrantCard — disconnect", () => {
  it("names the customer-side revocation step in the confirm dialog before deleting", async () => {
    deleteCloudGrant.mockResolvedValue({ ok: true, cloud: "aws", revocation_required: true, message: "" });
    render(
      <CloudGrantCard
        cloud="aws"
        grant={makeGrant({ status: "active" })}
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Disconnect AWS/ }));

    const dialog = await screen.findByRole("alertdialog");
    expect(dialog.textContent).toContain(CLOUD_REVOCATION_STEP.aws);
    expect(deleteCloudGrant).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Remove our record" }));
    await waitFor(() => expect(deleteCloudGrant).toHaveBeenCalledWith("org-1", "aws"));
  });
});

// unit R17 tasks/03 (VD5, ADR 0090 §3) — the sibling-tenant warning renders only for an
// active Azure grant whose pre-delete read reported a sibling, never for AWS/GCP and never
// when there is none. Both branches, per the spec Evaluation Criterion.
describe("CloudGrantCard — Azure sibling-tenant warning", () => {
  function azureGrant(overrides: Partial<CloudGrant> = {}): CloudGrant {
    return makeGrant({
      cloud: "azure",
      audience: null,
      external_id: null,
      aws_role_arn: null,
      aws_regions: [],
      aws_stack_name: null,
      azure_tenant_id: "11111111-2222-3333-4444-555555555555",
      azure_consent_status: "granted",
      azure_subscription_id: "99999999-8888-7777-6666-555555555555",
      azure_resource_group: "rg-customer-app",
      azure_log_analytics_workspace_id: "ws-guid",
      azure_role_removal_commands: [
        'az role assignment delete --assignee-object-id "$SP_OBJECT_ID" --role "Reader" --scope "/subscriptions/99999999-8888-7777-6666-555555555555/resourceGroups/rg-customer-app"',
      ],
      status: "active",
      ...overrides,
    });
  }

  it("warns when the pre-delete read reports a sibling", async () => {
    deleteCloudGrant.mockResolvedValue({ ok: true, cloud: "azure", revocation_required: true, message: "" });
    render(
      <CloudGrantCard
        cloud="azure"
        grant={azureGrant({ other_orgs_share_tenant: true })}
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Disconnect Azure/ }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog.textContent).toMatch(/other org shares this Entra tenant/i);
    expect(dialog.textContent).toContain("az role assignment delete");
  });

  it("does not warn when no sibling was reported", async () => {
    render(
      <CloudGrantCard
        cloud="azure"
        grant={azureGrant({ other_orgs_share_tenant: false })}
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Disconnect Azure/ }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog.textContent).not.toMatch(/other org shares this Entra tenant/i);
  });
});

describe("CloudGrantCard — the delegate path", () => {
  it("routes the capability token through validateCloudGrant instead of a cookie, and never exposes the config/destructive controls", async () => {
    validateCloudGrant.mockResolvedValue({
      cloud: "aws",
      status: "active",
      checks: [],
      warnings: [],
      last_error: null,
      failure_class: null,
      grant: makeGrant({ status: "active" }),
    });
    fetchCloudGrantTemplate.mockResolvedValue({
      cloud: "aws",
      format: "json",
      filename: "template.json",
      instructions: [],
    });

    render(
      <CloudGrantCard
        cloud="aws"
        grant={makeGrant()}
        orgId="org-1"
        isAdmin={false}
        isDelegate
        capabilityToken="tok-xyz"
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    // A delegate never sees the scope checkboxes or the disconnect button — those are
    // canManage-only (unit R14, ADR 0082 §3).
    expect(screen.queryByText(/Observability read/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Disconnect/ })).not.toBeInTheDocument();

    const verifyButton = await screen.findByRole("button", { name: "Verify connection" });
    fireEvent.click(verifyButton);

    await waitFor(() =>
      expect(validateCloudGrant).toHaveBeenCalledWith("org-1", "aws", "tok-xyz")
    );
  });
});

describe("CloudGrantCard — no background re-validation", () => {
  it("never calls validateCloudGrant on its own while mounted (ADR 0068 — no poller)", async () => {
    vi.useFakeTimers();
    fetchCloudGrantTemplate.mockResolvedValue({
      cloud: "aws",
      format: "json",
      filename: "template.json",
      instructions: [],
    });

    render(
      <CloudGrantCard
        cloud="aws"
        grant={makeGrant()}
        orgId="org-1"
        isAdmin
        gcpProject={null}
        onChanged={() => {}}
      />
    );

    await vi.advanceTimersByTimeAsync(10 * 60 * 1000);

    expect(validateCloudGrant).not.toHaveBeenCalled();
    vi.useRealTimers();
  });
});
