// The org members list and the invite control (ADR 0045: admin gates config).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import {
  fetchOrgMembers,
  inviteMember,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { formatDateTime } from "../../format";
import { useIdentity } from "../../identity";
import type {
  OrgMember,
} from "../../types";

export function MembersSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [inviteError, setInviteError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchOrgMembers(identity.org_id)
      .then(setMembers)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleInvite() {
    if (!email.trim()) return;
    setBusy(true);
    setInviteError(null);
    try {
      await inviteMember(identity.org_id, email.trim());
      setEmail("");
      load();
    } catch (e) {
      setInviteError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Members</h2>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : members.length === 0 ? (
        <EmptyState message="No members yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Email</th>
              <th>Name</th>
              <th>Joined</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.user_id}>
                <td>{m.email}</td>
                <td className="cell-muted">{m.display_name ?? "—"}</td>
                <td className="cell-muted num">{formatDateTime(m.joined_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {isAdmin && (
        <>
          <h3>Invite a teammate</h3>
          <p className="hint">
            They must have signed in at least once (to any org) before they can be added here — an invite is an
            immediate membership grant, not a pending state.
          </p>
          {inviteError ? <ErrorState error={inviteError} /> : null}
          <div className="settings-row">
            <input className="input" type="email" placeholder="teammate@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className="btn" disabled={busy || !email.trim()} onClick={handleInvite}>
              {busy ? "Inviting…" : "Invite"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

