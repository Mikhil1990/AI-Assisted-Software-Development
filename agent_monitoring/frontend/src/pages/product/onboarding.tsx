// A repository's onboarding checklist (units D1/D6/D7/D9/D18, G2, ADR 0096), shown as a
// visible checklist on the Product page's Repositories view (ADR 0165). It moved here from
// Settings; the hook, step labels and the calls are unchanged — only the presentation is new.
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import {
  ApiError,
  fetchOnboarding,
  getRepoProfile,
  isTransientError,
  putRepoProfile,
  repoProfileAction,
  reindexRepo,
  startOnboarding,
} from "../../api";
import ErrorState from "../../components/ErrorState";
import { RECONNECTING } from "../../copy";
import { useLiveRead } from "../../hooks/useLiveRead";
import { Reveal, SubHeading } from "../../components/card-parts";
import { Button } from "@/components/ui/button";
import { relativeTime } from "../../format";
import type { OnboardingChecklist, OnboardingStep, RepoProfile } from "../../types";

// phase-b/39 VD4: the three steps that fail an onboard (`agents/onboarding.py`). Every other
// step is best-effort and never blocks setup.
export const NEEDED_STEPS = ["repo_reachable", "map_built", "derive_baseline"];

export const CHECKLIST_STEP_LABELS: Record<string, string> = {
  repo_reachable: "We can reach your repository",
  map_built: "Your code has been read",
  derive_baseline: "Your architecture description has been drafted",
};

// Listed only when present in `checklist.steps` — an extra that did not run is not shown.
export const EXTRA_STEP_LABELS: Record<string, string> = {
  repo_profile: "Your project notes",
  docs_bridge: "Your documentation has been read",
  interview: "Your profile questions have been answered",
  mirror_docs: "Your documentation has been copied for reference",
  draft_repo_profile: "Your repo notes have been drafted",
  compiled_skills: "Your agent guides have been set up",
  repo_docs: "Your code has been documented",
};

// Quality notes on the repo profile, not steps of the onboard — never a pass/fail row.
export const WARNING_STEP_KEYS = ["repo_profile_growth", "repo_profile_contradiction", "repo_profile_check"];
const WARNING_STEP_LABELS: Record<string, string> = {
  repo_profile_growth: "Project notes checked for length",
  repo_profile_contradiction: "Project notes checked against your documentation",
  repo_profile_check: "Project notes checked",
};

// The icon differs in shape per state and always carries its word for a screen reader (ADR 0145).
function StateIcon({ kind }: { kind: "done" | "warn" | "todo" }) {
  if (kind === "done") {
    return (
      <span className="inline-flex shrink-0 text-success">
        <CheckCircle2 className="size-4" aria-hidden />
        <span className="sr-only">Done</span>
      </span>
    );
  }
  if (kind === "warn") {
    return (
      <span className="inline-flex shrink-0 text-warning">
        <AlertTriangle className="size-4" aria-hidden />
        <span className="sr-only">Needs attention</span>
      </span>
    );
  }
  return (
    <span className="inline-flex shrink-0 text-faint">
      <CircleDashed className="size-4" aria-hidden />
      <span className="sr-only">Not done</span>
    </span>
  );
}

export function stepIcon(
  step: { status: string; error?: string; found?: boolean; skipped?: boolean } | undefined,
) {
  if (!step) return <StateIcon kind="todo" />;
  if (step.status === "error" || step.status === "warning") return <StateIcon kind="warn" />;
  if ("found" in step && step.found === false) return <StateIcon kind="warn" />;
  // A skipped best-effort step reports `status: "done"`; it must not read as having run.
  if (step.skipped === true) return <StateIcon kind="todo" />;
  return step.status === "done" ? <StateIcon kind="done" /> : <StateIcon kind="todo" />;
}

export function prereqIcon(status: string) {
  if (status === "ok") return <StateIcon kind="done" />;
  if (status === "missing" || status === "warn") return <StateIcon kind="warn" />;
  return <StateIcon kind="todo" />;
}

