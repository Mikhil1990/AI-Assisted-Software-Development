import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { FileWarning, GitPullRequest, ShieldQuestion } from "lucide-react";
import {
  ensureOrgProductProfile,
  fetchApprovalDelta,
  fetchApprovals,
  fetchOrgMembers,
  fetchProductBaselineSection,
  raiseUrgency,
} from "../api";
import type { BaselineSectionDetail } from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import DecisionActions from "../components/DecisionActions";
import Markdown from "../components/Markdown";
import UnifiedDiff from "../components/UnifiedDiff";
import RecommendationsBlock from "../components/RecommendationsBlock";
import { CopyBlock } from "../components/ConnectCloud/CopyBlock";
import { Button, Card, Chip, Disclosure, PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import { formatDateTime, relativeTime } from "../format";
import { useIdentity } from "../identity";
import { memberName, membersById } from "../members";
import {
  AGE_BAND_LABEL,
  AGENT_OPTIONS,
  APPROVAL_TITLE,
  APPROVAL_TITLE_DEFAULT,
  CLOUD_CHANGE,
  DECISION,
  DEPENDENCY_EVIDENCE_LABEL,
  humaniseKey,
  PACKET_CONTENTS,
  personaLabel,
  SECTION_RATIFICATION,
  UI_REVIEW,
  PLAN_READY,
} from "../copy";
import type { Approval, ApprovalDelta, CloudChangePayload, OrgMember, UiReviewEvidence } from "../types";

// Colour bands for queue age (phase-b/27 / unit S5, ADR 0035 amendment). A display
// concern — the API returns `age_days`, the SPA maps it. Thresholds are tunable here
// without an ADR or a migration. ADR 0035's "eleven days" example sits inside `stalled`.
function ageBand(days: number): { label: string; className: string } {
  if (days >= 7) return { label: AGE_BAND_LABEL.stalled, className: "age-band-stalled" };
  if (days >= 3) return { label: AGE_BAND_LABEL.aging, className: "age-band-aging" };
  return { label: AGE_BAND_LABEL.fresh, className: "age-band-fresh" };
}

const STATUS_TABS = [
  { value: "pending", label: "Pending" },
  { value: "", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

function ApprovalCard({
  approval,
  onResolved,
  members,
  productId,
}: {
  approval: Approval;
  onResolved: () => void;
  members: Map<string, OrgMember>;
  productId: string | null;
}) {
  const [urgencyReason, setUrgencyReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

  const age = approval.age_days ?? 0;
  const band = ageBand(age);
  const identity = useIdentity();
  // Rendered wherever a gate names its signer. `assigned_to` is a user id; showing it
  // raw put "assigned to a3f8-…" on the card.
  const assignee = approval.assigned_to
    ? memberName(members.get(approval.assigned_to), approval.assigned_to)
    : null;

  async function handleRaiseUrgency() {
    if (!urgencyReason.trim()) {
      setError("A reason is required to raise urgency.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await raiseUrgency(approval.id, urgencyReason);
      toast("Urgency raised", "info");
      onResolved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const isPatch = approval.type === "code_correction_patch";
  const isFeatureSpecBuild = approval.type === "feature_spec_build";
  const isSectionRatification = approval.type === "section_ratification";
  const isSeamChange = approval.type === "seam_change";
  const isDriftCheck = approval.type === "drift_check";
  const isPlanningQuestion = approval.type === "planning_question";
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
  const [delta, setDelta] = useState<ApprovalDelta | null>(null);
  const [deltaOpen, setDeltaOpen] = useState(false);

  async function toggleDelta() {
    if (deltaOpen) {
      setDeltaOpen(false);
      return;
    }
    setDeltaOpen(true);
    if (!delta) {
      try {
        setDelta(await fetchApprovalDelta(approval.id));
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    }
  }
  // gap G4b (ADR 0136 §2, spec phase-d/29 tasks/03): a `test_coverage` gate carries its
  // own dossier's Feature Build test-run evidence in `patch_data`, attached when the gate
  // opened. Same shape as the D4 reliability attach below — evidence beside what you are
  // signing, never merged into it (ADR 0073). A gate with no matched build run has no
  // `build_evidence` key at all, and renders no panel.
  const isTestCoverage = approval.type === "test_coverage";
  let buildEvidence: {
    run_id?: string;
    status?: string;
    pr_number?: number;
    report?: string;
  } | null = null;
  if (isTestCoverage && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      buildEvidence = data.build_evidence ?? null;
    } catch {
      // patch_data wasn't valid JSON — render no evidence panel rather than crash
    }
  }
  let attachedReliabilityNarrative = "";
  // unit S7 (ADR 0113 §5/VD8): the fields `create_section_ratification_approval` writes
  // (agent_monitoring/db_sqlite.py:478) — which section, which version this gate opened
  // against, and whether it supersedes an earlier (now-stale) ratification.
  let ratificationArc42Section = "";
  let ratificationTargetVersion: number | null = null;
  let ratificationSupersedes = false;
  if (isSectionRatification && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      attachedReliabilityNarrative = data.audit_report_narrative ?? "";
      ratificationArc42Section = data.arc42_section ?? "";
      ratificationTargetVersion = typeof data.target_version === "number" ? data.target_version : null;
      ratificationSupersedes = Boolean(data.supersedes);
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
      // patch_data wasn't valid JSON — leave the seam-change panel empty rather than crash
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
  let pqQuestions: {
    question: string;
    persona?: string | null;
    options?: { text: string; recommended: boolean }[];
  }[] = [];
  let pqRound = 1;
  let pqAnswers: string[] = [];
  if (isPlanningQuestion && approval.patch_data) {
    try {
      const data = JSON.parse(approval.patch_data);
      pqQuestions = Array.isArray(data.questions) ? data.questions : [];
      pqRound = typeof data.round === "number" ? data.round : 1;
      pqAnswers = Array.isArray(data.answers) ? data.answers : [];
    } catch {
      // patch_data wasn't valid JSON — leave the thread empty rather than crash
    }
  }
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

  const title = APPROVAL_TITLE[approval.type] ?? APPROVAL_TITLE_DEFAULT;
  const icon = isPatch
    ? <FileWarning size={15} />
    : isFeatureSpecBuild || isSeamChange || isDriftCheck || isPlanningQuestion || isSecurityReview || isCloudChange
      ? <ShieldQuestion size={15} />
      : <GitPullRequest size={15} />;

  return (
    <Card id={`run-${approval.run_id}`} className="approval-card">
      <div className="approval-card-header">
        <span className="approval-icon">{icon}</span>
        <strong>{title}</strong>
      </div>
      <p className="approval-card-meta">
        {approval.persona && <>For {personaLabel(approval.persona)} · </>}
        {assignee ? <>{assignee} · </> : null}
        {/* unit U2 (ADR 0134 VD7): every persona but SRE / Ops has no org-wide slot, so its
            sign-off lands on the earliest admin as a stand-in — said plainly, never silently. */}
        {isSectionRatification && approval.persona && approval.persona !== "sre_ops" && (
          <>
            {SECTION_RATIFICATION.substituteFor} {personaLabel(approval.persona)} ·{" "}
          </>
        )}
        asked {relativeTime(approval.created_at)}
        {!approval.resolved_at && (
          <>
            {" · "}
            <Chip className={band.className}>{band.label}</Chip>
          </>
        )}
        {/* An approval whose subject is a row rather than a run has `run_id` NULL —
            every `profile_ratification` and `section_ratification`
            (db_sqlite.py::create_profile_ratification_approval: "a baseline Section row
            — not a run — is the subject"). Reading `.slice` off that null threw out of
            ApprovalCard and blanked the whole Inbox, not just the card. Found while
            wiring unit U2's *Sign the profile*, which lands on exactly those rows. */}
        {approval.run_id && (
          <>
            {" · "}
            <Link
              className="run-ref"
              to={`/orgs/${identity.org_id}/runs/${approval.run_id}`}
              title={approval.run_id}
            >
              Run {approval.run_id.slice(0, 8)}
            </Link>
          </>
        )}
      </p>

      {approval.stale ? (
        <div className="urgency-banner">
          <strong>Out of date</strong> — this was signed off on version{" "}
          {approval.section_snapshot_version ?? "?"}, and it has since changed to version{" "}
          {approval.stale_against_version ?? "?"}. Nothing was undone: this stays as a
          record, and a fresh sign-off has been opened.
        </div>
      ) : null}

      {isTestCoverage && buildEvidence && (
        <div className="section-delta">
          {/* gap G4b (ADR 0136 §2/§3): the Feature Build run behind this sign-off. */}
          <p className="hint">
            Feature Build evidence for this PR — run {buildEvidence.run_id ?? "?"} (
            {buildEvidence.status ?? "?"}), PR #{buildEvidence.pr_number ?? "?"}. Background
            for your sign-off.
          </p>
          {buildEvidence.report ? (
            <Disclosure open={false} summary="Read the build report">
              <Markdown>{buildEvidence.report}</Markdown>
            </Disclosure>
          ) : (
            <p className="hint">The build run recorded no report text.</p>
          )}
        </div>
      )}

      {isSectionRatification && attachedReliabilityNarrative && (
        <div className="section-delta">
          {/* unit D4 (ADR 0073): evidence attaches, it never merges into the section text. */}
          <p className="hint">
            Reliability summary from the ops team — background for your sign-off. It is not
            part of the text you are signing.
          </p>
          <Disclosure open={false} summary="Read the summary">
            <Markdown>{attachedReliabilityNarrative}</Markdown>
          </Disclosure>
        </div>
      )}

      {/* unit S7 (ADR 0113 §5/VD8): the artifact this card asks a person to sign. Fail
          modes (a load failure, a version that has moved since the gate opened) are said
          plainly and never hide the delta toggle or the decision verbs below (ADR 0113
          §1, the fail-open-on-display rule of ADR 0110 §3). */}
      {isSectionRatification && sectionTextError && (
        <p className="hint">{SECTION_RATIFICATION.loadFailed}</p>
      )}
      {isSectionRatification && !sectionTextError && ratificationVersionMismatch && (
        <p className="hint">{SECTION_RATIFICATION.versionMismatch}</p>
      )}
      {isSectionRatification &&
        !sectionTextError &&
        !ratificationVersionMismatch &&
        sectionDetail &&
        !ratificationSupersedes && (
          <div className="section-delta">
            <h3>
              {SECTION_RATIFICATION.textHeading} (v{sectionDetail.version})
            </h3>
            <Markdown>{sectionDetail.text}</Markdown>
          </div>
        )}

      {isSectionRatification && (
        <p>
          <button className="link-button" onClick={toggleDelta}>
            {deltaOpen ? "Hide delta" : "View delta"}
          </button>
          {deltaOpen && delta && (
            <div className="section-delta">
              <p className="hint">
                signed v{delta.signed_version} → current v{delta.current_version}
              </p>
              <UnifiedDiff diff={delta.prose_diff || "(no textual difference)"} />
              {delta.current_artifacts.length > 0 && (
                <ul className="hint">
                  {delta.current_artifacts.map((a) => (
                    <li key={`${a.artifact_path}:${a.source}`}>
                      {a.artifact_path} <em>({a.source})</em>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </p>
      )}

      {isSectionRatification &&
        !sectionTextError &&
        !ratificationVersionMismatch &&
        sectionDetail &&
        ratificationSupersedes && (
          <Disclosure open={false} summary={SECTION_RATIFICATION.textDisclosureSummary}>
            <Markdown>{sectionDetail.text}</Markdown>
          </Disclosure>
        )}

      {approval.urgency_raised_by && (
        <div className="urgency-banner">
          <strong>Urgent</strong> — {approval.urgency_reason}
          <span className="hint">
            {" "}raised by {approval.urgency_raised_by}
            {approval.urgency_raised_at ? ` · ${formatDateTime(approval.urgency_raised_at)}` : ""}
          </span>
        </div>
      )}

      {approval.pr_url && (
        <p>
          <a href={approval.pr_url} target="_blank" rel="noreferrer">
            {approval.pr_url}
          </a>
        </p>
      )}

      {explanation && <p>{explanation}</p>}
      {patch && <UnifiedDiff diff={patch} />}

      {isFeatureSpecBuild && (
        <div className="feature-spec-build">
          <p className="hint">{PLAN_READY.explainer}</p>
          {/* unit A7 (ADR 0114 §1/§2/§3, VD1/VD6/VD7): the summary leads, above the
              existing "The plan" disclosure — nothing else about this card moves. */}
          <div>
            <h3>{PACKET_CONTENTS.plainSummaryLabel}</h3>
            {plainSummary ? (
              <Markdown>{plainSummary}</Markdown>
            ) : (
              <p className="hint">{PACKET_CONTENTS.noSummaryProduced}</p>
            )}
          </div>
          {requestSummary && <p>{requestSummary}</p>}
          {repoRoot && <p className="hint">repo: {repoRoot}</p>}
          {specMarkdown && (
            <Disclosure open summary="The plan">
              <Markdown>{specMarkdown}</Markdown>
            </Disclosure>
          )}
          {taskFileContent && (
            <Disclosure open={false} summary="Step-by-step build notes (technical detail)">
              <Markdown>{taskFileContent}</Markdown>
            </Disclosure>
          )}
        </div>
      )}

      {isCloudChange && cloudChange && (
        <div className="feature-spec-build">
          <p>{cloudChange.proposal.summary}</p>
          {cloudChange.proposal.risk_level && (
            <p>
              <Chip className={`risk-${cloudChange.proposal.risk_level}`}>
                {cloudChange.proposal.risk_level}
              </Chip>{" "}
              {cloudChange.proposal.risk}
            </p>
          )}
          {cloudChange.proposal.rationale && (
            <>
              <h3>{CLOUD_CHANGE.rationaleHeading}</h3>
              <Markdown>{cloudChange.proposal.rationale}</Markdown>
            </>
          )}
          {cloudChange.proposal.commands.length > 0 && (
            <>
              <h3>{CLOUD_CHANGE.commandsHeading}</h3>
              <p className="hint">{CLOUD_CHANGE.neverRun}</p>
              {cloudChange.proposal.commands.map((c, i) => (
                <div key={i}>
                  {c.purpose && <p className="hint">{c.purpose}</p>}
                  <CopyBlock text={c.argv.join(" ")} />
                </div>
              ))}
            </>
          )}
          {cloudChange.proposal.expected_check.length > 0 && (
            <>
              <h3>{CLOUD_CHANGE.checksHeading}</h3>
              <ul className="hint">
                {cloudChange.proposal.expected_check.map((e, i) => (
                  <li key={i}>
                    <code>{e.argv.join(" ")}</code> → {e.expect}
                  </li>
                ))}
              </ul>
            </>
          )}
          {cloudChange.proposal.iac_patch && (
            <>
              <h3>{CLOUD_CHANGE.iacHeading}</h3>
              <UnifiedDiff diff={cloudChange.proposal.iac_patch} />
            </>
          )}
          {cloudChange.proposal.rollback && (
            <>
              <h3>{CLOUD_CHANGE.rollbackHeading}</h3>
              <Markdown>{cloudChange.proposal.rollback}</Markdown>
            </>
          )}
          {cloudChange.verification && (
            <>
              <h3>{CLOUD_CHANGE.verificationHeading}</h3>
              <p>
                <Chip className={cloudChange.verification.ok ? "verification-pass" : "verification-fail"}>
                  {cloudChange.verification.ok ? CLOUD_CHANGE.verificationOk : CLOUD_CHANGE.verificationFailed}
                </Chip>
              </p>
              <ul className="hint">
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
            </>
          )}
          {cloudChange.assignee_is_substitute && (
            <p className="approval-card-meta">
              Nobody is assigned yet — an org admin can sign off instead.
            </p>
          )}
          <Disclosure open={false} summary={CLOUD_CHANGE.rawProposalSummary}>
            <pre className="report">{JSON.stringify(cloudChange.proposal, null, 2)}</pre>
          </Disclosure>
        </div>
      )}

      {isSeamChange && seamChange && (
        <div className="seam-change">
          {/* A `seam_change` gate (unit D8, ADR 0094 §4). The whole vocabulary of this
              payload is wire-shaped — `seam_key`, `consumer_block_key`, `evidence`,
              `breaks_existing_callers` — and part 1 of the legibility pass deliberately
              left it alone rather than half-rewrite it. Rewritten here for a reader who
              does not know what a seam is: what the change touches, what depends on it,
              how sure we are about that list. The raw payload stays one click away. */}
          <p>
            This change alters something other parts of the product depend on
            {seamChange.seam_key ? <> — <strong>{humaniseKey(seamChange.seam_key)}</strong></> : null}.
            {approval.persona ? ` It is owned by the ${personaLabel(approval.persona).toLowerCase()}.` : ""}
          </p>
          <p>
            {seamChange.breaks_existing_callers
              ? "The person proposing it says it will break what currently depends on it."
              : "The person proposing it says it will not break what currently depends on it."}
            {approval.resolved_at ? "" : " Nothing has changed yet — this is waiting on your decision."}
          </p>
          {seamChange.consumers_state === "unknown" && (
            <div className="error-banner">
              This list may be incomplete. We could not confirm every part of the product
              that depends on this, so something not shown below could still be affected.
            </div>
          )}
          {seamChange.consumers && seamChange.consumers.length > 0 && (
            <>
              <h3>What depends on it</h3>
              <ul className="hint">
                {seamChange.consumers.map((c) => (
                  <li key={c.consumer_block_key}>
                    {humaniseKey(c.consumer_block_key)}{" "}
                    <em>({DEPENDENCY_EVIDENCE_LABEL[c.evidence] ?? c.evidence})</em>
                  </li>
                ))}
              </ul>
            </>
          )}
          {seamChange.proposed_change != null && (
            <>
              <Disclosure open={false} summary="Exactly what is being changed (technical detail)">
                <pre className="report">{JSON.stringify(seamChange.proposed_change, null, 2)}</pre>
              </Disclosure>
            </>
          )}
          {seamChange.notified_connections && seamChange.notified_connections.length > 0 && (
            <p className="hint">
              We have told {seamChange.notified_connections.length} other connected
              {seamChange.notified_connections.length === 1 ? " repository" : " repositories"} about this
              {seamChange.notification_incomplete ? ", though the list above may be incomplete" : ""}
              {seamChange.landed ? ". The change has since gone in." : "."}
            </p>
          )}
        </div>
      )}

      {isDriftCheck && driftCheck && (
        <div className="seam-change">
          <p>
            What the change actually touched differs from what we predicted. The
            documentation already matches reality — you are only saying whether the
            difference matters.
          </p>
          <p className="hint">predicted: {(driftCheck.predicted ?? []).map((t) => `${t.target_type}:${t.target_key}`).join(", ") || "(none)"}</p>
          <p className="hint">actual: {(driftCheck.actual ?? []).map((t) => `${t.target_type}:${t.target_key}`).join(", ") || "(none)"}</p>
          {driftCheck.classification && (
            <p className="hint">classified: {driftCheck.classification}</p>
          )}
        </div>
      )}

      {isPlanningQuestion && (
        <div className="feature-spec-build">
          {/* `round n` is context only — no governor, no threshold (ADR 0108). */}
          <p className="approval-card-meta">
            Round {pqRound}
            {approval.assigned_to ? null : " · nobody is assigned yet — an org admin can answer instead"}
          </p>
          <p className="hint">
            Planning stopped to ask before it could finish. Answer every question below, then{" "}
            <strong>{DECISION.approve.label}</strong> to continue with your answers.{" "}
            <strong>{DECISION.reject.label}</strong> also continues planning — the reason you
            give is used as the answer. <strong>{DECISION.kill.label}</strong> stops the work
            entirely.
          </p>
          {pqQuestions.length === 0 ? (
            <p className="hint">(No question text on this approval — check the run log.)</p>
          ) : (
            pqQuestions.map((q, i) => (
              <div key={i} className="planning-question">
                <p>
                  <strong>Q{pqQuestions.length > 1 ? ` ${i + 1}` : ""}.</strong> {q.question}
                </p>
                {approval.resolved_at ? (
                  <p className="report">{pqAnswers[i] ?? "(no answer recorded)"}</p>
                ) : (
                  <>
                    <textarea
                      className="input"
                      rows={2}
                      placeholder="Your answer (required)"
                      value={answerDraft[i] ?? ""}
                      onChange={(e) => {
                        const next = [...answerDraft];
                        next[i] = e.target.value;
                        setAnswerDraft(next);
                      }}
                    />
                    {/* unit A7 (ADR 0114 §4, VD9, Review Note 8): options only FILL the
                        answer box above — they never preselect it (the box starts empty
                        and stays that way until the reviewer or a click sets it), and
                        `approveBlocked` below is unaffected by a marked recommendation. */}
                    {q.options && q.options.length > 0 && (
                      <div className="planning-question-options">
                        {q.options.map((opt, j) => (
                          <Button
                            key={j}
                            size="sm"
                            onClick={() => {
                              const next = [...answerDraft];
                              next[i] = opt.text;
                              setAnswerDraft(next);
                            }}
                          >
                            {opt.text}
                            {opt.recommended ? ` (${AGENT_OPTIONS.recommendedTag})` : ""}
                          </Button>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* unit D17 (ADR 0109 §1): a section-less persona gate, `ux_intent`'s shape.
          Opened on level-1 approval when security_compliance is in the ratified set;
          flips no arc42 section — consultation on 02/07/08 is a named deferral. */}
      {isSecurityReview && (
        <p className="hint">
          You are confirming that this feature respects the security and compliance rules it
          must not break. Approving does not change any document — it records your sign-off.
        </p>
      )}

      {isUiReview && (
        <div className="feature-spec-build">
          {/* Approving is the only thing that creates the `feature_build_pr` merge gate;
              rejecting posts the reason to the PR as a blocker (ADR 0013). Distinct from
              `ux_intent`, which signed the intent before the build ran. */}
          {approval.assigned_to ? null : (
            <p className="approval-card-meta">
              Nobody is assigned yet — an org admin can sign off instead.
            </p>
          )}
          <p className="hint">
            The change is built and waiting in a draft. It touches parts of the product people
            see, listed below. <strong>{DECISION.approve.label}</strong> and it becomes ready to
            merge. <strong>{DECISION.reject.label}</strong> keeps it as a draft and posts your
            reason on it, so nothing ships until it is addressed.
          </p>
          {/* unit D17 Stage A (ADR 0110 §4). The reviewer leads with the screens this
              affects and the wording it changes; the file paths — which is all this card
              used to show — are demoted behind a disclosure whose `open` is a CONSTANT,
              so the card renders identically for every viewer (ADR 0018/0037). */}
          {uiEvidence?.capture_failed && (
            <p className="approval-card-meta">{UI_REVIEW.captureFailed}</p>
          )}

          <h3>{UI_REVIEW.screensHeading}</h3>
          {uiScreens.length > 0 ? (
            <ul className="hint">
              {uiScreens.map((g) => (
                <li key={g.screen}>
                  {g.screen}{" "}
                  <em>
                    ({g.paths.length} {g.paths.length === 1 ? "file" : "files"})
                  </em>
                </li>
              ))}
            </ul>
          ) : (
            <p className="hint">{UI_REVIEW.screensNone}</p>
          )}

          <h3>{UI_REVIEW.wordingHeading}</h3>
          {uiTextChanges.length > 0 ? (
            <>
              <ul className="hint">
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
              </ul>
              {uiEvidence?.text_changes_truncated && (
                <p className="hint">{UI_REVIEW.wordingTruncated}</p>
              )}
            </>
          ) : (
            <p className="hint">{UI_REVIEW.wordingNone}</p>
          )}

          {uiReviewPaths.length > 0 && (
            <Disclosure open={false} summary={UI_REVIEW.pathsSummary}>
              <ul className="hint">
                {uiReviewPaths.map((p) => (
                  <li key={p}><code>{p}</code></li>
                ))}
              </ul>
            </Disclosure>
          )}
        </div>
      )}

      {approval.resolved_at && (
        <p className="hint">
          Resolved {relativeTime(approval.resolved_at)} by <strong>{approval.resolved_by ?? "unknown"}</strong>
          {approval.decision ? ` · ${approval.decision}` : ""}
        </p>
      )}
      {!approval.resolved_at && approval.decision === "hold" && (
        <p className="hint">On hold — still in the queue, still ageing.</p>
      )}

      <RecommendationsBlock approval={approval} membersById={members} onAction={onResolved} />

      {error && <div className="error-banner">{error}</div>}

      {!approval.resolved_at && (
        <DecisionActions
          approval={approval}
          onResolved={onResolved}
          approveLabel={
            isPatch
              ? "Approve & apply"
              : isFeatureSpecBuild
                ? PLAN_READY.approveLabel
                : isSeamChange
                  ? DECISION.approve.label
                  : isDriftCheck
                    ? "That's fine"
                    : isPlanningQuestion
                      ? "Send answers & continue"
                      : isSecurityReview
                        ? "Approve — the rules hold"
                        : isUiReview
                          ? "Approve — this looks right"
                          : isCloudChange
                            ? CLOUD_CHANGE.approveLabel
                            : "Approve & merge"
          }
          rejectLabel={isDriftCheck ? "Something's wrong" : DECISION.reject.label}
          reasonPlaceholder={
            isDriftCheck
              ? "Required if something's wrong — say what."
              : isPlanningQuestion
                ? "Required to send back or stop. If you send back, this is used as the answer."
                : isUiReview
                  ? "Required to send back or stop. If you send back, this is posted on the draft."
                  : isCloudChange
                    ? CLOUD_CHANGE.reasonHint
                    : undefined
          }
          hideRecycle={isPlanningQuestion || isUiReview}
          answers={isPlanningQuestion ? answerDraft : undefined}
          approveBlocked={
            isPlanningQuestion &&
            (pqQuestions.length === 0 || answerDraft.some((a) => !a.trim()))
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
        />
      )}

      {!approval.resolved_at && !approval.urgency_raised_by && (
        <div className="approval-actions urgency-row">
          <label className="sr-only" htmlFor={`urgency-${approval.id}`}>
            Why is this urgent?
          </label>
          <input
            id={`urgency-${approval.id}`}
            className="input"
            type="text"
            placeholder="Why is this urgent? (required)"
            value={urgencyReason}
            onChange={(e) => setUrgencyReason(e.target.value)}
          />
          <Button disabled={busy} onClick={handleRaiseUrgency}>
            Raise urgency
          </Button>
        </div>
      )}
    </Card>
  );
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

  function load() {
    setLoading(true);
    fetchApprovals(status || undefined)
      .then(setApprovals)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [status]);

  const shown = typeFilter ? approvals.filter((a) => a.type === typeFilter) : approvals;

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
    ensureOrgProductProfile(identity.org_id)
      .then((profile) => setProductId(profile.id))
      .catch(() => setProductId(null));
  }, [identity.org_id, approvals]);

  return (
    <div>
      <PageHeader
        title="Inbox"
        description="Decisions waiting on a person. Nothing moves forward until these are answered."
        actions={
          <div className="segmented">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab.value}
                className={status === tab.value ? "active" : ""}
                onClick={() => setStatus(tab.value)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        }
      />

      {error ? <ErrorState error={error} /> : null}

      {typeFilter && (
        <p className="hint">
          Showing {humaniseKey(typeFilter).toLowerCase()} only.{" "}
          <button
            className="btn btn-sm btn-ghost"
            onClick={() => {
              searchParams.delete("type");
              setSearchParams(searchParams, { replace: true });
            }}
          >
            Show everything
          </button>
        </p>
      )}

      {loading ? (
        <Loading />
      ) : shown.length === 0 ? (
        <EmptyState
          title="All clear"
          message="No approvals in this view. When agents need a human decision, requests appear here."
        />
      ) : (
        shown.map((a) => (
          <ApprovalCard key={a.id} approval={a} onResolved={load} members={members} productId={productId} />
        ))
      )}
    </div>
  );
}
