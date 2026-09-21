// "What was found" on Home and Activity (ADR 0163, ADR 0174 §8): new or returned log signals
// and recorded incidents. Known noise is never in this list — the server does not send it.
import { useEffect, useState } from "react";
import { ensureOrgProductProfile, fetchFound } from "../api";
import type { LogSignal, RecordedIncident } from "../api";

export default function FoundBlock({ orgId }: { orgId: string }) {
  const [found, setFound] = useState<{ candidates: LogSignal[]; incidents: RecordedIncident[] } | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await ensureOrgProductProfile(orgId);
        const data = await fetchFound(profile.id);
        if (!cancelled) setFound(data);
      } catch {
        // best-effort — a failed read must not break the page it sits on
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  // A response with a missing array must not blank the page the way an outright fetch
  // failure doesn't (the effect's catch only sees network/HTTP errors, not shape errors).
  const candidates = found?.candidates ?? [];
  const incidents = found?.incidents ?? [];
  if (candidates.length === 0 && incidents.length === 0) return null;
  return (
    <section aria-label="What was found" className="flex flex-col gap-2 rounded-md border border-border bg-surface px-3 py-2">
      <h2 className="m-0 text-md font-semibold text-fg">What was found</h2>
      <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm text-fg">
        {candidates.map((s) => (
          <li key={s.id}>
            {s.state === "fixed" ? "Returned after a fix: " : "New in the logs: "}
            {s.masked_template}
          </li>
        ))}
        {incidents.map((i) => (
          <li key={i.id}>
            Incident {i.incident_date}: {i.title}
          </li>
        ))}
      </ul>
    </section>
  );
}
