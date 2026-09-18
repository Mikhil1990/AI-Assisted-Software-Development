import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import Approvals from "./Approvals";
import { renderWithProviders } from "../test/testUtils";
import { APPROVAL_TITLE, DECISION } from "../copy";
import type { Approval } from "../types";

const fetchApprovals = vi.fn();
// unit D12 (ADR 0102) routed every verb on this page through `DecisionActions`, which
// calls `resolveDecision` — `approveApproval`/`rejectApproval` are no longer reachable
// from the Inbox. These tests asserted the old pair and had been failing since.
const resolveDecision = vi.fn();
const fetchApprovalDelta = vi.fn();
const raiseUrgency = vi.fn();

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchApprovals: (...args: unknown[]) => fetchApprovals(...args),
    resolveDecision: (...args: unknown[]) => resolveDecision(...args),
    fetchApprovalDelta: (...args: unknown[]) => fetchApprovalDelta(...args),
    raiseUrgency: (...args: unknown[]) => raiseUrgency(...args),
  };
});

function pendingApproval(overrides: Partial<Approval> = {}): Approval {
  return {
    id: "a1",
    run_id: "run-1",
    type: "code_correction_patch",
    status: "pending",
    pr_url: null,
    reason: null,
    patch_data: null,
    created_at: "2026-01-01T00:00:00Z",
    resolved_at: null,
    resolved_by: null,
    ...overrides,
  };
}

afterEach(() => {
  fetchApprovals.mockReset();
  resolveDecision.mockReset();
  fetchApprovalDelta.mockReset();
  raiseUrgency.mockReset();
});

describe("Approvals — loading and empty/error states", () => {
  it("refetches with the new status when a tab is clicked", async () => {
    fetchApprovals.mockResolvedValue([]);
    renderWithProviders(<Approvals />);
    await waitFor(() => expect(fetchApprovals).toHaveBeenCalledWith("pending"));

    fireEvent.click(screen.getByRole("button", { name: "All" }));

    await waitFor(() => expect(fetchApprovals).toHaveBeenCalledWith(undefined));
  });

  it("renders EmptyState when there are no approvals", async () => {
    fetchApprovals.mockResolvedValue([]);
    renderWithProviders(<Approvals />);
    expect(await screen.findByText("All clear")).toBeInTheDocument();
  });

  it("renders ErrorState when the load fails", async () => {
    fetchApprovals.mockRejectedValue(new Error("boom"));
    renderWithProviders(<Approvals />);
    expect(await screen.findByText("boom")).toBeInTheDocument();
  });
});

describe("Approvals — approve/reject", () => {
  it("approve calls the API, toasts, and reloads the list", async () => {
    fetchApprovals.mockResolvedValue([pendingApproval()]);
    resolveDecision.mockResolvedValue(pendingApproval({ status: "approved" }));
    renderWithProviders(<Approvals />);

    fireEvent.click(await screen.findByRole("button", { name: /approve & apply/i }));

    await waitFor(() =>
      expect(resolveDecision).toHaveBeenCalledWith("a1", "approve", expect.anything())
    );
    await waitFor(() =>
      expect(document.querySelector("[role=status]")?.textContent).toBe("Approved")
    );
    await waitFor(() => expect(fetchApprovals).toHaveBeenCalledTimes(2));
  });

  it("rejecting with a blank reason is blocked client-side and makes no API call", async () => {
    fetchApprovals.mockResolvedValue([pendingApproval()]);
    renderWithProviders(<Approvals />);

    // Send back opens the reason box; its confirm stays disabled until a reason exists.
    fireEvent.click(await screen.findByRole("button", { name: DECISION.reject.label }));
    const confirm = await screen.findByRole("button", { name: DECISION.reject.label });
    expect(confirm).toBeDisabled();
    fireEvent.click(confirm);

    expect(resolveDecision).not.toHaveBeenCalled();
  });

  it("rejecting with a reason calls the API", async () => {
    fetchApprovals.mockResolvedValue([pendingApproval()]);
    resolveDecision.mockResolvedValue(pendingApproval({ status: "rejected" }));
    renderWithProviders(<Approvals />);

    fireEvent.click(await screen.findByRole("button", { name: DECISION.reject.label }));
    fireEvent.change(await screen.findByLabelText("Why are you sending it back?"), {
      target: { value: "not ready" },
    });
    fireEvent.click(screen.getByRole("button", { name: DECISION.reject.label }));

    await waitFor(() =>
      expect(resolveDecision).toHaveBeenCalledWith(
        "a1",
        "reject",
        expect.objectContaining({ reason: "not ready" })
      )
    );
  });

  it("disables both approve and reject while a request is in flight (double-submit guard)", async () => {
    fetchApprovals.mockResolvedValue([pendingApproval()]);
    let resolveApprove!: (v: Approval) => void;
    resolveDecision.mockReturnValue(new Promise((resolve) => (resolveApprove = resolve)));
    renderWithProviders(<Approvals />);

    const approveBtn = await screen.findByRole("button", { name: /approve & apply/i });
    const rejectBtn = screen.getByRole("button", { name: DECISION.reject.label });
    fireEvent.click(approveBtn);

    await waitFor(() => expect(approveBtn).toBeDisabled());
    expect(rejectBtn).toBeDisabled();

    resolveApprove(pendingApproval({ status: "approved" }));
  });
});

describe("Approvals — rendering edge cases", () => {
  it("renders no action row for a resolved approval", async () => {
    fetchApprovals.mockResolvedValue([
      pendingApproval({ resolved_at: "2026-01-02T00:00:00Z", resolved_by: "alice" }),
    ]);
    renderWithProviders(<Approvals />);

    await screen.findByText(/resolved/i);
    const card = document.querySelector(".approval-card") as HTMLElement;
    expect(card.querySelector(".approval-actions")).toBeNull();
  });

  it("still renders the card when patch_data is malformed JSON, without crashing", async () => {
    fetchApprovals.mockResolvedValue([pendingApproval({ patch_data: "{not valid json" })]);
    renderWithProviders(<Approvals />);

    expect(
      await screen.findByText(APPROVAL_TITLE.code_correction_patch)
    ).toBeInTheDocument();
  });
});
