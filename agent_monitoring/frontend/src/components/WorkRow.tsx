import { useState } from "react";
import { Link } from "react-router-dom";
import {
  CircleCheck,
  CircleHelp,
  CircleSlash,
  CircleX,
  Clock,
  Ellipsis,
  Hand,
  Hourglass,
  LoaderCircle,
  Pause,
  Play,
  Undo2,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { cancelJob, pauseJob, resumeJob } from "../api";
import { AgentAvatar, agentIdentity } from "../agentIdentity";
import { WORK_STATE_LABEL } from "../copy";
import { relativeTime } from "../format";
import { requestPath } from "../requestLinks";
import type { ActivityItem, PipelineStage, Run, UnifiedStatus } from "../types";
import ConfirmDialog from "./ConfirmDialog";
import PipelineStages from "./PipelineStages";
import { useToast } from "./Toast";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

export type WorkState = keyof typeof WORK_STATE_LABEL;

export const IN_FLIGHT: ActivityItem["unified_status"][] = ["queued", "running", "waiting_on_human", "paused"];

// One state word per row, from the unified status (and, for a run on the run page,
// `runs.status`). A waiting run says "on you" only when the viewer's own pending
// decisions include it — that is data, not a role branch (ADR 0163 §4).
export function workState(status: string, opts: { hasRun?: boolean; waitingOnViewer?: boolean } = {}): WorkState {
  switch (status) {
    case "queued":
      return opts.hasRun ? "starting" : "queued";
    case "running":
      return "running";
    case "paused":
      return "paused";
    case "waiting_on_human":
      return opts.waitingOnViewer ? "waiting_on_you" : "waiting_on_person";
    case "pending_approval":
      return "waiting_on_decision";
    case "succeeded":
      return "done";
    case "failed":
      return "failed";
    case "cancelled":
      return "stopped";
    case "rejected":
      return "sent_back";
    default:
      return "unknown";
  }
}

// Each state carries an icon and a word — never colour alone (ADR 0145).
const LOOK: Record<WorkState, { icon: LucideIcon; tone: BadgeProps["tone"]; spin?: boolean }> = {
  queued: { icon: Clock, tone: "neutral" },
  starting: { icon: Hourglass, tone: "neutral" },
  running: { icon: LoaderCircle, tone: "accent", spin: true },
  paused: { icon: Pause, tone: "neutral" },
  waiting_on_you: { icon: Hand, tone: "warning" },
  waiting_on_person: { icon: Hand, tone: "warning" },
  waiting_on_decision: { icon: Hand, tone: "warning" },
  done: { icon: CircleCheck, tone: "success" },
  failed: { icon: CircleX, tone: "danger" },
  stopped: { icon: CircleSlash, tone: "neutral" },
  sent_back: { icon: Undo2, tone: "warning" },
  unknown: { icon: CircleHelp, tone: "neutral" },
};

export function WorkStateBadge({ state }: { state: WorkState }) {
  const { icon: Icon, tone, spin } = LOOK[state];
  return (
    <Badge tone={tone}>
      <Icon className={spin ? "motion-safe:animate-spin" : undefined} aria-hidden />
      {WORK_STATE_LABEL[state]}
    </Badge>
  );
}

// "12m", "2h 5m", "3d" — minute resolution, since the clock that drives it ticks every 30s.
export function elapsed(fromIso: string, now: number): string {
  const ms = now - new Date(fromIso).getTime();
  if (Number.isNaN(ms) || ms < 0) return "";
  const minutes = Math.floor(ms / 60_000);
  if (minutes < 1) return "under a minute";
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 ? `${hours}h ${minutes % 60}m` : `${hours}h`;
  return `${Math.floor(hours / 24)}d`;
}

// A run the page already holds, as the feed row WorkRow renders — no extra request.
export function runAsWorkItem(r: Run): ActivityItem {
  return {
    id: r.run_id,
    kind: "run",
    unified_status: r.status as UnifiedStatus,
    repo: r.repo,
    action: r.action,
    actor: r.initiated_by,
    started_at: r.started_at,
    run_id: r.run_id,
    job_id: null,
  };
}

// One piece of work — the same row on Home and on Activity. The title names the task
// (agent on repo) and opens the run when there is one; everything else on the row stays
// clickable on its own. In-flight rows show how long they have been going and the stages
// reached so far. The server has no live "current step", so none is shown.
export function WorkRow({
  item,
  orgId,
  now,
  stages,
  waitingOnViewer = false,
  controls,
  detail,
  below,
}: {
  item: ActivityItem;
  orgId: string;
  now: number;
  stages?: PipelineStage[];
  waitingOnViewer?: boolean;
  controls?: React.ReactNode;
  /** One line under the title — a finished run's result, when there is one. */
  detail?: string | null;
  /** Clickable content under the row's body (unit R20's Check deployment card). */
  below?: React.ReactNode;
}) {
  const { name } = agentIdentity(item.action);
  const inFlight = IN_FLIGHT.includes(item.unified_status);
  const state = workState(item.unified_status, { hasRun: !!item.run_id, waitingOnViewer });
  const runPath = item.run_id ? `/orgs/${orgId}/runs/${item.run_id}` : null;
  const time = inFlight ? elapsed(item.started_at, now) : relativeTime(item.started_at);
  const title = (
    <>
      <span className="font-medium text-fg">{name}</span>
      <span className="text-muted"> on {item.repo ?? "a repository not chosen yet"}</span>
    </>
  );

  return (
    <li className="relative flex flex-col gap-2 px-4 py-3 hover:bg-surface-sunken/60 sm:flex-row sm:items-start sm:gap-3">
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <AgentAvatar action={item.action} />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {inFlight ? null : <WorkStateBadge state={state} />}
            {runPath ? (
              <Link to={runPath} className="min-w-0 truncate text-sm no-underline after:absolute after:inset-0 hover:underline">
                {title}
              </Link>
            ) : (
              <span className="min-w-0 truncate text-sm">{title}</span>
            )}
            {inFlight ? <WorkStateBadge state={state} /> : null}
          </div>
          {item.request && (
            // What this run was for, and the way to the request itself (ADR 0184 §5).
            <p className="m-0 line-clamp-1 text-sm text-muted">
              For{" "}
              <Link to={requestPath(orgId, item.request.dossier_id)} className="relative z-10">
                {item.request.heading}
              </Link>
            </p>
          )}
          {detail && <p className="m-0 line-clamp-1 text-sm text-muted">{detail}</p>}
          <p className="m-0 text-xs text-faint" title={new Date(item.started_at).toLocaleString()}>
            {inFlight ? (time ? `Started ${time} ago` : "Just started") : `Started ${time}`}
            {item.actor ? ` · by ${item.actor}` : ""}
          </p>
          {stages && stages.length > 0 && item.run_id && (
            <PipelineStages stages={stages} runId={item.run_id} inProgress={inFlight} size="sm" className="relative z-10 mt-0.5" />
          )}
          {below && <div className="relative z-10 mt-1">{below}</div>}
        </div>
      </div>
      {(item.unified_status === "waiting_on_human" && item.run_id) || controls ? (
        <div className="relative z-10 flex shrink-0 items-center gap-1.5 pl-11 sm:pl-0">
          {item.unified_status === "waiting_on_human" && item.run_id && (
            <Button asChild size="sm" variant="secondary">
              <Link
                to={
                  item.request
                    ? requestPath(orgId, item.request.dossier_id, item.request.gate_type ?? undefined)
                    : `/orgs/${orgId}/approvals#run-${item.run_id}`
                }
                className="no-underline hover:no-underline"
              >
                Open the decision
              </Link>
            </Button>
          )}
          {controls}
        </div>
      ) : null}
    </li>
  );
}

// Pause / resume / cancel for a job. The job routes refuse a wrong-state call (409), so
// only the control that can currently succeed is offered
// (agent_monitoring/db_sqlite.py::pause_job/resume_job/cancel_job): pause only from
// queued, resume only from paused, cancel from queued/paused/running/waiting_on_human
// (still a running subprocess underneath an unresolved approval). With two controls, the
// first is a button and the other sits in a ⋯ menu.
export function JobControls({ item, onChanged }: { item: ActivityItem; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const toast = useToast();

  if (!item.job_id) return null;
  const jobId = item.job_id;
  const { name } = agentIdentity(item.action);

  async function run(action: () => Promise<unknown>, verb: string) {
    setBusy(true);
    try {
      await action();
      toast(`${verb} ${name} on ${item.repo ?? "this repo"}`);
      onChanged();
    } catch (e) {
      toast(String(e instanceof Error ? e.message : e), "error");
    } finally {
      setBusy(false);
    }
  }

  const s = item.unified_status;
  const canCancel = s === "queued" || s === "paused" || s === "running" || s === "waiting_on_human";
  const first =
    s === "queued" ? (
      <Button size="sm" variant="secondary" loading={busy} onClick={() => run(() => pauseJob(jobId), "Paused")}>
        <Pause className="size-3.5" aria-hidden /> Pause
      </Button>
    ) : s === "paused" ? (
      <Button size="sm" variant="secondary" loading={busy} onClick={() => run(() => resumeJob(jobId), "Resumed")}>
        <Play className="size-3.5" aria-hidden /> Resume
      </Button>
    ) : null;

  return (
    <>
      {first}
      {canCancel &&
        (first ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button size="icon" variant="ghost" className="size-7" aria-label="More actions" disabled={busy}>
                <Ellipsis className="size-4" aria-hidden />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onSelect={() => setConfirming(true)}>
                <XCircle /> Cancel run
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ) : (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirming(true)}>
            <XCircle className="size-3.5" aria-hidden /> Cancel
          </Button>
        ))}
      <ConfirmDialog
        open={confirming}
        title="Cancel this run?"
        body={`${name} on ${item.repo ?? "this repo"} will stop. Work already in progress is ended immediately.`}
        confirmLabel="Cancel run"
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          run(() => cancelJob(jobId), "Cancelled");
        }}
      />
    </>
  );
}
