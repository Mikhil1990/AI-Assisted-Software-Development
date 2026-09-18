// The five guided-flow steps, derived (unit U5, ADR 0145 §1, spec phase-b/43 VD1–VD3).
// Supersedes unit U2's four stages (ADR 0134 §1) — §2's "one next action" and §3's
// who-reviews-what still stand and still shape the rules below.
//
// Pure: every input is already-fetched data, nothing here fetches, and no server field
// carries step state — VD1 derives it in the SPA from reads that already exist, and no
// new API field, route or migration was added for it.
//
// The three rules that shape every branch below, all from Review Note 1 (unit U2, still
// binding):
//   - a step is never done from an `auto` answer (an unconfirmed guess),
//   - never from an `observed` baseline section (nobody signed it),
//   - never from an *opened* sign-off (opening a request ratifies nothing, ADR 0035).
//
// VD2/Review Note 6 (unit U5): `blocked` means the step's INPUTS DO NOT EXIST YET —
// never "an earlier step is merely unfinished". `review` is openable while `answer` still
// has open questions, because ADR 0145 accepted a list that reads as a sequence only on
// that condition.
import type { BaselineSectionRow } from "../api";
import type {
  Approval,
  OnboardingChecklist,
  ProfileAnswer,
  ProfileCompleteness,
  RepoConnection,
} from "../types";
import { isInstallUnfinished } from "./Settings/ReposSection";

export type StageKey = "connect" | "read" | "answer" | "review" | "signoff";
export type StageState = "done" | "current" | "todo" | "blocked" | "failed";

export interface Stage {
  key: StageKey;
  label: string;
  state: StageState;
  detail: string;
  /** VD1: a signed section whose text moved on. Never a stage regression (ADR 0039). */
  needsReSigning?: boolean;
  /** ADR 0155: `answer` is done but a critical field was dismissed/"I don't know"-ed —
   *  a warning, never a stage regression (same shape as `needsReSigning`). */
  hasUnresolvedCritical?: boolean;
  /** The one action this step's own body offers — never a second one elsewhere (Review Note 7). */
  action: NextAction;
}

export type ActionKind =
  | "finish_installing"
  | "set_up"
  | "rescan"
  | "sign_profile"
  | "ask_for_signoff"
  | "connect_repo"
  | "retry_checklist"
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
  /**
   * Open `product_questions` rows (unit U3, ADR 0140 §2/§5) — a real input, not derived
   * here. `tasks/03` built the store and `GET /api/products/{id}/questions?status=open`
   * (its result length is the count) — no caller passes one yet (`Product.tsx`,
   * `tasks/05`'s file, is untouched this session), so this still defaults to 0 rather
   * than being faked from other data.
   */
  openQuestionCount?: number;
  /**
   * Per repo id, the rejection from its own `GET …/onboarding` read — `Product.tsx` keeps
   * these since D1 (2026-09-17) instead of discarding them. Still pure: this is
   * already-fetched data like every other input, and nothing here fetches or retries.
   *
   * It exists because a repo whose checklist could not be read used to land in **none**
   * of `succeeded`/`inFlight`/`failed`/`neverRun` — `neverRun` requires `checklist != null`
   * — so the Scanned stage fell through to `current` / "Not read yet" and the next action
   * fell through to `none`: no button, no reason, indefinitely (D5).
   */
  checklistErrors?: Record<string, unknown>;
  /**
   * unit U5 (VD3): "every repository this product declares has been read"
   * (ADR 0139 §4's existing gate on questions) — `Product.tsx` already holds it as
   * `runtimeConfig.repos.all_read`; passed in rather than re-derived here.
   */
  reposAllRead: boolean;
  /** unit U5 (VD3): `answer`'s done rule also needs a redraft to have actually run. */
  lastUnderstoodAt?: string | null;
  /**
   * unit U5 (VD3/VD9): whether the draft is older than the newest answered-or-withdrawn
   * question — `review`'s done rule needs it, but computing it (and showing it) is
   * session C's job (VD9). Defaults to `false` — no caller passes `true` yet, the same
   * shape `openQuestionCount` was introduced in by unit U3 before its first real caller.
   */
  draftStale?: boolean;
}

