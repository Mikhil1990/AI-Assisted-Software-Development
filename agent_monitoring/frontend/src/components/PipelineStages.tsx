import { Link } from "react-router-dom";
import { CheckCircle2, CircleDashed, CircleDot, MinusCircle, XCircle } from "lucide-react";
import { useIdentity } from "../identity";
import { cn } from "@/lib/utils";
import type { PipelineStage } from "../types";

export type StageState = "done" | "current" | "failed" | "skipped" | "todo";

export interface StageItem {
  key: string;
  label: string;
  state: StageState;
  /** In-app route this step opens, when there is somewhere to go. */
  to?: string;
  /** Replaces the state word under the label (e.g. "Waiting for your decision"). */
  note?: string;
}

// Every step carries its state as an icon *and* a word — never colour alone (ADR 0145).
const STATE: Record<StageState, { word: string; icon: typeof CheckCircle2; tone: string }> = {
  done: { word: "Done", icon: CheckCircle2, tone: "text-success" },
  current: { word: "In progress", icon: CircleDot, tone: "text-accent-fg" },
  failed: { word: "Failed", icon: XCircle, tone: "text-danger" },
  skipped: { word: "Not run", icon: MinusCircle, tone: "text-faint" },
  todo: { word: "Not yet", icon: CircleDashed, tone: "text-faint" },
};

// The stage strip shared by a run (RunDetail), a feature (Dossier) and a running row on
// Home/Activity (`size="sm"`): a row of steps joined by a rule, wrapping on a narrow screen.
// The small size drops the rule and the state word's line, keeping the icon and label.
export function StageStrip({ items, className, size }: { items: StageItem[]; className?: string; size?: "sm" }) {
  if (items.length === 0) return null;
  const sm = size === "sm";
  return (
    <ol className={cn("m-0 flex list-none flex-wrap items-stretch p-0", sm ? "gap-x-3 gap-y-1" : "gap-x-5 gap-y-3 sm:gap-x-0", className)}>
      {items.map((item, i) => {
        const s = STATE[item.state];
        const Icon = s.icon;
        const body = (
          <span className={cn("flex gap-2", sm ? "items-center gap-1" : "items-start")}>
            <Icon className={cn("shrink-0", sm ? "size-3.5" : "mt-0.5 size-4", s.tone)} aria-hidden />
            <span className="flex flex-col">
              <span className={cn(sm ? "text-xs" : "text-sm font-medium", item.state === "todo" || item.state === "skipped" ? "text-muted" : "text-fg")}>
                {item.label}
                {/* The word still goes with the icon at the small size, for a screen reader. */}
                {sm && <span className="sr-only">: {item.note ?? s.word}</span>}
              </span>
              {!sm && <span className={cn("text-xs", s.tone)}>{item.note ?? s.word}</span>}
            </span>
          </span>
        );
        return (
          <li key={item.key} className="flex items-center">
            {i > 0 && !sm && <span className="mx-3 hidden h-px w-6 bg-border-strong sm:block" aria-hidden />}
            {item.to ? (
              <Link to={item.to} className="rounded-sm text-inherit no-underline hover:no-underline hover:[&_span]:underline">
                {body}
              </Link>
            ) : (
              body
            )}
          </li>
        );
      })}
    </ol>
  );
}

// A run's reached stages. When the run is stopped on a person's decision, the last
// reached stage opens that decision in the Inbox — a failed stage does not: a failure is
// not something the Inbox can resolve. The server marks every stage a run has not reached
// `skipped` (api/_helpers.py::derive_pipeline_stages), so while the run is still going
// (`inProgress`) those read *Not yet*, not *Not run*.
export default function PipelineStages({
  stages,
  runId,
  waitingOnDecision = false,
  inProgress = false,
  size,
  className = "mb-6 mt-4",
}: {
  stages: PipelineStage[];
  runId: string;
  waitingOnDecision?: boolean;
  inProgress?: boolean;
  size?: "sm";
  className?: string;
}) {
  const identity = useIdentity();
  const lastReached = stages.map((s) => s.status).lastIndexOf("reached");
  const items: StageItem[] = stages.map((stage, i) => {
    const waitingHere = waitingOnDecision && i === lastReached;
    return {
      key: stage.name,
      label: stage.label,
      state: stage.status === "reached" ? "done" : stage.status === "failed" ? "failed" : inProgress ? "todo" : "skipped",
      to: waitingHere ? `/orgs/${identity.org_id}/approvals#run-${runId}` : undefined,
      note: waitingHere ? "Waiting for a decision" : undefined,
    };
  });
  return <StageStrip items={items} size={size} className={className} />;
}
