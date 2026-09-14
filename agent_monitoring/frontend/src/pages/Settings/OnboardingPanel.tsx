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
import { relativeTime } from "../../format";
import type {
  MintedApiToken,
  OnboardingChecklist,
  OnboardingStep,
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
        <button className="btn btn-sm" disabled={saving || !dirty} onClick={handleSave}>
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

// phase-b/39 VD4: the three steps that fail an onboard (`agents/onboarding.py` — `materialize`
// raises on `repo_reachable` / `map_built`, `_finish` on `derive_baseline`). Every other step is
// best-effort and never blocks setup.
export const NEEDED_STEPS = ["repo_reachable", "map_built", "derive_baseline"];

export const CHECKLIST_STEP_LABELS: Record<string, string> = {
  repo_reachable: "We can reach your repository",
  map_built: "Your code has been read",
  derive_baseline: "Your architecture description has been drafted",
};

// Listed only when present in `checklist.steps` — an extra that did not run is not shown.
// G2 (2026-09-15): wording matches the gap report verbatim (ADR 0045 plain-language bar).
export const EXTRA_STEP_LABELS: Record<string, string> = {
  repo_profile: "Your project notes",
  docs_bridge: "Your documentation has been read",
  interview: "Your profile questions have been answered",
  mirror_docs: "Your documentation has been copied for reference",
  draft_repo_profile: "Your repo notes have been drafted",
  compiled_skills: "Your agent guides have been set up",
};

// G2: these three are notes on the *quality* of the repo profile, not steps of the
// onboard — rendered as a separate warning block below the checklist, never as a
// pass/fail row (Proposed fix #1). `repo_profile_check` only ever appears with
// status "error" (the check itself crashed); the other two are `"warning"` notes,
// zero, one, or both may be present.
export const WARNING_STEP_KEYS = ["repo_profile_growth", "repo_profile_contradiction", "repo_profile_check"];
const WARNING_STEP_LABELS: Record<string, string> = {
  repo_profile_growth: "Project notes checked for length",
  repo_profile_contradiction: "Project notes checked against your documentation",
  repo_profile_check: "Project notes checked",
};

export function stepIcon(step: { status: string; error?: string; found?: boolean; skipped?: boolean } | undefined) {
  if (!step) return <span className="step-icon todo"><CircleDashed size={14} /></span>;
  // "warning" (G6) is a non-blocking outcome — shown, never counted as a failure
  // (`neededFailed` below only checks for "error").
  if (step.status === "error" || step.status === "warning") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  if ("found" in step && step.found === false) return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  // G2: a best-effort step that was *skipped* (e.g. no LLM credentials) reports
  // `status: "done"` — `_saved_step_outcome` only overrides `"done"` for a save
  // failure, not a skip — so a plain checkmark would misrepresent it as having run.
  // Render it like an unstarted step instead; `stepDetail` carries the reason.
  if (step.skipped === true) return <span className="step-icon todo"><CircleDashed size={14} /></span>;
  return step.status === "done"
    ? <span className="step-icon done"><CheckCircle2 size={14} /></span>
    : <span className="step-icon todo"><CircleDashed size={14} /></span>;
}

export function stepDetail(name: string, step: {
  error?: string; found?: boolean; folder?: string;
  files?: number; edges?: number; endpoints?: number; entities?: number;
  docs_indexed?: number; sections_indexed?: number; mentions_indexed?: number;
  skipped?: boolean; reason?: string; not_saved?: string[];
  questions_asked?: number; auto_detected?: number; answered?: number; unknown?: number;
  sections?: Record<string, string>;
  reported?: boolean; spooled?: boolean | string[];
  materialized?: number;
}): string {
  if (step.error) return step.error;
  if (step.skipped === true) return `skipped${step.reason ? ` — ${step.reason}` : ""}`;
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
  if (name === "interview" && step.answered !== undefined) {
    return `${step.answered} answered · ${step.auto_detected ?? 0} auto-detected` + (step.unknown ? ` · ${step.unknown} unknown` : "");
  }
  if (name === "derive_baseline" && step.sections) {
    // Sorted explicitly: object key order hoists integer-index-looking keys like "12"
    // ahead of non-canonical ones like "01"/"03" (no leading zero) — verified against a
    // real `{"01": ..., "03": ..., "12": ...}` payload, unsorted this rendered "12, 01, 03".
    return Object.entries(step.sections)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([section, outcome]) => `§${section}: ${outcome}`)
      .join(" · ");
  }
  if (name === "mirror_docs" && step.files !== undefined) {
    return step.reported ? `${step.files} document(s) mirrored for reference` : `${step.files} document(s) found`;
  }
  if (name === "compiled_skills" && step.materialized !== undefined) {
    return `${step.materialized} agent guide(s) set up`;
  }
  return "";
}

