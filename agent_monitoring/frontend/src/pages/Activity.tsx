import { useEffect, useMemo, useRef, useState } from "react";
import FoundBlock from "../components/FoundBlock";
import { useParams, useSearchParams } from "react-router-dom";
import { CircleDollarSign, CircleX, Hand, LoaderCircle, Search, SlidersHorizontal, X } from "lucide-react";
import { fetchStats } from "../api";
import ErrorState from "../components/ErrorState";
import { SkeletonRows } from "../components/ui/skeleton";
import { SummaryTiles } from "../components/card-parts";
import { IN_FLIGHT, JobControls, WorkRow } from "../components/WorkRow";
import { CheckDeployment } from "../components/CheckDeployment";
import { useActivityFeed, useNow, useRunContexts } from "../hooks/useActivityFeed";
import { agentLabel, statusLabel } from "../copy";
import type { ActivityItem, Stats, UnifiedStatus } from "../types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// Scroll position is per-tab, not meaningfully a URL concern (task 02 step 7) — keyed by
// org so switching orgs doesn't restore the wrong scroll offset.
function scrollStorageKey(orgId: string): string {
  return `activity-scroll:${orgId}`;
}

// How many in-flight rows get their reached stages read — one request each.
const STAGES_READ = 5;

const STATUS_OPTIONS: UnifiedStatus[] = [
  "queued",
  "running",
  "waiting_on_human",
  "paused",
  "succeeded",
  "failed",
  "cancelled",
  "rejected",
];
const GROUP_OPTIONS = [
  { value: "repo", label: "By repo" },
  { value: "action", label: "By agent" },
  { value: "actor", label: "By actor" },
] as const;

// The URL keys a filter lives under — the command palette and the Agents page link here
// with `?repo=` / `?agent=`, so they must not change.
const FILTER_KEYS = ["repo", "agent", "actor", "status", "group"] as const;
type FilterKey = (typeof FILTER_KEYS)[number];

function filterBadgeLabel(key: FilterKey, value: string): string {
  if (key === "agent") return `Agent: ${agentLabel(value)}`;
  if (key === "status") return `Status: ${statusLabel(value)}`;
  if (key === "group") return GROUP_OPTIONS.find((g) => g.value === value)?.label ?? value;
  return `${key === "repo" ? "Repo" : "Started by"}: ${value}`;
}

const SELECT =
  "h-8 min-w-0 cursor-pointer rounded-sm border border-border bg-surface px-2 font-sans text-sm text-fg hover:border-border-strong";

function newestFirst(a: ActivityItem, b: ActivityItem) {
  return new Date(b.started_at).getTime() - new Date(a.started_at).getTime();
}