export function stepDetail(
  name: string,
  step: {
    error?: string; found?: boolean; folder?: string;
    files?: number; edges?: number; endpoints?: number; entities?: number;
    docs_indexed?: number; sections_indexed?: number; mentions_indexed?: number;
    skipped?: boolean; reason?: string; not_saved?: string[];
    questions_asked?: number; auto_detected?: number; answered?: number; unknown?: number;
    sections?: Record<string, string>;
    reported?: boolean; spooled?: boolean | string[];
    materialized?: number;
  },
): string {
  if (step.error) return step.error;
  if (step.skipped === true) return `skipped${step.reason ? ` — ${step.reason}` : ""}`;
  if (name === "map_built" && step.files !== undefined) {
    return `${step.files} files · ${step.edges} links between them · ${step.endpoints} endpoints · ${step.entities} data types`;
  }
  if (name === "repo_profile") {
    return step.found ? `saved in ${step.folder ?? ".sdlc-agent"}` : "none yet — start from a template, or skip this";
  }
  if (name === "docs_bridge" && step.docs_indexed !== undefined) {
    return `${step.docs_indexed} documents · ${step.sections_indexed} sections · ${step.mentions_indexed} links`;
  }
  if (name === "interview" && step.answered !== undefined) {
    return `${step.answered} answered · ${step.auto_detected ?? 0} auto-detected` + (step.unknown ? ` · ${step.unknown} unknown` : "");
  }
  if (name === "derive_baseline" && step.sections) {
    // Sorted explicitly: integer-looking keys like "12" otherwise hoist ahead of "01"/"03".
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

// A step key in none of the lists still gets a row, labelled from its own key, rather than vanishing.
function fallbackStepLabel(key: string): string {
  return key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

// Admin-only gating is cosmetic — every gated action is server-enforced (`_require_org_admin`).
// The row owns Set up / Re-read, so the state and `handleStart` live in this hook.
export function useOnboardingChecklist(orgId: string, repoId: string) {
  const [checklist, setChecklist] = useState<OnboardingChecklist | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [starting, setStarting] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  // Which repo the checklist on screen belongs to, so a failed first read of another repo
  // never keeps this one's steps.
  const shownFor = useRef<string | null>(null);

  // ADR 0264 §1: a refresh that fails for a passing reason keeps the steps on screen and says
  // "Reconnecting…"; a first read, a 401 or a 404 still shows its error state.
  function read(): Promise<void> {
    const key = `${orgId}/${repoId}`;
    return fetchOnboarding(orgId, repoId)
      .then((c) => {
        shownFor.current = key;
        setChecklist(c);
        setError(null);
        setReconnecting(false);
      })
      .catch((e) => {
        if (shownFor.current === key && isTransientError(e)) setReconnecting(true);
        else setError(e);
        throw e;
      });
  }

  function load() {
    read().catch(() => undefined);
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orgId, repoId]);

  // A queued job polls too, so the checklist moves on when it starts.
  useLiveRead(
    read,
    (kind, key) => kind === "repo" && key === repoId,
    checklist?.status === "running" || checklist?.status === "queued",
    2000
  );

  async function handleStart(scanRoot?: string) {
    const alreadyOnboarded = checklist && checklist.status !== "not_started";
    setStarting(true);
    setError(null);
    try {
      // First run uses /onboard; an already-onboarded repo uses /reindex — same job (D6).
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

  return { checklist, error, setError, reconnecting, starting, load, handleStart };
}

export type OnboardingState = ReturnType<typeof useOnboardingChecklist>;

const NOTE = "m-0 text-xs text-muted";

function StepRow({ icon, label, detail }: { icon: React.ReactNode; label: string; detail?: string }) {
  return (
    <li className="flex items-start gap-2 text-sm text-fg">
      <span className="mt-0.5">{icon}</span>
      <span className="min-w-0">
        {label}
        {detail ? <span className="text-muted"> — {detail}</span> : null}
      </span>
    </li>
  );
}

// The customer's own document, edited freely — nothing here queues a review (ADR 0096 §5, VD9).
export function RepoProfileEditor({ orgId, repoId }: { orgId: string; repoId: string }) {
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
        // Refuse and hand back — never merge, never overwrite.
        const current = e.data as { body?: string; version?: string | null };
        setProfile({ body: current.body ?? "", version: current.version ?? null });
        setError(
          "Someone else edited these notes while you were writing. Their version is shown below — re-apply your change if it still makes sense.",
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
    return error ? <ErrorState error={error} /> : <p className={NOTE}>Loading your project notes…</p>;
  }
  const dirty = draft !== profile.body;

  return (
    <div className="flex flex-col gap-2">
      <textarea
        aria-label="Project notes"
        className="min-h-[180px] w-full rounded-sm border border-border-strong bg-surface p-2 font-mono text-xs text-fg"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="not known — please fill this in"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" disabled={saving || !dirty} onClick={handleSave}>
          {saving ? "Saving…" : "Save notes"}
        </Button>
        {savedAt && <span className={NOTE}>Saved</span>}
        {typeof error === "string" ? (
          <span className="text-xs text-warning">{error}</span>
        ) : error ? (
          <ErrorState error={error} />
        ) : null}
      </div>
    </div>
  );
}

// The checklist is shown, not hidden: the three needed steps always, everything else behind
// one "More detail" reveal. `state` is the row's own hook, so Set up on the row refreshes it.
export function RepoChecklist({
  orgId,
  repoId,
  isAdmin,
  state,
}: {
  orgId: string;
  repoId: string;
  isAdmin: boolean;
  state: OnboardingState;
}) {
  const { checklist, error, setError, reconnecting, load } = state;
  const [profileBusy, setProfileBusy] = useState(false);

  async function handleRepoProfile(action: "template" | "skip") {
    setProfileBusy(true);
    try {
      await repoProfileAction(orgId, repoId, action);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setProfileBusy(false);
    }
  }

  const ran = checklist != null && checklist.status !== "not_started";
  const profileStep = checklist?.steps.repo_profile;
  const profileMissing = profileStep?.status === "done" && profileStep.found === false;
  const knownKeys = new Set([...NEEDED_STEPS, ...Object.keys(EXTRA_STEP_LABELS), ...WARNING_STEP_KEYS]);
  const extras = ran
    ? Object.keys(checklist.steps).filter((name) => !knownKeys.has(name) || EXTRA_STEP_LABELS[name])
    : [];
  const warnings = ran ? WARNING_STEP_KEYS.filter((name) => checklist.steps[name]) : [];
  const neededFailed =
    checklist?.status === "failed" || NEEDED_STEPS.some((name) => checklist?.steps[name]?.status === "error");

  return (
    <div className="flex flex-col gap-3">
      {error ? <ErrorState error={error} /> : null}
      {reconnecting && (
        <p role="status" className={NOTE}>
          {RECONNECTING}
        </p>
      )}

      {checklist?.stale && (
        <p className="m-0 flex items-center gap-1.5 text-sm text-warning">
          <AlertTriangle className="size-4" aria-hidden />
          Out of date — code was pushed since we last read this repository
        </p>
      )}

      <ul className="m-0 flex list-none flex-col gap-1.5 p-0" aria-label="Setup checklist">
        {NEEDED_STEPS.map((name) => {
          const step = checklist?.steps[name];
          return (
            <StepRow
              key={name}
              icon={stepIcon(ran ? step : undefined)}
              label={CHECKLIST_STEP_LABELS[name]}
              detail={ran && step ? stepDetail(name, step) : undefined}
            />
          );
        })}
      </ul>
      {checklist?.status === "failed" && Object.keys(checklist.steps).length === 0 && checklist.error && (
        <p className="m-0 text-sm text-warning">{checklist.error}</p>
      )}

      {neededFailed && checklist?.prerequisites && checklist.prerequisites.length > 0 && (
        <Reveal label="Why did this fail?">
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {checklist.prerequisites.map((p) => (
              <li key={p.key} className="flex items-start gap-2 text-sm text-fg">
                <span className="mt-0.5">{prereqIcon(p.status)}</span>
                <span className="min-w-0">
                  {p.label}
                  <span className="text-muted"> — {p.detail}</span>
                  {p.action && <span className="block text-muted">{p.action}</span>}
                </span>
              </li>
            ))}
          </ul>
        </Reveal>
      )}

      {checklist?.credential_in_url && (
        <p className="m-0 flex items-start gap-2 rounded-md border border-danger-border bg-danger-soft px-3 py-2 text-sm text-danger">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          The address we hold for this repository has a password embedded in it. Change that token with your git
          provider, then disconnect and reconnect this repository using a plain address with no credentials in it.
        </p>
      )}

      {(extras.length > 0 || warnings.length > 0) && (
        <Reveal label={`More detail (${extras.length + warnings.length})`}>
          <div className="flex flex-col gap-3">
            {extras.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <SubHeading>Extras</SubHeading>
                <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                  {extras.map((name) => {
                    const step = checklist!.steps[name];
                    return (
                      <StepRow
                        key={name}
                        icon={stepIcon(step)}
                        label={EXTRA_STEP_LABELS[name] ?? fallbackStepLabel(name)}
                        detail={stepDetail(name, step)}
                      />
                    );
                  })}
                </ul>
              </div>
            )}
            {warnings.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <SubHeading>Notes on your project notes</SubHeading>
                <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                  {warnings.map((name) => {
                    const step: OnboardingStep = checklist!.steps[name];
                    return (
                      <li key={name} className="flex flex-col gap-1 text-sm text-fg">
                        <span className="flex items-start gap-2">
                          <span className="mt-0.5">{stepIcon(step)}</span>
                          <span className="min-w-0">
                            {WARNING_STEP_LABELS[name]}
                            {step.error && <span className="text-muted"> — {step.error}</span>}
                            {step.note && <span className="text-muted"> — {step.note}</span>}
                          </span>
                        </span>
                        {step.contradictions && step.contradictions.length > 0 && (
                          <ul className="m-0 ml-6 flex list-disc flex-col gap-0.5 pl-4 text-xs text-muted">
                            {step.contradictions.map((c) => (
                              <li key={c.job}>
                                {c.job}: your notes say <code>{c.ours}</code>, your documentation says{" "}
                                <code>{c.theirs}</code>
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
          </div>
        </Reveal>
      )}

      <Reveal label={`Project notes (AGENTS.md) — ${checklist?.has_repo_profile ? "saved" : "none yet"}`}>
        <div className="flex flex-col gap-3">
          <p className={NOTE}>
            Your document — nobody reviews it. It is written into your working copy as <code>AGENTS.md</code> the
            next time this repository is read, and never committed.
          </p>
          {isAdmin && profileMissing && !checklist?.has_repo_profile && (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" disabled={profileBusy} onClick={() => handleRepoProfile("template")}>
                Start from a template
              </Button>
              <Button variant="ghost" size="sm" disabled={profileBusy} onClick={() => handleRepoProfile("skip")}>
                Skip this
              </Button>
            </div>
          )}
          <RepoProfileEditor orgId={orgId} repoId={repoId} />
        </div>
      </Reveal>

      {checklist?.last_reindexed_at && (
        <p className={NOTE}>Last read {relativeTime(checklist.last_reindexed_at)}</p>
      )}
    </div>
  );
}
