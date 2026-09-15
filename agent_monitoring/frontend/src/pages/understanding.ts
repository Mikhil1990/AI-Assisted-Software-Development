// The four understanding stages, derived (unit U2, ADR 0134 §1–§2, spec phase-b/40 VD1/VD4).
//
// Pure: every input is already-fetched data, nothing here fetches, and no server field
// carries stage state — VD1 derives it in the SPA from reads that already exist, and
// Review Note 9 forbids a new API field, route or migration for it.
//
// The three rules that shape every branch below, all from Review Note 1:
//   - a stage is never done from an `auto` answer (an unconfirmed guess),
//   - never from an `observed` baseline section (nobody signed it),
//   - never from an *opened* sign-off (opening a request ratifies nothing, ADR 0035).
import type { BaselineSectionRow } from "../api";
import type {
  Approval,
  OnboardingChecklist,
  ProfileAnswer,
  ProfileCompleteness,
  RepoConnection,
} from "../types";
import { isInstallUnfinished } from "./Settings/ReposSection";

export type StageKey = "connected" | "scanned" | "drafted" | "confirmed";
export type StageState = "done" | "current" | "todo" | "failed";

export interface Stage {
  key: StageKey;
  label: string;
  state: StageState;
  detail: string;
  /** VD1: a signed section whose text moved on. Never a stage regression (ADR 0039). */
  needsReSigning?: boolean;
}

export type ActionKind =
  | "finish_installing"
  | "set_up"
  | "local_command"
  | "rescan"
  | "review_answers"
  | "sign_profile"
  | "ask_for_signoff"
  | "connect_repo"
  | "none";

export interface NextAction {
  kind: ActionKind;
  label: string;
  /** The repo the action acts on, for the handlers this reuses. */
  repoId?: string;
  /** VD4: admin-only actions render this sentence for everyone else instead. */
  adminOnly: boolean;
  memberHint?: string;
  /** Shown instead of a button when the stage is simply waiting on someone. */
  waitingOn?: string[];
}

export interface UnderstandingInputs {
  repos: RepoConnection[];
  orgInstallationId: number | null;
  /** `GET …/onboarding` per connection, keyed by repo id; `undefined` = not read yet. */
  onboarding: Record<string, OnboardingChecklist | undefined>;
  completeness: ProfileCompleteness | null;
  answers: ProfileAnswer[];
  baseline: BaselineSectionRow[] | null;
  /** Every approval for the org, any status — profile/section ratifications are picked out here. */
  approvals: Approval[] | null;
  /** Resolves a user id to a name for "Waiting for sign-off by …". */
  nameFor: (userId: string) => string;
}

export interface UnderstandingJourney {
  stages: Stage[];
  nextAction: NextAction;
}

function patchData(a: Approval): Record<string, unknown> {
  if (!a.patch_data) return {};
  try {
    const parsed = JSON.parse(a.patch_data);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
  } catch {
    // Not valid JSON — treat as carrying nothing, never throw out of a derivation the
    // whole page renders from.
    return {};
  }
}

function latestFirst(a: Approval, b: Approval): number {
  return (b.created_at ?? "").localeCompare(a.created_at ?? "");
}

/** VD1: every category that has a `profile_ratification` — its most recent, and whether any is pending. */
export function profileSignOffState(approvals: Approval[]): { allSigned: boolean; anyPending: boolean; any: boolean } {
  const gates = approvals.filter((a) => a.type === "profile_ratification");
  if (gates.length === 0) return { allSigned: true, anyPending: false, any: false };
  const byCategory = new Map<string, Approval[]>();
  for (const a of gates) {
    const category = String(patchData(a).category ?? "");
    byCategory.set(category, [...(byCategory.get(category) ?? []), a]);
  }
  let allSigned = true;
  for (const list of byCategory.values()) {
    const latest = [...list].sort(latestFirst)[0];
    if (latest.status !== "approved") allSigned = false;
  }
  return {
    allSigned,
    anyPending: gates.some((a) => a.status === "pending"),
    any: true,
  };
}

/**
 * Pending `section_ratification` gates by the baseline section they were opened against.
 * Exported so `Product.tsx` (`tasks/06`) can render "Waiting for …" per section from the
 * same map the derivation itself uses — never a second scan of `approvals` (Review Note 1:
 * a stage, and the per-section state, are never read from two places that could disagree).
 */
