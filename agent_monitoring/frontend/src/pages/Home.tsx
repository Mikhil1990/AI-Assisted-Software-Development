import { useEffect, useMemo, useState } from "react";
import FoundBlock from "../components/FoundBlock";
import { Link, useParams } from "react-router-dom";
import { groupByRequest, isWaitingOnViewer, requestPath, type InboxItem } from "../requestLinks";
import { ArrowRight, CircleX, Flame, GitBranch, Hand, History, Inbox, LoaderCircle } from "lucide-react";
import { ensureOrgProductProfile, fetchApprovals, fetchAuditReports, fetchRepoConnections, fetchStats, type AuditReport } from "../api";
import { AUDIT_SEEN_KEY } from "./product/AuditReport";
import { useIdentity } from "../identity";
import ErrorState from "../components/ErrorState";
import { SkeletonRows } from "../components/ui/skeleton";
import { IN_FLIGHT, WorkRow } from "../components/WorkRow";
import { useActivityFeed, useNow, useRunContexts } from "../hooks/useActivityFeed";
import { APPROVAL_TITLE, APPROVAL_TITLE_DEFAULT, personaLabel } from "../copy";
import type { ActivityItem, Approval, RepoConnection } from "../types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

// How many running rows get their stages read (one request each), and how many finished
// rows get their result line read. The rest show without — never a request per row.
const RUNNING_SHOWN = 5;
const FINISHED_SHOWN = 8;
const FINISHED_WITH_RESULT = 3;

// A read that is loading, failed, or done — so each section can say which, on its own
// (ADR 0142): one failing read never blanks the page or claims there is nothing.
type Read<T> = { state: "loading" } | { state: "failed"; error: unknown } | { state: "ok"; data: T };

