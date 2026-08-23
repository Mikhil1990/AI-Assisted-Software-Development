import { useEffect, useState } from "react";
import {
  createApiToken,
  createOrg,
  createRepoConnection,
  deleteRepoConnection,
  fetchApiTokens,
  fetchOrgMembers,
  fetchRepoConnections,
  inviteMember,
  renameOrg,
  revokeApiToken,
} from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import { useIdentity } from "../identity";
import type { ApiToken, MintedApiToken, OrgMember, RepoConnection } from "../types";

function OrgSection() {
  const identity = useIdentity();
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const [name, setName] = useState(currentOrg?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);
  const readOnly = identity.auth_mode === "local";

  async function handleSave() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await renameOrg(identity.org_id, name.trim());
      setSaved(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Organization</h2>
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        <input
          type="text"
          value={name}
          disabled={readOnly}
          onChange={(e) => {
            setName(e.target.value);
            setSaved(false);
          }}
        />
        <button disabled={readOnly || busy || !name.trim() || name.trim() === currentOrg?.name} onClick={handleSave}>
          {busy ? "Saving…" : "Rename"}
        </button>
      </div>
      {saved && <p className="hint">Saved.</p>}
      {readOnly && <p className="hint">Local mode uses a single fixed org — rename is unavailable.</p>}

      {!readOnly && <CreateOrgControl />}
    </section>
  );
}

function CreateOrgControl() {
  const [newOrgName, setNewOrgName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [created, setCreated] = useState(false);

  async function handleCreate() {
    if (!newOrgName.trim()) return;
    setBusy(true);
    setError(null);
    setCreated(false);
    try {
      await createOrg(newOrgName.trim());
      setNewOrgName("");
      setCreated(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h3>Create another organization</h3>
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        <input type="text" placeholder="New org name" value={newOrgName} onChange={(e) => setNewOrgName(e.target.value)} />
        <button disabled={busy || !newOrgName.trim()} onClick={handleCreate}>
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
      {created && (
        <p className="hint">
          Created, and you&apos;re a member. Use the org switcher in the top nav to switch into it.
        </p>
      )}
    </>
  );
}

function MembersSection() {
  const identity = useIdentity();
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
                <td>{m.display_name ?? "—"}</td>
                <td>{new Date(m.joined_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Invite a teammate</h3>
      <p className="hint">
        They must have signed in at least once (to any org) before they can be added here — an invite is an
        immediate membership grant, not a pending state.
      </p>
      {inviteError ? <ErrorState error={inviteError} /> : null}
      <div className="settings-row">
        <input type="email" placeholder="teammate@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <button disabled={busy || !email.trim()} onClick={handleInvite}>
          {busy ? "Inviting…" : "Invite"}
        </button>
      </div>
    </section>
  );
}

function ReposSection() {
  const identity = useIdentity();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [remoteUrl, setRemoteUrl] = useState("");
  const [provider, setProvider] = useState("github");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchRepoConnections(identity.org_id)
      .then(setRepos)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleConnect() {
    if (!remoteUrl.trim()) return;
    setBusy(true);
    setCreateError(null);
    try {
      await createRepoConnection(identity.org_id, { provider, remote_url: remoteUrl.trim() });
      setRemoteUrl("");
      load();
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect(repoId: string) {
    setBusy(true);
    try {
      await deleteRepoConnection(identity.org_id, repoId);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Connected repos</h2>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : repos.length === 0 ? (
        <EmptyState message="No repos connected yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Provider</th>
              <th>Remote</th>
              <th>Branch</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {repos.map((r) => (
              <tr key={r.id}>
                <td>{r.provider}</td>
                <td>{r.remote_url}</td>
                <td>{r.default_branch ?? "—"}</td>
                <td>
                  <button disabled={busy} onClick={() => handleDisconnect(r.id)}>
                    Disconnect
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Connect a repo</h3>
      {createError ? <ErrorState error={createError} /> : null}
      <div className="settings-row">
        <select value={provider} onChange={(e) => setProvider(e.target.value)}>
          <option value="github">GitHub</option>
          <option value="gitlab">GitLab</option>
          <option value="bitbucket">Bitbucket</option>
        </select>
        <input
          type="text"
          placeholder="https://github.com/org/repo"
          value={remoteUrl}
          onChange={(e) => setRemoteUrl(e.target.value)}
        />
        <button disabled={busy || !remoteUrl.trim()} onClick={handleConnect}>
          {busy ? "Connecting…" : "Connect"}
        </button>
      </div>
    </section>
  );
}

function TokensSection() {
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [minted, setMinted] = useState<MintedApiToken | null>(null);
  const [copied, setCopied] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchApiTokens()
      .then(setTokens)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function handleCreate() {
    if (!name.trim()) return;
    setBusy(true);
    setCreateError(null);
    try {
      const token = await createApiToken(name.trim());
      setMinted(token);
      setCopied(false);
      setName("");
      load();
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(tokenId: string) {
    setBusy(true);
    try {
      await revokeApiToken(tokenId);
      if (minted?.id === tokenId) setMinted(null);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleCopy() {
    if (!minted) return;
    try {
      await navigator.clipboard.writeText(minted.token);
      setCopied(true);
    } catch {
      // Clipboard access can be denied by the browser — the plaintext stays visible
      // to select/copy by hand either way.
    }
  }

  return (
    <section className="card settings-section">
      <h2>API tokens</h2>
      <p className="hint">
        Paste a token into the VS Code extension&apos;s secret storage to authenticate it (ADR 0020). It
        authenticates like a signed-in browser session; revoking it here takes effect on its very next
        request.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {minted && (
        <div className="token-reveal">
          <p>
            <strong>{minted.name}</strong> created. Copy it now — <strong>you will not see this again</strong>.
          </p>
          <div className="settings-row">
            <code className="token-plaintext">{minted.token}</code>
            <button onClick={handleCopy}>{copied ? "Copied!" : "Copy"}</button>
          </div>
        </div>
      )}

      {loading ? (
        <Loading />
      ) : tokens.length === 0 ? (
        <EmptyState message="No tokens minted yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Prefix</th>
              <th>Created</th>
              <th>Last used</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tokens.map((t) => (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td>
                  <code>{t.prefix}…</code>
                </td>
                <td>{new Date(t.created_at).toLocaleString()}</td>
                <td>{t.last_used_at ? new Date(t.last_used_at).toLocaleString() : "never"}</td>
                <td>{t.revoked_at ? "Revoked" : "Active"}</td>
                <td>
                  {!t.revoked_at && (
                    <button disabled={busy} onClick={() => handleRevoke(t.id)}>
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Mint a new token</h3>
      {createError ? <ErrorState error={createError} /> : null}
      <div className="settings-row">
        <input type="text" placeholder="e.g. laptop VS Code" value={name} onChange={(e) => setName(e.target.value)} />
        <button disabled={busy || !name.trim()} onClick={handleCreate}>
          {busy ? "Minting…" : "Mint token"}
        </button>
      </div>
    </section>
  );
}

export default function Settings() {
  return (
    <div>
      <h1>Settings</h1>
      <OrgSection />
      <MembersSection />
      <ReposSection />
      <TokensSection />
    </div>
  );
}
