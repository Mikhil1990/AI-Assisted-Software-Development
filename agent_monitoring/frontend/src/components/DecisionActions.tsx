import { useEffect, useRef, useState, type ReactNode } from "react";
import { Ban, Clock, Flame, MessageSquarePlus, MoreHorizontal, RotateCcw, Undo2 } from "lucide-react";
import { resolveDecision } from "../api";
import { useToast } from "./Toast";
import { AGENT_OPTIONS, DECISION } from "../copy";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Approval } from "../types";

// The six ADR 0102 §1 verbs, shared by Approvals.tsx (the Inbox) and Dossier.tsx (a
// dossier's own gate rows) so the reason/conditions/recycle rules live in exactly one
// place. `approve`/`reject` still hit their own long-standing routes (Review Note 1);
// `approve_with_conditions`/`kill`/`hold`/`recycle` go through
// `POST /api/approvals/{id}/decision`. Wire values are untouched.
//
// Layout (ADR 0162 principle 2): one primary verb, *Send back* beside it, everything else
// under ⋯. A verb that needs words — a reason, a note — opens one small composer when it
// is chosen, instead of every card carrying two always-open fields and a sentence under
// every button. The composer's confirm button is disabled until the words exist, so the
// requirement is shown by the control itself, not by a "Needs a reason" label.

type Verb = Parameters<typeof resolveDecision>[1];
// Verbs that open the composer. `urgency` is not a decision — it is the card's own
// *Raise urgency*, offered from the same menu so the card has one place for secondary
// actions.
type ComposerKind = "approve_with_conditions" | "reject" | "kill" | "recycle" | "urgency";

// Best-effort label for the recycle confirmation — client-side only, from the approval's
// own `type`. The server is the authority on which packet regenerates (VD10/VD11).
const PRODUCING_AGENT_LABEL: Record<string, string> = {
  feature_spec_build: "Feature Planning",
  test_coverage: "QA Test Owner (test plan)",
  deployment_view: "Infrastructure (deployment view)",
};

// Keyed by verb because "Approved" is wrong for four of the six.
const DECISION_TOAST: Record<Verb, string> = {
  approve: "Approved",
  approve_with_conditions: "Approved with a note",
  reject: "Sent back",
  hold: "Put on hold — still in your inbox",
  kill: "Closed for good",
  recycle: "Sent back to re-run",
};

