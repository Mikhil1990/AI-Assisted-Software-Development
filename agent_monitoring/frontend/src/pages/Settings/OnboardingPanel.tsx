// The onboarding checklist panel and its per-step status rendering.
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import {
  ApiError,
  createApiToken,
  fetchOnboarding,
  getRepoProfile,
  putRepoProfile,
  repoProfileAction,
  reindexRepo,
  startOnboarding,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import { statusLabel } from "../../copy";
import { relativeTime } from "../../format";
import type {
  MintedApiToken,
  OnboardingChecklist,
  RepoProfile,
} from "../../types";
import { MintedTokenReveal } from "./TokensSection";

// The six headings the drafting pass (unit D9, `tasks/03`, ADR 0096 §2) produces —
// shown here as guidance text only. The customer's document is free-form; nothing in
// this editor enforces this shape (`tasks/04` Step 5).
const REPO_PROFILE_HEADINGS = [
  "Header", "Commands", "Before those work", "Only true here", "Do not touch", "Verify",
];

// Unit D9, ADR 0096 §5, `tasks/04` — the customer's own document, edited freely. No
// diff view, no approval affordance, no "propose" language: nothing here queues a
// review, because nothing about this write is gated (VD9).
function RepoProfileEditor({ orgId, repoId }: { orgId: string; repoId: string }) {
  const [profile, setProfile] = useState<RepoProfile | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  useEffect(() => {
    getRepoProfile(orgId, repoId)
      .then((p) => {
        setProfile(p);
        setDraft(p.body);
      })
      .catch(setError);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId, repoId]);

  async function handleSave() {
    setSaving(true);
    setError(null);
    setSavedAt(null);
    try {
      const updated = await putRepoProfile(orgId, repoId, draft, profile?.version ?? null);
      setProfile(updated);
      setDraft(updated.body);
      setSavedAt(Date.now());
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.data && typeof e.data === "object") {
        // Refuse and hand back — never merge, never overwrite (Step 6).
        const current = e.data as { body?: string; version?: string | null };
        setProfile({ body: current.body ?? "", version: current.version ?? null });
        setError(
          "Someone else edited these notes while you were writing. Their version is shown below — re-apply your change if it still makes sense."
        );
        if (typeof current.body === "string") setDraft(current.body);
      } else {
        setError(e);
      }
    } finally {
      setSaving(false);
    }
  }

  if (!profile) {
    return error ? <ErrorState error={error} /> : <p className="hint">Loading your project notes…</p>;
  }

  const dirty = draft !== profile.body;

  return (
    <div className="settings-section">
      <p className="hint" style={{ margin: "0 0 4px" }}>
        This is your document. Edit it freely — nobody reviews or approves it. It is
        written into your working copy as <code>AGENTS.md</code> the next time this
        repository is read, and is never committed to git. Suggested headings, none of
        them required: {REPO_PROFILE_HEADINGS.join(" · ")}.
      </p>
      <textarea
        className="repo-profile-textarea"
        style={{ width: "100%", minHeight: 220, fontFamily: "monospace", fontSize: 12 }}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="not known — please fill this in"
      />
      <div className="settings-row" style={{ marginTop: 6 }}>
        <button className="btn btn-primary btn-sm" disabled={saving || !dirty} onClick={handleSave}>
          {saving ? "Saving…" : "Save"}
        </button>
        {savedAt && <span className="hint">saved</span>}
        {typeof error === "string" ? (
          <span className="hint" style={{ color: "var(--yellow)" }}>{error}</span>
        ) : error ? (
          <ErrorState error={error} />
        ) : null}
      </div>
    </div>
  );
}

export const CHECKLIST_STEP_LABELS: Record<string, string> = {
  repo_reachable: "We can reach your repository",
  map_built: "Your code has been read",
  repo_profile: "Your project notes",
  docs_bridge: "Your documentation has been read",
};

