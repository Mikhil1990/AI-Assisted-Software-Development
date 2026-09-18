import { statusLabel } from "../copy";
import { Badge } from "@/components/ui/badge";

type Tone = "neutral" | "success" | "danger" | "info" | "warning";

const TONE: Record<string, Tone> = {
  succeeded: "success",
  failed: "danger",
  cancelled: "danger",
  rejected: "danger",
  running: "info",
  pending_approval: "warning",
  pending_clarification: "warning",
  waiting_on_human: "warning",
};

// The status pill used by every surface that shows a run or job (Activity, Agents,
// RunDetail, SessionDetail, Settings/SchedulesSection). The text is looked up, so a
// status is never rendered to a reader as a raw key, and it is never colour alone.
export default function StatusBadge({ status }: { status: string }) {
  return (
    <Badge tone={TONE[status] ?? "neutral"} className="gap-1.5 px-[9px] py-0.5">
      <span
        className={`size-1.5 shrink-0 rounded-full bg-current ${status === "running" ? "animate-pulse-dot" : ""}`}
        aria-hidden
      />
      {statusLabel(status)}
    </Badge>
  );
}
