import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { closeSession, fetchSession, updateSessionDigest } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import Markdown from "../components/Markdown";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { agentLabel } from "../copy";
import { formatDateTime, relativeTime } from "../format";
import type { SessionDetail as SessionDetailType } from "../types";

export default function SessionDetail() {
  const { orgId, sessionId } = useParams<{ orgId: string; sessionId: string }>();
  const [session, setSession] = useState<SessionDetailType | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const toast = useToast();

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
      toast("Closed. A summary has been written.");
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
      toast("Saved, and marked as checked by you.");
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title={session.title}
        description={
          <>
            {session.repo} · started by <strong>{session.opened_by ?? "unknown"}</strong> ·{" "}
            {formatDateTime(session.opened_at)}
            {session.closed_at && ` · closed ${formatDateTime(session.closed_at)}`}
          </>
        }
        actions={
          !session.closed_at ? (
            <button className="btn" onClick={handleClose} disabled={saving}>
              {saving ? "Closing…" : "Finish and summarise"}
            </button>
          ) : undefined
        }
      />

      {/* A digest is evidence, not instruction (spec-plan.md Contracts) — this view is
          read-only context plus an optional human correction, never an "apply this"
          affordance. */}
      {session.digest_markdown ? (
        session.reviewed_by ? (
          <p className="hint">
            Checked by <strong>{session.reviewed_by}</strong> ·{" "}
            {session.reviewed_at && relativeTime(session.reviewed_at)}
          </p>
        ) : (
          <p className="hint">Nobody has checked this yet.</p>
        )
      ) : null}

      <h2>Summary</h2>
      {session.digest_markdown ? (
        editing ? (
          <>
            <textarea
              className="input"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={20}
              style={{ width: "100%", fontFamily: "var(--font-mono)", fontSize: 12.5 }}
            />
            <div className="approval-actions">
              <button className="btn btn-primary" onClick={handleSaveDigest} disabled={saving}>
                {saving ? "Saving…" : "Save"}
              </button>
              <button
                className="btn"
                onClick={() => { setEditing(false); setDraft(session.digest_markdown ?? ""); }}
                disabled={saving}
              >
                Cancel
              </button>
            </div>
          </>
        ) : (
          <>
            <Markdown>{session.digest_markdown ?? ""}</Markdown>
            <button className="btn" onClick={() => setEditing(true)}>
              Correct anything wrong
            </button>
          </>
        )
      ) : (
        <EmptyState message="No summary yet — finish the session to write one." />
      )}

      <h2>
        Participants <span className="count-pill">{session.participants.length}</span>
      </h2>
      {session.participants.length === 0 ? (
        <EmptyState message="Nobody is recorded as taking part." />
      ) : (
        <ul>
          {session.participants.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}

      <h2>
        Work done in this session <span className="count-pill">{session.runs.length}</span>
      </h2>
      {session.runs.length === 0 ? (
        <EmptyState message="No work is linked to this session yet." />
      ) : (
        <div className="table-card">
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
                    <Link to={`/orgs/${orgId}/runs/${run.run_id}`} className="cell-primary">
                      {agentLabel(run.action)}
                    </Link>
                  </td>
                  <td>
                    <StatusBadge status={run.status} />
                  </td>
                  <td className="cell-muted num" title={new Date(run.started_at).toLocaleString()}>
                    {relativeTime(run.started_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
