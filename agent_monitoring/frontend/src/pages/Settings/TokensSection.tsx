// API tokens: mint, list, revoke. A minted token is shown once and never again.
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import {
  createApiToken,
  fetchApiTokens,
  revokeApiToken,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { formatDateTime, relativeTime } from "../../format";
import type {
  ApiToken,
  MintedApiToken,
} from "../../types";

// The one show-once display for a minted secret — also used by OnboardingPanel's inline
// mint (phase-b/38 `tasks/04`, VD6), so there is a single convention for it.
export function MintedTokenReveal({ minted }: { minted: MintedApiToken }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(minted.token);
      setCopied(true);
    } catch {
      // Clipboard access can be denied by the browser — the plaintext stays visible
      // to select/copy by hand either way.
    }
  }

  return (
    <div className="token-reveal">
      <p>
        <strong>{minted.name}</strong> created. Copy it now — <strong>you will not see this again</strong>.
      </p>
      <div className="settings-row">
        <code className="token-plaintext">{minted.token}</code>
        <button className="btn btn-sm" onClick={handleCopy}>{copied ? "Copied!" : "Copy"}</button>
      </div>
    </div>
  );
}

export function TokensSection() {
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [minted, setMinted] = useState<MintedApiToken | null>(null);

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

  return (
    <section className="card settings-section">
      <h2>API tokens</h2>
      <p className="hint">
        Paste a token into the VS Code extension&apos;s secret storage to sign it in. A token
        acts just like a signed-in browser session; revoking it here takes effect on its very
        next request.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {minted && <MintedTokenReveal key={minted.id} minted={minted} />}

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
                <td className="cell-muted num">{formatDateTime(t.created_at)}</td>
                <td className="cell-muted num">{t.last_used_at ? relativeTime(t.last_used_at) : "never"}</td>
                <td>
                  <span className={`badge ${t.revoked_at ? "badge-cancelled" : "badge-succeeded"}`}>
                    <span className="badge-dot" />
                    {t.revoked_at ? "Revoked" : "Active"}
                  </span>
                </td>
                <td>
                  {!t.revoked_at && (
                    <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => handleRevoke(t.id)}>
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
        <input className="input" type="text" placeholder="e.g. laptop VS Code" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn" disabled={busy || !name.trim()} onClick={handleCreate}>
          {busy ? "Minting…" : "Mint token"}
        </button>
      </div>
    </section>
  );
}

