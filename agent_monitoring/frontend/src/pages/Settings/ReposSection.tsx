// Connected repositories — two sections (unit U3, ADR 0139 §1): "Your repositories"
// declares how many repos make up the product and connects them; "Reached and read"
// answers only two questions per repo — can we reach it, have we read it. Nothing about
// what the product *is* appears here (that lives on Product, ADR 0139 §1 last line).
import { Fragment, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Link } from "react-router-dom";
import {
  deleteRepoConnection,
  fetchRepoConnections,
  fetchRuntimeConfig,
  startGithubInstall,
  updateExpectedRepoCount,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import EmptyState from "../../components/EmptyState";
import { relativeTime } from "../../format";
import { useIdentity } from "../../identity";
import type {
  RepoConnection,
  RepoReadiness,
} from "../../types";
import { ConnectRepoForm } from "./ConnectRepoForm";
import { OnboardingPanel, useOnboardingChecklist } from "./OnboardingPanel";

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

const REMOVE_WARNING =
  "A connected repository can't be edited. To change it, remove it and add it again — this clears everything learned from it.";

// unit U3 tasks/01 Step 5: Reachable is `steps.repo_reachable`; Read is the checklist's
// own status + `last_reindexed_at` — the same fields VD2's server-side `repos_readiness`
// reads, so the row's badges and the declared/connected/read counts can't disagree.
function reachableBadge(checklist: ReturnType<typeof useOnboardingChecklist>["checklist"]): { label: string; reason?: string } {
  const step = checklist?.steps?.repo_reachable;
  if (!step) return { label: "not checked yet" };
  if (step.status === "error") return { label: "No", reason: step.error };
  if (step.status === "done") return { label: "Yes" };
  return { label: "not checked yet" };
}

function readLabel(checklist: ReturnType<typeof useOnboardingChecklist>["checklist"]): string {
  if (!checklist || checklist.status === "not_started") return "not yet";
  if (checklist.status === "queued") return "waiting to start";
  if (checklist.status === "running") return "reading…";
  if (checklist.status === "succeeded" && checklist.last_reindexed_at) {
    return `read ${relativeTime(checklist.last_reindexed_at)}`;
  }
  if (checklist.status === "failed") return "failed";
  return checklist.status;
}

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
  const { checklist, handleStart, starting } = onboarding;
  const [confirmingRemove, setConfirmingRemove] = useState(false);
  const unfinished = isInstallUnfinished(r, orgInstallationId);
  const reachable = reachableBadge(checklist);
  const ran = checklist != null && checklist.status !== "not_started";

  return (
    <Fragment>
      <tr>
        <td>
          <span className="cell-muted">{r.provider} · </span>
          {r.remote_url}
        </td>
        <td>
          {unfinished ? (
            <span className="hint" style={{ margin: 0 }}>install not finished</span>
          ) : (
            <span className={reachable.label === "No" ? "badge badge-queued" : reachable.label === "Yes" ? "badge badge-succeeded" : "badge"}>
              <span className="badge-dot" />
              {reachable.label}
            </span>
          )}
          {reachable.reason && <div className="hint" style={{ margin: 0 }}>{reachable.reason}</div>}
        </td>
        <td className="cell-muted">
          {readLabel(checklist)}
          {checklist?.status === "failed" && checklist.error && (
            <details style={{ display: "inline", marginLeft: 6 }}>
              <summary className="hint" style={{ display: "inline", cursor: "pointer" }}>Why</summary>
              <div className="hint" style={{ color: "var(--yellow)" }}>{checklist.error}</div>
            </details>
          )}
        </td>
        <td>
          {isAdmin && (
            <span className="row-controls">
              {unfinished ? (
                <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => onResumeInstall(r.id)}>
                  Finish installing
                </button>
              ) : (
                <button
                  className="btn btn-sm"
                  disabled={starting || checklist?.status === "running"}
                  onClick={() => handleStart()}
                >
                  {checklist?.status === "running" ? "Reading…" : ran ? "Re-read" : "Set up"}
                </button>
              )}
              {!confirmingRemove ? (
                <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => setConfirmingRemove(true)}>
                  Remove
                </button>
              ) : (
                <span className="settings-row" style={{ margin: 0 }}>
                  <button
                    className="btn btn-sm btn-danger"
                    disabled={busy}
                    onClick={() => {
                      setConfirmingRemove(false);
                      onDisconnect(r.id);
                    }}
                  >
                    Remove {r.remote_url}
                  </button>
                  <button className="btn btn-sm btn-ghost" disabled={busy} onClick={() => setConfirmingRemove(false)}>
                    Cancel
                  </button>
                </span>
              )}
            </span>
          )}
        </td>
      </tr>
      {confirmingRemove && (
        <tr>
          <td colSpan={4}>
            <p className="hint cloud-warning" style={{ margin: 0 }}>{REMOVE_WARNING}</p>
          </td>
        </tr>
      )}
      <tr>
        <td colSpan={4}>
          <details className="onboarding-project-notes">
            <summary className="hint">More</summary>
            <OnboardingPanel orgId={orgId} repoId={r.id} isAdmin={isAdmin} state={onboarding} />
          </details>
        </td>
      </tr>
    </Fragment>
  );
}

