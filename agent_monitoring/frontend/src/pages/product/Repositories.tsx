// Repositories — declare, connect, read and remove (ADR 0139 §1–§5, moved here from Settings by
// ADR 0165). The admin states how many repositories make the product; each connected one is read
// by its own run, and its setup checklist is shown on its card. Nothing about what the product
// *is* appears here — that is the rest of this page.
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, GitBranch, Loader2, Plus } from "lucide-react";
import {
  deleteRepoConnection,
  fetchRepoConnections,
  fetchRuntimeConfig,
  startGithubInstall,
  updateExpectedRepoCount,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { relativeTime } from "../../format";
import { useIdentity } from "../../identity";
import type { RepoConnection, RepoReadiness } from "../../types";
import { ConnectRepoForm } from "./ConnectRepoForm";
import { RepoChecklist, useOnboardingChecklist } from "./onboarding";
import { RepoDocs } from "./RepoDocs";
import { repoLabel } from "./repos";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE, WARN } from "./ui";

// unit X1 (ADR 0127 §2, ADR 0082 §1): a connection's install state is a view of its row — its
// own id, else the org-level fallback, else "install not finished". Never component state, so a
// closed GitHub tab or another device resumes at the same place. Product's stage derivation
// imports this so the two can never disagree (phase-b/40 VD1, Review Note 3).
export function isInstallUnfinished(r: RepoConnection, orgInstallationId: number | null): boolean {
  if (r.provider !== "github") return false;
  return r.github_installation_id == null && orgInstallationId == null;
}

const REMOVE_WARNING =
  "A connected repository can't be edited. To change it, remove it and add it again — this clears everything learned from it.";

type Checklist = ReturnType<typeof useOnboardingChecklist>["checklist"];

// Reachable is `steps.repo_reachable`; Read is the checklist's own status + `last_reindexed_at` —
// the fields the server's `repos_readiness` reads, so a card and the counts cannot disagree.
function reachable(checklist: Checklist): { label: string; tone: "success" | "danger" | "neutral"; reason?: string } {
  const step = checklist?.steps?.repo_reachable;
  if (step?.status === "error") return { label: "Can't reach", tone: "danger", reason: step.error };
  if (step?.status === "done") return { label: "Reachable", tone: "success" };
  return { label: "Not checked yet", tone: "neutral" };
}

function readState(checklist: Checklist): { label: string; tone: "success" | "danger" | "info" | "neutral" } {
  if (!checklist || checklist.status === "not_started") return { label: "Not read yet", tone: "neutral" };
  if (checklist.status === "queued") return { label: "Waiting to start", tone: "info" };
  if (checklist.status === "running") return { label: "Reading…", tone: "info" };
  if (checklist.status === "succeeded" && checklist.last_reindexed_at) {
    return { label: `Read ${relativeTime(checklist.last_reindexed_at)}`, tone: "success" };
  }
  if (checklist.status === "failed") return { label: "Read failed", tone: "danger" };
  return { label: checklist.status, tone: "neutral" };
}

const TONE_ICON = {
  success: CheckCircle2,
  danger: AlertTriangle,
  info: Loader2,
  neutral: CircleDashed,
} as const;

function StateBadge({ label, tone }: { label: string; tone: keyof typeof TONE_ICON }) {
  const Icon = TONE_ICON[tone];
  return (
    <Badge tone={tone}>
      <Icon className={tone === "info" ? "animate-spin" : undefined} aria-hidden />
      {label}
    </Badge>
  );
}

