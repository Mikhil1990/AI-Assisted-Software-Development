import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { MessagesSquare } from "lucide-react";
import { fetchSessions } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import { PageHeader } from "../components/ui";
import { relativeTime } from "../format";
import type { Session } from "../types";

// Mirrors RunList.tsx's structure/fetch pattern (task 02 Step 7) — a session has no
// status filter (only open/closed, visible via `closed_at`), so the filter row is
// narrower than RunList's.
function sessionStatusLabel(session: Session): string {
  if (!session.closed_at) return "Open";
  if (session.digest_markdown) return session.reviewed_by ? "Closed · reviewed" : "Closed · unreviewed";
  return "Closed";
}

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
      <PageHeader
        title="Sessions"
        description="Durable context a run leaves behind — digests a human can review and correct."
      />
      <div className="filters">
        <select className="select" value={repo} onChange={(e) => setRepo(e.target.value)}>
          <option value="">All repos</option>
          {repoOptions.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
        <select className="select" value={actor} onChange={(e) => setActor(e.target.value)}>
          <option value="">All actors</option>
          {actorOptions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </div>

      {error ? <ErrorState error={error} /> : null}

      <div className="table-card">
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
                  <EmptyState
                    title="No sessions yet"
                    message="Sessions appear here when runs leave durable context behind."
                    icon={<MessagesSquare size={18} />}
                  />
                </td>
              </tr>
            ) : (
              sessions.map((session) => (
                <tr key={session.id}>
                  <td>
                    <Link to={`/orgs/${orgId}/sessions/${session.id}`} className="cell-primary">
                      {session.title}
                    </Link>
                  </td>
                  <td className="cell-muted">{session.repo}</td>
                  <td className="cell-muted">{session.opened_by ?? "unknown"}</td>
                  <td className="cell-muted num" title={new Date(session.opened_at).toLocaleString()}>
                    {relativeTime(session.opened_at)}
                  </td>
                  <td>
                    <span className={`badge ${session.closed_at ? "" : "badge-running"}`}>
                      <span className="badge-dot" />
                      {sessionStatusLabel(session)}
                    </span>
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
