import { useEffect, useState } from "react";
import { fetchStats } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import type { Stats } from "../types";

function StatTile({ value, label }: { value: string | number; label: string }) {
  return (
    <div className="card stat-tile">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    fetchStats().then(setStats).catch(setError);
  }, []);

  if (error) return <ErrorState error={error} />;
  if (!stats) return <Loading />;

  const turnaround =
    stats.avg_approval_turnaround_seconds == null
      ? "—"
      : formatDuration(stats.avg_approval_turnaround_seconds);

  return (
    <div>
      <h1>Dashboard</h1>
      <div className="stat-grid">
        <StatTile value={stats.total_runs} label="Total runs" />
        <StatTile value={stats.runs_by_status.succeeded ?? 0} label="Succeeded" />
        <StatTile value={stats.runs_by_status.failed ?? 0} label="Failed" />
        <StatTile value={stats.pending_approvals} label="Pending approvals" />
        <StatTile value={turnaround} label="Avg approval turnaround" />
      </div>

      <h2>Runs by agent</h2>
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Agent</th>
              <th>Total</th>
              <th>Succeeded</th>
              <th>Failed</th>
            </tr>
          </thead>
          <tbody>
            {Object.keys(stats.runs_by_action).length === 0 ? (
              <tr>
                <td colSpan={4}>
                  <EmptyState message="No runs yet." />
                </td>
              </tr>
            ) : (
              Object.entries(stats.runs_by_action).map(([action, total]) => {
                const passFail = stats.pass_fail_by_action[action] ?? { succeeded: 0, failed: 0 };
                return (
                  <tr key={action}>
                    <td>{action}</td>
                    <td>{total}</td>
                    <td>{passFail.succeeded}</td>
                    <td>{passFail.failed}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}
