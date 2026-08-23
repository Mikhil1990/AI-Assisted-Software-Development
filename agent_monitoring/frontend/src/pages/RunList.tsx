import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { fetchRuns } from "../api";
import ErrorState from "../components/ErrorState";
import StatusBadge from "../components/StatusBadge";
import type { Run } from "../types";

const STATUS_OPTIONS = ["", "running", "succeeded", "failed", "pending_approval", "pending_clarification", "rejected"];

export default function RunList() {
  const [searchParams, setSearchParams] = useSearchParams();
  // `?action=` deep-links here from the Agents screen (spec: phase-d/02 step 6) — runs
  // are already fetched org-scoped, so the action filter is client-side rather than a
  // second backend query path.
  const action = searchParams.get("action") ?? "";
  const [runs, setRuns] = useState<Run[]>([]);
  const [status, setStatus] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchRuns({ status: status || undefined })
      .then(setRuns)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [status]);

  const visibleRuns = action ? runs.filter((r) => r.action === action) : runs;

  return (
    <div>
      <h1>Run History</h1>
      <div className="filters">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s === "" ? "All statuses" : s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        {action && (
          <span className="hint">
            Filtered to agent: <strong>{action}</strong>{" "}
            <button className="link-button" onClick={() => setSearchParams({})}>
              clear
            </button>
          </span>
        )}
      </div>

      {error ? <ErrorState error={error} /> : null}

      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Repo</th>
              <th>Agent</th>
              <th>PR</th>
              <th>Status</th>
              <th>Started</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={5} className="empty-state">
                  Loading…
                </td>
              </tr>
            ) : visibleRuns.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty-state">
                  No runs recorded yet.
                </td>
              </tr>
            ) : (
              visibleRuns.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/runs/${run.run_id}`}>{run.repo}</Link>
                  </td>
                  <td>{run.action}</td>
                  <td>{run.pr_number ? `#${run.pr_number}` : "—"}</td>
                  <td>
                    <StatusBadge status={run.status} />
                  </td>
                  <td>{new Date(run.started_at).toLocaleString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
