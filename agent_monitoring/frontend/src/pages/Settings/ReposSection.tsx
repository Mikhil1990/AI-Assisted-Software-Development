// Connected repositories, and the three per-repo panels they open.
//
// Split out of the former single-file pages/Settings.tsx.
import { Fragment, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  createRepoConnection,
  deleteRepoConnection,
  fetchRepoConnections,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { useIdentity } from "../../identity";
import type {
  RepoConnection,
} from "../../types";
import { BaselinePanel } from "./BaselinePanel";
import { OnboardingPanel } from "./OnboardingPanel";
import { BenchmarkPanel } from "./BenchmarkPanel";
import { ProductProfilePanel } from "./ProductProfilePanel";

export function ReposSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const navigate = useNavigate();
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

  // unit D15 (ADR 0104 §1/§2, spec phase-d/23 `tasks/02`): opening a dossier now needs a
  // write-up and a kind, which this button has nowhere to collect — it opens the shared
  // "Raise a request" surface instead, pre-selecting this repo, rather than duplicating
  // a second small form here. Still opens a dossier against this repo the same way it
  // always did; no PR yet still lands sections 11/10 in "waiting for a PR" (unchanged).
  function handleOpenDossier(repoId: string) {
    window.dispatchEvent(new CustomEvent("agent-platform:raise-request", { detail: { repoId } }));
  }

  return (
    <section className="card settings-section">
      <h2>Connected repos</h2>
      <ProductProfilePanel orgId={identity.org_id} />
      <BenchmarkPanel orgId={identity.org_id} />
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
              <Fragment key={r.id}>
                <tr>
                  <td>{r.provider}</td>
                  <td className="cell-muted">{r.remote_url}</td>
                  <td className="cell-muted">{r.default_branch ?? "—"}</td>
                  <td>
                    <span className="row-controls">
                      <button className="btn btn-sm" onClick={() => handleOpenDossier(r.id)}>
                        Open Dossier
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={() => navigate(`/orgs/${identity.org_id}/repos/${r.id}/vision-sections`)}
                      >
                        Vision Sections
                      </button>
                      {isAdmin && (
                        <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => handleDisconnect(r.id)}>
                          Disconnect
                        </button>
                      )}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td colSpan={4}>
                    <OnboardingPanel orgId={identity.org_id} repoId={r.id} isAdmin={isAdmin} />
                    <BaselinePanel orgId={identity.org_id} repoId={r.id} />
                  </td>
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      )}

      {isAdmin && (
        <>
          <h3>Connect a repo</h3>
          {createError ? <ErrorState error={createError} /> : null}
          <div className="settings-row">
            <select className="select" style={{ flex: "0 0 auto" }} value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="github">GitHub</option>
              <option value="gitlab">GitLab</option>
              <option value="bitbucket">Bitbucket</option>
            </select>
            <input
              className="input"
              type="text"
              placeholder="https://github.com/org/repo"
              value={remoteUrl}
              onChange={(e) => setRemoteUrl(e.target.value)}
            />
            <button className="btn btn-primary" disabled={busy || !remoteUrl.trim()} onClick={handleConnect}>
              {busy ? "Connecting…" : "Connect"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