export interface UnderstandingJourney {
  stages: Stage[];
  /** VD4: the first step neither `done` nor `blocked`; `null` when every step is. */
  openStep: StageKey | null;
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
    if (typeof sectionId !== "string") continue;
    // "Ask again" opens a fresh gate without closing the stale one, so a section can
    // briefly carry more than one pending gate. `list_approvals` orders `created_at DESC`,
    // so the newest one for a section is whichever we see first — never let an older
    // one (a later iteration) overwrite it.
    const existing = out.get(sectionId);
    if (!existing || a.created_at > existing.created_at) out.set(sectionId, a);
  }
  return out;
}

/**
 * ADR 0157 §4: the `auto` proposals that actually keep step 3 open — an auto answer whose
 * field is still in `missing_required`, minus `parts` (its own per-item Confirm in the parts
 * tree owns it, ADR 0142 §2). `ProductQuestions` renders one card per key and `answerWork`
 * counts the same set, so the number in the step header is the number of cards in the step
 * body by construction. A non-required `auto` answer blocks nothing and is in neither.
 */
export function autoProposalKeys(
  completeness: ProfileCompleteness | null,
  answers: ProfileAnswer[],
): string[] {
  const autoKeys = new Set(answers.filter((a) => a.produced_by === "auto").map((a) => a.field_key));
  // A `record_list` reports its gaps per item ("repositories[0].url") — the field is one
  // question either way, so gaps are counted against the field they belong to.
  const missingFields = new Set((completeness?.missing_required ?? []).map((k) => k.split("[")[0]));
  return [...autoKeys].filter((k) => k !== "parts" && missingFields.has(k));
}

/** VD4's Drafted row: how many `auto` guesses await confirming, how many required answers are absent. */
export function answerWork(
  completeness: ProfileCompleteness | null,
  answers: ProfileAnswer[],
): { toConfirm: number; unanswered: number } {
  const autoKeys = new Set(answers.filter((a) => a.produced_by === "auto").map((a) => a.field_key));
  const missing = completeness?.missing_required ?? [];
  const missingFields = new Set(missing.map((k) => k.split("[")[0]));
  let unanswered = 0;
  for (const key of missingFields) if (!autoKeys.has(key)) unanswered += 1;
  return { toConfirm: autoProposalKeys(completeness, answers).length, unanswered };
}

function pluralRepos(n: number): string {
  return n === 1 ? "1 repository" : `${n} repositories`;
}