export function stepIcon(step: { status: string; error?: string; found?: boolean } | undefined) {
  if (!step) return <span className="step-icon todo"><CircleDashed size={14} /></span>;
  if (step.status === "error") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  if ("found" in step && step.found === false) return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  return step.status === "done"
    ? <span className="step-icon done"><CheckCircle2 size={14} /></span>
    : <span className="step-icon todo"><CircleDashed size={14} /></span>;
}

export function stepDetail(name: string, step: { error?: string; found?: boolean; folder?: string; files?: number; edges?: number; endpoints?: number; entities?: number; docs_indexed?: number; sections_indexed?: number; mentions_indexed?: number }): string {
  if (step.error) return step.error;
  if (name === "map_built" && step.files !== undefined) {
    return `${step.files} files · ${step.edges} links between them · ${step.endpoints} endpoints · ${step.entities} data types`;
  }
  if (name === "repo_profile") {
    return step.found
      ? `saved in ${step.folder ?? ".sdlc-agent"}`
      : "none yet — start from a template, or skip this";
  }
  if (name === "docs_bridge" && step.docs_indexed !== undefined) {
    return `${step.docs_indexed} documents · ${step.sections_indexed} sections · ${step.mentions_indexed} links`;
  }
  return "";
}

// Admin-only control gating (VD5, ADR 0045 / spec phase-b/10). These are cosmetic —
// every gated action is already server-enforced by `_require_org_admin`; a non-admin
// who reached the endpoint anyway would get 403. `me.role` is the caller's role in the
// *current* org.
export function OnboardingPanel({ orgId, repoId, isAdmin }: { orgId: string; repoId: string; isAdmin: boolean }) {
  const [checklist, setChecklist] = useState<OnboardingChecklist | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [starting, setStarting] = useState(false);
  const [repoProfileBusy, setRepoProfileBusy] = useState(false);
  const pollRef = useRef<number | null>(null);

  function load() {
    fetchOnboarding(orgId, repoId).then(setChecklist).catch(setError);
  }

  useEffect(() => {
    load();
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId, repoId]);

  useEffect(() => {
    const running = checklist?.status === "running";
    if (running && pollRef.current === null) {
      pollRef.current = window.setInterval(load, 2000);
    } else if (!running && pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checklist?.status]);

  async function handleStart() {
    const alreadyOnboarded = checklist && checklist.status !== "not_started";
    setStarting(true);
    setError(null);
    try {
      // First run uses /onboard; an already-onboarded repo's "Re-index" button uses the
      // dedicated /reindex route (Step 8) — same underlying job either way (D6).
      if (alreadyOnboarded) {
        await reindexRepo(orgId, repoId);
      } else {
        await startOnboarding(orgId, repoId);
      }
      load();
    } catch (e) {
      setError(e);
    } finally {
      setStarting(false);
    }
  }

  async function handleRepoProfile(action: "template" | "skip") {
    setRepoProfileBusy(true);
    try {
      await repoProfileAction(orgId, repoId, action);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setRepoProfileBusy(false);
    }
  }

  const repoProfileStep = checklist?.steps.repo_profile;
  const repoProfileMissing = repoProfileStep?.status === "done" && repoProfileStep.found === false;

  return (
    <div className="onboarding-panel">
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        {isAdmin && (
          <button className="btn btn-primary" disabled={starting || checklist?.status === "running"} onClick={handleStart}>
            {checklist?.status === "running" ? "Setting up…" : checklist && checklist.status !== "not_started" ? "Re-scan" : "Set up"}
          </button>
        )}
        {checklist && checklist.status !== "not_started" && (
          <span className="hint">{statusLabel(checklist.status)}</span>
        )}
        {checklist?.stale && <span className="hint" style={{ color: "var(--yellow)" }}>Out of date — code has been pushed since we last read this repository</span>}
        {checklist?.last_reindexed_at && (
          <span className="hint">last read {relativeTime(checklist.last_reindexed_at)}</span>
        )}
      </div>
      {checklist && checklist.status !== "not_started" && (
        <ul className="onboarding-checklist">
          {Object.keys(CHECKLIST_STEP_LABELS).map((name) => {
            const step = checklist.steps[name];
            return (
              <li key={name}>
                {stepIcon(step)} {CHECKLIST_STEP_LABELS[name]}
                {step && <span className="hint" style={{ margin: 0 }}> — {stepDetail(name, step)}</span>}
              </li>
            );
          })}
        </ul>
      )}
      {isAdmin && repoProfileMissing && !checklist?.has_repo_profile && (
        <div className="settings-row">
          <span className="hint">
            No project notes yet. Adding them makes the agents better at working in this
            repository; leaving them out never stops setup.
          </span>
          <button className="btn btn-sm" disabled={repoProfileBusy} onClick={() => handleRepoProfile("template")}>
            Start from a template
          </button>
          <button className="btn btn-sm btn-ghost" disabled={repoProfileBusy} onClick={() => handleRepoProfile("skip")}>
            Skip this
          </button>
        </div>
      )}
      {checklist?.has_repo_profile && (
        <p className="hint">
          A starter set of project notes is ready. It will be written into your working copy the next time this repository is read.
        </p>
      )}
      <RepoProfileEditor orgId={orgId} repoId={repoId} />

      {/* unit X3 / ADR 0070 §5 (tasks/03 Step 4): a stored URL still carrying an embedded token. */}
      {checklist?.credential_in_url && (
        <div className="settings-row" style={{ color: "var(--red)" }}>
          <AlertTriangle size={14} />
          <span className="hint" style={{ color: "var(--red)", margin: 0 }}>
            The address we hold for this repository has a password embedded in it. Change
            that token with your git provider, then disconnect and reconnect this
            repository using a plain address with no credentials in it.
          </span>
        </div>
      )}

      {/* unit D6 (tasks/03 Step 3): the hard prerequisites and their live state. */}
      {checklist?.prerequisites && checklist.prerequisites.length > 0 && (
        <>
          <p className="hint" style={{ margin: "10px 0 4px" }}>Before setup can succeed</p>
          <ul className="onboarding-checklist">
            {checklist.prerequisites.map((p) => (
              <li key={p.key}>
                {prereqIcon(p.status)} {p.label}
                <span className="hint" style={{ margin: "0 0 0 6px" }}>— {p.detail}</span>
                {p.action && (
                  <div className="hint" style={{ margin: "2px 0 0 20px" }}>{p.action}</div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {/* unit X3 / ADR 0070 §4 (tasks/03 Step 6): a `local` connection runs onboarding on the
          customer's own runtime — show the exact command. A `hosted` one shows nothing. */}
      {checklist?.execution_mode === "local" && checklist.local_onboard_command && (
        <div style={{ margin: "8px 0 0" }}>
          <p className="hint" style={{ margin: "0 0 2px" }}>
            Run this on the machine where your own copy of the agents is installed:
          </p>
          <pre className="code-block" style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>
            {checklist.local_onboard_command}
          </pre>
          <LocalTokenMint />
        </div>
      )}
    </div>
  );
}

// phase-b/38 `tasks/04` (VD6): mint the command's AGENT_PLATFORM_PAT without leaving the
// connect flow — the same `createApiToken` call and show-once display as TokensSection.
function LocalTokenMint() {
  const [minted, setMinted] = useState<MintedApiToken | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function handleMint() {
    setBusy(true);
    setError(null);
    try {
      setMinted(await createApiToken("local onboarding"));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ margin: "4px 0 0" }}>
      <p className="hint" style={{ margin: "0 0 4px" }}>
        Without a token the run finishes but reports nothing, and this checklist stays empty.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {minted ? (
        <MintedTokenReveal key={minted.id} minted={minted} />
      ) : (
        <button className="btn btn-sm" disabled={busy} onClick={handleMint}>
          {busy ? "Minting…" : "Mint a token for this command"}
        </button>
      )}
    </div>
  );
}

export function prereqIcon(status: string) {
  if (status === "ok") return <span className="step-icon done"><CheckCircle2 size={14} /></span>;
  if (status === "missing") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  if (status === "warn") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  return <span className="step-icon todo"><CircleDashed size={14} /></span>;
}

