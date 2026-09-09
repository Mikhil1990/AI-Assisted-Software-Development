import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import DossierPage from "./Dossier";
import { renderWithProviders, makeMe } from "../test/testUtils";
import { DOSSIER_SECTION_LABEL } from "../copy";
import type { Approval, Dossier, OrgMember } from "../types";

// DossierPage reads :orgId/:dossierId via useParams(), so it must be rendered under an
// actual matched <Route> — a bare MemoryRouter with no route config leaves them undefined.
function renderDossier(me: ReturnType<typeof makeMe>) {
  return renderWithProviders(
    <Routes>
      <Route path="/orgs/:orgId/dossiers/:dossierId" element={<DossierPage />} />
    </Routes>,
    { route: "/orgs/org-1/dossiers/d1", me }
  );
}

const fetchDossier = vi.fn();
const fetchOrgMembers = vi.fn();
const assignDossierPersona = vi.fn();
const ratifyDossierSection = vi.fn();
const approveApproval = vi.fn();
const rejectApproval = vi.fn();
const setAutoDelegation = vi.fn();
const clearAutoDelegation = vi.fn();
const addRecommendation = vi.fn();

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchDossier: (...a: unknown[]) => fetchDossier(...a),
    fetchOrgMembers: (...a: unknown[]) => fetchOrgMembers(...a),
    assignDossierPersona: (...a: unknown[]) => assignDossierPersona(...a),
    ratifyDossierSection: (...a: unknown[]) => ratifyDossierSection(...a),
    approveApproval: (...a: unknown[]) => approveApproval(...a),
    rejectApproval: (...a: unknown[]) => rejectApproval(...a),
    setAutoDelegation: (...a: unknown[]) => setAutoDelegation(...a),
    clearAutoDelegation: (...a: unknown[]) => clearAutoDelegation(...a),
    addRecommendation: (...a: unknown[]) => addRecommendation(...a),
  };
});

const members: OrgMember[] = [
  { user_id: "u1", email: "a@x.com", display_name: "Alice Admin", joined_at: "", role: "admin" },
  { user_id: "u2", email: "b@x.com", display_name: "Bob Builder", joined_at: "", role: "member" },
];

function baseDossier(overrides: Partial<Dossier> = {}): Dossier {
  return {
    id: "d1",
    tenant_id: "org-1",
    product_id: "prod-1",
    pr_url: null,
    status: "open",
    primary_run_id: null,
    sections: { "01": "unstarted", "03": "unstarted", "12": "pending_review", "11": "unstarted", "10": "unstarted" },
    claims: {},
    approvals: [],
    auto_delegations: {},
    recommendations: {},
    opened_at: "2026-01-01T00:00:00Z",
    closed_at: null,
    ...overrides,
  };
}

afterEach(() => {
  fetchDossier.mockReset();
  fetchOrgMembers.mockReset();
  assignDossierPersona.mockReset();
  ratifyDossierSection.mockReset();
  approveApproval.mockReset();
  rejectApproval.mockReset();
  setAutoDelegation.mockReset();
  clearAutoDelegation.mockReset();
  addRecommendation.mockReset();
});

describe("Dossier — persona assignment", () => {
  it("assigning a persona posts {persona, user_id}", async () => {
    fetchDossier.mockResolvedValue(baseDossier());
    fetchOrgMembers.mockResolvedValue(members);
    assignDossierPersona.mockResolvedValue({ dossier_id: "d1", persona: "business_stakeholder", assigned_to: "u2" });

    renderDossier(makeMe({ role: "admin" }));

    // Section 01 (business_stakeholder) is the first section row on the page.
    await screen.findByText(DOSSIER_SECTION_LABEL["01"].label);
    const select = screen.getAllByDisplayValue("— unassigned —")[0];
    fireEvent.change(select, { target: { value: "u2" } });

    await waitFor(() =>
      expect(assignDossierPersona).toHaveBeenCalledWith("d1", "business_stakeholder", "u2")
    );
  });

  it("hides the assign control for a non-admin, showing a read-only assignee line instead", async () => {
    fetchDossier.mockResolvedValue(baseDossier({ claims: { business_stakeholder: "u2" } }));
    fetchOrgMembers.mockResolvedValue(members);

    renderDossier(makeMe({ role: "member" }));

    await screen.findByText(DOSSIER_SECTION_LABEL["01"].label);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.getByText(/Assigned: Bob Builder/)).toBeInTheDocument();
  });
});

describe("Dossier — ratification", () => {
  it("ratifying a direct-ratify section (12) calls the API and reloads", async () => {
    fetchDossier.mockResolvedValue(baseDossier());
    fetchOrgMembers.mockResolvedValue(members);
    ratifyDossierSection.mockResolvedValue(baseDossier({ sections: { "12": "ratified" } }));

    renderDossier(makeMe({ role: "admin" }));

    await screen.findByText(DOSSIER_SECTION_LABEL["12"].label);
    const ratifyButtons = await screen.findAllByRole("button", { name: "Sign off" });
    fireEvent.click(ratifyButtons[0]);

    await waitFor(() => expect(ratifyDossierSection).toHaveBeenCalledWith("d1", "12"));
    await waitFor(() => expect(fetchDossier).toHaveBeenCalledTimes(2));
  });
});

describe("Dossier — substitute marker", () => {
  it("renders '(substitute)' when an admin resolves a gate they are not assigned to", async () => {
    const gate: Approval = {
      id: "g1",
      run_id: "run-1",
      type: "feature_scope",
      status: "approved",
      pr_url: null,
      reason: null,
      patch_data: null,
      created_at: "2026-01-01T00:00:00Z",
      resolved_at: "2026-01-02T00:00:00Z",
      resolved_by: "u1", // Alice (admin)
      assigned_to: "u2", // Bob was assigned — Alice acted as substitute
    };
    fetchDossier.mockResolvedValue(
      baseDossier({ claims: { business_stakeholder: "u2" }, approvals: [gate] })
    );
    fetchOrgMembers.mockResolvedValue(members);

    renderDossier(makeMe({ role: "admin" }));

    expect(await screen.findByText(/Resolved by Alice Admin — standing in for the assignee/)).toBeInTheDocument();
  });
});