export default function Activity() {
  const { orgId } = useParams<{ orgId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const repo = searchParams.get("repo") ?? "";
  const agent = searchParams.get("agent") ?? "";
  const actor = searchParams.get("actor") ?? "";
  const status = searchParams.get("status") ?? "";
  const group = searchParams.get("group") ?? "";
  const [query, setQuery] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);

  const { items, loading, error, live, reload } = useActivityFeed({ repo, agent, actor, status });
  const now = useNow();
  // phase-b/11 (P6, VD11) — org-wide total spend, one tile of the summary.
  const [totalCostUsd, setTotalCostUsd] = useState<number | null>(null);

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next);
  }

  useEffect(() => {
    fetchStats()
      .then((s: Stats) => setTotalCostUsd(s.total_cost_usd))
      .catch(() => setTotalCostUsd(null));
  }, [orgId]);

  // Restore scroll position on the initial render only, once data has actually loaded
  // (restoring against an empty/loading page would scroll to nothing) — then save it on
  // every scroll so a plain reload of the same URL lands back where the user left off
  // (task 02 step 7; not persisted across devices, per the spec's Data Changes section).
  const restoredScroll = useRef(false);
  useEffect(() => {
    if (loading || restoredScroll.current || !orgId) return;
    restoredScroll.current = true;
    const saved = window.sessionStorage.getItem(scrollStorageKey(orgId));
    if (saved) window.scrollTo(0, Number(saved));
  }, [loading, orgId]);

  useEffect(() => {
    if (!orgId) return;
    function handleScroll() {
      window.sessionStorage.setItem(scrollStorageKey(orgId!), String(window.scrollY));
    }
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, [orgId]);

  const actorOptions = useMemo(
    () => Array.from(new Set(items.map((i) => i.actor).filter((v): v is string => !!v))).sort(),
    [items]
  );
  const repoOptions = useMemo(
    () => Array.from(new Set(items.map((i) => i.repo).filter((v): v is string => !!v))).sort(),
    [items]
  );
  const agentOptions = useMemo(() => Array.from(new Set(items.map((i) => i.action))).sort(), [items]);

  // Client-side text search over the already-loaded rows — narrows repo/agent/actor
  // text without another round-trip; the dropdown filters stay server-side.
  const q = query.trim().toLowerCase();
  const searched = (
    q ? items.filter((i) => [i.repo, i.action, agentLabel(i.action), i.actor].some((v) => v?.toLowerCase().includes(q))) : items
  )
    .slice()
    .sort(newestFirst);

  const inFlight = searched.filter((i) => IN_FLIGHT.includes(i.unified_status));
  const history = searched.filter((i) => !IN_FLIGHT.includes(i.unified_status));
  const stageContexts = useRunContexts(
    inFlight.flatMap((i) => (i.run_id ? [i.run_id] : [])).slice(0, STAGES_READ),
    30_000
  );

  function groupKey(item: ActivityItem): string {
    if (group === "repo") return item.repo ?? "(no repo yet)";
    if (group === "action") return agentLabel(item.action);
    if (group === "actor") return item.actor ?? "unknown";
    return "";
  }

  function groupRows(rows: ActivityItem[]): [string, ActivityItem[]][] {
    if (!group) return [["", rows]];
    const groups = new Map<string, ActivityItem[]>();
    for (const row of rows) {
      const key = groupKey(row);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(row);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }

  if (!orgId) return null;

  const active = FILTER_KEYS.filter((k) => searchParams.get(k));
  const showSelects = filtersOpen || active.length > 0;

  function renderList(rows: ActivityItem[], empty: string) {
    if (rows.length === 0) {
      return <p className="m-0 rounded-lg border border-border bg-surface px-4 py-4 text-sm text-muted shadow-1">{empty}</p>;
    }
    return groupRows(rows).map(([key, groupItems]) => (
      <div key={key || "all"} className="flex flex-col gap-1.5">
        {key && <h3 className="m-0 text-sm font-semibold text-muted">{key}</h3>}
        <ul className="m-0 list-none divide-y divide-border rounded-lg border border-border bg-surface p-0 shadow-1">
          {groupItems.map((item) => (
            <WorkRow
              key={`${item.kind}-${item.id}`}
              item={item}
              orgId={orgId!}
              now={now}
              stages={item.run_id ? stageContexts[item.run_id]?.stages : undefined}
              controls={IN_FLIGHT.includes(item.unified_status) ? <JobControls item={item} onChanged={reload} /> : undefined}
              below={item.can_check_deployment && item.run_id ? <CheckDeployment orgId={orgId!} runId={item.run_id} /> : undefined}
            />
          ))}
        </ul>
      </div>
    ));
  }

  return (
    <div className="flex max-w-[960px] flex-col gap-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">Activity</h1>
        <span title={live ? "Updating as things change" : "Checking for changes every few seconds"}>
          <Badge tone={live ? "success" : "neutral"}>
            <span className={cn("size-1.5 rounded-full", live ? "bg-success" : "bg-faint")} aria-hidden />
            {live ? "Live" : "Checking"}
          </Badge>
        </span>
      </div>

      {!loading && !error && (
        <SummaryTiles
          tiles={[
            {
              label: "Running",
              value: items.filter((i) => i.unified_status === "running").length,
              icon: LoaderCircle,
              tone: "text-info",
            },
            {
              label: "Waiting on a person",
              value: items.filter((i) => i.unified_status === "waiting_on_human").length,
              icon: Hand,
              tone: "text-warning",
            },
            { label: "Failed", value: items.filter((i) => i.unified_status === "failed").length, icon: CircleX, tone: "text-danger" },
            {
              label: "Total spend",
              value: totalCostUsd == null ? "—" : `$${totalCostUsd.toFixed(2)}`,
              icon: CircleDollarSign,
              tone: "text-success",
            },
          ]}
        />
      )}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex h-8 min-w-0 flex-1 items-center gap-2 rounded-sm border border-border bg-surface px-2.5 focus-within:border-accent sm:max-w-80">
            <Search className="size-3.5 shrink-0 text-faint" aria-hidden />
            <input
              className="min-w-0 flex-1 border-0 bg-transparent p-0 font-sans text-sm text-fg outline-none placeholder:text-faint"
              placeholder="Search repo, agent or person"
              aria-label="Search activity"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          {/* While a filter is set the dropdowns stay open, so there is nothing to toggle. */}
          {active.length === 0 && (
            <Button size="sm" variant="secondary" aria-expanded={filtersOpen} onClick={() => setFiltersOpen((v) => !v)}>
              <SlidersHorizontal className="size-3.5" aria-hidden />
              Filters
            </Button>
          )}
        </div>

        {showSelects && (
          <div className="flex flex-wrap items-center gap-2">
            <select className={SELECT} aria-label="Repository" value={repo} onChange={(e) => setParam("repo", e.target.value)}>
              <option value="">All repos</option>
              {repoOptions.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
            <select className={SELECT} aria-label="Agent" value={agent} onChange={(e) => setParam("agent", e.target.value)}>
              <option value="">All agents</option>
              {agentOptions.map((a) => (
                <option key={a} value={a}>
                  {agentLabel(a)}
                </option>
              ))}
            </select>
            <select className={SELECT} aria-label="Started by" value={actor} onChange={(e) => setParam("actor", e.target.value)}>
              <option value="">Anyone</option>
              {actorOptions.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
            <select className={SELECT} aria-label="Status" value={status} onChange={(e) => setParam("status", e.target.value)}>
              <option value="">Any status</option>
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {statusLabel(s)}
                </option>
              ))}
            </select>
            <select className={SELECT} aria-label="Grouping" value={group} onChange={(e) => setParam("group", e.target.value)}>
              <option value="">No grouping</option>
              {GROUP_OPTIONS.map((g) => (
                <option key={g.value} value={g.value}>
                  {g.label}
                </option>
              ))}
            </select>
          </div>
        )}

        {active.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {active.map((key) => (
              <Badge key={key} tone="accent" className="pr-0.5">
                {filterBadgeLabel(key, searchParams.get(key)!)}
                <button
                  type="button"
                  className="grid size-4 cursor-pointer place-items-center rounded-pill border-0 bg-transparent p-0 text-inherit hover:bg-accent/15"
                  aria-label={`Remove filter ${filterBadgeLabel(key, searchParams.get(key)!)}`}
                  onClick={() => setParam(key, "")}
                >
                  <X aria-hidden />
                </button>
              </Badge>
            ))}
          </div>
        )}
      </div>

      {orgId ? <FoundBlock orgId={orgId} /> : null}

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <SkeletonRows />
      ) : (
        <>
          <section aria-live="polite" className="flex flex-col gap-2">
            <h2 className="m-0 text-md font-semibold text-fg">
              In flight <span className="font-normal text-muted tabular-nums">{inFlight.length}</span>
            </h2>
            {renderList(inFlight, "Nothing in flight.")}
          </section>
          <section aria-live="polite" className="flex flex-col gap-2">
            <h2 className="m-0 text-md font-semibold text-fg">
              History <span className="font-normal text-muted tabular-nums">{history.length}</span>
            </h2>
            {renderList(history, "No history yet.")}
          </section>
        </>
      )}
    </div>
  );
}
