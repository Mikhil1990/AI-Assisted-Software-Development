import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchSessions } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import type { Session } from "../types";

// Mirrors RunList.tsx's structure/fetch pattern (task 02 Step 7) — a session has no
// status filter (only open/closed, visible via `closed_at`), so the filter row is
// narrower than RunList's.
export default function Sessions() {
  const { orgId } = useParams<{ orgId: string }>();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [repo, setRepo] = useState("");
  const [actor, setActor] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchSessions({ repo: repo || undefined, actor: actor || undefined })
      .then(setSessions)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [repo, actor]);

  const actorOptions = Array.from(new Set(sessions.map((s) => s.opened_by).filter((v): v is string => !!v))).sort();
  const repoOptions = Array.from(new Set(sessions.map((s) => s.repo))).sort();

  return (
    <div>
      <h1>Sessions</h1>
      <div className="filters">
        <select value={repo} onChange={(e) => setRepo(e.target.value)}>
          <option value="">All repos</option>
          {repoOptions.map((r) => (
            <option key={r} value={r}>
              {r}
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
      </div>

      {error ? <ErrorState error={error} /> : null}

      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Title</th>
              <th>Repo</th>
              <th>Opened by</th>
              <th>Opened</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={5}>
                  <Loading />
                </td>
              </tr>
            ) : sessions.length === 0 ? (
              <tr>
                <td colSpan={5}>
                  <EmptyState message="No sessions recorded yet." />
                </td>
              </tr>
            ) : (
              sessions.map((session) => (
                <tr key={session.id}>
                  <td>
                    <Link to={`/orgs/${orgId}/sessions/${session.id}`}>{session.title}</Link>
                  </td>
                  <td>{session.repo}</td>
                  <td>{session.opened_by ?? "unknown"}</td>
                  <td>{new Date(session.opened_at).toLocaleString()}</td>
                  <td>
                    {session.closed_at ? (
                      session.digest_markdown ? (
                        session.reviewed_by ? "Closed · reviewed" : "Closed · unreviewed"
                      ) : (
                        "Closed"
                      )
                    ) : (
                      "Open"
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
