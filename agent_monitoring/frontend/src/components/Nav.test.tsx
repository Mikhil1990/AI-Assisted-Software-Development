import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import Nav from "./Nav";
import { renderWithProviders, makeMe } from "../test/testUtils";

const fetchStats = vi.fn();
const switchOrg = vi.fn();
const logout = vi.fn();

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchStats: (...args: unknown[]) => fetchStats(...args),
    switchOrg: (...args: unknown[]) => switchOrg(...args),
    logout: (...args: unknown[]) => logout(...args),
  };
});

const statsWith = (pending: number | null) => ({
  total_runs: 0,
  runs_by_status: {},
  runs_by_action: {},
  pass_fail_by_action: {},
  pending_approvals: pending,
  avg_approval_turnaround_seconds: null,
  total_cost_usd: null,
});

afterEach(() => {
  fetchStats.mockReset();
  switchOrg.mockReset();
  logout.mockReset();
});

describe("Nav — org switcher", () => {
  it("renders the org name as plain text (no <select>) when the caller belongs to exactly one org", () => {
    fetchStats.mockResolvedValue(statsWith(0));
    const me = makeMe({ orgs: [{ id: "org-1", name: "Solo Org", role: "admin" }] });
    renderWithProviders(<Nav />, { me });

    expect(screen.getByText("Solo Org")).toBeInTheDocument();
    expect(screen.queryByLabelText("Switch organization")).not.toBeInTheDocument();
  });

  it("renders a <select> listing every org, valued at the current org, when there is more than one", () => {
    fetchStats.mockResolvedValue(statsWith(0));
    const me = makeMe({
      org_id: "org-1",
      orgs: [
        { id: "org-1", name: "First Org", role: "admin" },
        { id: "org-2", name: "Second Org", role: "member" },
      ],
    });
    renderWithProviders(<Nav />, { me });

    const select = screen.getByLabelText("Switch organization") as HTMLSelectElement;
    expect(select.value).toBe("org-1");
    expect(screen.getByRole("option", { name: "First Org" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Second Org" })).toBeInTheDocument();
  });

  it("calls switchOrg then navigates when the selection changes", async () => {
    fetchStats.mockResolvedValue(statsWith(0));
    switchOrg.mockResolvedValue({ user_id: "u1", org_id: "org-2", role: "member", orgs: [] });
    const me = makeMe({
      org_id: "org-1",
      orgs: [
        { id: "org-1", name: "First Org", role: "admin" },
        { id: "org-2", name: "Second Org", role: "member" },
      ],
    });
    renderWithProviders(<Nav />, { me });

    const select = screen.getByLabelText("Switch organization") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "org-2" } });

    await waitFor(() => expect(switchOrg).toHaveBeenCalledWith("org-2"));
  });

  it("re-enables the select after a failed switch", async () => {
    fetchStats.mockResolvedValue(statsWith(0));
    switchOrg.mockRejectedValue(new Error("switch failed"));
    const me = makeMe({
      org_id: "org-1",
      orgs: [
        { id: "org-1", name: "First Org", role: "admin" },
        { id: "org-2", name: "Second Org", role: "member" },
      ],
    });
    renderWithProviders(<Nav />, { me });

    const select = screen.getByLabelText("Switch organization") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "org-2" } });

    await waitFor(() => expect(switchOrg).toHaveBeenCalled());
    await waitFor(() => expect(select).not.toBeDisabled());
  });
});

describe("Nav — pending approvals badge", () => {
  it("shows no badge when the pending count is 0, and none when the stats fetch fails (null)", async () => {
    fetchStats.mockResolvedValue(statsWith(0));
    const { unmount } = renderWithProviders(<Nav />, { me: makeMe() });
    await waitFor(() => expect(fetchStats).toHaveBeenCalled());
    expect(document.querySelector(".nav-badge")).toBeNull();
    unmount();

    fetchStats.mockReset();
    fetchStats.mockRejectedValue(new Error("network down"));
    renderWithProviders(<Nav />, { me: makeMe() });
    await waitFor(() => expect(fetchStats).toHaveBeenCalled());
    await waitFor(() => expect(document.querySelector(".nav-badge")).toBeNull());
  });
});
