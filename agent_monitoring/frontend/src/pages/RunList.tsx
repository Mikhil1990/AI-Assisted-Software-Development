import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { fetchRuns } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";
import type { Run } from "../types";

const STATUS_OPTIONS = ["", "running", "succeeded", "failed", "pending_approval", "pending_clarification", "rejected"];

export default function RunList() {
  const { orgId } = useParams<{ orgId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  // `?action=` deep-links here from the Agents screen (spec: phase-d/02 step 6) — runs
  // are already fetched org-scoped, so the action filter is client-side rather than a
  // second backend query path.
  const action = searchParams.get("action") ?? "";
  const [runs, setRuns] = useState<Run[]>([]);
  const [status, setStatus] = useState("");
  const [actor, setActor] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchRuns({ status: status || undefined, actor: actor || undefined })
      .then(setRuns)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [status, actor]);

  // Options are sourced from whatever's already loaded on the page, not a separate
  // distinct-actors endpoint (spec-plan.md's Implementation Plan step 6).
  const actorOptions = Array.from(new Set(runs.map((r) => r.initiated_by).filter((v): v is string => !!v))).sort();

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
        <select value={actor} onChange={(e) => setActor(e.target.value)}>
          <option value="">All actors</option>
          {actorOptions.map((a) => (
            <option key={a} value={a}>
              {a}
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
              <th>Actor</th>
              <th>Started</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6}>
                  <Loading />
                </td>
              </tr>
            ) : visibleRuns.length === 0 ? (
              <tr>
                <td colSpan={6}>
                  <EmptyState message="No runs recorded yet." />
                </td>
              </tr>
            ) : (
              visibleRuns.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/orgs/${orgId}/runs/${run.run_id}`}>{run.repo}</Link>
                  </td>
                  <td>{run.action}</td>
                  <td>{run.pr_number ? `#${run.pr_number}` : "—"}</td>
                  <td>
                    <StatusBadge status={run.status} />
                  </td>
                  <td>{run.initiated_by ?? "unknown"}</td>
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