function RepoCard({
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
  const [docsOpen, setDocsOpen] = useState(false);
  const unfinished = isInstallUnfinished(r, orgInstallationId);
  const reach = reachable(checklist);
  const read = readState(checklist);
  const ran = checklist != null && checklist.status !== "not_started";

  return (
    <li className={CARD} aria-label={repoLabel(r.remote_url)}>
      <header className={CARD_HEAD}>
        <span className="grid size-8 place-items-center rounded-md bg-surface-sunken text-muted" aria-hidden>
          <GitBranch className="size-4" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          {/* break-words: a long repo name must wrap, not paint over the badges (the
              flex-1 column can shrink below the text's width while the badges keep
              theirs). The badges then take a full line of their own below 640px. */}
          <h3 className={`${CARD_TITLE} break-words`}>{repoLabel(r.remote_url)}</h3>
          <span className="text-xs text-muted">{r.provider}</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 max-sm:basis-full max-sm:pl-11">
          {unfinished ? (
            <StateBadge label="Install not finished" tone="danger" />
          ) : (
            <StateBadge label={reach.label} tone={reach.tone} />
          )}
          <StateBadge label={read.label} tone={read.tone} />
        </div>
      </header>

      <div className={CARD_BODY}>
        {reach.reason && <p className="m-0 text-sm text-danger">{reach.reason}</p>}
        {checklist?.status === "failed" && checklist.error && <p className="m-0 text-sm text-warning">{checklist.error}</p>}
        <RepoChecklist orgId={orgId} repoId={r.id} isAdmin={isAdmin} state={onboarding} />
        {/* unit U41 (VD13): every member reads the repo docs; nothing here is admin-gated. */}
        <div className="flex flex-col gap-3">
          <div>
            <Button size="sm" variant="secondary" aria-expanded={docsOpen} onClick={() => setDocsOpen((v) => !v)}>
              {docsOpen ? "Hide repo docs" : "Repo docs"}
            </Button>
          </div>
          {docsOpen && <RepoDocs orgId={orgId} repoId={r.id} />}
        </div>
      </div>

      {isAdmin && (
        <footer className="flex flex-col gap-2 rounded-b-lg border-t border-border px-5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            {unfinished ? (
              <Button size="sm" disabled={busy} onClick={() => onResumeInstall(r.id)}>
                Finish installing
              </Button>
            ) : (
              <Button
                size="sm"
                variant="secondary"
                disabled={starting || checklist?.status === "running"}
                onClick={() => handleStart()}
              >
                {checklist?.status === "running" ? "Reading…" : ran ? "Re-read" : "Set up"}
              </Button>
            )}
            {!confirmingRemove ? (
              <Button size="sm" variant="ghost" className="ml-auto" disabled={busy} onClick={() => setConfirmingRemove(true)}>
                Remove
              </Button>
            ) : (
              <span className="ml-auto flex items-center gap-2">
                <Button
                  size="sm"
                  variant="danger"
                  disabled={busy}
                  onClick={() => {
                    setConfirmingRemove(false);
                    onDisconnect(r.id);
                  }}
                >
                  Remove {repoLabel(r.remote_url)}
                </Button>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirmingRemove(false)}>
                  Cancel
                </Button>
              </span>
            )}
          </div>
          {confirmingRemove && <p className={WARN}>{REMOVE_WARNING}</p>}
        </footer>
      )}
    </li>
  );
}

// D2 (2026-09-17): reachable at any time with the current value in it, so an admin who
// over-declared can correct it — `all_read` needs `connected >= declared`. `initial` is the
// declared count when changing one, "" when declaring for the first time.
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

  if (!isAdmin) return <p className={LINE}>An admin sets how many repositories make up this product.</p>;

  async function handleSubmit() {
    const n = Number(value);
    // D3: say what is wrong, rather than a silent no-op for "1.5" or a negative number.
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
    <div className="flex flex-col gap-2">
      {error ? <ErrorState error={error} /> : null}
      <label className="text-sm font-medium text-fg" htmlFor="expected-repo-count">
        How many repositories make up your product?
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <input
          id="expected-repo-count"
          className={`${INPUT} w-24`}
          type="number"
          min={1}
          step={1}
          value={value}
          disabled={busy}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button size="sm" disabled={busy || !value} onClick={handleSubmit}>
          Save
        </Button>
        {onCancel && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </div>
  );
}

