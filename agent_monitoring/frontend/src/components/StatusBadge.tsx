import { statusLabel } from "../copy";

// The status pill used by every surface that shows a run or job (Activity, Agents,
// RunDetail, SessionDetail, Settings/SchedulesSection). The wire value stays the
// `className` suffix — the CSS keys on `.badge-waiting_on_human` and friends — while the
// text is looked up, so a status is never rendered to a reader as a raw key.
export default function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge badge-${status}`}>
      <span className="badge-dot" />
      {statusLabel(status)}
    </span>
  );
}
