import { useState } from "react";
import { resolveDecision } from "../api";
import ConfirmDialog from "./ConfirmDialog";
import { useToast } from "./Toast";
import { AGENT_OPTIONS, DECISION } from "../copy";
import { Button, Disclosure, Field } from "./ui";
import type { Approval } from "../types";

// The six ADR 0102 §1 verbs, shared by Approvals.tsx (the Inbox) and Dossier.tsx (a
// dossier's own gate rows) so the reason/conditions/recycle-confirmation rules live in
// exactly one place. `approve`/`reject` still hit their own long-standing routes
// (unchanged, Review Note 1); `approve_with_conditions`/`kill`/`hold`/`recycle` go
// through `POST /api/approvals/{id}/decision`.
//
// The six used to render as one flat row of equal-weight buttons — so "yes" and "abandon
// this for good" looked like peers — with each verb's meaning hidden in a `title=`
// tooltip, which is unreachable on touch and unreliable under a screen reader. Now: the
// two everyday choices lead, the three rare ones sit behind a disclosure, and every
// consequence is visible text. Wire values are untouched.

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

// Confirmation that the decision landed. Before this, `onResolved()` was the only
// feedback — the row simply vanished from the list — while the *Raise urgency* control
// beside it toasted. So the lesser action confirmed and the merge approval did not.
// Keyed by verb because "Approved" is wrong for four of the six.
const DECISION_TOAST: Record<Parameters<typeof resolveDecision>[1], string> = {
  approve: "Approved",
  approve_with_conditions: "Approved with conditions",
  reject: "Sent back",
  hold: "Put on hold — still in the queue",
  kill: "Closed for good",
  recycle: "Sent back to re-run",
};

export default function DecisionActions({
  approval,
  onResolved,
  approveLabel = DECISION.approve.label,
  rejectLabel = DECISION.reject.label,
  reasonPlaceholder,
  hideRecycle = false,
  answers,
  approveBlocked = false,
  suggestedReasons,
}: {
  approval: Approval;
  onResolved: () => void;
  approveLabel?: string;
  rejectLabel?: string;
  /** Extra guidance under the reason field, when this gate type needs it. */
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
  // unit A7 (ADR 0114 §4, VD10, Review Note 9): the alternatives a `feature_spec`'s
  // producer rejected while choosing, offered as one-click reason fills. Clicking one
  // only sets the reason text below — it never opens the recycle confirmation, never
  // picks the verb, and never submits. The reviewer still chooses `recycle` and still
  // confirms.
  suggestedReasons?: { label: string; hint?: string; reason: string }[];
}) {
  const [reason, setReason] = useState("");
  const [conditions, setConditions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recycleConfirmOpen, setRecycleConfirmOpen] = useState(false);
  const toast = useToast();

  const reasonRequired = reason.trim().length === 0;

  async function run(decision: Parameters<typeof resolveDecision>[1], opts?: { conditions?: string[] }) {
    if ((decision === "reject" || decision === "kill" || decision === "recycle") && reasonRequired) {
      setError(`Add a reason first — ${DECISION[decision].label.toLowerCase()} needs one.`);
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
      toast(
        DECISION_TOAST[decision],
        decision === "approve" || decision === "approve_with_conditions" ? "success" : "info",
      );
      onResolved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="approval-actions decision-actions">
      <div className="decision-primary">
        <Button variant="success" disabled={busy || approveBlocked} onClick={() => run("approve")}>
          {approveLabel}
        </Button>
        <Button
          disabled={busy || approveBlocked}
          onClick={() =>
            run("approve_with_conditions", {
              conditions: conditions.trim() ? [conditions.trim()] : undefined,
            })
          }
        >
          {DECISION.approve_with_conditions.label}
        </Button>
        <Button variant="danger" disabled={busy} onClick={() => run("reject")}>
          {rejectLabel}
        </Button>
      </div>

      {suggestedReasons && suggestedReasons.length > 0 && (
        <div className="decision-suggestions">
          <p className="hint">{AGENT_OPTIONS.alternativesHeading}</p>
          {suggestedReasons.map((s, i) => (
            <Button key={i} size="sm" title={s.hint} onClick={() => setReason(s.reason)}>
              {s.label}
            </Button>
          ))}
        </div>
      )}

      <Field
        label="Reason"
        hint={
          reasonPlaceholder ??
          "Required to send back, close for good, or ask for another attempt."
        }
      >
        {(id) => (
          <input
            id={id}
            className="input"
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
      </Field>

      <Field
        label="Note"
        hint={
          <>
            Travels with &ldquo;{DECISION.approve_with_conditions.label}&rdquo; for the next
            person to read — nothing checks it.
          </>
        }
      >
        {(id) => (
          <input
            id={id}
            className="input"
            type="text"
            value={conditions}
            onChange={(e) => setConditions(e.target.value)}
          />
        )}
      </Field>

      {/* `open` is a constant, never derived from who is viewing: ADR 0018/0037 want one
          shell with the same content and the same defaults for every member. */}
      <Disclosure className="decision-more" open={false} summary="Other options">
        <div className="decision-more-body">
          <div className="decision-option">
            <Button disabled={busy} onClick={() => run("hold")}>
              {DECISION.hold.label}
            </Button>
            <span className="hint">{DECISION.hold.consequence}</span>
          </div>
          {!hideRecycle && (
            <div className="decision-option">
              <Button disabled={busy} onClick={() => setRecycleConfirmOpen(true)}>
                {DECISION.recycle.label}
              </Button>
              <span className="hint">{DECISION.recycle.consequence}</span>
            </div>
          )}
          <div className="decision-option decision-option-destructive">
            <Button variant="danger" disabled={busy} onClick={() => run("kill")}>
              {DECISION.kill.label}
            </Button>
            <span className="hint">{DECISION.kill.consequence}</span>
          </div>
        </div>
      </Disclosure>

      {error && <div className="error-banner">{error}</div>}

      {!hideRecycle && (
        <ConfirmDialog
          open={recycleConfirmOpen}
          title="Ask for another attempt?"
          body={`${agentLabel(approval)} will re-run with your reason as input, and write a new packet superseding this one. This costs a model call and cannot be undone.`}
          confirmLabel="Yes — re-run it"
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
