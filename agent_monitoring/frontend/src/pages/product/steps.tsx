import type { MutableRefObject } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, CircleDot, Lock } from "lucide-react";
import type { NextAction, Stage, StageKey, UnderstandingJourney } from "../understanding";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { LINE } from "./ui";

// unit U5 (ADR 0145 §1, VD2): every step carries an icon *and* its state in words, so the
// stepper reads the same to someone who cannot tell the colours apart. The words are
// ADR 0145's five; the tones are StageStrip's.
export const STAGE_MARKER: Record<Stage["state"], { icon: typeof CheckCircle2; word: string; tone: string }> = {
  done: { icon: CheckCircle2, word: "done", tone: "text-success" },
  // A static marker, not a spinner: a current step is often waiting on a person for days,
  // and a spinner says the machine is busy.
  current: { icon: CircleDot, word: "in progress", tone: "text-accent-fg" },
  todo: { icon: CircleDashed, word: "not started", tone: "text-faint" },
  blocked: { icon: Lock, word: "blocked", tone: "text-faint" },
  failed: { icon: AlertTriangle, word: "failed", tone: "text-warning" },
};

// unit U5 (VD4): one action per step, rendered inside that step's own card — the
// derivation's own `action`, the same calls the repo row owns (`startGithubInstall` /
// `startOnboarding` / `reindexRepo`). A member sees the "an admin needs to…" line instead
// of a button the server would refuse.
export function StepAction({
  action,
  orgId,
  isAdmin,
  busy,
  onAction,
  onAskForSignoff,
}: {
  action: NextAction;
  orgId: string;
  isAdmin: boolean;
  busy: boolean;
  onAction: (kind: string, repoId?: string) => void;
  onAskForSignoff: () => void;
}) {
  if (action.kind === "none") {
    if (action.waitingOn && action.waitingOn.length > 0) {
      return <p className={LINE}>Waiting for sign-off by {action.waitingOn.join(", ")}</p>;
    }
    return null;
  }
  if (action.kind === "ask_for_signoff") {
    return (
      <Button size="sm" disabled={busy} onClick={onAskForSignoff}>
        {action.label}
      </Button>
    );
  }
  if (action.adminOnly && !isAdmin) return <p className={LINE}>{action.memberHint}</p>;
  if (action.kind === "connect_repo") {
    return (
      <Button asChild size="sm">
        <Link to={`/orgs/${orgId}/product?tab=repos`} className="no-underline hover:no-underline">
          Connect a repository
        </Link>
      </Button>
    );
  }
  if (action.kind === "sign_profile") {
    return (
      <Button asChild size="sm">
        <Link to={`/orgs/${orgId}/approvals?type=profile_ratification`} className="no-underline hover:no-underline">
          Sign the profile
        </Link>
      </Button>
    );
  }
  return (
    <Button size="sm" disabled={busy} onClick={() => onAction(action.kind, action.repoId)}>
      {action.label}
    </Button>
  );
}

// unit U5 (ADR 0145 §1, VD4) as re-laid by ADR 0164 §2: the five steps as one compact
// stepper — a row on a wide screen, a column on a narrow one. Any step that isn't blocked
// can be opened by hand; `blocked` means its inputs do not exist yet (never merely that an
// earlier step is unfinished). A stale signature is a badge and never moves a step back.
export function Stepper({
  journey,
  activeKey,
  onOpen,
  stepRefs,
}: {
  journey: UnderstandingJourney;
  activeKey: StageKey | null;
  onOpen: (key: StageKey) => void;
  stepRefs: MutableRefObject<Partial<Record<StageKey, HTMLButtonElement | null>>>;
}) {
  return (
    <ol className="m-0 grid list-none gap-2 p-0 lg:grid-cols-5">
      {journey.stages.map((s, idx) => {
        const marker = STAGE_MARKER[s.state];
        const Icon = marker.icon;
        const blocked = s.state === "blocked";
        const isOpen = activeKey === s.key;
        const button = (
          <button
            type="button"
            ref={(el) => {
              stepRefs.current[s.key] = el;
            }}
            aria-current={isOpen ? "step" : undefined}
            aria-disabled={blocked}
            onClick={() => {
              if (!blocked) onOpen(s.key);
            }}
            className={cn(
              "flex h-full w-full cursor-pointer items-start gap-2.5 rounded-md border bg-surface px-3 py-2.5 text-left font-sans",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
              isOpen ? "border-accent shadow-1 ring-1 ring-accent" : "border-border hover:bg-surface-sunken",
              blocked && "cursor-default opacity-70 hover:bg-surface",
            )}
          >
            <Icon className={cn("mt-0.5 size-4 shrink-0", marker.tone)} aria-hidden />
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="text-xs text-faint tabular-nums">Step {idx + 1}</span>
              <span className={cn("text-sm font-medium leading-snug", blocked ? "text-muted" : "text-fg")}>
                {s.label}
              </span>
              <span className={cn("text-xs", marker.tone === "text-faint" ? "text-muted" : marker.tone)}>
                {marker.word}
              </span>
              {(s.needsReSigning || s.hasUnresolvedCritical) && (
                <span className="mt-1 flex flex-wrap gap-1">
                  {s.needsReSigning && <Badge tone="warning">Needs re-signing</Badge>}
                  {s.hasUnresolvedCritical && <Badge tone="warning">Needs attention</Badge>}
                </span>
              )}
            </span>
          </button>
        );
        return (
          <li key={s.key} className="min-w-0">
            {blocked ? <Tooltip content={s.detail}>{button}</Tooltip> : button}
          </li>
        );
      })}
    </ol>
  );
}
