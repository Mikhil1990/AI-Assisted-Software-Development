// Connected repositories, and the three per-repo panels they open.
//
// Split out of the former single-file pages/Settings.tsx.
import { Fragment, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  deleteRepoConnection,
  fetchRepoConnections,
  fetchRuntimeConfig,
  startGithubInstall,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { statusLabel } from "../../copy";
import { useIdentity } from "../../identity";
import type {
  RepoConnection,
} from "../../types";
import { ConnectRepoForm } from "./ConnectRepoForm";
import { OnboardingPanel, SetUpButton, useOnboardingChecklist } from "./OnboardingPanel";

// unit X1 (ADR 0127 §2, ADR 0082 §1): a connection's install state is a view of its row — the
// connection's own id, else the org-level fallback, else "install not finished". Never
// component state, so a closed GitHub tab or another device resumes at the same place.
//
// phase-b/40 VD1 (unit U2): the Connected stage asks the same question the badge does, so
// the rule lives here once and the stage strip imports it. Re-deriving "is the install
// finished?" on Product would let the two screens disagree (Review Note 3).
export function isInstallUnfinished(r: RepoConnection, orgInstallationId: number | null): boolean {
  if (r.execution_mode !== "hosted") return false;
  if (r.provider !== "github") return false;
  return r.github_installation_id == null && orgInstallationId == null;
}

function repoAccessBadge(r: RepoConnection, orgInstallationId: number | null): { label: string; cls: string; detail?: string } {
  if (r.execution_mode !== "hosted") return { label: "runs locally", cls: "badge" };
  if (r.provider !== "github") return { label: "hosted", cls: "badge" };
  if (r.github_installation_id != null)
    return { label: "GitHub App installed", cls: "badge badge-succeeded", detail: `installation ${r.github_installation_id}` };
  if (orgInstallationId != null)
    return { label: "GitHub App installed", cls: "badge badge-succeeded", detail: `org-level installation ${orgInstallationId}` };
  return { label: "install not finished", cls: "badge badge-queued" };
}

// phase-b/39 `tasks/02`: one repository = one row with one primary action — *Finish
// installing* while the install is unfinished (phase-b/38), else Set up / Re-scan (VD5).
function RepoRow({
  repo: r,
  orgId,
  orgInstallationId,
  isAdmin,
  busy,
  onResumeInstall,
  onDisconnect,
}: {
  repo: RepoConnection;
  orgId: string;
  orgInstallationId: number | null;
  isAdmin: boolean;
  busy: boolean;
  onResumeInstall: (repoId: string) => void;
  onDisconnect: (repoId: string) => void;
}) {
  const onboarding = useOnboardingChecklist(orgId, r.id);
  const access = repoAccessBadge(r, orgInstallationId);
  const unfinished = access.label === "install not finished";
  const status = onboarding.checklist?.status;
  return (
    <Fragment>
      <tr>
        <td>
          <span className="cell-muted">{r.provider} · </span>
          {r.remote_url}
        </td>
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
        <td className="cell-muted">
          {status && status !== "not_started" ? statusLabel(status) : "not set up yet"}
        </td>
        <td>
          {isAdmin && (
            <span className="row-controls">
              {unfinished && (
                <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => onResumeInstall(r.id)}>
                  Finish installing
                </button>
              )}
              <SetUpButton state={onboarding} primary={!unfinished} />
              <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => onDisconnect(r.id)}>
                Disconnect
              </button>
            </span>
          )}
        </td>
      </tr>
      <tr>
        <td colSpan={4}>
          <OnboardingPanel orgId={orgId} repoId={r.id} isAdmin={isAdmin} state={onboarding} />
        </td>
      </tr>
    </Fragment>
  );
}

export function ReposSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [orgInstallationId, setOrgInstallationId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // VD7: with at least one repo, the connect form waits behind "Connect another repo".
  const [showConnect, setShowConnect] = useState(false);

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

  return (
    <section className="card settings-section">
      <h2>Connected repos</h2>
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
              <th>Repository</th>
              <th>Access</th>
              <th>Setup</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {repos.map((r) => (
              <RepoRow
                key={r.id}
                repo={r}
                orgId={identity.org_id}
                orgInstallationId={orgInstallationId}
                isAdmin={isAdmin}
                busy={busy}
                onResumeInstall={handleResumeInstall}
                onDisconnect={handleDisconnect}
              />
            ))}
          </tbody>
        </table>
      )}

      {isAdmin && !loading && (
        repos.length === 0 || showConnect ? (
          <ConnectRepoForm orgId={identity.org_id} onConnected={load} />
        ) : (
          <button className="btn btn-sm" onClick={() => setShowConnect(true)}>
            Connect another repo
          </button>
        )
      )}
    </section>
  );
}

