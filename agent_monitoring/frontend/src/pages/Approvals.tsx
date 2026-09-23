import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  ExternalLink,
  Flame,
  FileWarning,
  GitPullRequest,
  History,
  Info,
  Inbox as InboxIcon,
  ShieldQuestion,
  UserRound,
  X,
  XCircle,
} from "lucide-react";
import {
  ensureOrgProductProfile,
  fetchApprovals,
  fetchDossier,
  fetchOrgMembers,
  fetchProductBaselineSection,
  raiseUrgency,
} from "../api";
import type { BaselineSectionDetail } from "../api";
import { gateAssigneeIsSubstitute } from "./product/sections";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import DecisionActions from "../components/DecisionActions";
import Markdown from "../components/Markdown";
import UnifiedDiff from "../components/UnifiedDiff";
import SectionDelta from "../components/SectionDelta";
import RecommendationsBlock from "../components/RecommendationsBlock";
import { CopyBlock } from "../components/ConnectCloud/CopyBlock";
import { Clamped, RawJson, Reveal, SubHeading, SummaryTiles } from "../components/card-parts";
import { Badge } from "@/components/ui/badge";
import { Button as UiButton } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { useToast } from "../components/Toast";
import { formatDateTime, relativeTime } from "../format";
import { useIdentity } from "../identity";
import { memberName, memberNameForEmail, membersById } from "../members";
import { WORK_KINDS } from "../components/RaiseRequestModal";
import { requestPath } from "../requestLinks";
import {
  AGE_BAND_LABEL,
  AGENT_OPTIONS,
  ARC42_SECTION_LABEL,
  APPROVAL_TITLE,
  APPROVAL_TITLE_DEFAULT,
  CLOUD_CHANGE,
  DECISION,
  DEPENDENCY_EVIDENCE_LABEL,
  FEATURE_BRIEF,
  humaniseKey,
  PACKET_CONTENTS,
  PLANNING_QUESTION_TITLE_BY_STAGE,
  personaLabel,
  SECTION_RATIFICATION,
  TEST_PLAN,
  UI_REVIEW,
  PLAN_READY,
} from "../copy";
import type { Approval, CloudChangePayload, Dossier, FeatureBriefLogEntry, OrgMember, UiReviewEvidence } from "../types";

// Colour bands for queue age (phase-b/27 / unit S5, ADR 0035 amendment). A display
// concern — the API returns `age_days`, the SPA maps it. Thresholds are tunable here
// without an ADR or a migration. ADR 0035's "eleven days" example sits inside `stalled`.
function ageBand(days: number): { label: string; tone: "danger" | "warning" | "success" } {
  if (days >= 7) return { label: AGE_BAND_LABEL.stalled, tone: "danger" };
  if (days >= 3) return { label: AGE_BAND_LABEL.aging, tone: "warning" };
  return { label: AGE_BAND_LABEL.fresh, tone: "success" };
}

// The primary verb says what approving *does* for each gate type. The old chain fell
// through to "Approve & merge" for every type it did not name — so a section sign-off,
// a profile sign-off and a standing-rule proposal all offered to merge something.
const APPROVE_LABEL: Record<string, string> = {
  code_correction_patch: "Approve & apply",
  feature_spec_build: PLAN_READY.approveLabel,
  drift_check: "That's fine",
  planning_question: "Send answers & continue",
  security_review: "Approve — the rules hold",
  ui_review: "Approve — this looks right",
  cloud_change: CLOUD_CHANGE.approveLabel,
  feature_build_pr: "Approve & merge",
  section_ratification: "Sign off",
  profile_ratification: "Sign off",
  policy_guardrail: "Make it a rule",
};

const RESOLVED_LABEL: Record<string, { label: string; tone: "success" | "danger" | "neutral" }> = {
  approve: { label: "Approved", tone: "success" },
  approve_with_conditions: { label: "Approved with a note", tone: "success" },
  reject: { label: "Sent back", tone: "danger" },
  kill: { label: "Closed", tone: "neutral" },
  recycle: { label: "Re-run", tone: "neutral" },
  hold: { label: "On hold", tone: "neutral" },
  // ADR 0168: the system withdrew a sign-off request whose section was redrafted.
  stale: { label: "Out of date", tone: "neutral" },
};
// A resolved card never prints the wire enum, whatever the server wrote.
const RESOLVED_FALLBACK = { label: "Closed", tone: "neutral" as const };

// Cloud-change risk as a word with its colour, never the colour alone (ADR 0145).
const RISK_TONE: Record<string, "success" | "warning" | "danger"> = {
  low: "success",
  medium: "warning",
  high: "danger",
};

// What the `?type=` filter chip calls a type. Anything unnamed falls back to its
// humanised key.
const APPROVAL_TYPE_NAME: Record<string, string> = {
  profile_ratification: "product description",
  section_ratification: "write-up sign-off",
  feature_spec_build: "plan",
  cloud_change: "cloud change",
  code_correction_patch: "code fix",
};

