import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { cancelJob, fetchActivity, pauseJob, resumeJob, subscribeToActivity } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";
import type { ActivityItem, UnifiedStatus } from "../types";

// Scroll position is per-tab, not meaningfully a URL concern (task 02 step 7) — keyed by
// org so switching orgs doesn't restore the wrong scroll offset.
function scrollStorageKey(orgId: string): string {
  return `activity-scroll:${orgId}`;
}

const IN_FLIGHT: UnifiedStatus[] = ["queued", "running", "waiting_on_human", "paused"];
const STATUS_OPTIONS: (UnifiedStatus | "")[] = [
  "",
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
  { value: "", label: "No grouping" },
  { value: "repo", label: "By repo" },
  { value: "action", label: "By agent" },
  { value: "actor", label: "By actor" },
] as const;

// Polling fallback cadence when the SSE connection drops (spec-plan.md's Contracts
// section: "a dropped connection degrades to polling; the state is always re-derivable
// from the API") — matches the backend's own poll-and-diff interval so a lost stream
// doesn't feel meaningfully slower than a live one.
const POLL_INTERVAL_MS = 3000;

// Job endpoints reject the wrong-state call server-side (409), but only offering the
// button that can currently succeed avoids a click that's guaranteed to fail
// (agent_monitoring/db_sqlite.py::pause_job/resume_job/cancel_job): pause only from
// queued, resume only from paused, cancel from queued/paused/running/waiting_on_human
// (still a running subprocess underneath an unresolved approval).
function RowControls({ item, onChanged }: { item: ActivityItem; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (!item.job_id) return null;
  const jobId = item.job_id;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  function handleCancel() {
    if (!window.confirm("Cancel this run? A running subprocess will be killed.")) return;
    run(() => cancelJob(jobId));
  }

  return (
    <span className="row-controls">
      {item.unified_status === "queued" && (
        <button disabled={busy} onClick={() => run(() => pauseJob(jobId))}>
          Pause
        </button>
      )}
      {item.unified_status === "paused" && (
        <button disabled={busy} onClick={() => run(() => resumeJob(jobId))}>
          Resume
        </button>
      )}
      {(item.unified_status === "queued" ||
        item.unified_status === "paused" ||
        item.unified_status === "running" ||
        item.unified_status === "waiting_on_human") && (
        <button disabled={busy} onClick={handleCancel}>
          Cancel
        </button>
      )}
      {error ? <span className="hint row-controls-error">{String(error)}</span> : null}
    </span>
  );
}

function ActivityRow({ item, orgId, onChanged }: { item: ActivityItem; orgId: string; onChanged: () => void }) {
  const detailPath = item.run_id ? `/orgs/${orgId}/runs/${item.run_id}` : null;
  return (
    <tr>
      <td>{item.repo ?? "—"}</td>
      <td>{item.action}</td>
      <td>
        <StatusBadge status={item.unified_status} />
      </td>
      <td>{item.actor ?? "unknown"}</td>
      <td>{new Date(item.started_at).toLocaleString()}</td>
      <td>{detailPath ? <Link to={detailPath}>Open</Link> : <span className="hint">queued</span>}</td>
      <td>
        <RowControls item={item} onChanged={onChanged} />
      </td>
    </tr>
  );
}

function ActivityTable({
  items,
  orgId,
  emptyMessage,
  onChanged,
}: {
  items: ActivityItem[];
  orgId: string;
  emptyMessage: string;
  onChanged: () => void;
}) {
  return (
    <div className="card">
      <table>
        <thead>
          <tr>
            <th>Repo</th>
            <th>Agent</th>
            <th>Status</th>
            <th>Actor</th>
            <th>Started</th>
            <th></th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {items.length === 0 ? (
            <tr>
              <td colSpan={7}>
                <EmptyState message={emptyMessage} />
              </td>
            </tr>
          ) : (
            items.map((item) => (
              <ActivityRow key={`${item.kind}-${item.id}`} item={item} orgId={orgId} onChanged={onChanged} />
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function Activity() {
  const { orgId } = useParams<{ orgId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const repo = searchParams.get("repo") ?? "";
  const agent = searchParams.get("agent") ?? "";
  const actor = searchParams.get("actor") ?? "";
  const status = searchParams.get("status") ?? "";
  const group = searchParams.get("group") ?? "";

  const [items, setItems] = useState<ActivityItem[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(false);
  const itemsRef = useRef<ActivityItem[]>([]);
  itemsRef.current = items;

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next);
  }

  function load() {
    setLoading(true);
    fetchActivity({
      repo: repo || undefined,
      agent: agent || undefined,
      actor: actor || undefined,
      status: status || undefined,
    })
      .then((rows) => {
        setItems(rows);
        setError(null);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [repo, agent, actor, status]);

  // Live updates via SSE, merged into the current row set by (kind, id). Falls back to
  // polling `fetchActivity` on any stream error, since the backend's push is an
  // optimization layered over the same source of truth the plain GET route reads.
  useEffect(() => {
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    const stopPolling = () => {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };
    const startPolling = () => {
      if (pollTimer) return;
      pollTimer = setInterval(load, POLL_INTERVAL_MS);
    };

    const unsubscribe = subscribeToActivity(
      (changed) => {
        setLive(true);
        stopPolling();
        setItems((current) => {
          const byKey = new Map(current.map((i) => [`${i.kind}-${i.id}`, i]));
          for (const item of changed) byKey.set(`${item.kind}-${item.id}`, item);
          return Array.from(byKey.values());
        });
      },
      () => {
        setLive(false);
        startPolling();
      }
    );

    return () => {
      unsubscribe();
      stopPolling();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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

  const inFlight = items.filter((i) => IN_FLIGHT.includes(i.unified_status));
  const history = items.filter((i) => !IN_FLIGHT.includes(i.unified_status));

  function groupKey(item: ActivityItem): string {
    if (group === "repo") return item.repo ?? "(no repo yet)";
    if (group === "action") return item.action;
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

  return (
    <div>
      <h1>
        Activity
        <span className={`live-indicator ${live ? "live" : "polling"}`} title={live ? "Live" : "Polling"}>
          {live ? "● live" : "○ polling"}
        </span>
      </h1>

      <div className="filters">
        <select value={repo} onChange={(e) => setParam("repo", e.target.value)}>
          <option value="">All repos</option>
          {repoOptions.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
        <select value={agent} onChange={(e) => setParam("agent", e.target.value)}>
          <option value="">All agents</option>
          {agentOptions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <select value={actor} onChange={(e) => setParam("actor", e.target.value)}>
          <option value="">All actors</option>
          {actorOptions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <select value={status} onChange={(e) => setParam("status", e.target.value)}>
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s === "" ? "All statuses" : s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <select value={group} onChange={(e) => setParam("group", e.target.value)}>
          {GROUP_OPTIONS.map((g) => (
            <option key={g.value} value={g.value}>
              {g.label}
            </option>
          ))}
        </select>
      </div>

      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : (
        <>
          <h2>In flight</h2>
          {groupRows(inFlight).map(([key, rows]) => (
            <div key={key || "in-flight"}>
              {key && <h3>{key}</h3>}
              <ActivityTable items={rows} orgId={orgId} emptyMessage="Nothing in flight." onChanged={load} />
            </div>
          ))}

          <h2>History</h2>
          {groupRows(history).map(([key, rows]) => (
            <div key={key || "history"}>
              {key && <h3>{key}</h3>}
              <ActivityTable items={rows} orgId={orgId} emptyMessage="No history yet." onChanged={load} />
            </div>
          ))}
        </>
      )}
    </div>
  );
}
