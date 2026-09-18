// Per-event notification preferences (ADR 0023 digest frequency).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import {
  fetchNotificationPreferences,
  updateNotificationPreference,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { Panel, Row, RowList } from "./parts";
import type {
  NotificationPreference,
} from "../../types";

export const NOTIFICATION_EVENT_TYPES = [
  { event_type: "approval", channel: "email", label: "Approval requests", defaultFrequency: "immediate" },
];

export function NotificationPreferencesSection() {
  const [prefs, setPrefs] = useState<NotificationPreference[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchNotificationPreferences()
      .then(setPrefs)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  function frequencyFor(eventType: string, channel: string, fallback: string): string {
    const row = prefs.find((p) => p.event_type === eventType && p.channel === channel);
    return row ? row.frequency : fallback;
  }

  async function handleChange(eventType: string, channel: string, frequency: string) {
    const key = `${eventType}:${channel}`;
    setBusyKey(key);
    setError(null);
    try {
      const updated = await updateNotificationPreference(eventType, channel, frequency);
      setPrefs(updated);
    } catch (e) {
      setError(e);
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <Panel title="Notifications" summary="Changes apply to future events, not anything already sent or queued.">
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : (
        <RowList label="Notification preferences">
          {NOTIFICATION_EVENT_TYPES.map(({ event_type, channel, label, defaultFrequency }) => {
            const key = `${event_type}:${channel}`;
            const frequency = frequencyFor(event_type, channel, defaultFrequency);
            return (
              <Row key={key}>
                <div className="flex min-w-[160px] flex-1 flex-col">
                  <span className="text-sm font-medium text-fg">{label}</span>
                  <span className="text-xs text-muted">By {channel}</span>
                </div>
                <select
                  aria-label={`${label} frequency`}
                  className={INPUT}
                  value={frequency}
                  disabled={busyKey === key}
                  onChange={(e) => handleChange(event_type, channel, e.target.value)}
                >
                  <option value="immediate">Immediate</option>
                  <option value="digest">Digest</option>
                  <option value="off">Off</option>
                </select>
              </Row>
            );
          })}
        </RowList>
      )}
    </Panel>
  );
}
