import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchRuns } from "../api";
import StatusBadge from "../components/StatusBadge";
import type { Run } from "../types";

const STATUS_OPTIONS = ["", "running", "succeeded", "failed", "pending_approval", "pending_clarification", "rejected"];

export default function RunList() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [status, setStatus] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchRuns({ status: status || undefined, tenant_id: tenantId || undefined })
      .then(setRuns)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [status, tenantId]);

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
        <input
          type="text"
          placeholder="Filter by tenant"
          value={tenantId}
          onChange={(e) => setTenantId(e.target.value)}
        />
      </div>

      {error && <div className="error-banner">{error}</div>}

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
            ) : runs.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty-state">
                  No runs recorded yet.
                </td>
              </tr>
            ) : (
              runs.map((run) => (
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