const STATUS_TABS = [
  { value: "pending", label: "Pending" },
  { value: "", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

// One line every Inbox card opens with: which request this is and where it is decided. The
// heading is the request's own (read fresh by the server), never a copy from `patch_data`.
function RequestLine({
  approval,
  members,
  orgId,
  unreadable,
}: {
  approval: Approval;
  members: Map<string, OrgMember>;
  orgId: string | undefined;
  unreadable: boolean;
}) {
  const request = approval.request;
  if (!request) {
    return <p className="m-0 text-xs text-muted">Not tied to a request</p>;
  }
  const kind = WORK_KINDS.find((k) => k.value === request.kind)?.label;
  return (
    <div className="flex flex-col gap-0.5 rounded-sm bg-surface-sunken px-3 py-2">
      <p className="m-0 text-sm font-medium text-fg">
        <Link to={requestPath(orgId, request.dossier_id)}>{request.heading}</Link>
      </p>
      <p className="m-0 text-xs text-muted">
        {kind ?? "Request"}
        {request.requested_by && <> · Raised by {memberNameForEmail(members, request.requested_by)}</>}
      </p>
      {unreadable && (
        <p className="m-0 text-xs text-warning">Summary unavailable — open the request.</p>
      )}
    </div>
  );
}

// unit U15 (ADR 0195 §1, ADR 0196 §2): the "what happened so far" log — one shared
// component, used identically by `Dossier.tsx`'s section/decision cards and this file's
// `ApprovalCard` (Inbox and request-page alike, ADR 0113 §4: no persona branch here).
// Display only: nothing here is a control, and a degraded read still renders every entry
// it could read plus one honest notice, never an empty silent box (ADR 0187 §3).
const LOG_ORIGIN_LABEL: Record<FeatureBriefLogEntry["origin"], string> = {
  brief: "Planning",
  learning: "Earlier decision",
  approval: "Gate resolved",
  notice: "Note",
};

export function FeatureBriefLogView({ entries }: { entries: FeatureBriefLogEntry[] | undefined }) {
  const rows = (entries ?? []).filter((e) => e.origin !== "notice");
  const notice = (entries ?? []).find((e) => e.origin === "notice");
  if (rows.length === 0 && !notice) return null;
  return (
    <section className="flex flex-col gap-1.5 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <SubHeading>{FEATURE_BRIEF.logHeading}</SubHeading>
      {notice && <p className="m-0 text-xs text-warning">{notice.text}</p>}
      {rows.length === 0 ? (
        <p className="m-0 text-sm text-muted">{FEATURE_BRIEF.logEmpty}</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {rows.map((e, i) => (
            <li key={i} className="flex flex-col gap-0.5">
              <div className="flex flex-wrap items-center gap-x-2 text-xs text-faint">
                <span className="font-medium text-muted">{LOG_ORIGIN_LABEL[e.origin]}</span>
                {e.gate && (
                  <>
                    <span aria-hidden>·</span>
                    <span>{humaniseKey(e.gate)}</span>
                  </>
                )}
                {e.at && (
                  <>
                    <span aria-hidden>·</span>
                    <span>{formatDateTime(e.at)}</span>
                  </>
                )}
              </div>
              <p className="m-0 whitespace-pre-wrap text-sm text-fg">{e.text}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function ApprovalCard({
  approval,
  onResolved,
  members,
  productId,
  productIdFailed,
  mode = "inbox",
  canDecide = true,
}: {
  approval: Approval;
  onResolved: () => void;
  members: Map<string, OrgMember>;
  productId: string | null;
  productIdFailed: boolean;
  // "inbox": a request-bound gate shows what is asked and links to the request, which is
  // where it is decided. "page": the request page's own decision list — full controls.
  mode?: "inbox" | "page";
  canDecide?: boolean;
}) {
  const toast = useToast();

  const age = approval.age_days ?? 0;
  const band = ageBand(age);
  const identity = useIdentity();
  // Rendered wherever a gate names its signer. `assigned_to` is a user id; showing it
  // raw put "assigned to a3f8-…" on the card.
  const assignee = approval.assigned_to
    ? memberName(members.get(approval.assigned_to), approval.assigned_to)
    : null;

  // Offered from the decision bar's ⋯ menu; a failure is shown there, beside the box.
  async function handleRaiseUrgency(reason: string) {
    await raiseUrgency(approval.id, reason);
    toast("Marked as urgent", "info");
    onResolved();
  }

  const isPatch = approval.type === "code_correction_patch";
  const isFeatureSpecBuild = approval.type === "feature_spec_build";
  const isSectionRatification = approval.type === "section_ratification";
  const isSeamChange = approval.type === "seam_change";
  const isDriftCheck = approval.type === "drift_check";
  // unit D17 (ADR 0109 §1): a section-less persona gate, `ux_intent`'s shape — the
  // Security / Compliance sign-off on the feature's non-negotiable constraints.
  const isSecurityReview = approval.type === "security_review";
  // unit D17 (ADR 0109 §3/§4): the UX Designer's sign-off on the diff a Feature Build
  // actually produced. Opened at build time (not level-1); approving it CREATES the
  // `feature_build_pr` merge gate, rejecting leaves the PR draft.
  const isUiReview = approval.type === "ui_review";
  // unit S7 (ADR 0113, spec phase-b/37 `tasks/02`, VD5): the SRE / Ops sanction gate on a
  // Track C `ChangeProposal`. The card renders `patch_data` exactly as stored — no
  // per-resource inference, that is unit R18.
  const isCloudChange = approval.type === "cloud_change";
  // gap G4b (ADR 0136 §2, spec phase-d/29 tasks/03): a `test_coverage` gate carries its
  // own dossier's Feature Build test-run evidence in `patch_data`, attached when the gate
  // opened. Same shape as the D4 reliability attach below — evidence beside what you are
  // signing, never merged into it (ADR 0073). A gate with no matched build run has no
  // `build_evidence` key at all, and renders no panel.
  const isTestCoverage = approval.type === "test_coverage";
  // Spec phase-b/54 (ADR 0182) + ADR 0113: a level-1 gate opens with every request, so the
  // Inbox must show what is being signed. It is read-only here — the decision (personas,
  // repos, kind) is made on the dossier page, where the whole scope card lives.
  const isLevel1 = approval.type === "level_1_decision";
  let level1: {
    dispatch?: {
      request_text?: string | null;
      work_kind?: string | null;
      requested_by?: string | null;
      required_personas?: { proposed?: { persona: string; reason: string }[]; suggestion_error?: string | null };
      note?: string | null;
      blocks?: { block_key: string; name?: string | null; purpose?: string | null }[];
      seams?: {
        seam_key: string;
        contract_kind?: string | null;
        identifier?: string | null;
        consumers_state?: string | null;
        consumers_message?: string | null;
      }[];
      repos?: string[];
    };
  } = {};
  if (isLevel1 && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      level1 = { dispatch: data.dispatch };
    } catch {
      // unreadable payload — the request line says so and still links
    }
  }
  // unit U15 (ADR 0194 §1, ADR 0195 §1, ADR 0196 §2/§3): the brief, its sources'
  // staleness (level-1 only), and the composed "what happened so far" log (every
  // request-bound gate) all ride the dossier the approval already names — one fetch,
  // the same shape `Dossier.tsx` makes. Kept on `level1DossierId`/`level1Dossier` (not
  // renamed) to keep this diff to the fetch's scope, not its name. Inbox-only: the
  // request page already holds this same dossier and passes its own `feature_brief_log`
  // down instead (`RequestDecisions` in `Dossier.tsx`) — fetching it again here in
  // "page" mode would be the second copy Review Note 3 forbids.
  const level1DossierId = mode === "inbox" ? approval.request?.dossier_id ?? null : null;
  const [level1Dossier, setLevel1Dossier] = useState<Dossier | null>(null);
  useEffect(() => {
    if (!level1DossierId) return;
    let cancelled = false;
    fetchDossier(level1DossierId)
      .then((d) => {
        if (!cancelled) setLevel1Dossier(d);
      })
      .catch(() => {
        // unreadable — the card falls back to the honest "brief appears once…" empty state
      });
    return () => {
      cancelled = true;
    };
  }, [level1DossierId]);
  const requestBound = mode === "inbox" && !!approval.request;
  let payloadUnreadable = false;
  if (approval.patch_data) {
    try {
      JSON.parse(approval.patch_data);
    } catch {
      payloadUnreadable = true;
    }
  }
  let buildEvidence: {
    run_id?: string;
    status?: string;
    pr_number?: number;
    report?: string;
  } | null = null;
  // unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, or its failure marker —
  // a second key beside build_evidence on the same patch_data, never a second gate.
  let testPlan: {
    packet_id?: string;
    status?: string;
    produced_by?: string;
    cases?: { name?: string; description?: string; source?: string }[];
    coverage_notes?: string | null;
    plain_summary?: string | null;
    test_plan_error?: string;
  } | null = null;
  if (isTestCoverage && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      buildEvidence = data.build_evidence ?? null;
      testPlan = data.test_plan ?? null;
    } catch {
      // patch_data wasn't valid JSON — render no evidence panel rather than crash
    }
  }
  let attachedReliabilityNarrative = "";
  // unit S7 (ADR 0113 §5/VD8): the fields `create_section_ratification_approval` writes
  // (agent_monitoring/db_sqlite.py:478) — which section, which version this gate opened
  // against. (It also records whether it supersedes an earlier ratification; that once
  // hid the text behind a "technical detail" disclosure, and no longer changes the card.)
  let ratificationArc42Section = "";
  let ratificationTargetVersion: number | null = null;
  if (isSectionRatification && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      attachedReliabilityNarrative = data.audit_report_narrative ?? "";
      ratificationArc42Section = data.arc42_section ?? "";
      ratificationTargetVersion = typeof data.target_version === "number" ? data.target_version : null;
    } catch {
      // patch_data wasn't valid JSON — leave the attached-evidence panel empty
    }
  }
  const [sectionDetail, setSectionDetail] = useState<BaselineSectionDetail | null>(null);
  const [sectionTextError, setSectionTextError] = useState(false);
  useEffect(() => {
    if (!isSectionRatification || !productId || !ratificationArc42Section) return;
    let cancelled = false;
    setSectionDetail(null);
    setSectionTextError(false);
    fetchProductBaselineSection(productId, ratificationArc42Section)
      .then((detail) => {
        if (!cancelled) setSectionDetail(detail);
      })
      .catch(() => {
        if (!cancelled) setSectionTextError(true);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSectionRatification, productId, ratificationArc42Section, approval.id]);
  // The section could not be read (product id or text). The server is still the real check,
  // so signing stays open and the card says so (ADR 0110 §3).
  const sectionLoadFailed = sectionTextError || productIdFailed;
  // Approve stays hidden until the version check has settled, so it never shows and then
  // vanishes on a request whose section has moved on.
  const ratificationCheckPending =
    isSectionRatification &&
    !approval.resolved_at &&
    ratificationTargetVersion != null &&
    !!ratificationArc42Section &&
    sectionDetail == null &&
    !sectionLoadFailed;
  const ratificationVersionMismatch =
    isSectionRatification &&
    sectionDetail != null &&
    ratificationTargetVersion != null &&
    sectionDetail.version !== ratificationTargetVersion;

  let patch = "";
  let explanation = "";
  if (isPatch && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      patch = data.patch ?? "";
      explanation = data.explanation ?? "";
    } catch {
      // patch_data wasn't valid JSON — leave the diff viewer empty rather than crash
    }
  }

  let seamChange: {
    seam_key?: string;
    consumers_state?: string;
    consumers_message?: string | null;
    breaks_existing_callers?: boolean;
    proposed_change?: unknown;
    consumers?: { consumer_block_key: string; evidence: string }[];
    notified_connections?: string[];
    notification_incomplete?: boolean;
    landed?: boolean;
  } | null = null;
  if (isSeamChange && approval.patch_data) {
    try {
      seamChange = JSON.parse(approval.patch_data);
    } catch {
      // patch_data wasn't valid JSON — leave the shared-part panel empty rather than crash
    }
  }

  let driftCheck: {
    arc42_section?: string;
    predicted?: { target_type: string; target_key: string }[];
    actual?: { target_type: string; target_key: string }[];
    classification?: string | null;
  } | null = null;
  if (isDriftCheck && approval.patch_data) {
    try {
      driftCheck = JSON.parse(approval.patch_data);
    } catch {
      // patch_data wasn't valid JSON — leave the drift panel empty rather than crash
    }
  }

  // unit D16 (ADR 0108 §3/§6, VD5/VD8): the clarifying-question thread. `patch_data`
  // carries the questions for this one persona, which round it is, and — once resolved —
  // the answers in the same order.
  // unit A7 (ADR 0114 §4, VD9): `options` is additive and optional — a legacy question
  // (no option lines in the model's response) carries no `options` key at all.
  // unit U16 (ADR 0197 §6, VD7): the thread is now data-driven, not type-keyed — any
  // approval whose `patch_data.questions` is a non-empty array carries the thread. `stage`
  // names the producing stage (`plan`/`level-2`); a row with no `stage` key (legacy) reads
  // as `plan`, matching the backend's own default (agent_monitoring/plan_submissions.py).
  let pqQuestions: {
    question: string;
    persona?: string | null;
    options?: { text: string; recommended: boolean }[];
  }[] = [];
  let pqRound = 1;
  let pqAnswers: string[] = [];
  let pqStage = "plan";
  if (approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      pqQuestions = Array.isArray(data.questions) ? data.questions : [];
      pqRound = typeof data.round === "number" ? data.round : 1;
      pqAnswers = Array.isArray(data.answers) ? data.answers : [];
      pqStage = typeof data.stage === "string" ? data.stage : "plan";
    } catch {
      // patch_data wasn't valid JSON — leave the thread empty rather than crash
    }
  }
  const hasQuestionThread = pqQuestions.length > 0;
  const [answerDraft, setAnswerDraft] = useState<string[]>(() => pqQuestions.map(() => ""));

  let uiReviewPaths: string[] = [];
  // unit D17 Stage A (ADR 0110 §2): `ui_evidence` is ATTACHED beside `matched_paths`,
  // never instead of it. A row written before Stage A has no such key and the card falls
  // back to the paths, which is why this stays optional rather than becoming required.
  let uiEvidence: UiReviewEvidence | null = null;
  if (isUiReview && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      uiReviewPaths = Array.isArray(data.matched_paths) ? data.matched_paths : [];
      uiEvidence = data.ui_evidence ?? null;
    } catch {
      // patch_data wasn't valid JSON — leave the matched-paths list empty rather than crash
    }
  }
  const uiScreens = uiEvidence && !uiEvidence.capture_failed ? uiEvidence.screens ?? [] : [];
  const uiTextChanges = uiEvidence && !uiEvidence.capture_failed ? uiEvidence.text_changes ?? [] : [];

  let specMarkdown = "";
  let taskFileContent = "";
  let requestSummary = "";
  let repoRoot = "";
  // unit A7 (ADR 0114 §1/§2/§4, VD1/VD7/VD10): `undefined` (not "") when the agent
  // produced none — the absence is stated plainly (below), never silently blank.
  let plainSummary: string | undefined;
  let alternativesConsidered: { alternative: string; why_not: string }[] = [];
  // unit U13 (ADR 0190 §3): the decision ledger, shown above the Mark ready control; absent on legacy plans.
  let decisionsVerified: Record<string, string>[] = [];
  let decisionsRequired: Record<string, string>[] = [];
  if (isFeatureSpecBuild && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      specMarkdown = data.spec_markdown ?? "";
      taskFileContent = data.task_file_content ?? "";
      requestSummary = data.request_summary ?? "";
      repoRoot = data.repo_root ?? "";
      plainSummary = typeof data.plain_summary === "string" ? data.plain_summary : undefined;
      alternativesConsidered = Array.isArray(data.alternatives_considered)
        ? data.alternatives_considered
        : [];
      decisionsVerified = Array.isArray(data.decisions_verified) ? data.decisions_verified : [];
      decisionsRequired = Array.isArray(data.decisions_required) ? data.decisions_required : [];
    } catch {
      // patch_data wasn't valid JSON — leave the spec viewer empty rather than crash
    }
  }

  let cloudChange: CloudChangePayload | null = null;
  if (isCloudChange && approval.patch_data) {
    try {
      cloudChange = JSON.parse(approval.patch_data);
    } catch {
      // patch_data wasn't valid JSON — leave the proposal panel empty rather than crash
    }
  }


  const title = hasQuestionThread
    ? PLANNING_QUESTION_TITLE_BY_STAGE[pqStage] ?? PLANNING_QUESTION_TITLE_BY_STAGE.plan
    : APPROVAL_TITLE[approval.type] ?? APPROVAL_TITLE_DEFAULT;
  const icon = isPatch
    ? <FileWarning size={15} />
    : isFeatureSpecBuild || isSeamChange || isDriftCheck || hasQuestionThread || isSecurityReview || isCloudChange
      ? <ShieldQuestion size={15} />
      : <GitPullRequest size={15} />;

  const resolved = approval.resolved_at ? (RESOLVED_LABEL[approval.decision ?? ""] ?? RESOLVED_FALLBACK) : null;
  const sectionName = ARC42_SECTION_LABEL[ratificationArc42Section] ?? humaniseKey(ratificationArc42Section);
  // unit U2 (ADR 0134 VD7): a sign-off whose persona slot is empty lands on the earliest
  // admin as a stand-in — said plainly, never silently, and only when the server recorded
  // it (`assignee_is_substitute`): a slot holder is never called a stand-in. A cloud change
  // carries the same flag.
  const standingIn =
    (isSectionRatification && gateAssigneeIsSubstitute(approval) === true) ||
    (isCloudChange && cloudChange?.assignee_is_substitute === true);
  const standingInFor = approval.persona ? personaLabel(approval.persona).toLowerCase() : "assigned";

  // Small parts reused by several bodies below.
  const blockBox = "rounded-md border border-border bg-surface-sunken px-4 py-3";
  const plainList = "m-0 flex list-disc flex-col gap-1 pl-5 text-sm text-fg";

  return (
    <article
      id={`run-${approval.run_id}`}
      className="approval-card mb-4 rounded-lg border border-border bg-surface shadow-1"
    >
      <header className="flex flex-wrap items-start gap-3 px-5 pb-3 pt-4">
        <span className="hidden size-8 shrink-0 place-items-center rounded-sm bg-accent-soft text-accent-fg sm:grid" aria-hidden>
          {icon}
        </span>
        <div className="min-w-0 flex-1 basis-56">
          <h3 className="m-0 flex items-center gap-1.5 text-md font-semibold leading-tight text-fg">
            {title}
            {isFeatureSpecBuild && (
              <Tooltip content={PLAN_READY.explainer}>
                <span tabIndex={0} className="inline-flex cursor-help text-faint" aria-label={PLAN_READY.explainer}>
                  <Info className="size-3.5" aria-hidden />
                </span>
              </Tooltip>
            )}
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-muted">
            {approval.persona && <span>For {personaLabel(approval.persona)}</span>}
            {assignee ? (
              <>
                <span aria-hidden>·</span>
                <span>
                  {assignee}
                  {standingIn && (
                    <Tooltip
                      content={`Nobody holds the ${standingInFor} role yet, so an admin signs in their place.`}
                    >
                      <span tabIndex={0} className="ml-1 cursor-help underline decoration-dotted underline-offset-2">
                        standing in
                      </span>
                    </Tooltip>
                  )}
                </span>
              </>
            ) : (
              !approval.resolved_at && (
                <>
                  <span aria-hidden>·</span>
                  <Tooltip content="Nobody is assigned yet, so an org admin can decide instead.">
                    <span tabIndex={0} className="cursor-help underline decoration-dotted underline-offset-2">
                      unassigned
                    </span>
                  </Tooltip>
                </>
              )
            )}
            <span aria-hidden>·</span>
            <span>{relativeTime(approval.created_at)}</span>
            {/* An approval whose subject is a row rather than a run has `run_id` NULL —
                every `profile_ratification` and `section_ratification`. Reading `.slice`
                off that null once threw out of the card and blanked the whole Inbox. */}
            {approval.run_id && (
              <>
                <span aria-hidden>·</span>
                <Link className="font-mono text-[11.5px] text-faint hover:text-accent-fg" to={`/orgs/${identity.org_id}/runs/${approval.run_id}`} title={approval.run_id}>
                  View run
                </Link>
              </>
            )}
            {approval.pr_url && (
              <>
                <span aria-hidden>·</span>
                <a href={approval.pr_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5">
                  View pull request
                  <ExternalLink className="size-3" aria-hidden />
                </a>
              </>
            )}
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-1.5">
          {approval.urgency_raised_by && (
            <Badge tone="danger">
              <Flame aria-hidden />
              Urgent
            </Badge>
          )}
          {hasQuestionThread && pqRound > 1 && <Badge tone="neutral">Round {pqRound}</Badge>}
          {!approval.resolved_at && approval.decision === "hold" && (
            <Badge tone="neutral">On hold</Badge>
          )}
          {!approval.resolved_at && <Badge tone={band.tone}>{band.label}</Badge>}
          {resolved && <Badge tone={resolved.tone}>{resolved.label}</Badge>}
        </div>
      </header>

      <div className="flex flex-col gap-4 px-5 pb-4">
      {mode === "inbox" && (
        <RequestLine approval={approval} members={members} orgId={identity.org_id} unreadable={payloadUnreadable} />
      )}
      {approval.decision === "stale" && approval.reason && (
        // ADR 0168: say why the system closed it — the reason names both versions.
        <p className="m-0 text-sm text-muted">{approval.reason}</p>
      )}
      {approval.urgency_raised_by && (
        <p className="m-0 flex items-start gap-2 rounded-sm bg-danger-soft px-3 py-2 text-sm text-fg">
          <Flame className="mt-0.5 size-3.5 shrink-0 text-danger" aria-hidden />
          <span>
            {approval.urgency_reason}
            <span className="text-muted">
              {" "}— {approval.urgency_raised_by}
              {approval.urgency_raised_at ? `, ${formatDateTime(approval.urgency_raised_at)}` : ""}
            </span>
          </span>
        </p>
      )}

      {approval.stale ? (
        <p className="m-0 flex items-start gap-2 rounded-sm bg-warning-soft px-3 py-2 text-sm text-fg">
          <History className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
          <span>
            <strong>Out of date:</strong> the section changed after this was signed, and a fresh
            sign-off is open.
          </span>
        </p>
      ) : null}

      {isTestCoverage && buildEvidence && (
        // gap G4b (ADR 0136 §2/§3): the Feature Build run behind this sign-off — evidence
        // beside what is signed, never merged into it (ADR 0073).
        <Reveal label={`Build report — PR #${buildEvidence.pr_number ?? "?"}, ${buildEvidence.status ?? "unknown"}`}>
          {buildEvidence.report ? (
            <Markdown>{buildEvidence.report}</Markdown>
          ) : (
            <span className="text-muted">The build run recorded no report text.</span>
          )}
        </Reveal>
      )}

      {/* unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, rendered verbatim —
          or, on a failed draft, the visible marker. Never a persona-keyed branch (ADR
          0113 §4's one-card rule) — every signer sees the same panel. */}
      {isTestCoverage && testPlan?.test_plan_error && (
        <p className="m-0 flex items-start gap-2 rounded-sm bg-warning-soft px-3 py-2 text-sm text-fg">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
          <span>
            <strong>{TEST_PLAN.errorPrefix}</strong> {testPlan.test_plan_error}
            <br />
            {TEST_PLAN.errorNote}
          </span>
        </p>
      )}
      {isTestCoverage && testPlan && !testPlan.test_plan_error && (
        <Reveal label={TEST_PLAN.panelLabel}>
          {testPlan.plain_summary && <p className="m-0 mb-2 text-sm">{testPlan.plain_summary}</p>}
          {testPlan.coverage_notes && (
            <p className="m-0 mb-2 text-sm">
              <strong>{TEST_PLAN.coverageNotesLabel}:</strong> {testPlan.coverage_notes}
            </p>
          )}
          {testPlan.cases && testPlan.cases.length > 0 && (
            <div className="text-sm">
              <strong>{TEST_PLAN.casesLabel}</strong>
              <ul className="m-0 mt-1 list-disc pl-5">
                {testPlan.cases.map((c, i) => (
                  <li key={i}>
                    <strong>{c.name}</strong>
                    {c.description ? ` — ${c.description}` : ""}
                    {c.source ? (
                      <span className="text-muted">
                        {" "}
                        ({TEST_PLAN.caseSourceLabel}: {c.source})
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Reveal>
      )}
      {isTestCoverage && !testPlan && (
        <p className="m-0 text-sm text-muted">{TEST_PLAN.noneYet}</p>
      )}

      {/* unit S7 (ADR 0113 §5/VD8): the artifact this card asks a person to sign, shown
          first. It is rendered even when the section has moved on since the request was
          opened — the reader still sees what the section says now; only the approve verbs
          are withdrawn (below), because the server would refuse them. */}
      {isSectionRatification && sectionLoadFailed && (
        <p className="m-0 text-sm text-muted">{SECTION_RATIFICATION.loadFailed}</p>
      )}
      {isSectionRatification && !sectionLoadFailed && sectionDetail && (
        <section className="flex flex-col gap-2">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <h4 className="m-0 text-sm font-semibold text-fg">{sectionName}</h4>
            <span className="text-xs text-faint">updated {relativeTime(sectionDetail.updated_at)}</span>
          </div>
          <div className={blockBox}>
            <Clamped>
              <Markdown>{sectionDetail.text}</Markdown>
            </Clamped>
          </div>
        </section>
      )}

      {isSectionRatification && <SectionDelta approvalId={approval.id} />}

      {isSectionRatification && attachedReliabilityNarrative && (
        // unit D4 (ADR 0073): evidence attaches, it never merges into the section text.
        <Reveal label="Reliability summary from the ops team (not part of what you sign)">
          <Markdown>{attachedReliabilityNarrative}</Markdown>
        </Reveal>
      )}

      {explanation && <p className="m-0 text-sm leading-relaxed text-fg">{explanation}</p>}
      {patch && <UnifiedDiff diff={patch} />}

      {isFeatureSpecBuild && (
        <div className="flex flex-col gap-3">
          {/* unit A7 (ADR 0114 §1/§2/§3, VD1/VD6/VD7): the summary leads. */}
          {plainSummary ? (
            <div className="text-sm leading-relaxed text-fg [&_p]:my-1.5 [&>*:first-child]:mt-0">
              <Markdown>{plainSummary}</Markdown>
            </div>
          ) : (
            <p className="m-0 text-sm text-muted">{PACKET_CONTENTS.noSummaryProduced}</p>
          )}
          {requestSummary && (
            <p className="m-0 text-sm text-muted">
              <span className="font-medium text-fg">Asked for:</span> {requestSummary}
            </p>
          )}
          {specMarkdown && (
            <section className="flex flex-col gap-2">
              <SubHeading>The plan</SubHeading>
              <div className={blockBox}>
                <Clamped>
                  <Markdown>{specMarkdown}</Markdown>
                </Clamped>
              </div>
            </section>
          )}
          {[
            [PACKET_CONTENTS.decisionsVerifiedLabel, decisionsVerified],
            [PACKET_CONTENTS.decisionsRequiredLabel, decisionsRequired],
          ].map(([label, rows]) =>
            (rows as Record<string, string>[]).length > 0 ? (
              <section key={label as string} className="flex flex-col gap-1">
                <SubHeading>{label as string}</SubHeading>
                <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-sm text-fg">
                  {(rows as Record<string, string>[]).map((r, i) => (
                    <li key={i}>
                      {Object.entries(r)
                        .map(([k, v]) => `${humaniseKey(k)}: ${v}`)
                        .join(" · ")}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null,
          )}
          {(taskFileContent || repoRoot) && (
            <Reveal label="Build notes">
              {repoRoot && <p className="m-0 mb-2 text-xs text-muted">Repository: <code>{repoRoot}</code></p>}
              {taskFileContent && <Markdown>{taskFileContent}</Markdown>}
            </Reveal>
          )}
        </div>
      )}

      {isCloudChange && cloudChange && (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <p className="m-0 text-sm font-medium text-fg">{cloudChange.proposal.summary}</p>
            {cloudChange.proposal.risk_level && (
              <p className="m-0 flex flex-wrap items-center gap-2 text-sm text-muted">
                <Badge tone={RISK_TONE[cloudChange.proposal.risk_level] ?? "neutral"}>
                  {cloudChange.proposal.risk_level === "high" && <AlertTriangle aria-hidden />}
                  {humaniseKey(cloudChange.proposal.risk_level)} risk
                </Badge>
                {cloudChange.proposal.risk}
              </p>
            )}
          </div>
          {cloudChange.proposal.rationale && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>{CLOUD_CHANGE.rationaleHeading}</SubHeading>
              <div className="text-sm leading-relaxed text-fg [&_p]:my-1 [&>*:first-child]:mt-0">
                <Markdown>{cloudChange.proposal.rationale}</Markdown>
              </div>
            </section>
          )}
          {cloudChange.proposal.commands.length > 0 && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>
                {CLOUD_CHANGE.commandsHeading}
                <Tooltip content={CLOUD_CHANGE.neverRun}>
                  <span tabIndex={0} className="inline-flex cursor-help normal-case" aria-label={CLOUD_CHANGE.neverRun}>
                    <Info className="size-3.5" aria-hidden />
                  </span>
                </Tooltip>
              </SubHeading>
              {cloudChange.proposal.commands.map((c, i) => (
                <div key={i} className="flex flex-col gap-1">
                  {c.purpose && <span className="text-xs text-muted">{c.purpose}</span>}
                  <CopyBlock text={c.argv.join(" ")} />
                </div>
              ))}
            </section>
          )}
          {cloudChange.proposal.expected_check.length > 0 && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>{CLOUD_CHANGE.checksHeading}</SubHeading>
              <ul className={plainList}>
                {cloudChange.proposal.expected_check.map((e, i) => (
                  <li key={i}>
                    <code>{e.argv.join(" ")}</code> → {e.expect}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {cloudChange.proposal.iac_patch && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>{CLOUD_CHANGE.iacHeading}</SubHeading>
              <UnifiedDiff diff={cloudChange.proposal.iac_patch} />
            </section>
          )}
          {cloudChange.proposal.rollback && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>{CLOUD_CHANGE.rollbackHeading}</SubHeading>
              <div className="text-sm leading-relaxed text-fg [&_p]:my-1 [&>*:first-child]:mt-0">
                <Markdown>{cloudChange.proposal.rollback}</Markdown>
              </div>
            </section>
          )}
          {cloudChange.verification && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>
                {CLOUD_CHANGE.verificationHeading}
                <Badge tone={cloudChange.verification.ok ? "success" : "danger"} className="normal-case tracking-normal">
                  {cloudChange.verification.ok ? <CheckCircle2 aria-hidden /> : <XCircle aria-hidden />}
                  {cloudChange.verification.ok ? CLOUD_CHANGE.verificationOk : CLOUD_CHANGE.verificationFailed}
                </Badge>
              </SubHeading>
              <ul className={plainList}>
                {cloudChange.verification.checks.map((c, i) => (
                  <li key={i}>
                    <code>{c.argv.join(" ")}</code> —{" "}
                    {c.status === "pass"
                      ? CLOUD_CHANGE.checkPass
                      : c.status === "fail"
                        ? CLOUD_CHANGE.checkFail
                        : CLOUD_CHANGE.checkUnverified}
                    {c.observed ? ` (${c.observed})` : ""}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <Reveal label={CLOUD_CHANGE.rawProposalSummary}>
            <RawJson value={cloudChange.proposal} />
          </Reveal>
        </div>
      )}

      {isSeamChange && seamChange && (
        // A `seam_change` gate (unit D8, ADR 0094 §4), written for a reader who does not
        // know what a seam is: what the change touches, what depends on it, how sure we
        // are about that list. The raw payload stays one click away.
        <div className="flex flex-col gap-3">
          <p className="m-0 text-sm leading-relaxed text-fg">
            Changes <strong>{seamChange.seam_key ? humaniseKey(seamChange.seam_key) : "a shared part"}</strong>,
            which other parts rely on. The proposer says it{" "}
            <strong>{seamChange.breaks_existing_callers ? "will break" : "will not break"}</strong> them.
          </p>
          {seamChange.consumers_state === "unknown" && (
            <p className="m-0 flex items-start gap-2 text-sm text-warning">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              This list may be incomplete: we could not confirm everything that depends on it.
            </p>
          )}
          {seamChange.consumers && seamChange.consumers.length > 0 && (
            <section className="flex flex-col gap-1.5">
              <SubHeading>
                What depends on it
                {seamChange.notified_connections && seamChange.notified_connections.length > 0 && (
                  <Tooltip
                    content={`We told ${seamChange.notified_connections.length} other connected ${
                      seamChange.notified_connections.length === 1 ? "repository" : "repositories"
                    } about this${seamChange.landed ? ". The change has since gone in." : "."}`}
                  >
                    <span tabIndex={0} className="inline-flex cursor-help" aria-label="Who was told">
                      <Info className="size-3.5" aria-hidden />
                    </span>
                  </Tooltip>
                )}
              </SubHeading>
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {seamChange.consumers.map((c) => (
                  <li key={c.consumer_block_key} className="flex flex-wrap items-center gap-2 text-sm text-fg">
                    {humaniseKey(c.consumer_block_key)}
                    <Badge tone={c.evidence === "unknown" ? "warning" : "neutral"}>
                      {DEPENDENCY_EVIDENCE_LABEL[c.evidence] ?? humaniseKey(c.evidence)}
                    </Badge>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {seamChange.proposed_change != null && (
            <Reveal label="Raw data">
              <RawJson value={seamChange.proposed_change} />
            </Reveal>
          )}
        </div>
      )}

      {isDriftCheck && driftCheck && (
        <div className="flex flex-col gap-3">
          <p className="m-0 text-sm leading-relaxed text-fg">
            What the change touched differs from what we predicted. Does the difference matter?
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {([
              ["Predicted", driftCheck.predicted ?? []],
              ["Actually touched", driftCheck.actual ?? []],
            ] as const).map(([label, targets]) => (
              <section key={label} className={`${blockBox} flex flex-col gap-1.5 py-2.5`}>
                <SubHeading>{label}</SubHeading>
                {targets.length === 0 ? (
                  <span className="text-sm text-faint">Nothing</span>
                ) : (
                  <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
                    {targets.map((t) => (
                      <li key={`${t.target_type}:${t.target_key}`} className="text-sm text-fg">
                        {humaniseKey(t.target_key)}{" "}
                        <span className="text-xs text-faint">{humaniseKey(t.target_type).toLowerCase()}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>
          {driftCheck.classification && (
            <p className="m-0 flex items-center gap-2 text-xs text-muted">
              Our read: <Badge tone="neutral">{humaniseKey(driftCheck.classification)}</Badge>
            </p>
          )}
        </div>
      )}

      {hasQuestionThread && (
        // `round n` is context only — no governor, no threshold (ADR 0108). The verbs'
        // meanings live on the buttons and the disabled-approve tooltip, not a paragraph.
        <div className="flex flex-col gap-3">
          {pqQuestions.length === 0 ? (
            <p className="m-0 text-sm text-muted">This request carries no question text. The run log has the detail.</p>
          ) : (
            pqQuestions.map((q, i) => (
              <section key={i} className={`${blockBox} flex flex-col gap-2`}>
                <label htmlFor={`pq-${approval.id}-${i}`} className="text-sm font-medium text-fg">
                  {pqQuestions.length > 1 && <span className="mr-1 text-muted">{i + 1}.</span>}
                  {q.question}
                </label>
                {approval.resolved_at ? (
                  <p className="m-0 text-sm text-fg">{pqAnswers[i] ?? <span className="text-faint">No answer recorded</span>}</p>
                ) : (
                  <>
                    {/* unit A7 (ADR 0114 §4, VD9, Review Note 8): options only FILL the
                        answer box — they never preselect it, and `approveBlocked` below is
                        unaffected by a marked recommendation. */}
                    {q.options && q.options.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {q.options.map((opt, j) => (
                          <UiButton
                            key={j}
                            size="sm"
                            variant="secondary"
                            // Long option texts ("Each person's own timezone") must wrap at
                            // 320px, where the Button primitive's nowrap would overflow.
                            className="whitespace-normal"
                            onClick={() => {
                              const next = [...answerDraft];
                              next[i] = opt.text;
                              setAnswerDraft(next);
                            }}
                          >
                            {opt.text}
                            {opt.recommended && (
                              <Badge tone="accent" className="ml-0.5">
                                {humaniseKey(AGENT_OPTIONS.recommendedTag)}
                              </Badge>
                            )}
                          </UiButton>
                        ))}
                      </div>
                    )}
                    <textarea
                      id={`pq-${approval.id}-${i}`}
                      rows={2}
                      placeholder="Your answer"
                      className="w-full resize-y rounded-sm border border-border-strong bg-surface px-3 py-2 font-sans text-sm leading-normal text-fg outline-none placeholder:text-faint focus:border-accent focus:ring-2 focus:ring-accent-soft"
                      value={answerDraft[i] ?? ""}
                      onChange={(e) => {
                        const next = [...answerDraft];
                        next[i] = e.target.value;
                        setAnswerDraft(next);
                      }}
                    />
                  </>
                )}
              </section>
            ))
          )}
        </div>
      )}

      {/* unit D17 (ADR 0109 §1): a section-less persona gate, `ux_intent`'s shape.
          Opened on level-1 approval when security_compliance is in the ratified set;
          flips no arc42 section — consultation on 02/07/08 is a named deferral. */}
      {isSecurityReview && (
        <p className="m-0 text-sm leading-relaxed text-fg">
          Confirm this feature keeps the security and compliance rules it must not break.
        </p>
      )}

      {isLevel1 && level1.dispatch && (
        <div className="flex flex-col gap-3">
          {level1.dispatch.request_text && (
            <p className="m-0 whitespace-pre-wrap text-sm leading-relaxed text-fg">{level1.dispatch.request_text}</p>
          )}
          <p className="m-0 text-xs text-muted">
            {WORK_KINDS.find((k) => k.value === level1.dispatch?.work_kind)?.label ?? level1.dispatch.work_kind ?? "Request"}
            {level1.dispatch.requested_by && <> · Raised by {memberNameForEmail(members, level1.dispatch.requested_by)}</>}
          </p>
          <section className="flex flex-col gap-1">
            <SubHeading>Suggested sign-offs</SubHeading>
            {level1.dispatch.required_personas?.suggestion_error && (
              <p className="m-0 text-sm text-warning">
                suggestion failed: {level1.dispatch.required_personas.suggestion_error} — ratify by hand
              </p>
            )}
            {(level1.dispatch.required_personas?.proposed ?? []).length === 0 ? (
              <p className="m-0 text-sm text-muted">None suggested yet.</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm">
                {(level1.dispatch.required_personas?.proposed ?? []).map((e) => (
                  <li key={e.persona} className="text-fg">
                    {personaLabel(e.persona)} <span className="text-muted">— {e.reason}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* unit U15 (ADR 0194 §1, ADR 0196 §2): the feature's own scope, in place of
              the PM signing "the scope" without seeing it. One card for every viewer —
              no persona-keyed branch anywhere below (ADR 0113 §4). */}
          <section className="flex flex-col gap-1">
            <SubHeading>{FEATURE_BRIEF.briefHeading}</SubHeading>
            {level1Dossier?.feature_brief ? (
              <>
                <p className="m-0 text-xs text-muted">
                  {FEATURE_BRIEF.briefVersion(level1Dossier.feature_brief.version)} —{" "}
                  {FEATURE_BRIEF.briefDraftedBy}, {formatDateTime(level1Dossier.feature_brief.drafted_at)}
                </p>
                <p className="m-0 text-sm leading-relaxed text-fg">{level1Dossier.feature_brief.meaning}</p>
                <p className="m-0 text-xs font-medium text-muted">{FEATURE_BRIEF.decisionsHeading}</p>
                {level1Dossier.feature_brief.decisions_needed.length === 0 ? (
                  <p className="m-0 text-sm text-muted">{FEATURE_BRIEF.decisionsNone}</p>
                ) : (
                  <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
                    {level1Dossier.feature_brief.decisions_needed.map((d, i) => (
                      <li key={i} className="text-fg">
                        {d.question}
                        {d.options && d.options.length > 0 && (
                          <span className="text-muted"> — {d.options.join(", ")}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            ) : (
              <p className="m-0 text-sm text-muted">
                {level1Dossier?.feature_brief_error
                  ? `${FEATURE_BRIEF.briefFailed} ${level1Dossier.feature_brief_error}`
                  : FEATURE_BRIEF.briefAbsent}
              </p>
            )}
          </section>

          <section className="flex flex-col gap-1">
            <SubHeading>{FEATURE_BRIEF.dispatchHeading}</SubHeading>
            {level1.dispatch.note && <p className="m-0 text-xs text-muted">{level1.dispatch.note}</p>}
            {(level1.dispatch.blocks?.length ?? 0) === 0 &&
            (level1.dispatch.seams?.length ?? 0) === 0 &&
            (level1.dispatch.repos?.length ?? 0) === 0 ? (
              <p className="m-0 text-sm text-muted">{FEATURE_BRIEF.dispatchNone}</p>
            ) : (
              <>
                {(level1.dispatch.blocks?.length ?? 0) > 0 && (
                  <div>
                    <p className="m-0 text-xs font-medium text-muted">{FEATURE_BRIEF.dispatchBlocksHeading}</p>
                    <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm">
                      {level1.dispatch.blocks!.map((b) => (
                        <li key={b.block_key} className="text-fg">
                          {b.name ?? b.block_key}
                          {b.purpose && <span className="text-muted"> — {b.purpose}</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {(level1.dispatch.seams?.length ?? 0) > 0 && (
                  <div>
                    <p className="m-0 text-xs font-medium text-muted">{FEATURE_BRIEF.dispatchSeamsHeading}</p>
                    <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm">
                      {level1.dispatch.seams!.map((s) => (
                        <li key={s.seam_key} className="text-fg">
                          {s.identifier ?? s.seam_key}
                          {s.contract_kind && <span className="text-muted"> ({s.contract_kind})</span>}
                          {s.consumers_state === "unknown" && (
                            <span className="text-warning"> — {s.consumers_message ?? FEATURE_BRIEF.unknownConsumers}</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {(level1.dispatch.repos?.length ?? 0) > 0 && (
                  <div>
                    <p className="m-0 text-xs font-medium text-muted">{FEATURE_BRIEF.dispatchReposHeading}</p>
                    <p className="m-0 text-sm text-fg">{level1.dispatch.repos!.join(", ")}</p>
                  </div>
                )}
              </>
            )}
          </section>

          <section className="flex flex-col gap-1">
            <SubHeading>{FEATURE_BRIEF.stalenessHeading}</SubHeading>
            {(level1Dossier?.feature_brief?.sources.length ?? 0) === 0 ? (
              <p className="m-0 text-sm text-muted">{FEATURE_BRIEF.stalenessNone}</p>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-sm">
                {level1Dossier!.feature_brief!.sources.map((s, i) => {
                  const current = level1Dossier?.section_artifacts?.[s.arc42_section];
                  return (
                    <li key={i} className="text-muted">
                      §{s.arc42_section}: drawn from v{s.version_read ?? "?"}
                      {current?.version != null && `; now v${current.version}`}
                      {current?.last_signed && `, last signed by ${current.last_signed.by}`}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      )}

      {/* unit U15 (ADR 0196 §2): level-1 carries its own brief/dispatch/staleness above —
          the log rides underneath every OTHER dossier-bound gate. */}
      {!isLevel1 && level1DossierId && <FeatureBriefLogView entries={level1Dossier?.feature_brief_log} />}

      {isUiReview && (
        // Approving is the only thing that creates the `feature_build_pr` merge gate;
        // rejecting posts the reason to the PR as a blocker (ADR 0013). The screens and
        // wording lead; the file paths sit behind a reveal whose `open` is never derived
        // from the viewer (ADR 0018/0037).
        <div className="flex flex-col gap-3">
          {uiEvidence?.capture_failed && (
            <p className="m-0 flex items-start gap-2 text-sm text-warning">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              {UI_REVIEW.captureFailed}
            </p>
          )}
          <section className="flex flex-col gap-1.5">
            <SubHeading>{UI_REVIEW.screensHeading}</SubHeading>
            {uiScreens.length > 0 ? (
              <ul className={plainList}>
                {uiScreens.map((g) => (
                  <li key={g.screen}>
                    {g.screen}{" "}
                    <span className="text-xs text-faint">
                      {g.paths.length} {g.paths.length === 1 ? "file" : "files"}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="m-0 text-sm text-muted">{UI_REVIEW.screensNone}</p>
            )}
          </section>
          <section className="flex flex-col gap-1.5">
            <SubHeading>{UI_REVIEW.wordingHeading}</SubHeading>
            {uiTextChanges.length > 0 ? (
              <ul className={plainList}>
                {uiTextChanges.map((c, i) => (
                  <li key={`${c.before ?? ""}->${c.after ?? ""}-${i}`}>
                    {c.before && c.after ? (
                      <>
                        “{c.before}” {UI_REVIEW.becomes} “{c.after}”
                      </>
                    ) : c.after ? (
                      <>
                        {UI_REVIEW.wordingAdded} “{c.after}”
                      </>
                    ) : (
                      <>
                        {UI_REVIEW.wordingRemoved} “{c.before}”
                      </>
                    )}
                  </li>
                ))}
                {uiEvidence?.text_changes_truncated && (
                  <li className="list-none text-xs text-faint">{UI_REVIEW.wordingTruncated}</li>
                )}
              </ul>
            ) : (
              <p className="m-0 text-sm text-muted">{UI_REVIEW.wordingNone}</p>
            )}
          </section>
          {uiReviewPaths.length > 0 && (
            <Reveal label={UI_REVIEW.pathsSummary}>
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-xs">
                {uiReviewPaths.map((p) => (
                  <li key={p}><code>{p}</code></li>
                ))}
              </ul>
            </Reveal>
          )}
        </div>
      )}

      {approval.resolved_at && (
        <p className="m-0 text-xs text-muted">
          {approval.decision === "stale" ? (
            // ADR 0168: nobody decided this — the system withdrew it when the section moved on.
            <>Closed automatically {relativeTime(approval.resolved_at)}</>
          ) : (
            <>
              Resolved {relativeTime(approval.resolved_at)} by <strong>{approval.resolved_by ? memberName(members.get(approval.resolved_by), approval.resolved_by) : "unknown"}</strong>
            </>
          )}
        </p>
      )}

      <RecommendationsBlock approval={approval} membersById={members} onAction={onResolved} />

      </div>

      {/* The decision bar sticks to the bottom of the viewport while the card is on screen,
          so a long plan or diff never pushes the verbs out of reach. */}
      {!approval.resolved_at && requestBound && approval.request && (
        // ADR 0186: the link is a way in to the full request; the buttons below stay in place — except the scope decision, which is ratified on the page.
        <footer className={canDecide && approval.type !== "level_1_decision" ? "border-t border-border bg-surface px-5 py-3" : "sticky bottom-0 z-10 rounded-b-lg border-t border-border bg-surface px-5 py-3"}>
          <UiButton asChild variant="secondary" size="sm">
            <Link to={requestPath(identity.org_id, approval.request.dossier_id, approval.type)} className="no-underline hover:no-underline">
              Open the request to decide
              <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          </UiButton>
        </footer>
      )}

      {!approval.resolved_at && canDecide && approval.type !== "level_1_decision" && (
        <footer className="sticky bottom-0 z-10 rounded-b-lg border-t border-border bg-surface px-5 py-3">
          <DecisionActions
            approval={approval}
            onResolved={onResolved}
            approveLabel={APPROVE_LABEL[approval.type] ?? DECISION.approve.label}
            rejectLabel={isDriftCheck ? "Something's wrong" : DECISION.reject.label}
            reasonPlaceholder={
              isDriftCheck
                ? "Say what's wrong."
                : hasQuestionThread
                  ? "Your reason is used as the answer, and planning continues."
                  : isUiReview
                    ? "Your reason is posted on the draft, which stays unmerged."
                    : isCloudChange
                      ? CLOUD_CHANGE.reasonHint
                      : undefined
            }
            hideRecycle={hasQuestionThread || isUiReview}
            answers={hasQuestionThread ? answerDraft : undefined}
            approveBlocked={
              hasQuestionThread &&
              (pqQuestions.length === 0 || answerDraft.some((a) => !a.trim()))
            }
            approveBlockedHint={hasQuestionThread ? "Answer every question first." : undefined}
            approveUnavailable={
              ratificationVersionMismatch
                ? {
                    reason: SECTION_RATIFICATION.versionMismatch,
                    action: (
                      <UiButton asChild variant="secondary" size="sm">
                        <Link to={`/orgs/${identity.org_id}/product?tab=setup&step=signoff`} className="no-underline hover:no-underline">
                          Ask again on Product
                          <ArrowRight className="size-3.5" aria-hidden />
                        </Link>
                      </UiButton>
                    ),
                  }
                : ratificationCheckPending
                  ? { reason: SECTION_RATIFICATION.checkingVersion }
                  : undefined
            }
            suggestedReasons={
              isFeatureSpecBuild && alternativesConsidered.length > 0
                ? alternativesConsidered.map((a) => ({
                    label: a.alternative,
                    hint: a.why_not,
                    reason: a.alternative,
                  }))
                : undefined
            }
            onRaiseUrgency={handleRaiseUrgency}
          />
        </footer>
      )}
    </article>
  );
}

// The Inbox's own summary (ADR 0162 principle 6): counts from the list already loaded,
// never a second request. Shown on the views that contain waiting requests.
function InboxSummary({ approvals, userId }: { approvals: Approval[]; userId: string | null | undefined }) {
  const waiting = approvals.filter((a) => !a.resolved_at);
  const tiles = [
    { label: "Waiting", value: waiting.length, icon: InboxIcon, tone: "text-accent-fg" },
    { label: "Urgent", value: waiting.filter((a) => a.urgency_raised_by).length, icon: Flame, tone: "text-danger" },
    { label: "Waiting 7+ days", value: waiting.filter((a) => (a.age_days ?? 0) >= 7).length, icon: Clock, tone: "text-warning" },
    { label: "Assigned to you", value: userId ? waiting.filter((a) => a.assigned_to === userId).length : 0, icon: UserRound, tone: "text-info" },
  ];
  return <SummaryTiles tiles={tiles} className="mb-5" />;
}

export default function Approvals() {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [status, setStatus] = useState("pending");
  // unit U2 (phase-b/40 VD4): Product's *Sign the profile* links here "filtered to it".
  // A display filter over the list already fetched — no query param on the API, no new
  // route (Review Note 9). Absent `?type=`, the Inbox is exactly what it was.
  const [searchParams, setSearchParams] = useSearchParams();
  const typeFilter = searchParams.get("type");
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const identity = useIdentity();
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  // unit S7 (ADR 0113 §5/VD8): resolved once per load, only when a `section_ratification`
  // card is present — not every Inbox load needs the product id.
  const [productId, setProductId] = useState<string | null>(null);
  const [productIdFailed, setProductIdFailed] = useState(false);

  function load() {
    setLoading(true);
    fetchApprovals(status || undefined)
      .then(setApprovals)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [status]);

  const shown = typeFilter ? approvals.filter((a) => a.type === typeFilter) : approvals;
  const typeName = typeFilter ? (APPROVAL_TYPE_NAME[typeFilter] ?? humaniseKey(typeFilter).toLowerCase()) : "";

  function clearTypeFilter() {
    searchParams.delete("type");
    setSearchParams(searchParams, { replace: true });
  }

  // Names for the people a gate is waiting on. Deliberately not part of `load()`: a
  // failure here must degrade to showing the raw user id, never block the inbox.
  useEffect(() => {
    if (!identity.org_id) return;
    fetchOrgMembers(identity.org_id)
      .then((list) => setMembers(membersById(list)))
      .catch(() => setMembers(new Map()));
  }, [identity.org_id]);

  useEffect(() => {
    if (!identity.org_id) return;
    if (!approvals.some((a) => a.type === "section_ratification")) return;
    setProductIdFailed(false);
    ensureOrgProductProfile(identity.org_id)
      .then((profile) => setProductId(profile.id))
      .catch(() => {
        setProductId(null);
        setProductIdFailed(true);
      });
  }, [identity.org_id, approvals]);

  return (
    <div>
      <div className="mb-4 flex max-w-[960px] flex-wrap items-center justify-between gap-3">
        <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">Inbox</h1>
        <div role="group" aria-label="Show" className="inline-flex rounded-sm border border-border bg-surface-sunken p-0.5">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              aria-pressed={status === tab.value}
              onClick={() => setStatus(tab.value)}
              className={`cursor-pointer rounded-[6px] border-0 px-3 py-1 font-sans text-sm font-medium transition-colors ${
                status === tab.value ? "bg-surface text-fg shadow-1" : "bg-transparent text-muted hover:text-fg"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {error ? <ErrorState error={error} /> : null}

      {!loading && (status === "pending" || status === "") && (
        <InboxSummary approvals={shown} userId={identity.user_id} />
      )}

      {typeFilter && (
        <div className="mb-4 flex items-center gap-2 text-sm text-muted">
          <Badge tone="accent" className="py-0.5 text-sm">
            Showing {typeName} only
          </Badge>
          <UiButton variant="ghost" size="sm" onClick={clearTypeFilter}>
            <X className="size-3.5" aria-hidden />
            Show everything
          </UiButton>
        </div>
      )}

      {loading ? (
        <Loading />
      ) : shown.length === 0 ? (
        <div className="flex max-w-[960px] flex-col items-center gap-1.5 rounded-lg border border-dashed border-border-strong px-6 py-10 text-center">
          <CheckCircle2 className="size-6 text-success" aria-hidden />
          <h2 className="m-0 text-md font-semibold text-fg">All clear</h2>
          <p className="m-0 text-sm text-muted">
            {typeFilter
              ? `No ${typeName} requests here.`
              : status === "pending"
                ? "Nothing is waiting for a decision."
                : "Nothing here yet."}
          </p>
          {typeFilter && (
            <UiButton variant="secondary" size="sm" className="mt-2" onClick={clearTypeFilter}>
              Show everything
            </UiButton>
          )}
        </div>
      ) : (
        // Capped so agent prose stays at a readable line length on a wide screen.
        <div className="max-w-[960px]">
          {shown.map((a) => (
            <ApprovalCard key={a.id} approval={a} onResolved={load} members={members} productId={productId} productIdFailed={productIdFailed} />
          ))}
        </div>
      )}
    </div>
  );
}