// G2 Proposed fix #4 — drift guard: any step key `checklist.steps` carries that is in
// neither the needed list, the extra-label map, nor the warning-block set renders here
// as a generic fallback row (key name, spaces for underscores) instead of silently
// vanishing the way `map_built` etc. did for the four best-effort steps added by
// D1/D6/D7/D9/D18 before this fix. Frontend-only per the user's call — no backend
// `step_catalog` field.
function fallbackStepLabel(key: string): string {
  return key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

// Admin-only control gating (VD5, ADR 0045 / spec phase-b/10). These are cosmetic —
// every gated action is already server-enforced by `_require_org_admin`; a non-admin
// who reached the endpoint anyway would get 403. `me.role` is the caller's role in the
// *current* org.
// phase-b/39 `tasks/02` Step 2: the row owns Set up / Re-scan, so the checklist state and
// `handleStart` live in this hook, shared by the row and the panel below it.
export function useOnboardingChecklist(orgId: string, repoId: string) {
  const [checklist, setChecklist] = useState<OnboardingChecklist | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [starting, setStarting] = useState(false);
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
    // phase-b/40 VD2: a queued job polls too, so the checklist moves on when it starts.
    const running = checklist?.status === "running" || checklist?.status === "queued";
    if (running && pollRef.current === null) {
      pollRef.current = window.setInterval(load, 2000);
    } else if (!running && pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checklist?.status]);

  async function handleStart(scanRoot?: string) {
    const alreadyOnboarded = checklist && checklist.status !== "not_started";
    setStarting(true);
    setError(null);
    try {
      // First run uses /onboard; an already-onboarded repo's "Re-index" button uses the
      // dedicated /reindex route (Step 8) — same underlying job either way (D6).
      // `scanRoot`, when given (G6 Layer 2), corrects the stored scan root before the
      // job is enqueued.
      if (alreadyOnboarded) {
        await reindexRepo(orgId, repoId, scanRoot);
      } else {
        await startOnboarding(orgId, repoId, scanRoot);
      }
      load();
    } catch (e) {
      setError(e);
    } finally {
      setStarting(false);
    }
  }

  return { checklist, error, setError, starting, load, handleStart };
}

export type OnboardingState = ReturnType<typeof useOnboardingChecklist>;

// The Set up / Re-scan button — rendered in the repo row (VD5). `primary` is false when
// *Finish installing* holds the row's one primary action.
export function SetUpButton({ state, primary }: { state: OnboardingState; primary: boolean }) {
  const { checklist, starting, handleStart } = state;
  return (
    <button
      className={primary ? "btn btn-sm btn-primary" : "btn btn-sm"}
      disabled={starting || checklist?.status === "running"}
      onClick={() => handleStart()}
    >
      {checklist?.status === "running" ? "Setting up…" : checklist && checklist.status !== "not_started" ? "Re-scan" : "Set up"}
    </button>
  );
}

