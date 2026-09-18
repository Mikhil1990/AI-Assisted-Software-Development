// Scheduled runs, and the enable/disable switch. `next_fire_at`/`last_job_status`/`last_run_id`
// are computed server-side (`_enrich_schedule`, the same value `SchedulerLoop` acts on), not
// re-derived here — a client-side cron re-implementation could drift from the loop.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchSchedules, setScheduleEnabled } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import StatusBadge from "../../components/StatusBadge";
import { Switch } from "@/components/ui/switch";
import { Tooltip } from "@/components/ui/tooltip";
import { formatDateTime, relativeTime } from "../../format";
import { useIdentity } from "../../identity";
import type { Schedule } from "../../types";
import { NOTE, Panel, Row, RowList } from "./parts";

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

  const on = schedules.filter((s) => s.enabled).length;
  const summary = loading || error ? undefined : `${schedules.length} scheduled · ${on} on`;

  return (
    <Panel
      title="Schedules"
      summary={summary}
      action={
        <Tooltip content="A schedule submits a job through the same queue as a manual run, so it shows up in Activity like any other.">
          <span className="cursor-help text-xs text-muted" tabIndex={0}>
            What is this?
          </span>
        </Tooltip>
      }
    >
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : schedules.length === 0 ? (
        <p className={NOTE}>No schedules yet.</p>
      ) : (
        <RowList label="Schedules">
          {schedules.map((schedule) => (
            <Row key={schedule.schedule_id}>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-sm font-medium text-fg">{schedule.name}</span>
                <span className="text-xs text-muted">
                  <code>{schedule.cron}</code> · next {formatDateTime(schedule.next_fire_at)} · last{" "}
                  {schedule.last_fired_at ? relativeTime(schedule.last_fired_at) : "never"} · overlap:{" "}
                  {schedule.overlap_policy}
                </span>
              </div>
              {schedule.last_job_status &&
                (schedule.last_run_id ? (
                  <Link to={`/orgs/${identity.org_id}/runs/${schedule.last_run_id}`}>
                    <StatusBadge status={schedule.last_job_status} />
                  </Link>
                ) : (
                  <StatusBadge status={schedule.last_job_status} />
                ))}
              <label className="flex items-center gap-2 text-sm text-muted">
                <Switch
                  aria-label={`${schedule.name} schedule`}
                  checked={schedule.enabled}
                  disabled={busyId === schedule.schedule_id}
                  onChange={() => handleToggle(schedule)}
                />
                {schedule.enabled ? "On" : "Off"}
              </label>
            </Row>
          ))}
        </RowList>
      )}
    </Panel>
  );
}
