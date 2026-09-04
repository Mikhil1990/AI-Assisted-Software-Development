// The derived-baseline panel for a connected repo (unit D1).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import {
  fetchBaseline,
  type BaselineSectionRow,
} from "../../api";

// Unit D1 (ADR 0047 / ADR 0035): the Product Architecture Baseline for a connected repo —
// each arc42 section a built agent has derived, with its version and a visually distinct
// observed/ratified badge. Display-only: the section_ratification gate is opened and
// resolved through the existing approval inbox, not here.
export function BaselinePanel({ orgId, repoId }: { orgId: string; repoId: string }) {
  const [rows, setRows] = useState<BaselineSectionRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    fetchBaseline(orgId, repoId).then(setRows).catch(setError);
  }, [orgId, repoId]);

  if (error || !rows || rows.length === 0) return null;

  return (
    <div className="baseline-panel">
      <p className="hint" style={{ margin: "10px 0 4px" }}>Architecture baseline</p>
      <ul className="onboarding-checklist">
        {rows.map((s) => (
          <li key={s.arc42_section}>
            arc42 §{s.arc42_section}
            <span className="hint" style={{ margin: "0 0 0 6px" }}>v{s.version}</span>{" "}
            <span className={`badge ${s.status === "ratified" ? "badge-succeeded" : "badge-queued"}`}>
              <span className="badge-dot" />
              {s.status}
            </span>
            {s.status === "ratified" && s.ratified_against_version != null && (
              <span className="hint" style={{ margin: "0 0 0 6px" }}>
                against v{s.ratified_against_version}
              </span>
            )}
            {s.has_stale_ratification && (
              <span className="badge badge-failed" style={{ margin: "0 0 0 6px" }} title="A signed ratification is stale — the section has changed since it was signed (unit D3)">
                <span className="badge-dot" />
                ⚠ stale — ratified against v{s.ratified_against_version ?? "?"}, now v{s.version}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