export function deriveUnderstandingStage(inputs: UnderstandingInputs): UnderstandingJourney {
  const { repos, orgInstallationId, onboarding, completeness, answers, baseline, nameFor } = inputs;
  const approvals = inputs.approvals ?? [];
  const openQuestionCount = inputs.openQuestionCount ?? 0;
  const checklistErrors = inputs.checklistErrors ?? {};
  const reposAllRead = inputs.reposAllRead;
  const lastUnderstoodAt = inputs.lastUnderstoodAt ?? null;
  const draftStale = inputs.draftStale ?? false;

  // --- connect -------------------------------------------------------------
  const unfinished = repos.filter((r) => isInstallUnfinished(r, orgInstallationId));
  const installed = repos.filter((r) => !isInstallUnfinished(r, orgInstallationId));
  const connectedDone = installed.length > 0;

  // --- read ------------------------------------------------------------------
  const checklists = installed.map((r) => ({ repo: r, checklist: onboarding[r.id] }));
  const succeeded = checklists.filter((c) => c.checklist?.status === "succeeded");
  const inFlight = checklists.filter(
    (c) => c.checklist?.status === "queued" || c.checklist?.status === "running",
  );
  const failed = checklists.filter((c) => c.checklist?.status === "failed");
  const neverRun = checklists.filter(
    (c) => c.checklist != null && (c.checklist.status === "not_started" || !c.checklist.status),
  );
  // The fifth bucket (D5): we have no checklist *and* the read that would have given us
  // one failed. Distinct from "not fetched yet", which is the honest first paint and
  // still falls through to `current`.
  const unreadable = checklists.filter((c) => c.checklist == null && checklistErrors[c.repo.id] != null);
  const scannedDone = connectedDone && succeeded.length > 0;

  // --- review ------------------------------------------------------------
  const rows = baseline ?? [];
  const draftedDone = rows.length > 0;
  const reviewDone = draftedDone && !draftStale;

  // --- answer / signoff ---------------------------------------------------
  // unit U3 (ADR 0140 §5): every v3 required fact answered/confirmed by a person, no
  // clarifying question left open, every drafted section signed. No per-category
  // profile sign-off any more (Review Note 7) — answering *is* the person's decision.
  const { toConfirm, unanswered } = answerWork(completeness, answers);
  const answersComplete = (completeness?.missing_required.length ?? 1) === 0;
  const openGates = openSectionGates(approvals);
  const everySectionRatified = rows.length > 0 && rows.every((r) => r.status === "ratified");
  const answerDone =
    reposAllRead && openQuestionCount === 0 && !!lastUnderstoodAt && answersComplete;
  // ADR 0155: `answer` can be `done` and still have a critical field resolved via
  // "I don't know"/dismiss rather than a real value — a warning, never a block.
  const hasUnresolvedCritical = (completeness?.unresolved_critical.length ?? 0) > 0;
  const confirmedDone =
    draftedDone && answersComplete && openQuestionCount === 0 && everySectionRatified;
  const needsReSigning = rows.some((r) => r.has_stale_ratification);

  // --- step states (VD2/VD3, Review Note 6) -------------------------------
  // `blocked` is always about a step's inputs not existing yet — never about an earlier
  // step being merely unfinished. `review` stays openable while `answer` still has open
  // questions (ADR 0145 accepted a list that only *reads* as a sequence).
  const connectState: StageState = connectedDone ? "done" : "todo";
  let readState: StageState = "todo";
  if (!connectedDone) readState = "blocked";
  else if (scannedDone) readState = "done";
  else if (failed.length > 0 && inFlight.length === 0) readState = "failed";
  else if (unreadable.length > 0 && inFlight.length === 0) readState = "failed";
  else readState = "current";
  const answerState: StageState = !reposAllRead ? "blocked" : answerDone ? "done" : "current";
  const reviewState: StageState = !draftedDone ? "blocked" : reviewDone ? "done" : "current";
  const signoffState: StageState = reviewState === "blocked" ? "blocked" : confirmedDone ? "done" : "current";

  // --- one-line details ----------------------------------------------------
  let connectDetail = "No repository connected yet";
  if (connectedDone && unfinished.length > 0) {
    connectDetail = `${pluralRepos(installed.length)} connected · ${unfinished.length} still finishing installing`;
  } else if (connectedDone) {
    connectDetail = `${pluralRepos(installed.length)} connected`;
  } else if (unfinished.length > 0) {
    connectDetail = `${pluralRepos(unfinished.length)} waiting for the install to finish`;
  }

  const unreadableNote =
    unreadable.length > 0 ? `we couldn't check ${pluralRepos(unreadable.length)}` : "";
  let readDetail = unreadableNote || "No repository connected yet";
  if (connectedDone) {
    readDetail = unreadableNote || "Not read yet";
    if (inFlight.length > 0) {
      readDetail = inFlight.some((c) => c.checklist?.status === "queued")
        ? "Waiting to start"
        : "Reading your code…";
    } else if (failed.length > 0 && succeeded.length === 0) {
      readDetail = `Setup failed: ${failed[0].checklist?.error ?? "no reason recorded"}`;
    } else if (installed.length > 0 && succeeded.length > 0) {
      readDetail = `${succeeded.length} of ${installed.length} repositories read`;
      if (failed.length > 0) readDetail += ` · ${failed.length} failed`;
    }
    if (unreadableNote && readDetail !== unreadableNote) readDetail += ` · ${unreadableNote}`;
  }

  let answerDetail = "No repository is read yet";
  if (reposAllRead) {
    const parts: string[] = [];
    if (unanswered > 0) parts.push(`${unanswered} unanswered`);
    if (toConfirm > 0) parts.push(`${toConfirm} to confirm`);
    if (openQuestionCount > 0) parts.push(`${openQuestionCount} question${openQuestionCount === 1 ? "" : "s"}`);
    answerDetail = answerDone
      ? "Answered"
      : parts.length > 0
        ? `Answer questions: ${parts.join(", ")}`
        : "Waiting for your first understanding run";
  }

  let reviewDetail = "Nothing drafted yet";
  if (draftedDone) {
    reviewDetail = reviewDone
      ? `${rows.length} section${rows.length === 1 ? "" : "s"} drafted`
      : "Your draft is older than your answers";
  }

  let signoffDetail = "Nothing to sign off yet";
  if (reviewState !== "blocked") {
    if (confirmedDone) {
      signoffDetail = needsReSigning ? "Signed — one section has changed since" : "Signed by your team";
    } else if (!everySectionRatified) {
      const unsignedNoGate = rows.filter((r) => r.status !== "ratified" && !openGates.has(r.id));
      if (unsignedNoGate.length > 0) {
        signoffDetail = "Ready to ask for sign-off";
      } else {
        const waiting = rows
          .filter((r) => r.status !== "ratified" && openGates.has(r.id))
          .map((r) => {
            const assignee = openGates.get(r.id)?.assigned_to;
            return assignee ? nameFor(assignee) : "nobody yet";
          });
        signoffDetail =
          waiting.length > 0
            ? `Waiting for sign-off by ${Array.from(new Set(waiting)).join(", ")}`
            : "Nothing to sign off yet";
      }
    } else {
      signoffDetail = "Answer the open questions first";
    }
  }

  // --- per-step actions (VD4's step bodies, Review Note 7: one control each) -----
  const connectAction: NextAction = ((): NextAction => {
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
    return { kind: "none", label: "", adminOnly: false };
  })();

  const readAction: NextAction = ((): NextAction => {
    if (!connectedDone || inFlight.length > 0) return { kind: "none", label: "", adminOnly: false };
    if (failed.length > 0 && succeeded.length === 0) {
      return { kind: "rescan", label: "Re-scan", repoId: failed[0].repo.id, adminOnly: true, memberHint: "An admin needs to run this again" };
    }
    if (!scannedDone && neverRun.length > 0) {
      const repo = neverRun[0].repo;
      return {
        kind: "set_up",
        label: "Set up",
        repoId: repo.id,
        adminOnly: true,
        memberHint: "An admin needs to set this up",
      };
    }
    // D5: last before the silent fall-through, so a real state always wins — this only
    // catches the repos whose state we genuinely do not know.
    if (!scannedDone && unreadable.length > 0) {
      return { kind: "retry_checklist", label: "Try again", adminOnly: false };
    }
    return { kind: "none", label: "", adminOnly: false };
  })();

  // ADR 0157 §4: `answer` has no action of its own. `StepList` excludes it from
  // `StepAction` for the same reason it excludes `signoff` — the step body owns every
  // control, and `ProductQuestions` (proposal cards, question cards, Re-run) is that body.
  // The label this used to compute duplicated `answerDetail` below word for word.
  const answerAction: NextAction = { kind: "none", label: "", adminOnly: false };

  // Session C builds the note box (VD6); this step has no action of its own yet.
  const reviewAction: NextAction = { kind: "none", label: "", adminOnly: false };

  const signoffAction: NextAction = ((): NextAction => {
    if (reviewState === "blocked") return { kind: "none", label: "", adminOnly: false };
    if (everySectionRatified) return { kind: "none", label: "", adminOnly: false };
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

  const stages: Stage[] = [
    { key: "connect", label: "Connect your repositories", state: connectState, detail: connectDetail, action: connectAction },
    { key: "read", label: "Read the code", state: readState, detail: readDetail, action: readAction },
    {
      key: "answer",
      label: "Answer our questions",
      state: answerState,
      detail: answerDetail,
      action: answerAction,
      hasUnresolvedCritical: answerDone && hasUnresolvedCritical,
    },
    { key: "review", label: "Review what we drafted", state: reviewState, detail: reviewDetail, action: reviewAction },
    {
      key: "signoff",
      label: "Sign it off",
      state: signoffState,
      detail: signoffDetail,
      action: signoffAction,
      needsReSigning: confirmedDone && needsReSigning,
    },
  ];

  // VD4: the open step is the first neither `done` nor `blocked` — a step's own action,
  // if any, renders inside its body (the renderer's branch on who may take it, VD4's
  // third column; the derivation only says which action it is and that it is admin-only).
  const openStep = stages.find((s) => s.state !== "done" && s.state !== "blocked")?.key ?? null;

  return { stages, openStep };
}
