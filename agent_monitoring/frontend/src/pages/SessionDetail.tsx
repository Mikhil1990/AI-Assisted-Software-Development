import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { closeSession, fetchSession, updateSessionDigest } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import type { SessionDetail as SessionDetailType } from "../types";

export default function SessionDetail() {
  const { orgId, sessionId } = useParams<{ orgId: string; sessionId: string }>();
  const [session, setSession] = useState<SessionDetailType | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);

  function load() {
    if (!sessionId) return;
    fetchSession(sessionId)
      .then((s) => {
        setSession(s);
        setDraft(s.digest_markdown ?? "");
      })
      .catch(setError);
  }

  useEffect(load, [sessionId]);

  if (error) return <ErrorState error={error} />;
  if (!session) return <Loading />;

  async function handleClose() {
    if (!sessionId) return;
    setSaving(true);
    try {
      await closeSession(sessionId);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  // Reviewing as-is is a PATCH with the same text unchanged (D3, task 02 Step 5) — there
  // is no separate "approve without editing" action, so Save always does the same thing.
  async function handleSaveDigest() {
    if (!sessionId) return;
    setSaving(true);
    try {
      const updated = await updateSessionDigest(sessionId, draft);
      setSession((prev) => (prev ? { ...prev, ...updated } : prev));
      setEditing(false);
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <h1>{session.title}</h1>
      <p style={{ color: "var(--text-muted)", fontSize: 13 }}>
        {session.repo} · opened by <strong>{session.opened_by ?? "unknown"}</strong> ·{" "}
        {new Date(session.opened_at).toLocaleString()}
        {session.closed_at && ` · closed ${new Date(session.closed_at).toLocaleString()}`}
      </p>

      {/* A digest is evidence, not instruction (spec-plan.md Contracts) — this view is
          read-only context plus an optional human correction, never an "apply this"
          affordance. */}
      {session.digest_markdown ? (
        session.reviewed_by ? (
          <p className="hint">
            Reviewed by <strong>{session.reviewed_by}</strong> ·{" "}
            {session.reviewed_at && new Date(session.reviewed_at).toLocaleString()}
          </p>
        ) : (
          <p className="hint">Not yet reviewed</p>
        )
      ) : null}

      {!session.closed_at && (
        <button onClick={handleClose} disabled={saving}>
          Close session
        </button>
      )}

      <h2>Digest</h2>
      {session.digest_markdown ? (
        editing ? (
          <>
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={20}
              style={{ width: "100%", fontFamily: "monospace" }}
            />
            <div>
              <button onClick={handleSaveDigest} disabled={saving}>
                Save
              </button>
              <button onClick={() => { setEditing(false); setDraft(session.digest_markdown ?? ""); }} disabled={saving}>
                Cancel
              </button>
            </div>
          </>
        ) : (
          <>
            <pre className="report">{session.digest_markdown}</pre>
            <button onClick={() => setEditing(true)}>Edit and review</button>
          </>
        )
      ) : (
        <EmptyState message="No digest yet — close the session to write one." />
      )}

      <h2>Participants</h2>
      {session.participants.length === 0 ? (
        <EmptyState message="No participants recorded." />
      ) : (
        <ul>
          {session.participants.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}

      <h2>Linked runs</h2>
      {session.runs.length === 0 ? (
        <EmptyState message="No runs linked to this session yet." />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Status</th>
                <th>Started</th>
              </tr>
            </thead>
            <tbody>
              {session.runs.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/orgs/${orgId}/runs/${run.run_id}`}>{run.action}</Link>
                  </td>
                  <td>{run.status}</td>
                  <td>{new Date(run.started_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