export function openSectionGates(approvals: Approval[]): Map<string, Approval> {
  const out = new Map<string, Approval>();
  for (const a of approvals) {
    if (a.type !== "section_ratification" || a.status !== "pending") continue;
    const sectionId = patchData(a).baseline_section_id;
    if (typeof sectionId === "string") out.set(sectionId, a);
  }
  return out;
}

/** VD4's Drafted row: how many `auto` guesses await confirming, how many required answers are absent. */
export function answerWork(
  completeness: ProfileCompleteness | null,
  answers: ProfileAnswer[],
): { toConfirm: number; unanswered: number } {
  const autoKeys = new Set(answers.filter((a) => a.produced_by === "auto").map((a) => a.field_key));
  const missing = completeness?.missing_required ?? [];
  // A `record_list` reports its gaps per item ("repositories[0].url") — the field is one
  // question either way, so gaps are counted against the field they belong to.
  const missingFields = new Set(missing.map((k) => k.split("[")[0]));
  let unanswered = 0;
  for (const key of missingFields) if (!autoKeys.has(key)) unanswered += 1;
  return { toConfirm: autoKeys.size, unanswered };
}

function pluralRepos(n: number): string {
  return n === 1 ? "1 repository" : `${n} repositories`;
}

export function deriveUnderstandingStage(inputs: UnderstandingInputs): UnderstandingJourney {
  const { repos, orgInstallationId, onboarding, completeness, answers, baseline, nameFor } = inputs;
  const approvals = inputs.approvals ?? [];

  // --- Connected ---------------------------------------------------------
  const unfinished = repos.filter((r) => isInstallUnfinished(r, orgInstallationId));
  const installed = repos.filter((r) => !isInstallUnfinished(r, orgInstallationId));
  const connectedDone = installed.length > 0;

  // --- Scanned -----------------------------------------------------------
  const checklists = installed.map((r) => ({ repo: r, checklist: onboarding[r.id] }));
  const succeeded = checklists.filter((c) => c.checklist?.status === "succeeded");
  const inFlight = checklists.filter(
    (c) => c.checklist?.status === "queued" || c.checklist?.status === "running",
  );
  const failed = checklists.filter((c) => c.checklist?.status === "failed");
  const neverRun = checklists.filter(
    (c) => c.checklist != null && (c.checklist.status === "not_started" || !c.checklist.status),
  );
  const scannedDone = connectedDone && succeeded.length > 0;

  // --- Drafted -----------------------------------------------------------
  const rows = baseline ?? [];
  const draftedDone = scannedDone && rows.length > 0;

  // --- Confirmed ---------------------------------------------------------
  const { toConfirm, unanswered } = answerWork(completeness, answers);
  const answersComplete = (completeness?.missing_required.length ?? 1) === 0;
  const profileSignOff = profileSignOffState(approvals);
  const openGates = openSectionGates(approvals);
  const everySectionRatified = rows.length > 0 && rows.every((r) => r.status === "ratified");
  const confirmedDone =
    draftedDone && answersComplete && profileSignOff.allSigned && !profileSignOff.anyPending && everySectionRatified;
  const needsReSigning = rows.some((r) => r.has_stale_ratification);

  // --- Stage rows --------------------------------------------------------
  // "A stage is shown done only when every earlier stage is done" (VD1) — each flag
  // above already carries its predecessor, so `current` is simply the first one left.
  const connectedState: StageState = connectedDone ? "done" : "todo";
  let scannedState: StageState = "todo";
  if (scannedDone) scannedState = "done";
  else if (connectedDone && failed.length > 0 && inFlight.length === 0) scannedState = "failed";
  else if (connectedDone) scannedState = "current";
  let draftedState: StageState = "todo";
  if (draftedDone) draftedState = "done";
  else if (scannedDone) draftedState = "current";
  const confirmedState: StageState = confirmedDone ? "done" : draftedDone ? "current" : "todo";

  let connectedDetail = "No repository connected yet";
  if (connectedDone && unfinished.length > 0) {
    connectedDetail = `${pluralRepos(installed.length)} connected · ${unfinished.length} still finishing installing`;
  } else if (connectedDone) {
    connectedDetail = `${pluralRepos(installed.length)} connected`;
  } else if (unfinished.length > 0) {
    connectedDetail = `${pluralRepos(unfinished.length)} waiting for the install to finish`;
  }

  let scannedDetail = "Not read yet";
  if (inFlight.length > 0) {
    scannedDetail = inFlight.some((c) => c.checklist?.status === "queued")
      ? "Waiting to start"
      : "Reading your code…";
  } else if (failed.length > 0 && succeeded.length === 0) {
    scannedDetail = `Setup failed: ${failed[0].checklist?.error ?? "no reason recorded"}`;
  } else if (installed.length > 0 && succeeded.length > 0) {
    scannedDetail = `${succeeded.length} of ${installed.length} repositories read`;
    if (failed.length > 0) scannedDetail += ` · ${failed.length} failed`;
  }

  const draftedDetail = draftedDone
    ? `${rows.length} section${rows.length === 1 ? "" : "s"} drafted`
    : "Drafted the first time a repository is read";

  let confirmedDetail = "Nothing reviewed yet";
  if (confirmedDone) {
    confirmedDetail = needsReSigning ? "Signed — one section has changed since" : "Signed by your team";
  } else if (draftedDone) {
    const parts: string[] = [];
    if (toConfirm > 0) parts.push(`${toConfirm} to confirm`);
    if (unanswered > 0) parts.push(`${unanswered} unanswered`);
    if (parts.length > 0) confirmedDetail = `Profile questions: ${parts.join(", ")}`;
    else if (profileSignOff.anyPending) confirmedDetail = "The profile is waiting for a signature";
    else if (!everySectionRatified) confirmedDetail = "The architecture description is waiting for a signature";
  }

  const stages: Stage[] = [
    { key: "connected", label: "Connected", state: connectedState, detail: connectedDetail },
    { key: "scanned", label: "Scanned", state: scannedState, detail: scannedDetail },
    { key: "drafted", label: "Drafted", state: draftedState, detail: draftedDetail },
    {
      key: "confirmed",
      label: "Confirmed by your team",
      state: confirmedState,
      detail: confirmedDetail,
      needsReSigning: confirmedDone && needsReSigning,
    },
  ];

  // --- The one next action, in VD4's order ------------------------------
  const nextAction = ((): NextAction => {
    if (repos.length === 0) {
      return { kind: "connect_repo", label: "Connect a repository", adminOnly: true, memberHint: "An admin needs to connect a repository" };
    }
    if (!connectedDone) {
      return {
        kind: "finish_installing",
        label: "Finish installing",
        repoId: unfinished[0]?.id,
        adminOnly: true,
        memberHint: "An admin needs to finish installing",
      };
    }
    if (inFlight.length > 0) {
      return { kind: "none", label: "", adminOnly: false };
    }
    if (failed.length > 0 && succeeded.length === 0) {
      return { kind: "rescan", label: "Re-scan", repoId: failed[0].repo.id, adminOnly: true, memberHint: "An admin needs to run this again" };
    }
    if (!scannedDone && neverRun.length > 0) {
      const repo = neverRun[0].repo;
      const local = neverRun[0].checklist?.execution_mode === "local";
      return {
        kind: local ? "local_command" : "set_up",
        label: local ? "Set up from your own machine" : "Set up",
        repoId: repo.id,
        adminOnly: true,
        memberHint: "An admin needs to set this up",
      };
    }
    if (!scannedDone) {
      return { kind: "none", label: "", adminOnly: false };
    }
    if (!draftedDone) {
      return { kind: "none", label: "", adminOnly: false };
    }
    if (toConfirm > 0 || unanswered > 0) {
      const parts: string[] = [];
      if (toConfirm > 0) parts.push(`${toConfirm} to confirm`);
      if (unanswered > 0) parts.push(`${unanswered} unanswered`);
      return { kind: "review_answers", label: `Review profile answers (${parts.join(", ")})`, adminOnly: false };
    }
    if (profileSignOff.anyPending) {
      return { kind: "sign_profile", label: "Sign the profile", adminOnly: false };
    }
    // Every drafted section that nobody has signed and nobody has been asked to sign.
    const unsignedNoGate = rows.filter((r) => r.status !== "ratified" && !openGates.has(r.id));
    if (unsignedNoGate.length > 0) {
      return { kind: "ask_for_signoff", label: "Ask for sign-off", adminOnly: false };
    }
    const waiting = rows
      .filter((r) => r.status !== "ratified" && openGates.has(r.id))
      .map((r) => {
        const assignee = openGates.get(r.id)?.assigned_to;
        return assignee ? nameFor(assignee) : "nobody yet";
      });
    if (waiting.length > 0) {
      return { kind: "none", label: "", adminOnly: false, waitingOn: Array.from(new Set(waiting)) };
    }
    return { kind: "none", label: "", adminOnly: false };
  })();

  // Whether the viewer may *take* the action is the renderer's branch (VD4's third
  // column) — the derivation only says which action it is and that it is admin-only.
  return { stages, nextAction };
}