export function Repositories({ orgId, onChanged }: { orgId: string; onChanged?: () => void }) {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [readiness, setReadiness] = useState<RepoReadiness | null>(null);
  const [orgInstallationId, setOrgInstallationId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [runtimeError, setRuntimeError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // VD7 (phase-b/39): with at least one repo, the connect form waits behind a button.
  const [showConnect, setShowConnect] = useState(false);
  const [editingCount, setEditingCount] = useState(false);

  function load() {
    setError(null);
    return fetchRepoConnections(orgId)
      .then(setRepos)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  function loadRuntimeConfig() {
    setRuntimeError(null);
    return fetchRuntimeConfig(orgId)
      .then((c) => {
        setOrgInstallationId(c.github_installation_id);
        setReadiness(c.repos);
      })
      .catch(setRuntimeError);
  }

  useEffect(() => {
    load();
    loadRuntimeConfig();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId]);

  async function refresh() {
    await Promise.all([load(), loadRuntimeConfig()]);
    onChanged?.();
  }

  async function handleResumeInstall(repoId: string) {
    setBusy(true);
    setError(null);
    try {
      const { install_url } = await startGithubInstall(orgId, repoId);
      window.location.assign(install_url);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  // Back from GitHub (`/auth/github/install/callback` redirects to Settings, which forwards
  // here). What we say is read from the row, not from the query string.
  const returnedRepoId = searchParams.get("github_install") === "connected" ? searchParams.get("repo") : null;
  const returnedRepo = returnedRepoId ? repos.find((r) => r.id === returnedRepoId) : undefined;
  function dismissReturn() {
    const next = new URLSearchParams(searchParams);
    next.delete("github_install");
    next.delete("repo");
    setSearchParams(next, { replace: true });
  }

  async function handleDisconnect(repoId: string) {
    setBusy(true);
    try {
      await deleteRepoConnection(orgId, repoId);
      await refresh();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleConnected() {
    setShowConnect(false);
    await refresh();
  }

  const declared = readiness?.declared ?? null;
  const summary =
    readiness && declared !== null
      ? `${readiness.connected} of ${declared} ${declared === 1 ? "repository" : "repositories"} connected · ${readiness.read} read`
      : null;

  return (
    <div className="flex flex-col gap-4">
      {error ? <ErrorState error={error} /> : null}
      {runtimeError ? <ErrorState error={runtimeError} /> : null}

      {returnedRepoId &&
        !loading &&
        (returnedRepo?.github_installation_id != null ? (
          <p className="m-0 flex flex-wrap items-center gap-2 rounded-md border border-success-border bg-success-soft px-3 py-2 text-sm text-fg">
            <CheckCircle2 className="size-4 text-success" aria-hidden />
            GitHub App installed for {repoLabel(returnedRepo.remote_url)}.
            <Button size="sm" variant="ghost" className="ml-auto" onClick={dismissReturn}>
              Dismiss
            </Button>
          </p>
        ) : (
          <p className={WARN}>
            <AlertTriangle className="size-4 text-warning" aria-hidden />
            You came back from GitHub, but no installation is recorded. Use Finish installing on the repository to try
            again.
            <Button size="sm" variant="ghost" className="ml-auto" onClick={dismissReturn}>
              Dismiss
            </Button>
          </p>
        ))}

      <section className={CARD} aria-label="Repositories summary">
        <div className={`${CARD_BODY} pt-4`}>
          {declared === null ? (
            <DeclareRepoCount orgId={orgId} isAdmin={isAdmin} onSet={loadRuntimeConfig} />
          ) : editingCount ? (
            <DeclareRepoCount
              orgId={orgId}
              isAdmin={isAdmin}
              initial={String(declared)}
              onSet={() => {
                setEditingCount(false);
                loadRuntimeConfig();
              }}
              onCancel={() => setEditingCount(false)}
            />
          ) : (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <p className="m-0 text-md font-semibold text-fg">{summary}</p>
              {isAdmin && (
                <Button size="sm" variant="link" onClick={() => setEditingCount(true)}>
                  Change how many
                </Button>
              )}
              {isAdmin && repos.length > 0 && !showConnect && (
                <Button size="sm" className="ml-auto" onClick={() => setShowConnect(true)}>
                  <Plus className="size-3.5" aria-hidden />
                  Connect a repository
                </Button>
              )}
            </div>
          )}
          {isAdmin && declared !== null && !editingCount && (repos.length === 0 || showConnect) && (
            <>
              <ConnectRepoForm orgId={orgId} onConnected={handleConnected} />
              <p className="m-0 text-xs text-muted">{REMOVE_WARNING}</p>
            </>
          )}
        </div>
      </section>

      {loading ? (
        <Loading />
      ) : repos.length === 0 ? (
        <p className={LINE}>
          {isAdmin ? "No repositories connected yet." : "No repositories are connected yet. An admin connects the first one."}
        </p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {repos.map((r) => (
            <RepoCard
              key={r.id}
              repo={r}
              orgId={orgId}
              orgInstallationId={orgInstallationId}
              isAdmin={isAdmin}
              busy={busy}
              onResumeInstall={handleResumeInstall}
              onDisconnect={handleDisconnect}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
