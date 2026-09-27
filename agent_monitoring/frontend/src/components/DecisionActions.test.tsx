import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import DecisionActions from "./DecisionActions";
import { renderWithProviders } from "../test/testUtils";
import type { Approval } from "../types";

// request 04 statements #71/#72 (ADR 0222/0223): the approve button's enablement is owned
// by `canDecide` (the request-flow controller's `canAct`), never by text content alone —
// this is the one regression test for that structural rule (K7 — pre-authorized test (b)).

function pendingApproval(overrides: Partial<Approval> = {}): Approval {
  return {
    id: "a1",
    run_id: "run-1",
    type: "planning_question",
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

describe("DecisionActions canDecide gating", () => {
  it("keeps approve disabled when canDecide is false, even with answer text present", () => {
    renderWithProviders(
      <DecisionActions
        approval={pendingApproval()}
        onResolved={() => {}}
        canDecide={false}
        answers={["a full answer"]}
        approveBlocked={false}
      />,
    );
    const approveButton = screen.getByRole("button", { name: /approve/i });
    expect(approveButton).toBeDisabled();
  });
});
