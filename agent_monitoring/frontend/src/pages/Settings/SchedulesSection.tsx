// Scheduled runs, and the enable/disable toggle.
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  fetchSchedules,
  setScheduleEnabled,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import StatusBadge from "../../components/StatusBadge";
import { formatDateTime, relativeTime } from "../../format";
import { useIdentity } from "../../identity";
import type {
  Schedule,
} from "../../types";

// Phase 4 spec 03 task 04 — the schedule visibility view. `next_fire_at`/`last_job_status`/
// `last_run_id` are computed server-side by `agent_monitoring/api.py::_enrich_schedule`
// (same value `SchedulerLoop` itself acts on), not re-derived here — a client-side cron
// re-implementation could drift from what the loop actually does.
export function SchedulesSection() {
  const identity = useIdentity();
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchSchedules()
      .then(setSchedules)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function handleToggle(schedule: Schedule) {
    setBusyId(schedule.schedule_id);
    setError(null);
    try {
      const updated = await setScheduleEnabled(schedule.schedule_id, !schedule.enabled);
      setSchedules((prev) => prev.map((s) => (s.schedule_id === updated.schedule_id ? updated : s)));
    } catch (e) {
      setError(e);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Schedules</h2>
      <p className="hint">
        Recurring `agent-cli` actions (cron, action, args). A firing submits a job through the
        same queue as any manual run — it appears in Activity like any other, with no
        special-casing.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : schedules.length === 0 ? (
        <EmptyState message="No schedules yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Cron</th>
              <th>Next fire</th>
              <th>Last fired</th>
              <th>Last job</th>
              <th>Overlap policy</th>
              <th>Enabled</th>
            </tr>
          </thead>
          <tbody>
            {schedules.map((schedule) => (
              <tr key={schedule.schedule_id}>
                <td>{schedule.name}</td>
                <td>
                  <code>{schedule.cron}</code>
                </td>
                <td className="cell-muted num">{formatDateTime(schedule.next_fire_at)}</td>
                <td className="cell-muted num">{schedule.last_fired_at ? relativeTime(schedule.last_fired_at) : "never"}</td>
                <td>
                  {schedule.last_job_status ? (
                    schedule.last_run_id ? (
                      <Link to={`/orgs/${identity.org_id}/runs/${schedule.last_run_id}`}>
                        <StatusBadge status={schedule.last_job_status} />
                      </Link>
                    ) : (
                      <StatusBadge status={schedule.last_job_status} />
                    )
                  ) : (
                    "—"
                  )}
                </td>
                <td className="cell-muted">{schedule.overlap_policy}</td>
                <td>
                  <label className="toggle" aria-label={schedule.enabled ? "Disable schedule" : "Enable schedule"}>
                    <input
                      type="checkbox"
                      checked={schedule.enabled}
                      disabled={busyId === schedule.schedule_id}
                      onChange={() => handleToggle(schedule)}
                    />
                    <span className="toggle-track" />
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

