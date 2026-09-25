import { useEffect, useRef, useState } from "react";
import { fetchActivity, fetchRunContext, subscribeToActivity } from "../api";
import type { ActivityItem, PipelineStage } from "../types";

// Polling fallback cadence when the SSE connection drops (phase-d/05 spec-plan's Contracts
// section: "a dropped connection degrades to polling; the state is always re-derivable
// from the API") — matches the backend's own poll-and-diff interval so a lost stream
// doesn't feel meaningfully slower than a live one.
const POLL_INTERVAL_MS = 3000;

export interface ActivityFilters {
  repo?: string;
  agent?: string;
  actor?: string;
  status?: string;
}

// The activity feed Home and Activity both read: `GET /api/activity`, merged with live rows
// from the SSE stream by (kind, id), falling back to polling on any stream error — the
// push is an optimization over the same source of truth the plain GET reads. Only the
// first load of a filter set shows as loading; a poll or a reload refreshes in place.
export function useActivityFeed(filters: ActivityFilters = {}) {
  const { repo, agent, actor, status } = filters;
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(false);

  function load(quiet: boolean) {
    if (!quiet) setLoading(true);
    fetchActivity({ repo: repo || undefined, agent: agent || undefined, actor: actor || undefined, status: status || undefined })
      .then((rows) => {
        setItems(rows);
        setError(null);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }
  // The poll timer outlives a filter change, so it calls whatever `load` is current.
  const loadRef = useRef(load);
  loadRef.current = load;

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => load(false), [repo, agent, actor, status]);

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
      // A hidden tab's poll is wasted work (nothing paints it) and keeps the shared
      // stream's per-org loop alive with a subscriber that's about to fall back and
      // hit the DB every 3s besides — skip the tick, not the timer, so it resumes the
      // moment the tab is shown again without a re-subscribe.
      pollTimer = setInterval(() => {
        if (!document.hidden) loadRef.current(true);
      }, POLL_INTERVAL_MS);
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
      },
      (removed) => {
        setItems((current) => {
          const drop = new Set(removed.map((k) => `${k.kind}-${k.id}`));
          return current.filter((i) => !drop.has(`${i.kind}-${i.id}`));
        });
      },
      { repo: repo || undefined, agent: agent || undefined, actor: actor || undefined, status: status || undefined }
    );

    return () => {
      unsubscribe();
      stopPolling();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repo, agent, actor, status]);

  return { items, loading, error, live, reload: () => load(true) };
}

// A clock that ticks, for elapsed times.
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

export interface RunContextSummary {
  stages: PipelineStage[];
  // The impact report, when the run wrote one — the run's result text.
  report: string | null;
}

// `GET /api/runs/{id}/context` for a few runs. The server has no live "current step", so
// the reached stages are what a running row can honestly show. Callers cap the ids (≤5
// running, ≤3 finished) — this is one request per id. `refreshMs` re-reads them while the
// work runs; 0 reads once. A run whose read failed is `null`: its row still renders,
// without a strip.
export function useRunContexts(runIds: string[], refreshMs = 0): Record<string, RunContextSummary | null> {
  const [byId, setById] = useState<Record<string, RunContextSummary | null>>({});
  const key = runIds.join(",");
  useEffect(() => {
    if (runIds.length === 0) return;
    let cancelled = false;
    const readAll = () => {
      for (const id of runIds) {
        fetchRunContext(id)
          .then((r) => {
            if (cancelled) return;
            const report = r.context?.change_impact_report;
            setById((m) => ({ ...m, [id]: { stages: r.pipeline_stages, report: typeof report === "string" ? report : null } }));
          })
          .catch(() => {
            if (!cancelled) setById((m) => ({ ...m, [id]: null }));
          });
      }
    };
    readAll();
    const timer = refreshMs ? setInterval(readAll, refreshMs) : null;
    return () => {
      cancelled = true;
      if (timer) clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, refreshMs]);
  return byId;
}