// D2 (2026-09-17): this used to render only while `expected_repo_count` was `null`, so an
// admin who over-declared could never correct it — and `repos_readiness.all_read` needs
// `connected >= declared`, which left Product's "Questions for you" gated with no way out.
// The route (`PUT .../expected-repo-count`) and both store paths were already upserts;
// this was purely a UI gate, so the same form is now reachable with the current value in
// it. `initial` is the declared count when changing one, "" when declaring the first time.
function DeclareRepoCount({
  orgId,
  isAdmin,
  initial,
  onSet,
  onCancel,
}: {
  orgId: string;
  isAdmin: boolean;
  initial?: string;
  onSet: () => void;
  onCancel?: () => void;
}) {
  const [value, setValue] = useState(initial ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (!isAdmin) {
    return <EmptyState message="An admin sets this." />;
  }

  async function handleSubmit() {
    const n = Number(value);
    // D3: a bare `return` here meant *Save* did nothing at all, silently, for "1.5" or a
    // pasted space — `type="number"` empties `value` for "abc" so the button's own
    // `!value` guard catches that one, but never a fractional or negative number. Saying
    // what is wrong is the fix rather than a second disabled-predicate, because the two
    // would then have to be kept identical.
    if (!Number.isInteger(n) || n < 1) {
      setError(new Error("Enter a whole number of repositories — 1 or more."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await updateExpectedRepoCount(orgId, n);
      onSet();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="settings-row">
      {error ? <ErrorState error={error} /> : null}
      <label className="hint" htmlFor="expected-repo-count">
        How many repositories make up your product?
      </label>
      <input
        id="expected-repo-count"
        className="input"
        type="number"
        min={1}
        step={1}
        style={{ width: 80 }}
        value={value}
        disabled={busy}
        onChange={(e) => setValue(e.target.value)}
      />
      <button className="btn btn-sm btn-primary" disabled={busy || !value} onClick={handleSubmit}>
        Save
      </button>
      {onCancel && (
        <button className="btn btn-sm btn-ghost" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      )}
    </div>
  );
}

export function ReposSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [readiness, setReadiness] = useState<RepoReadiness | null>(null);
  const [orgInstallationId, setOrgInstallationId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // VD7 (phase-b/39): with at least one repo, the connect form waits behind "Connect another repo".
  const [showConnect, setShowConnect] = useState(false);
  // D2: the declared count, revealed for editing. Admin-only, matching the route's 403 —
  // a member sees the number and no control.
  const [editingCount, setEditingCount] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchRepoConnections(identity.org_id)
      .then(setRepos)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  function loadRuntimeConfig() {
    fetchRuntimeConfig(identity.org_id)
      .then((c) => {
        setOrgInstallationId(c.github_installation_id);
        setReadiness(c.repos);
      })
      .catch(() => undefined);
  }

  useEffect(load, [identity.org_id]);
  useEffect(loadRuntimeConfig, [identity.org_id]);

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
      loadRuntimeConfig();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  function handleConnected() {
    setShowConnect(false);
    load();
    loadRuntimeConfig();
  }

  const declared = readiness?.declared ?? null;

  return (
    <>
      <section className="card settings-section">
        <h2>Your repositories</h2>
        {error ? <ErrorState error={error} /> : null}
        {readiness?.all_read && (
          <p className="cloud-outcome">
            All {readiness.declared} repositories are read.{" "}
            <Link to={`/orgs/${identity.org_id}/product`}>Go to Product to answer questions →</Link>
          </p>
        )}
        {declared === null ? (
          <DeclareRepoCount orgId={identity.org_id} isAdmin={isAdmin} onSet={loadRuntimeConfig} />
        ) : editingCount ? (
          <DeclareRepoCount
            orgId={identity.org_id}
            isAdmin={isAdmin}
            initial={String(declared)}
            onSet={() => {
              setEditingCount(false);
              loadRuntimeConfig();
            }}
            onCancel={() => setEditingCount(false)}
          />
        ) : (
          <>
            <p className="hint">
              {readiness?.connected ?? 0} of {declared} repositories connected
              {isAdmin && (
                <>
                  {" · "}
                  <button className="link-button" onClick={() => setEditingCount(true)}>
                    Change how many repositories make up your product
                  </button>
                </>
              )}
            </p>
            {isAdmin && (
              repos.length === 0 || showConnect ? (
                <ConnectRepoForm orgId={identity.org_id} onConnected={handleConnected} />
              ) : (
                <button className="btn btn-sm" onClick={() => setShowConnect(true)}>
                  Connect another repo
                </button>
              )
            )}
            <p className="hint" style={{ marginTop: 8 }}>{REMOVE_WARNING}</p>
          </>
        )}
      </section>

      <section className="card settings-section">
        <h2>Reached and read</h2>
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
                <th>Reachable</th>
                <th>Read</th>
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
      </section>
    </>
  );
}