function useRead<T>(load: () => Promise<T>, deps: unknown[]): Read<T> {
  const [read, setRead] = useState<Read<T>>({ state: "loading" });
  useEffect(() => {
    let cancelled = false;
    setRead({ state: "loading" });
    load()
      .then((data) => !cancelled && setRead({ state: "ok", data }))
      .catch((error) => !cancelled && setRead({ state: "failed", error }));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return read;
}

function newestFirst(a: ActivityItem, b: ActivityItem) {
  return new Date(b.started_at).getTime() - new Date(a.started_at).getTime();
}

// The first readable line of a markdown report: skips headings and strips list/emphasis marks.
function firstLine(markdown: string | null | undefined): string | null {
  if (!markdown) return null;
  for (const raw of markdown.split("\n")) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || line.startsWith("|") || line.startsWith("```")) continue;
    return line.replace(/^([-*>]|\d+\.)\s+/, "").replace(/[*_`]/g, "");
  }
  return null;
}

function Section({
  title,
  icon: Icon,
  action,
  children,
}: {
  title: string;
  icon: typeof Inbox;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section aria-live="polite" className="rounded-lg border border-border bg-surface shadow-1">
      <header className="flex items-center gap-2 border-b border-border px-4 py-3">
        <Icon className="size-4 text-muted" aria-hidden />
        <h2 className="m-0 flex-1 text-md font-semibold text-fg">{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}

function SectionBody<T>({ read, empty, children }: { read: Read<T>; empty: string; children: (data: T) => React.ReactNode | null }) {
  if (read.state === "loading") return <div className="px-4 py-3"><SkeletonRows rows={2} /></div>;
  if (read.state === "failed") return <div className="p-3"><ErrorState error={read.error} /></div>;
  return <>{children(read.data) ?? <p className="m-0 px-4 py-4 text-sm text-muted">{empty}</p>}</>;
}

function ageLabel(days: number | undefined) {
  if (!days) return "today";
  return days === 1 ? "1 day" : `${days} days`;
}

// ADR 0211 §1: one row per request — its heading, never the gate's section title. A gate tied
// to no request keeps its own title and opens the Inbox, where it is decided (§6).
function NeedsYouRow({ item, orgId }: { item: InboxItem; orgId: string }) {
  const approval = item.approvals[0];
  const urgent = item.approvals.some((a) => a.urgency_raised_by);
  const oldest = Math.max(0, ...item.approvals.map((a) => a.age_days ?? 0));
  const to = item.request
    ? `${requestPath(orgId, item.request.dossier_id)}#waiting-on-you`
    : approval.run_id
      ? `/orgs/${orgId}/approvals#run-${approval.run_id}`
      : `/orgs/${orgId}/approvals`;
  return (
    <li className="relative flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-3 hover:bg-surface-sunken/60">
      <span className="grid size-8 shrink-0 place-items-center rounded-sm bg-accent-soft text-accent-fg" aria-hidden>
        <Hand className="size-4" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <Link to={to} className="text-sm font-medium text-fg no-underline after:absolute after:inset-0 hover:underline sm:truncate">
          {item.request ? item.request.heading : (APPROVAL_TITLE[approval.type] ?? APPROVAL_TITLE_DEFAULT)}
        </Link>
        {item.approvals.length > 1 ? (
          <span className="text-xs text-muted">{item.approvals.length} things need you</span>
        ) : (
          approval.persona && <span className="text-xs text-muted">As the {personaLabel(approval.persona).toLowerCase()}</span>
        )}
      </div>
      <div className="flex w-full flex-wrap items-center gap-1.5 pl-11 sm:w-auto sm:shrink-0 sm:justify-end sm:pl-0">
        {urgent && (
          <Badge tone="danger">
            <Flame aria-hidden /> Urgent
          </Badge>
        )}
        <Badge tone={oldest >= 7 ? "warning" : "neutral"}>Waiting {ageLabel(oldest)}</Badge>
      </div>
    </li>
  );
}

// Home (ADR 0163): what needs you, what is running, what just finished — in that order,
// the same for every member. Built only from reads that already exist.
export default function Home() {
  const { orgId } = useParams<{ orgId: string }>();
  const identity = useIdentity();
  const repos = useRead<RepoConnection[]>(() => fetchRepoConnections(orgId!), [orgId]);
  // 2026-09-28: every pending gate, narrowed below to the ones waiting on the viewer
  // (`isWaitingOnViewer`, the Inbox's own rule) — a persona-routed question is never
  // `assigned_to` anyone, so `?assigned_to=me` alone could not find it.
  const mine = useRead<Approval[]>(() => fetchApprovals("pending"), [orgId]);
  const stats = useRead(() => fetchStats(), [orgId]);
  // The newest audit report, when there is one this viewer has not opened yet (phase-b/46,
  // ADR 0171 §7). A failed or empty read shows nothing — Home is unchanged without a report.
  const audit = useRead<AuditReport | null>(
    async () => {
      const product = await ensureOrgProductProfile(orgId!);
      const reports = await fetchAuditReports(orgId!, product.id);
      const newest = reports[0] ?? null;
      let seen = "";
      try {
        seen = localStorage.getItem(AUDIT_SEEN_KEY) ?? "";
      } catch {
        // storage unavailable — treat as unseen
      }
      return newest && newest.created_at > seen ? newest : null;
    },
    [orgId],
  );
  const feed = useActivityFeed();
  const now = useNow();

  const inFlight = useMemo(() => feed.items.filter((i) => IN_FLIGHT.includes(i.unified_status)).sort(newestFirst), [feed.items]);
  const finished = useMemo(
    () => feed.items.filter((i) => !IN_FLIGHT.includes(i.unified_status)).sort(newestFirst).slice(0, FINISHED_SHOWN),
    [feed.items]
  );
  const running = inFlight.slice(0, RUNNING_SHOWN);
  const runningCtx = useRunContexts(running.flatMap((i) => (i.run_id ? [i.run_id] : [])), 30_000);
  const finishedCtx = useRunContexts(
    finished.slice(0, FINISHED_WITH_RESULT).flatMap((i) => (i.run_id ? [i.run_id] : []))
  );

  if (!orgId) return null;

  // Setup takes Home's place while nothing is connected (ADR 0163 §3). Only a read that
  // succeeded and came back empty counts — a failed read never claims zero.
  if (repos.state === "ok" && repos.data.length === 0) {
    return (
      <div className="mx-auto flex max-w-[640px] flex-col gap-4 pt-10">
        <section className="flex flex-col items-start gap-3 rounded-lg border border-border bg-surface p-6 shadow-1">
          <span className="grid size-10 place-items-center rounded-md bg-accent-soft text-accent-fg" aria-hidden>
            <GitBranch className="size-5" />
          </span>
          <h1 className="m-0 text-xl font-semibold text-fg">Connect a repository</h1>
          <p className="m-0 text-sm text-muted">The agents start reading your product once a repository is connected.</p>
          <Button asChild>
            <Link to={`/orgs/${orgId}/product?tab=repos`} className="no-underline hover:no-underline">
              Connect a repository <ArrowRight className="size-4" aria-hidden />
            </Link>
          </Button>
        </section>
      </div>
    );
  }

  const mineData = mine.state === "ok" ? mine.data.filter((a) => isWaitingOnViewer(a, identity.user_id)) : [];
  const mineRuns = new Set(mineData.map((a) => a.run_id).filter(Boolean));
  // Urgent first, then newest (ADR 0163 §2 "newest-urgent first").
  const sortedMine = [...mineData].sort(
    (a, b) => Number(!!b.urgency_raised_by) - Number(!!a.urgency_raised_by) || (a.age_days ?? 0) - (b.age_days ?? 0)
  );
  const mineItems = groupByRequest(sortedMine);
  const othersPending =
    stats.state === "ok" ? Math.max(0, (stats.data.pending_items ?? stats.data.pending_approvals) - mineItems.length) : 0;
  const today = new Date().toDateString();
  const failedToday = feed.items.filter(
    (i) => i.unified_status === "failed" && new Date(i.started_at).toDateString() === today
  ).length;

  // The summary line: each part only once its own read is in.
  const summary: { icon: typeof Inbox; text: string; tone: string }[] = [];
  if (mine.state === "ok") summary.push({ icon: Hand, text: `${mineItems.length} need you`, tone: mineItems.length ? "text-accent-fg" : "text-faint" });
  if (!feed.loading && !feed.error) {
    summary.push({ icon: LoaderCircle, text: `${inFlight.length} in progress`, tone: inFlight.length ? "text-info" : "text-faint" });
    summary.push({ icon: CircleX, text: `${failedToday} failed today`, tone: failedToday ? "text-danger" : "text-faint" });
  }

  const feedRead: Read<null> = feed.loading
    ? { state: "loading" }
    : feed.error
      ? { state: "failed", error: feed.error }
      : { state: "ok", data: null };

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">Home</h1>
        {summary.length > 0 && (
          <p className="m-0 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
            {summary.map(({ icon: Icon, text, tone }) => (
              <span key={text} className="inline-flex items-center gap-1.5">
                <Icon className={`size-3.5 ${tone}`} aria-hidden />
                {text}
              </span>
            ))}
          </p>
        )}
      </div>

      <Section
        title="Needs you"
        icon={Inbox}
        action={
          <Button asChild size="sm">
            <Link to={`/orgs/${orgId}/approvals`} className="no-underline hover:no-underline">Open the Inbox</Link>
          </Button>
        }
      >
        <SectionBody read={mine} empty="Nothing is waiting on you.">
          {() =>
            sortedMine.length === 0 && othersPending === 0 ? null : (
              <>
                {mineItems.length > 0 && (
                  <ul className="m-0 list-none divide-y divide-border p-0">
                    {mineItems.map((item) => <NeedsYouRow key={item.key} item={item} orgId={orgId} />)}
                  </ul>
                )}
                {sortedMine.length === 0 && <p className="m-0 px-4 pt-4 text-sm text-muted">Nothing is waiting on you.</p>}
                {othersPending > 0 && (
                  <p className="m-0 border-t border-border px-4 py-2.5 text-sm">
                    <Link to={`/orgs/${orgId}/approvals`}>{othersPending} more in the Inbox</Link>
                  </p>
                )}
              </>
            )
          }
        </SectionBody>
      </Section>

      <Section title="Working now" icon={LoaderCircle}>
        <SectionBody read={feedRead} empty="No agent is working right now.">
          {() =>
            inFlight.length === 0 ? null : (
              <>
                <ul className="m-0 list-none divide-y divide-border p-0">
                  {running.map((item) => (
                    <WorkRow
                      key={`${item.kind}-${item.id}`}
                      item={item}
                      orgId={orgId}
                      now={now}
                      stages={item.run_id ? runningCtx[item.run_id]?.stages : undefined}
                      waitingOnViewer={!!item.run_id && mineRuns.has(item.run_id)}
                    />
                  ))}
                </ul>
                {inFlight.length > RUNNING_SHOWN && (
                  <p className="m-0 border-t border-border px-4 py-2.5 text-sm">
                    <Link to={`/orgs/${orgId}/activity`}>+{inFlight.length - RUNNING_SHOWN} more running</Link>
                  </p>
                )}
              </>
            )
          }
        </SectionBody>
      </Section>

      <Section
        title="Recently finished"
        icon={History}
        action={
          <Button asChild size="sm" variant="ghost">
            <Link to={`/orgs/${orgId}/activity`} className="no-underline hover:no-underline">All activity</Link>
          </Button>
        }
      >
        <FoundBlock orgId={orgId} />
        {audit.state === "ok" && audit.data && (
          <p className="m-0 flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg">
            <span>A new audit found {audit.data.findings.length} promise{audit.data.findings.length === 1 ? "" : "s"} the code does not keep.</span>
            <Link to={`/orgs/${orgId}/product#audit`}>Read the report</Link>
          </p>
        )}
        <SectionBody read={feedRead} empty="Nothing has finished yet.">
          {() =>
            finished.length === 0 ? null : (
              <ul className="m-0 list-none divide-y divide-border p-0">
                {finished.map((item) => (
                  <WorkRow
                    key={`${item.kind}-${item.id}`}
                    item={item}
                    orgId={orgId}
                    now={now}
                    detail={item.run_id ? firstLine(finishedCtx[item.run_id]?.report) : null}
                  />
                ))}
              </ul>
            )
          }
        </SectionBody>
      </Section>
    </div>
  );
}