export function OnboardingPanel({ orgId, repoId, isAdmin, state }: { orgId: string; repoId: string; isAdmin: boolean; state: OnboardingState }) {
  const { checklist, error, setError, load, starting, handleStart } = state;
  const [repoProfileBusy, setRepoProfileBusy] = useState(false);
  const [scanRootDraft, setScanRootDraft] = useState(checklist?.scan_root ?? "src");

  useEffect(() => {
    if (checklist?.scan_root) setScanRootDraft(checklist.scan_root);
  }, [checklist?.scan_root]);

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
  const ran = checklist != null && checklist.status !== "not_started";
  // G2 Proposed fix #4: any step key present in `checklist.steps` but in neither the
  // needed list, the extra-label map, nor the warning-block set still gets a row here —
  // labeled from its own key — instead of silently vanishing the way the four D1/D6/D7/
  // D9/D18 steps did before this fix.
  const knownStepKeys = new Set([...NEEDED_STEPS, ...Object.keys(EXTRA_STEP_LABELS), ...WARNING_STEP_KEYS]);
  const extras = ran
    ? Object.keys(checklist.steps).filter((name) => !knownStepKeys.has(name) || EXTRA_STEP_LABELS[name])
    : [];
  const warnings = ran ? WARNING_STEP_KEYS.filter((name) => checklist.steps[name]) : [];
  const neededFailed =
    checklist?.status === "failed" || NEEDED_STEPS.some((name) => checklist?.steps[name]?.status === "error");

  return (
    <div className="onboarding-panel">
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        {checklist?.stale && <span className="hint" style={{ color: "var(--yellow)" }}>Out of date — code has been pushed since we last read this repository</span>}
        {checklist?.last_reindexed_at && (
          <span className="hint">last read {relativeTime(checklist.last_reindexed_at)}</span>
        )}
      </div>
      {checklist && !ran && (
        <p className="hint">Set up reads your repository and drafts a first description of your product. It takes a few minutes.</p>
      )}
      {checklist?.status === "queued" && <p className="hint">Waiting to start</p>}
      {checklist?.status === "failed" && Object.keys(checklist.steps).length === 0 && checklist.error && (
        <p className="hint" style={{ color: "var(--yellow)" }}>{checklist.error}</p>
      )}
      {ran && (
        <>
          <p className="hint" style={{ margin: "6px 0 2px" }}>Needed</p>
          <ul className="onboarding-checklist">
            {NEEDED_STEPS.map((name) => {
              const step = checklist.steps[name];
              return (
                <li key={name}>
                  {stepIcon(step)} {CHECKLIST_STEP_LABELS[name]}
                  {step && stepDetail(name, step) && <span className="hint" style={{ margin: 0 }}> — {stepDetail(name, step)}</span>}
                </li>
              );
            })}
          </ul>
        </>
      )}
      {/* G6 Layer 2 — a per-connection setting, shown once there's a checklist to attach
          it to. Not tied to the map_built error/warning below: that result comes from the
          repository having no mappable files at all, not from this value (scan_root is
          stored and shown to the admin but does not currently scope what gets indexed). */}
      {ran && (
        <div className="settings-row" style={{ margin: "4px 0" }}>
          <label className="hint" style={{ margin: 0 }}>Where does your code live?</label>
          <input
            className="input"
            type="text"
            value={scanRootDraft}
            disabled={starting}
            onChange={(e) => setScanRootDraft(e.target.value)}
            style={{ maxWidth: 160 }}
          />
          {scanRootDraft.trim() !== (checklist?.scan_root ?? "src") && (
            <button className="btn btn-sm" disabled={starting || !scanRootDraft.trim()} onClick={() => handleStart(scanRootDraft.trim())}>
              {starting ? "Saving…" : "Save and re-scan"}
            </button>
          )}
        </div>
      )}
      {extras.length > 0 && (
        <>
          <p className="hint" style={{ margin: "6px 0 2px" }}>Extras — never block setup</p>
          <ul className="onboarding-checklist" style={{ color: "var(--text-muted)" }}>
            {extras.map((name) => {
              const step = checklist!.steps[name];
              return (
                <li key={name}>
                  {stepIcon(step)} {EXTRA_STEP_LABELS[name] ?? fallbackStepLabel(name)}
                  {stepDetail(name, step) && <span className="hint" style={{ margin: 0 }}> — {stepDetail(name, step)}</span>}
                </li>
              );
            })}
          </ul>
        </>
      )}

      {/* G2 Proposed fix #1: repo-profile quality notes — never rendered as a pass/fail
          checklist row (they say nothing about whether onboarding succeeded), so their
          own payload is formatted here rather than through `stepDetail`'s generic path. */}
      {warnings.length > 0 && (
        <div className="onboarding-warning-block" style={{ margin: "8px 0" }}>
          <p className="hint" style={{ margin: "0 0 2px", color: "var(--yellow)" }}>Notes on your project notes</p>
          <ul className="onboarding-checklist">
            {warnings.map((name) => {
              const step: OnboardingStep = checklist!.steps[name];
              return (
                <li key={name}>
                  {stepIcon(step)} {WARNING_STEP_LABELS[name]}
                  {step.error && <span className="hint" style={{ margin: 0 }}> — {step.error}</span>}
                  {step.note && <span className="hint" style={{ margin: 0 }}> — {step.note}</span>}
                  {step.contradictions && step.contradictions.length > 0 && (
                    <ul style={{ margin: "2px 0 0 20px" }}>
                      {step.contradictions.map((c) => (
                        <li key={c.job} className="hint">
                          {c.job}: your notes say <code>{c.ours}</code>, your documentation says <code>{c.theirs}</code>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {/* unit D6 (tasks/03 Step 3): the hard prerequisites — phase-b/39 VD4: only when a Needed step failed. */}
      {neededFailed && checklist?.prerequisites && checklist.prerequisites.length > 0 && (
        <details className="onboarding-why-failed">
          <summary className="hint">Why did this fail?</summary>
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
        </details>
      )}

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

      {/* unit X3 / ADR 0070 §4 (tasks/03 Step 6): a `local` connection runs onboarding on the
          customer's own runtime — show the exact command. A `hosted` one shows nothing.
          phase-b/39 Review Note 2: always visible, never inside a disclosure. */}
      {checklist?.execution_mode === "local" && checklist.local_onboard_command && (
        <div style={{ margin: "8px 0 0" }}>
          <p className="hint" style={{ margin: "0 0 2px" }}>
            Run this from the root of your copy of this repository, on the machine where your own copy of the agents is installed:
          </p>
          <pre className="code-block" style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>
            {checklist.local_onboard_command}
          </pre>
          <LocalTokenMint />
        </div>
      )}

      {/* phase-b/39 `tasks/02` Step 6: project notes behind an expander; behavior inside unchanged. */}
      <details className="onboarding-project-notes">
        <summary className="hint">
          Project notes (AGENTS.md) — {checklist?.has_repo_profile ? "saved" : "none yet"}
        </summary>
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
      </details>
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

