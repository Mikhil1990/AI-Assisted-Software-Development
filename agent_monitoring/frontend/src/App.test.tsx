import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import App from "./App";
import { ApiError } from "./api";

const fetchMe = vi.fn();
const switchOrg = vi.fn();

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return {
    ...actual,
    fetchMe: (...args: unknown[]) => fetchMe(...args),
    switchOrg: (...args: unknown[]) => switchOrg(...args),
    loginUrl: () => "/auth/login",
    fetchStats: () =>
      Promise.resolve({
        total_runs: 0,
        runs_by_status: {},
        runs_by_action: {},
        pass_fail_by_action: {},
        pending_approvals: 0,
        avg_approval_turnaround_seconds: null,
        total_cost_usd: null,
      }),
  };
});

vi.mock("./components/ConnectCloud", () => ({
  DelegatedConnect: (props: { token: string; orgId: string; cloud: string }) => (
    <div data-testid="delegated-connect">
      {props.token}:{props.orgId}:{props.cloud}
    </div>
  ),
}));

function setUrl(path: string) {
  window.history.pushState({}, "", path);
}

afterEach(() => {
  fetchMe.mockReset();
  switchOrg.mockReset();
  setUrl("/app/");
});

describe("App — boot states", () => {
  it("shows the loading skeleton while identity is resolving", async () => {
    fetchMe.mockReturnValue(new Promise(() => {})); // never resolves
    const { container } = render(<App />);
    await waitFor(() => expect(container.querySelector(".skeleton, [class*=skeleton]")).toBeTruthy());
  });

  it("renders the sign-in screen on a 401", async () => {
    fetchMe.mockRejectedValue(new ApiError(401, "signed out"));
    render(<App />);
    expect(await screen.findByText("Sign in")).toBeInTheDocument();
    expect(await screen.findByText(/sign in to see/i)).toBeInTheDocument();
  });

  it("renders ErrorState for a non-401 boot failure", async () => {
    fetchMe.mockRejectedValue(new Error("boom"));
    render(<App />);
    expect(await screen.findByText("boom")).toBeInTheDocument();
  });
});

describe("App — delegation link", () => {
  it("renders DelegatedConnect and never calls fetchMe when the URL carries a delegation token", async () => {
    setUrl("/app/?delegation_token=tok123&org=org-9&cloud=aws");
    fetchMe.mockResolvedValue({ user_id: "u1", org_id: "org-1", role: "admin", orgs: [] });

    render(<App />);

    expect(await screen.findByTestId("delegated-connect")).toHaveTextContent("tok123:org-9:aws");
    expect(fetchMe).not.toHaveBeenCalled();
  });
});

describe("App — waiting for an org (ADR 0091)", () => {
  it("shows the waiting screen instead of the org-scoped shell for a zero-org identity", async () => {
    fetchMe.mockResolvedValue({ user_id: "u1", org_id: null, role: null, orgs: [] });

    render(<App />);

    expect(await screen.findByText(/waiting for an invite/i)).toBeInTheDocument();
    expect(screen.queryByText(/sign in/i)).not.toBeInTheDocument();
  });
});

describe("App — org-mismatch deep link (OrgShell)", () => {
  it("switches the session when the URL's :orgId differs from the session org, then redirects", async () => {
    setUrl("/app/orgs/org-2/");
    fetchMe.mockResolvedValue({ user_id: "u1", org_id: "org-1", role: "admin", orgs: [{ id: "org-1", name: "A", role: "admin" }, { id: "org-2", name: "B", role: "admin" }] });
    switchOrg.mockResolvedValue({ user_id: "u1", org_id: "org-2", role: "admin", orgs: [] });

    render(<App />);

    await waitFor(() => expect(switchOrg).toHaveBeenCalledWith("org-2"));
  });

  it("renders ErrorState when the switch fails", async () => {
    setUrl("/app/orgs/org-2/");
    fetchMe.mockResolvedValue({ user_id: "u1", org_id: "org-1", role: "admin", orgs: [{ id: "org-1", name: "A", role: "admin" }, { id: "org-2", name: "B", role: "admin" }] });
    switchOrg.mockRejectedValue(new Error("cannot switch"));

    render(<App />);

    expect(await screen.findByText("cannot switch")).toBeInTheDocument();
  });
});
