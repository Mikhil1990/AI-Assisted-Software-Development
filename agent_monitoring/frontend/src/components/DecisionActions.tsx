import { useState } from "react";
import { resolveDecision } from "../api";
import ConfirmDialog from "./ConfirmDialog";
import type { Approval } from "../types";

// The six ADR 0102 §1 verbs, shared by Approvals.tsx (the Inbox) and Dossier.tsx (a
// dossier's own gate rows) so the reason/conditions/recycle-confirmation rules live in
// exactly one place. `approve`/`reject` still hit their own long-standing routes
// (unchanged, Review Note 1); `approve_with_conditions`/`kill`/`hold`/`recycle` go
// through `POST /api/approvals/{id}/decision`.

// Best-effort label for the recycle confirmation ("names the producing agent",
// tasks/04 Step 4) — client-side only, from the approval's own `type`. The server is
// the actual authority on which packet regenerates and refuses anything not
// independently re-invokable (VD10/VD11); this is display text, nothing more.
const PRODUCING_AGENT_LABEL: Record<string, string> = {
  feature_spec_build: "Feature Planning",
  test_coverage: "QA Test Owner (test plan)",
  deployment_view: "Infrastructure (deployment view)",
};

function agentLabel(approval: Approval): string {
  return PRODUCING_AGENT_LABEL[approval.type] ?? "the producing agent";
}

export default function DecisionActions({
  approval,
  onResolved,
  approveLabel = "Approve",
  rejectLabel = "Reject",
  reasonPlaceholder = "Reason (required for reject / kill / recycle)",
  hideRecycle = false,
  answers,
  approveBlocked = false,
}: {
  approval: Approval;
  onResolved: () => void;
  approveLabel?: string;
  rejectLabel?: string;
  reasonPlaceholder?: string;
  // unit D16 (ADR 0108 §9, VD11): `recycle` is refused on a `planning_question` gate —
  // re-running the producer with no new input just re-asks the same question. The server
  // 422 stays the enforcement; this drops the control that can only ever fail there.
  hideRecycle?: boolean;
  // unit D16 (ADR 0108 §3, VD5): the reviewer's answer text, one per question on the
  // approval's `patch_data`, in the same order. Travels with `approve` /
  // `approve_with_conditions`. The server 422 on missing answers is the guarantee;
  // `approveBlocked` only stops a user reaching it (Review Note 4).
  answers?: string[];
  approveBlocked?: boolean;
}) {
  const [reason, setReason] = useState("");
  const [conditions, setConditions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recycleConfirmOpen, setRecycleConfirmOpen] = useState(false);

  const reasonRequired = reason.trim().length === 0;

  async function run(decision: Parameters<typeof resolveDecision>[1], opts?: { conditions?: string[] }) {
    if ((decision === "reject" || decision === "kill" || decision === "recycle") && reasonRequired) {
      setError(`A reason is required for '${decision}'.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await resolveDecision(approval.id, decision, {
        reason: reason || undefined,
        ...(answers ? { answers } : {}),
        ...opts,
      });
      onResolved();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="approval-actions decision-actions">
      <button className="btn btn-success" disabled={busy || approveBlocked} onClick={() => run("approve")}>
        {approveLabel}
      </button>
      <button
        className="btn"
        disabled={busy || approveBlocked}
        onClick={() => run("approve_with_conditions", { conditions: conditions.trim() ? [conditions.trim()] : undefined })}
        title="Proceeds like Approve — the conditions travel with the packet for the next signer to read. Nothing verifies them."
      >
        Approve w/ conditions
      </button>
      <button className="btn" disabled={busy} onClick={() => run("hold")} title="Stays pending, keeps its place and age in the queue — not resolved.">
        Hold
      </button>
      <button className="btn btn-danger" disabled={busy} onClick={() => run("reject")}>
        {rejectLabel}
      </button>
      <button
        className="btn btn-danger"
        disabled={busy}
        onClick={() => run("kill")}
        title="Not now and not later — closed for good. Nothing regenerates."
      >
        Kill
      </button>
      {!hideRecycle && (
        <button
          className="btn"
          disabled={busy}
          onClick={() => setRecycleConfirmOpen(true)}
          title="Re-runs the producing agent with this reason as input. Costs a model call."
        >
          Recycle
        </button>
      )}

      <input
        className="input"
        type="text"
        placeholder={reasonPlaceholder}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      <input
        className="input"
        type="text"
        placeholder="Conditions (for 'approve w/ conditions')"
        value={conditions}
        onChange={(e) => setConditions(e.target.value)}
      />

      {error && <div className="error-banner">{error}</div>}

      {!hideRecycle && (
      <ConfirmDialog
        open={recycleConfirmOpen}
        title="Recycle this packet?"
        body={`${agentLabel(approval)} will re-run with your reason as input, and write a new packet superseding this one. This costs a model call and cannot be undone.`}
        confirmLabel="Recycle — re-run and costs a model call"
        onConfirm={() => {
          setRecycleConfirmOpen(false);
          run("recycle");
        }}
        onCancel={() => setRecycleConfirmOpen(false)}
      />
      )}
    </div>
  );
}