export default function DecisionActions({
  approval,
  onResolved,
  canDecide,
  approveLabel = DECISION.approve.label,
  rejectLabel = DECISION.reject.label,
  reasonPlaceholder,
  hideRecycle = false,
  allowSendBack = true,
  answers,
  approveBlocked = false,
  approveBlockedHint,
  approveUnavailable,
  suggestedReasons,
  onRaiseUrgency,
}: {
  approval: Approval;
  onResolved: () => void;
  // request 04 statement #72 (ADR 0222/0223): the one source of "may this card's approve
  // button ever be enabled" — the request-flow controller's `canAct`, threaded down to the
  // button itself rather than left to whatever wraps this component. Never re-derived here.
  canDecide: boolean;
  approveLabel?: string;
  rejectLabel?: string;
  /** What the reason means for this gate type, shown in the send-back composer. */
  reasonPlaceholder?: string;
  // unit D16 (ADR 0108 §9, VD11): `recycle` is refused on a `planning_question` gate.
  // The server 422 stays the enforcement; this drops the control that can only fail.
  hideRecycle?: boolean;
  // ADR 0230 2026-10-03 correction note: the closing go/no-go has no send-back (nothing
  // re-opens it). False drops *Send back* and recycle; the server 422 stays the enforcement.
  allowSendBack?: boolean;
  // unit D16 (ADR 0108 §3, VD5): answer text, one per question, sent with approve.
  answers?: string[];
  /** A temporary block the person can clear on this card (e.g. unanswered questions). */
  approveBlocked?: boolean;
  approveBlockedHint?: string;
  // ADR 0162 principle 3: approving can never succeed in this state (e.g. the section
  // changed since the sign-off was asked), so the approve verbs are not rendered at all.
  // The card shows why and one next step instead; the other verbs still work.
  approveUnavailable?: { reason: ReactNode; action?: ReactNode };
  // unit A7 (ADR 0114 §4, VD10): alternatives the producer rejected, offered as
  // one-click reason fills. A click only fills the text — it never picks or submits a verb.
  suggestedReasons?: { label: string; hint?: string; reason: string }[];
  /** Present on Inbox cards only: adds *Raise urgency* to the ⋯ menu. */
  onRaiseUrgency?: (reason: string) => Promise<void>;
}) {
  const [composer, setComposer] = useState<ComposerKind | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();

  useEffect(() => {
    if (composer) textRef.current?.focus();
  }, [composer]);

  function open(kind: ComposerKind) {
    setComposer(kind);
    setError(null);
  }

  function close() {
    setComposer(null);
    setText("");
    setError(null);
  }

  async function run(decision: Verb, opts?: { reason?: string; conditions?: string[] }) {
    setBusy(true);
    setError(null);
    try {
      await resolveDecision(approval.id, decision, {
        ...(opts?.reason ? { reason: opts.reason } : {}),
        ...(answers ? { answers } : {}),
        ...(opts?.conditions ? { conditions: opts.conditions } : {}),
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

  async function confirm() {
    const words = text.trim();
    if (!composer || !words) return;
    if (composer === "urgency") {
      setBusy(true);
      setError(null);
      try {
        await onRaiseUrgency?.(words);
        close();
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setBusy(false);
      }
      return;
    }
    if (composer === "approve_with_conditions") {
      await run("approve_with_conditions", { conditions: [words] });
      return;
    }
    await run(composer, { reason: words });
  }

  const spec = composer ? COMPOSER[composer] : null;
  const agent = PRODUCING_AGENT_LABEL[approval.type] ?? "The agent that made this";

  return (
    <div className="decision-actions flex flex-col gap-3">
      {approveUnavailable && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-fg">
          <span className="min-w-0 flex-1 basis-56">{approveUnavailable.reason}</span>
          {approveUnavailable.action}
        </div>
      )}

      {!composer && (
        <div className="flex flex-wrap items-center gap-2">
          {!approveUnavailable &&
            (approveBlocked && approveBlockedHint ? (
              <Tooltip content={approveBlockedHint}>
                {/* A disabled button fires no pointer events, so the tooltip hangs off a wrapper. */}
                <span tabIndex={0}>
                  <Button variant="success" disabled>
                    {approveLabel}
                  </Button>
                </span>
              </Tooltip>
            ) : (
              <Button
                variant="success"
                disabled={busy || approveBlocked || !canDecide}
                loading={busy}
                onClick={() => run("approve")}
              >
                {approveLabel}
              </Button>
            ))}
          {allowSendBack && (
            <Button variant="secondary" disabled={busy} onClick={() => open("reject")}>
              <Undo2 className="size-3.5" aria-hidden />
              {rejectLabel}
            </Button>
          )}

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" disabled={busy} aria-label="More options">
                <MoreHorizontal className="size-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              {!approveUnavailable && (
                <DropdownMenuItem onSelect={() => open("approve_with_conditions")}>
                  <MessageSquarePlus />
                  {DECISION.approve_with_conditions.label}
                </DropdownMenuItem>
              )}
              <DropdownMenuItem onSelect={() => run("hold")}>
                <Clock />
                {DECISION.hold.label}
              </DropdownMenuItem>
              {!hideRecycle && allowSendBack && (
                <DropdownMenuItem onSelect={() => open("recycle")}>
                  <RotateCcw />
                  {DECISION.recycle.label}
                </DropdownMenuItem>
              )}
              {onRaiseUrgency && !approval.urgency_raised_by && (
                <DropdownMenuItem onSelect={() => open("urgency")}>
                  <Flame />
                  Mark as urgent
                </DropdownMenuItem>
              )}
              <DropdownMenuSeparator />
              <DropdownMenuItem tone="danger" onSelect={() => open("kill")}>
                <Ban />
                {DECISION.kill.label}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      )}

      {composer && spec && (
        <div
          className="flex flex-col gap-2.5"
          onKeyDown={(e) => {
            if (e.key === "Escape") close();
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void confirm();
          }}
        >
          <label htmlFor={`composer-${approval.id}`} className="text-sm font-medium text-fg">
            {spec.label}
          </label>
          {(composer === "reject" || composer === "recycle" || composer === "kill") &&
            suggestedReasons &&
            suggestedReasons.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-faint">{AGENT_OPTIONS.alternativesHeading}</span>
                {suggestedReasons.map((s, i) => (
                  <Button key={i} size="sm" variant="secondary" title={s.hint} onClick={() => setText(s.reason)}>
                    {s.label}
                  </Button>
                ))}
              </div>
            )}
          <textarea
            id={`composer-${approval.id}`}
            ref={textRef}
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={composer === "reject" && reasonPlaceholder ? reasonPlaceholder : spec.placeholder}
            className="w-full resize-y rounded-sm border border-border-strong bg-surface px-3 py-2 font-sans text-sm leading-normal text-fg outline-none placeholder:text-faint focus:border-accent focus:ring-2 focus:ring-accent-soft"
          />
          {composer === "recycle" && (
            <p className="m-0 text-xs text-muted">
              {agent} will run again with your reason and replace this version. Uses one more AI run.
            </p>
          )}
          {composer === "kill" && <p className="m-0 text-xs text-muted">This can&apos;t be undone.</p>}
          <div className="flex items-center gap-2">
            <Button
              variant={composer === "kill" ? "danger" : composer === "approve_with_conditions" ? "success" : "default"}
              disabled={!text.trim()}
              loading={busy}
              onClick={() => void confirm()}
            >
              {spec.confirm(rejectLabel)}
            </Button>
            <Button variant="ghost" disabled={busy} onClick={close}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="m-0 rounded-sm border border-danger-border bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

const COMPOSER: Record<
  ComposerKind,
  { label: string; placeholder: string; confirm: (rejectLabel: string) => string }
> = {
  reject: {
    label: "Why are you sending it back?",
    placeholder: "Your reason is recorded and goes back with the work.",
    confirm: (rejectLabel) => rejectLabel,
  },
  approve_with_conditions: {
    label: "Note for the next person",
    placeholder: "It goes ahead now; your note travels with it.",
    confirm: () => "Approve with note",
  },
  recycle: {
    label: "What should the next attempt do differently?",
    placeholder: "Your reason is the input for the re-run.",
    confirm: () => "Re-run it",
  },
  kill: {
    label: "Why close this for good?",
    placeholder: "Nothing will be regenerated.",
    confirm: () => DECISION.kill.label,
  },
  urgency: {
    label: "Why is this urgent?",
    placeholder: "Shown to everyone on this card.",
    confirm: () => "Mark as urgent",
  },
};
