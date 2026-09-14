// Connected repositories, and the three per-repo panels they open.
//
// Split out of the former single-file pages/Settings.tsx.
import { Fragment, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  deleteRepoConnection,
  fetchRepoConnections,
  fetchRuntimeConfig,
  startGithubInstall,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { useIdentity } from "../../identity";
import type {
  RepoConnection,
} from "../../types";
import { BaselinePanel } from "./BaselinePanel";
import { ConnectRepoForm } from "./ConnectRepoForm";
import { OnboardingPanel } from "./OnboardingPanel";
import { BenchmarkPanel } from "./BenchmarkPanel";
import { ProductProfilePanel } from "./ProductProfilePanel";

// unit X1 (ADR 0127 §2, ADR 0082 §1): a connection's install state is a view of its row — the
// connection's own id, else the org-level fallback, else "install not finished". Never
// component state, so a closed GitHub tab or another device resumes at the same place.
function repoAccessBadge(r: RepoConnection, orgInstallationId: number | null): { label: string; cls: string; detail?: string } {
  if (r.execution_mode !== "hosted") return { label: "runs locally", cls: "badge" };
  if (r.provider !== "github") return { label: "hosted", cls: "badge" };
  if (r.github_installation_id != null)
    return { label: "GitHub App installed", cls: "badge badge-succeeded", detail: `installation ${r.github_installation_id}` };
  if (orgInstallationId != null)
    return { label: "GitHub App installed", cls: "badge badge-succeeded", detail: `org-level installation ${orgInstallationId}` };
  return { label: "install not finished", cls: "badge badge-queued" };
}

export function ReposSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [orgInstallationId, setOrgInstallationId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchRepoConnections(identity.org_id)
      .then(setRepos)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  useEffect(() => {
    fetchRuntimeConfig(identity.org_id)
      .then((c) => setOrgInstallationId(c.github_installation_id))
      .catch(() => undefined);
  }, [identity.org_id]);

  async function handleResumeInstall(repoId: string) {
    setBusy(true);
    setError(null);
    try {
      const { install_url } = await startGithubInstall(identity.org_id, repoId);
      window.location.assign(install_url);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  // Back from GitHub (`/auth/github/install/callback` redirects here only after writing).
  // What we say is still read from the row, not from the query string.
  const returnedRepoId = searchParams.get("github_install") === "connected" ? searchParams.get("repo") : null;
  const returnedRepo = returnedRepoId ? repos.find((r) => r.id === returnedRepoId) : undefined;
  function dismissReturn() {
    searchParams.delete("github_install");
    searchParams.delete("repo");
    setSearchParams(searchParams, { replace: true });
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
      {returnedRepoId && !loading && (
        returnedRepo?.github_installation_id != null ? (
          <p className="cloud-outcome">
            GitHub App installed. {returnedRepo.remote_url} will clone through its own installation (
            {returnedRepo.github_installation_id}).{" "}
            <button className="btn btn-sm" onClick={dismissReturn}>Dismiss</button>
          </p>
        ) : (
          <p className="hint cloud-warning">
            You came back from GitHub, but no installation is recorded for this connection. Use{" "}
            <em>Finish installing</em> on the connection to try again.{" "}
            <button className="btn btn-sm" onClick={dismissReturn}>Dismiss</button>
          </p>
        )
      )}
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
              <th>Access</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {repos.map((r) => {
              const access = repoAccessBadge(r, orgInstallationId);
              const unfinished = access.label === "install not finished";
              return (
              <Fragment key={r.id}>
                <tr>
                  <td>{r.provider}</td>
                  <td className="cell-muted">{r.remote_url}</td>
                  <td className="cell-muted">{r.default_branch ?? "—"}</td>
                  <td>
                    <span className={access.cls}>
                      <span className="badge-dot" />
                      {access.label}
                    </span>
                    {access.detail && <div className="hint" style={{ margin: 0 }}>{access.detail}</div>}
                    {unfinished && (
                      <div className="hint" style={{ margin: 0 }}>
                        {isAdmin
                          ? "GitHub was closed before the install finished. Nothing is lost — pick up where you left off."
                          : "An org admin needs to finish installing the GitHub App."}
                      </div>
                    )}
                  </td>
                  <td>
                    <span className="row-controls">
                      {isAdmin && unfinished && (
                        <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => handleResumeInstall(r.id)}>
                          Finish installing
                        </button>
                      )}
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
                  <td colSpan={5}>
                    <OnboardingPanel orgId={identity.org_id} repoId={r.id} isAdmin={isAdmin} />
                    <BaselinePanel orgId={identity.org_id} repoId={r.id} />
                  </td>
                </tr>
              </Fragment>
              );
            })}
          </tbody>
        </table>
      )}

      {isAdmin && <ConnectRepoForm orgId={identity.org_id} onConnected={load} />}
    </section>
  );
}

