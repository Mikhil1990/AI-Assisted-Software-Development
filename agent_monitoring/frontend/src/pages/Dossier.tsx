import { useEffect, useRef, useState } from "react";
import RecordIncidentButton from "../components/RecordIncidentButton";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  CircleDashed,
  CircleEllipsis,
  ExternalLink,
  FileText,
  Info,
  Loader,
  XCircle,
} from "lucide-react";
import {
  approveApproval,
  assignDossierPersona,
  clearAutoDelegation,
  declarePacketAbsent,
  editFeatureScore,
  setDossierPrUrl,
  reviewPrAgain,
  fetchDossier,
  fetchOrgMembers,
  fetchPackets,
  fetchRepoConnections,
  fetchRequiredPackets,
  openLevel1Decision,
  closeDossier,
  rejectApproval,
  rescoreFeatureScore,
  ratifyDossierSection,
  restartStalledStage,
  sendBackDossierSection,
  setAutoDelegation,
  signPacket,
  uploadPacket,
  isTransientError,
} from "../api";
import ErrorState from "../components/ErrorState";
import { useLiveRead } from "../hooks/useLiveRead";
import Loading from "../components/Loading";
import DecisionActions from "../components/DecisionActions";
import RecommendationsBlock from "../components/RecommendationsBlock";
import PacketContents from "../components/PacketContents";
import UnifiedDiff from "../components/UnifiedDiff";
import { StageStrip, type StageItem } from "../components/PipelineStages";
import { Clamped, DisclosureToggle, INPUT, Reveal, SubHeading } from "../components/card-parts";
import { memberName, memberNameForEmail } from "../members";
import {
  ARC42_SECTION_LABEL,
  BUSINESS_TERMS_EMPTY,
  FEATURE_BRIEF,
  FEATURE_RISKS,
  FEATURE_TERMS,
  LEVEL_1_REPOS,
  PR_GOAL_REVIEW,
  productSectionHeading,
  REQUIRED_PERSONA_GATE as REQUIRED_PERSONA_GATE_COPY,
  SECTION_STATUS_LABEL,
  TEST_PLAN,
  WAITING_ON_YOU_NONE,
  humaniseKey,
  personaLabel,
  RECONNECTING,
} from "../copy";
import { WORK_KINDS } from "../components/RaiseRequestModal";
import { formatDateTime, relativeTime } from "../format";
import { useIdentity } from "../identity";
import { ApprovalCard, FeatureBriefLogView } from "./Approvals";
import DecisionPanel, { DocOutline } from "./DecisionPanel";
import TestPlanByCriterion from "../components/TestPlanByCriterion";
import { stripFrontmatter } from "./Sessions";
import { repoLabel } from "./product/repos";
import Markdown from "../components/Markdown";
import { requestPath } from "../requestLinks";
import {
  type DossierSection,
  type RequestFlowItem,
  directRatifySections,
  dossierSections,
  findGateApproval,
  isNotYetLive,
  orgAdminId,
  requestFlowController,
  sequenceStep,
  stageLabel,
} from "./requestFlow";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import type {
  Approval,
  AutoDecisionPayload,
  Dossier,
  DossierLearning,
  DossierSectionStatus,
  FeatureBrief,
  FeatureRisk,
  RequestStall,
  FeatureTerm,
  FeatureScore,
  Level1Dispatch,
  Level1GatePayload,
  LearningEvent,
  OrgMember,
  ContextManifest,
  ContextManifestRow,
  Packet,
  RequiredPacketsResponse,
  RiskScore,
  WorkKind,
  RequestStageInfo,
  BuildEvidenceEntry,
  PrLinkEntry,
  PrReview,
} from "../types";

// phase-b/17 (unit S6, ADR 0053 §3): auto coverage is available only for the
// approvals-backed persona gates. Mirrors the backend `COVERED_AUTO_PERSONAS` — the PM left
// it with its `feature_spec` gate (ADR 0151 §1), and QA is always a person (ADR 0229 §4).
const COVERED_AUTO_PERSONAS = new Set(["business_stakeholder"]);

// unit D10 (ADR 0100 §3): the persona vocabulary a computed set draws from, and which
// gate each ratified persona opens on level-1 approval. Mirrors the backend
// `DOSSIER_PERSONAS` + `RATIFIED_PERSONA_APPROVAL_GATE` / `RATIFIED_PERSONA_SECTION_FLIP`.
// Display text lives in ../copy; the keys here are the wire values and are unchanged.
const REQUIRED_PERSONA_GATE = REQUIRED_PERSONA_GATE_COPY;
// `product_manager` is not offered: the PM approves the feature at level-1 itself and has
// no separate gate to open (ADR 0151 §1).
const REQUIRED_PERSONA_VOCAB = Object.keys(REQUIRED_PERSONA_GATE).filter(
  (p) => p !== "architect" && p !== "product_manager",
);

// Level-1's signer. Mirrors the backend `LEVEL_1_ELIGIBLE_PERSONAS` — the Product Manager
// alone since ADR 0151 §1, plus the org admin as substitute (handled via `isAdmin` below).
const LEVEL_1_ELIGIBLE_PERSONAS = ["product_manager"];

// The card anatomy the Inbox uses (ADR 0162): header, content, then a footer for the verbs.
type BuildEvidence = BuildEvidenceEntry;
// unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, or its failure marker.
type TestPlanArtifact = {
  packet_id?: string;
  status?: string;
  produced_by?: string;
  cases?: { name?: string; description?: string; source?: string }[];
  coverage_notes?: string | null;
  plain_summary?: string | null;
  test_plan_error?: string;
};

const CARD = "mb-4 rounded-lg border border-border bg-surface shadow-1";
const CARD_HEAD = "flex flex-wrap items-center gap-x-3 gap-y-2 px-5 pb-3 pt-4";
const CARD_BODY = "flex flex-col gap-3 px-5 pb-4";
const CARD_FOOT = "rounded-b-lg border-t border-border px-5 py-3";
const CARD_TITLE = "m-0 text-md font-semibold leading-tight text-fg";
const ALERT = "m-0 text-sm text-danger";

// What each evidence document is called on screen. The keys are wire values.
const EVIDENCE_LABEL: Record<string, string> = {
  feature_intent: "Feature intent",
  feature_spec: "Spec",
  ux_intent: "Intended look and behaviour",
  test_plan: "Test plan",
  repo_handoff: "Repository brief",
  deployment_view: "Deployment view",
};
const evidenceLabel = (type: string) => EVIDENCE_LABEL[type] ?? humaniseKey(type);

const EVIDENCE_GAP: Record<string, string> = {
  absent: "missing",
  unsigned: "not signed",
  shape_review_thin_or_missing: "looks thin",
  unreviewed_upload: "upload not checked yet",
};

function safeParse<T>(raw: string | null): T | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}


// A section's state as a Badge: a word and an icon, never the colour alone (ADR 0145).
function SectionStatusBadge({ status }: { status: DossierSectionStatus | undefined }) {
  if (status === "ratified")
    return (
      <Badge tone="success">
        <CheckCircle2 aria-hidden />
        {SECTION_STATUS_LABEL.ratified}
      </Badge>
    );
  if (status === "pending_review")
    return (
      <Badge tone="warning">
        <CircleEllipsis aria-hidden />
        {SECTION_STATUS_LABEL.pending_review}
      </Badge>
    );
  if (status === "waiting_for_pr" || status === "waiting_for_build")
    return (
      <Badge tone="neutral">
        <Loader aria-hidden />
        {SECTION_STATUS_LABEL[status]}
      </Badge>
    );
  return (
    <Badge tone="neutral">
      <CircleDashed aria-hidden />
      Not started
    </Badge>
  );
}

// The same, for a sign-off that is an approvals row (approved / pending / anything else).
function GateStatusBadge({ status }: { status: string }) {
  if (status === "approved")
    return (
      <Badge tone="success">
        <CheckCircle2 aria-hidden />
        Signed off
      </Badge>
    );
  if (status === "pending")
    return (
      <Badge tone="warning">
        <CircleEllipsis aria-hidden />
        Waiting
      </Badge>
    );
  return (
    <Badge tone="neutral">
      <XCircle aria-hidden />
      {status === "rejected" ? "Sent back" : "Closed"}
    </Badge>
  );
}

// phase-b/15 / VD5: a substitute decision is inferred, never a stored flag. A gate whose
// resolver is an org admin who is NOT its assignee (assigned_to null counts as different)
// was decided by the admin acting as tier-1b substitute (ADR 0045 §5) — never rendered as
// the persona deciding.
function resolverLabel(a: Approval, membersById: Map<string, OrgMember>): string {
  if (!a.resolved_by) return "";
  // phase-b/17 / VD5, Review Note 2: an auto decision is keyed on `patch_data.auto === true`,
  // NEVER on "resolver is an admin" (that is the S3 substitute case). It must be impossible
  // to mistake an auto decision for a person having individually considered the gate.
  const payload = safeParse<AutoDecisionPayload>(a.patch_data);
  if (payload?.auto === true) {
    const admin = memberName(membersById.get(payload.enabled_by), payload.enabled_by);
    return `Decided by an agent — turned on by ${admin} · ${payload.model}`;
  }
  const who = membersById.get(a.resolved_by);
  const name = memberName(who, a.resolved_by);
  const isSubstitute = who?.role === "admin" && a.resolved_by !== a.assigned_to;
  return `Resolved by ${name}${isSubstitute ? " — standing in for the assignee" : ""}`;
}

// unit S7 (ADR 0113 §1/VD9): the latest non-superseded `feature_spec` packet, if any —
// section 03's card renders its contents through the shared `PacketContents`. Packets are
// not guaranteed newest-first, so pick the highest `version`.
function latestFeatureSpecPacket(packets: Packet[]): Packet | undefined {
  const candidates = packets.filter((p) => p.type === "feature_spec" && p.status !== "superseded");
  if (candidates.length === 0) return undefined;
  return candidates.reduce((best, p) => (p.version > best.version ? p : best));
}

// unit U46 (ADR 0240, spec phase-b/89 VD6): the criteria the test plan is read against — those
// of the newest SIGNED `feature_spec` on the request. [] when none is signed or it lists none.
function signedSpecCriteria(packets: Packet[]): string[] {
  const signed = packets.filter((p) => p.type === "feature_spec" && p.status === "signed");
  if (signed.length === 0) return [];
  const best = signed.reduce((b, p) => (p.version > b.version ? p : b));
  const list = best.payload_json?.acceptance_criteria;
  return Array.isArray(list) ? list.filter((c): c is string => typeof c === "string") : [];
}

// spec phase-b/87 (VD10): "What this run read" — the context manifest of the newest planning
// packet of THIS phase (not the latest packet: Design's would otherwise show on Analysis).
// Words only, never colour alone (ADR 0162).
function runInputsManifest(packets: Packet[], phase: string): { manifest: ContextManifest; packet: Packet } | undefined {
  let best: { manifest: ContextManifest; packet: Packet } | undefined;
  for (const p of packets) {
    if (p.type !== "feature_spec") continue;
    const m = p.payload_json?.context_manifest as ContextManifest | undefined;
    if (!m || m.phase !== phase) continue;
    if (!best || p.created_at > best.packet.created_at) best = { manifest: m, packet: p };
  }
  return best;
}

function runInputsFailure(dossier: Dossier, packets: Packet[], phase: string) {
  const err = dossier.run_inputs_error;
  if (!err || err.phase !== phase) return undefined;
  const found = runInputsManifest(packets, phase);
  return !found || err.at > found.packet.created_at ? err : undefined;
}

function hasRunInputsPanel(dossier: Dossier, packets: Packet[], phase: string): boolean {
  return !!runInputsManifest(packets, phase) || !!runInputsFailure(dossier, packets, phase);
}

function runInputsRowText(r: ContextManifestRow): string {
  if (r.state === "none") return `${r.label} — ${r.reason ?? "none"}`;
  const chars = `${r.chars_kept ?? 0} characters`;
  let text: string;
  switch (r.key) {
    case "brief":
      text = `${r.label} — v${r.version ?? "?"}, ${chars}`;
      break;
    case "intake_answers":
      text = `${r.label} — ${r.count}, ${chars}`;
      break;
    case "learnings":
      text = `${r.label} — ${r.count} rows`;
      break;
    case "session_digests":
      text = `${r.label} — ${r.count}`;
      break;
    case "repo_docs":
      text = `${r.label} — ${r.count} pages, ${chars}`;
      break;
    case "build_commands":
      text = `${r.label} — ${r.count} pages, ${chars}`;
      break;
    case "gate_conditions":
      text = `${r.label} — ${r.count}`;
      break;
    case "repo_profile":
      text = `${r.label} — ${chars}`;
      break;
    case "code_facts":
      text = `${r.label} — ${r.count} files from the brief`;
      break;
    default:
      text = `${r.label} — ${r.count}`;
  }
  if (r.state === "trimmed") {
    text += ` — kept ${r.chars_kept} of ${r.chars_total} in the prompt`;
    // ADR 0247: the rest is read in a separate pass and reaches the run as notes, never dropped.
    if (r.pass_chars) text += `; the other ${r.pass_chars} read in a separate pass`;
  }
  // spec phase-b/96 (VD8): a chosen page too big for the slot is read whole in a separate pass, never cut.
  if (r.key === "repo_docs" && r.chosen && r.pass_chars) {
    text += `; ${r.pass_chars} characters of chosen pages read in a separate pass`;
  }
  return text;
}

// spec phase-b/96 (VD12): why each repo-docs page was chosen, in words.
const REPO_DOCS_REASON: Record<string, string> = {
  fixed: "always read",
  block: "part the brief names",
  link: "linked from a chosen page",
  picker: "picked for this request",
  "plan asked": "the plan asked for it",
};

// spec phase-b/96 (owner, 2026-10-12): why the run did not fetch a page the plan asked for.
const IGNORED_ASK_NOTE: Record<string, string> = {
  "second ask": "asked a second time",
  "not in the table of contents": "not in the repo docs",
  "already read": "already read",
};

// spec phase-b/96 (VD12): the chosen and not-chosen lists under the repo-docs line. The
// not-chosen list is never shortened — it is the only place a skipped needed page shows
// (Review Note 1). Older runs carry no `chosen` and show nothing here.
function RepoDocsChoice({ r }: { r: ContextManifestRow }) {
  if (!r.chosen) return null;
  const skipped = r.skipped ?? [];
  const gone = r.gone ?? [];
  const asks = r.ignored_asks ?? [];
  return (
    <div className="ml-4 mt-1 flex flex-col gap-1">
      <details>
        <summary className="cursor-pointer">Chosen ({r.chosen.length})</summary>
        <ul className="m-0 list-disc pl-5">
          {r.chosen.map((c) => (
            <li key={c.key}>
              {c.key} — {REPO_DOCS_REASON[c.reason] ?? c.reason}
            </li>
          ))}
        </ul>
      </details>
      <details>
        <summary className="cursor-pointer">Not chosen ({skipped.length})</summary>
        <ul className="m-0 list-disc pl-5">
          {skipped.map((key) => (
            <li key={key}>{key}</li>
          ))}
        </ul>
      </details>
      {gone.length > 0 && <p className="m-0">No longer in the repo docs: {gone.join(", ")}</p>}
      {asks.length > 0 && (
        <p className="m-0">
          The plan asked for pages it did not get:{" "}
          {asks.map((a) => `${a.key} (${IGNORED_ASK_NOTE[a.note] ?? a.note})`).join(", ")}
        </p>
      )}
    </div>
  );
}

function RunInputsPanel({ dossier, packets, phase }: { dossier: Dossier; packets: Packet[]; phase: string }) {
  const failure = runInputsFailure(dossier, packets, phase);
  const found = runInputsManifest(packets, phase);
  if (!failure && !found) return null;
  return (
    <section className="mb-3 rounded-md border border-border bg-surface px-3 py-2 text-sm" aria-label="What this run read">
      <h3 className="m-0 mb-1 text-sm font-semibold text-fg">What this run read</h3>
      {failure ? (
        <p className="m-0 text-fg">This run did not start: {failure.reason}</p>
      ) : (
        found && (
          <>
            <ul className="m-0 list-none p-0">
              {found.manifest.inputs.map((r) => (
                <li key={r.key}>
                  {runInputsRowText(r)}
                  {r.key === "repo_docs" && <RepoDocsChoice r={r} />}
                </li>
              ))}
            </ul>
            <p className="m-0 mt-1 text-xs text-muted">
              Read {formatDateTime(found.packet.created_at)}, context {(found.manifest.context_version ?? "").slice(0, 12)}
            </p>
          </>
        )
      )}
    </section>
  );
}

// spec phase-b/58 (ADR 0187 §3): an empty artifact says who produces it and links where — or
// says honestly why there is nothing to link. Words carry the actor, never colour or icon alone.
function ArtifactEmpty({ children }: { children: React.ReactNode }) {
  return <p className="m-0 text-sm text-muted">{children}</p>;
}

// spec phase-b/58 (ADR 0187 §1/§2, ADR 0113 §5): the product's section text a §12/§11 signer
// signs, led by what moved since the product's last signature. A lead-in, never a gate — a
// missing diff leaves the sign controls exactly as usable as before.
function BaselineArtifact({
  sectionNumber,
  artifact,
  productHref,
  membersById,
}: {
  sectionNumber: string;
  artifact: NonNullable<Dossier["section_artifacts"]>[string];
  productHref: string | null;
  membersById: Map<string, OrgMember>;
}) {
  const [diffOpen, setDiffOpen] = useState(true);
  const signed = artifact.last_signed;
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      {/* unit U26 (ADR 0213 §1, spec phase-b/73 VD9): this whole block is the product's,
          never interleaved unlabelled with the feature-layer blocks that sit beside it
          (§11's `FeatureRiskLayer`s) — same heading shape session A gave §12's entries. */}
      <p className="m-0 flex flex-wrap items-center gap-x-2 text-xs font-medium text-muted">
        <span>{productSectionHeading(sectionNumber, artifact.version ?? "?")}</span>
        {productHref && (
          <>
            <span aria-hidden>·</span>
            <Link to={productHref}>Open on Product</Link>
          </>
        )}
      </p>
      <p className="m-0 flex flex-wrap items-center gap-x-2 text-xs text-muted">
        <span>
          {signed
            ? `last signed at version ${signed.version} by ${memberName(membersById.get(signed.by), signed.by)}, ${formatDateTime(signed.at)}`
            : "not signed yet"}
        </span>
      </p>
      {artifact.prose_diff && (
        <div className="flex flex-col gap-2">
          <Button variant="ghost" size="sm" className="self-start" aria-expanded={diffOpen} onClick={() => setDiffOpen((v) => !v)}>
            <ChevronDown className={`size-3.5 transition-transform ${diffOpen ? "" : "-rotate-90"}`} aria-hidden />
            What changed since it was last signed
          </Button>
          {diffOpen && <UnifiedDiff diff={artifact.prose_diff} />}
        </div>
      )}
      <Clamped>
        <Markdown>{artifact.text ?? ""}</Markdown>
      </Clamped>
    </div>
  );
}

// unit U21 (ADR 0208 §1): one of §11's two feature-risk layers — a heading and its list,
// or "None found yet." when this layer alone is empty (the other layer has content).
function FeatureRiskLayer({
  heading,
  risks,
  criteria,
}: {
  heading: string;
  risks: FeatureRisk[];
  // unit U46 (ADR 0240, VD7): passed for the spec-writing layer only — never the after-build one.
  criteria?: string[];
}) {
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <p className="m-0 text-xs font-medium text-muted">{heading}</p>
      {risks.length === 0 ? (
        <p className="m-0 text-sm text-muted">{FEATURE_RISKS.layerEmpty}</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {risks.map((r, i) => (
            <li key={i} className="flex flex-col gap-0.5">
              <span className="text-sm text-fg">{r.risk}</span>
              <span className="text-sm text-muted">{r.why}</span>
              <span className="text-xs text-muted">{r.source}</span>
              {criteria && (
                <span className="text-xs text-muted">
                  {Number.isInteger(r.criterion) && r.criterion! >= 1 && r.criterion! <= criteria.length
                    ? FEATURE_RISKS.checkedBy(r.criterion!)
                    : FEATURE_RISKS.noCriterion}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// unit U24 (ADR 0212 §4, spec phase-b/73 VD3): one of §12's two feature-terms layers — a
// heading and its list. A term sourced from the product's own §12 glossary carries that
// heading beneath it with a link; one sourced "new to this product" carries no such line
// (ADR 0213 §2 — the full glossary is never rendered here, only the entries this feature
// names).
function FeatureTermLayer({
  heading,
  terms,
  productVersion,
  productHref,
}: {
  heading: string;
  terms: FeatureTerm[];
  productVersion?: number | string;
  productHref: string | null;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <p className="m-0 text-xs font-medium text-muted">{heading}</p>
      {terms.length === 0 ? (
        <p className="m-0 text-sm text-muted">{FEATURE_TERMS.layerEmpty}</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {terms.map((t, i) => (
            <li key={i} className="flex flex-col gap-0.5">
              <span className="text-sm font-medium text-fg">{t.term}</span>
              <span className="text-sm text-muted">{t.meaning}</span>
              {t.source !== "new to this product" && (
                <span className="text-xs text-muted">
                  {productVersion != null ? FEATURE_TERMS.productHeading(productVersion) : t.source}
                  {productHref && (
                    <>
                      {" "}
                      · <Link to={productHref}>Open on Product</Link>
                    </>
                  )}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// unit U15 (ADR 0194 §1, ADR 0196 §2): the feature's own scope, leading §01/§03 above the
// unchanged `BaselineArtifact` below it — never in place of it (Review Note 4). Absent
// brief and no error: renders nothing extra, so a pre-migration dossier's card stays
// byte-identical to today's (ADR 0187 §3, Review Note 3 of tasks/04). `dispatch` is the
// level-1 gate's own already-joined block/seam names (never re-derived, Review Note 5) —
// a touched key with no match there falls back to a humanised label, never the raw key.
function FeatureBriefLead({
  brief,
  briefError,
  sectionArtifacts,
  dispatch,
  approvals,
  persona,
  viewHref,
}: {
  brief: FeatureBrief | null | undefined;
  briefError: string | null | undefined;
  sectionArtifacts: Dossier["section_artifacts"];
  dispatch: Level1Dispatch | null;
  approvals?: Approval[];
  persona?: string;
  viewHref?: string | null;
}) {
  if (!brief) {
    return briefError ? <ArtifactEmpty>{`${FEATURE_BRIEF.briefFailed} ${briefError}`}</ArtifactEmpty> : null;
  }
  const blockName = (key: string) => dispatch?.blocks?.find((b) => b.block_key === key)?.name ?? humaniseKey(key);
  const touched = [
    ...brief.touches.block_keys.map(blockName),
    ...brief.touches.seam_keys.map(humaniseKey),
    ...brief.touches.repos,
  ];
  // spec phase-b/69 VD11: once the brief's decisions carry a `persona` they are routed
  // questions — show how many are open and answered for this section's accountable persona
  // (an old `for:` brief keeps its stored list below).
  const routed = brief.decisions_needed.some((d) => d.persona);
  let openCount = 0;
  let answeredCount = 0;
  if (routed) {
    for (const a of approvals ?? []) {
      if (a.type !== "planning_question" || a.persona !== persona) continue;
      const n = safeParse<{ questions?: unknown[] }>(a.patch_data)?.questions?.length ?? 1;
      if (a.status === "pending") openCount += n;
      else if (a.status === "approved") answeredCount += n;
    }
  }
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <p className="m-0 flex flex-wrap items-center gap-x-2 text-xs text-muted">
        <span>{FEATURE_BRIEF.leadHeading(brief.version)}</span>
        <span aria-hidden>·</span>
        <span>{FEATURE_BRIEF.leadDraftedBy}, {formatDateTime(brief.drafted_at)}</span>
      </p>
      <p className="m-0 text-sm leading-relaxed text-fg">{brief.meaning}</p>
      {touched.length > 0 && (
        <p className="m-0 text-xs text-muted">Touches: {touched.join(", ")}</p>
      )}
      <p className="m-0 text-xs font-medium text-muted">{FEATURE_BRIEF.decisionsHeading}</p>
      {brief.decisions_needed.length === 0 ? (
        <p className="m-0 text-sm text-muted">{FEATURE_BRIEF.decisionsNone}</p>
      ) : routed ? (
        <p className="m-0 text-sm text-fg">
          {FEATURE_BRIEF.questionCounts(openCount, answeredCount)}
          {viewHref && (
            <>
              {" — "}
              <a href={viewHref}>{FEATURE_BRIEF.questionsView}</a>
            </>
          )}
        </p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-1 p-0">
          {brief.decisions_needed.map((d, i) => (
            <li key={i} className="text-sm text-fg">
              {d.question}
              {d.options && d.options.length > 0 && <span className="text-muted"> ({d.options.map((o) => (typeof o === "string" ? o : o.text)).join(" / ")})</span>}
            </li>
          ))}
        </ul>
      )}
      {brief.sources.length > 0 && (
        <p className="m-0 text-xs text-muted">
          {brief.sources.map((s, i) => {
            const current = sectionArtifacts?.[s.arc42_section];
            const stale = current?.version != null && s.version_read != null && current.version !== s.version_read;
            return (
              <span key={i}>
                {i > 0 && "; "}
                {ARC42_SECTION_LABEL[s.arc42_section] ?? `Section ${s.arc42_section}`}
                {stale ? ` moved since (read v${s.version_read}, now v${current!.version})` : " unchanged since it was read"}
              </span>
            );
          })}
        </p>
      )}
    </div>
  );
}

// spec phase-b/60 (ADR 0189 §3): what the request's earlier decisions said. Content, never a
// control — a learning never disables a sign control (ADR 0039, ADR 0113 §1). Steps are keyed by
// the sequence's own step keys (ADR 0185's one ordering source).
const LEARNING_EVENT_LABEL: Record<LearningEvent, string> = {
  sent_back: "Sent back",
  approved_with_conditions: "Approved with conditions",
  rejected: "Rejected",
  recommendation_promoted: "Advice promoted",
};
const GATE_STEP: Record<string, string> = {
  level_1_decision: "level_1",
  feature_scope: "business_stakeholder",
  ux_intent: "ux_designer",
  security_review: "security_compliance",
  test_coverage: "qa_test_owner",
};
const SECTION_STEP: Record<string, string> = { "12": "domain_expert", "11": "tech_lead" };

// spec phase-b/72 (ADR 0210 §2–§3): routes a composed log entry's own `gate` to the
// dossier section card it belongs under. Total for today's entries, silent for any
// gate/type not listed — an unrouted entry still appears in the unfiltered full log.
const GATE_SECTION: Record<string, string> = {
  feature_spec: "03",
  level_2: "03",
  level_1_decision: "03",
  gate_question: "03",
  test_coverage: "10",
  build_started: "10",
  build_finished: "10",
  feature_scope: "01",
};

// The step an entry came from (a recommendation's origin_type is its attached gate's type);
// undefined for an origin that is not a sequence step.
function learningStepKey(l: DossierLearning): string | undefined {
  return l.origin_kind === "section" ? SECTION_STEP[l.origin_type] : GATE_STEP[l.origin_type];
}

function learningOrigin(l: DossierLearning): string {
  const key = learningStepKey(l);
  if (key === "level_1") return "the scope decision";
  return key ? stepLabel(key) : l.origin_type.replace(/_/g, " ");
}

function LearningsList({
  entries,
  membersById,
}: {
  entries: DossierLearning[];
  membersById: Map<string, OrgMember>;
}) {
  return (
    <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
      {entries.map((l) => (
        <li key={l.id} className="flex flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-x-2 text-xs text-faint">
            <span className="font-medium text-muted">{LEARNING_EVENT_LABEL[l.event] ?? l.event}</span>
            <span aria-hidden>·</span>
            <span>from {learningOrigin(l)}</span>
            <span aria-hidden>·</span>
            <span>
              {l.author_persona ? `${personaLabel(l.author_persona)}, ` : ""}
              {l.author_user_id ? memberName(membersById.get(l.author_user_id), l.author_user_id) : "unknown"}
            </span>
            <span aria-hidden>·</span>
            <span>{formatDateTime(l.created_at)}</span>
          </div>
          <p className="m-0 whitespace-pre-wrap text-sm text-fg">{l.text}</p>
        </li>
      ))}
    </ul>
  );
}

// On a live card: only entries from steps that PRECEDE it in the request's sequence — no persona
// filter (the §11 signer must see §12's send-back). A grandfathered request has no sequence, so
// every entry, oldest first. Nothing renders for an empty ledger (no empty box).
function EarlierLearnings({
  dossier,
  stepKey,
  live,
  membersById,
}: {
  dossier: Dossier;
  stepKey: string;
  live: boolean;
  membersById: Map<string, OrgMember>;
}) {
  if (!live || dossier.status !== "open") return null;
  const all = dossier.learnings ?? [];
  const seq = dossier.request_sequence;
  let entries = all;
  if (seq?.sequenced) {
    const liveIdx = seq.steps.findIndex((s) => s.key === stepKey);
    if (liveIdx < 0) return null;
    entries = all.filter((l) => {
      const k = learningStepKey(l);
      if (!k) return true; // not a sequence step (e.g. a planning question) — it came earlier
      const i = seq.steps.findIndex((s) => s.key === k);
      return i >= 0 && i < liveIdx;
    });
  }
  if (entries.length === 0) return null;
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <h4 className="m-0 text-xs font-medium text-muted">What earlier steps learned</h4>
      <LearningsList entries={[...entries].reverse()} membersById={membersById} />
    </div>
  );
}

function promotedIdsOf(dossier: Dossier): Set<string> {
  return new Set((dossier.learnings ?? []).filter((l) => l.event === "recommendation_promoted").map((l) => l.origin_id));
}

// unit U38 (ADR 0219 §2-§5 Review, spec phase-b/81 VD4): the section's own content —
// everything a signer is asked to read before deciding. Factored out of `SectionCard` so
// there is exactly one render path for it: `SectionCard` calls this read-only, from the
// page; the sign-off pop-up tab (`SignoffPanel`, below) calls it interactively, rendering
// the action control beneath it itself (VD5) — this function never renders a control, so
// the two callers can never silently fork what a signer is shown (ADR 0113 §1).
function SectionCardBody({
  section,
  dossier,
  packets,
  gate,
  artifact,
  interactive,
  orgId,
  membersById,
  canAct,
  onAction,
  error,
}: {
  section: DossierSection;
  dossier: Dossier;
  packets: Packet[];
  gate: Approval | undefined;
  artifact: NonNullable<Dossier["section_artifacts"]>[string] | undefined;
  // Documents the two call sites' intent (VD4): the action control it gates is rendered by
  // the caller, beneath this function's output — carried here only as a test/review hook
  // (the `data-interactive` attribute below), never a content branch.
  interactive: boolean;
  orgId: string | undefined;
  membersById: Map<string, OrgMember>;
  canAct: boolean;
  onAction: () => void;
  error: string | null;
}) {
  const status = dossier.sections[section.key];
  const isDirectRatify = directRatifySections(dossier).has(section.key);
  // spec phase-b/57 (ADR 0185): a sequenced request's §11/§12 sign-off is only decidable on its turn
  // (an approvals-backed gate simply does not exist before it), so no control renders early.
  const notYetLive = isNotYetLive(dossier, section.persona);
  const sentBack = dossier.section_sent_back?.[section.key];
  // unit U14 (ADR 0192 §4, VD4b): an in-flight no-PR dossier opened before this unit can
  // still have §11 parked at `waiting_for_pr` — §11 alone accepts that status too, so its
  // sign-off is not stranded. Every other direct-ratify section keeps `pending_review`-only.
  const sectionIsLive =
    status === "pending_review" || (section.key === "11" && status === "waiting_for_pr");
  const resolved = resolverLabel(gate ?? ({} as Approval), membersById);
  const parsedPayload = gate ? safeParse<AutoDecisionPayload>(gate.patch_data) : null;
  const autoPayload = parsedPayload?.auto === true ? parsedPayload : null;
  // unit A7 (ADR 0114 §4, VD10): section 03's own `feature_spec` packet is the source for
  // the same one-click recycle-reason suggestions the Inbox card offers. Also read on §11
  // (unit U21, ADR 0208 §2 VD6) for the spec-writing risks layer.
  const specPacket =
    section.key === "03" || section.key === "11" || section.key === "12" ? latestFeatureSpecPacket(packets) : undefined;
  // unit U21 (ADR 0208 §2 VD6): §11's spec-writing risks layer reads the current
  // `feature_spec` packet's own `risks`; the after-build layer reads the newest
  // `test_coverage` brief append entry that carries `risks`.
  const specRisks =
    section.key === "11" && Array.isArray(specPacket?.payload_json?.risks)
      ? (specPacket!.payload_json.risks as FeatureRisk[])
      : [];
  // unit U24 (ADR 0212 §4, spec phase-b/73 VD2/VD3): the spec-writing terms layer reads
  // the current `feature_spec` packet's own `terms`, same shape as the risks layer above;
  // the intake layer reads the dossier meta the intake pass stored.
  const specTerms: FeatureTerm[] =
    section.key === "12" && Array.isArray(specPacket?.payload_json?.terms)
      ? (specPacket!.payload_json.terms as FeatureTerm[])
      : [];
  const intakeTerms: FeatureTerm[] = section.key === "12" ? dossier.terms ?? [] : [];
  const buildRisks =
    section.key === "11"
      ? [...(dossier.feature_brief?.appends ?? [])]
          .reverse()
          .find((a) => a.gate === "test_coverage" && Array.isArray(a.risks))?.risks ?? []
      : [];
  // ADR 0230 §6: on section 01 once ratified, the closing go/no-go shows the app's review of
  // every PR beside it — advisory, it never holds the decision. (ADR 0179's merge-gate
  // ledger is gone: the app holds no merge decision, ADR 0230 §1.)
  const closingGateOpen = section.key === "01" && status === "ratified" && gate?.status === "pending";
  // unit U14 (ADR 0192 §1, VD1): the RICE block is go/no-go advice — it renders only at the
  // closing `feature_scope` gate (§01 pending, status NOT `pending_review` — covers
  // `ratified` and the PM-fallback `not_required`, Review Note 2) or on the closed record.
  // Never while §01 is `pending_review` (the intake gate, sequenced or legacy alike).
  const showFeatureScore =
    section.key === "01" &&
    ((gate?.status === "pending" && status !== "pending_review") || dossier.status === "closed");
  // unit U15 (ADR 0196 §2): §01/§03's brief lead joins the level-1 gate's own already-computed
  // dispatch for block/seam names — the same source `ScopePanel` reads, never re-derived.
  const briefDispatch = dossier.level_1
    ? safeParse<{ dispatch: Level1Dispatch }>(dossier.level_1.patch_data)?.dispatch ?? null
    : null;
  const productHref = orgId ? `/orgs/${orgId}/product?tab=setup&step=review#section-${section.key}` : null;
  const sessionLink =
    orgId && dossier.session_id ? (
      <Link to={`/orgs/${orgId}/sessions/${dossier.session_id}`}>the session</Link>
    ) : null;
  // ADR 0216 correction 2026-09-30 (c): the live read first — this request's newest build per
  // PR link — and the gate's copy saved at open only when there is no live evidence.
  const savedEvidence =
    section.key === "10" && gate ? safeParse<{ build_evidence?: BuildEvidence }>(gate.patch_data)?.build_evidence : undefined;
  const builds: BuildEvidence[] =
    section.key !== "10"
      ? []
      : artifact?.builds?.length
        ? artifact.builds
        : artifact?.build_evidence
          ? [artifact.build_evidence]
          : savedEvidence
            ? [savedEvidence]
            : [];
  // unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, or its failure marker —
  // read off the gate's own patch_data first (the live copy), falling back to the
  // section artifact's copy (the same read that seeds it, kept in sync by the server).
  const testPlan =
    section.key === "10"
      ? (gate ? safeParse<{ test_plan?: TestPlanArtifact }>(gate.patch_data)?.test_plan : undefined) ?? artifact?.test_plan
      : undefined;
  const waitingOnEarlier = notYetLive && isDirectRatify && sectionIsLive;
  const waitingOnSomeone =
    !canAct && !waitingOnEarlier && status !== "unstarted" && status !== "waiting_for_pr" && status !== "waiting_for_build" && status !== "ratified";
  const isLive = dossier.request_sequence?.sequenced
    ? sequenceStep(dossier, section.persona)?.state === "live"
    : isDirectRatify
      ? status === "pending_review"
      : gate?.status === "pending";

  return (
    <div className={CARD_BODY} data-interactive={interactive}>
      {(section.key === "01" || section.key === "03") && (
        <FeatureBriefLead
          brief={dossier.feature_brief}
          briefError={dossier.feature_brief_error}
          sectionArtifacts={dossier.section_artifacts}
          dispatch={briefDispatch}
          approvals={dossier.approvals}
          persona={section.persona}
          viewHref="#waiting-on-you"
        />
      )}
      <FeatureBriefLogView
        entries={dossier.feature_brief_log?.filter((e) => e.gate != null && GATE_SECTION[e.gate] === section.key)}
      />

      {section.key === "03" &&
        (specPacket ? (
          <div className="rounded-md border border-border bg-surface-sunken px-4 py-3">
            <Clamped>
              <PacketContents packet={specPacket} />
            </Clamped>
          </div>
        ) : (
          <ArtifactEmpty>
            No spec yet — it is written when the tech lead marks the plan ready to build.{" "}
            {sessionLink ? <>Follow it in {sessionLink}.</> : "No session is attached to this request."}
          </ArtifactEmpty>
        ))}

      {/* unit U24 (ADR 0213 §2): §12 leads with the terms this feature uses, never the
          full product glossary — a spec-layer list when a spec exists, the intake-layer
          list beneath it as history. §11 shows three layers — product incidents, then
          the feature's own risks from the spec call and the after-build QE call (Review
          Note 3: neither feature layer waits on the other; both render as soon as their
          source exists). */}
      {section.key === "12" &&
        (specTerms.length === 0 && intakeTerms.length === 0 ? (
          <ArtifactEmpty>
            {BUSINESS_TERMS_EMPTY} {productHref && <Link to={productHref}>Open on Product</Link>}
          </ArtifactEmpty>
        ) : (
          <>
            {specTerms.length > 0 && (
              <FeatureTermLayer
                heading={FEATURE_TERMS.specHeading}
                terms={specTerms}
                productVersion={artifact?.version}
                productHref={productHref}
              />
            )}
            <FeatureTermLayer
              heading={FEATURE_TERMS.intakeHeading}
              terms={intakeTerms}
              productVersion={artifact?.version}
              productHref={productHref}
            />
          </>
        ))}

      {section.key === "11" && (
        <>
          {artifact?.text != null ? (
            <BaselineArtifact sectionNumber={section.key} artifact={artifact} productHref={productHref} membersById={membersById} />
          ) : (
            <ArtifactEmpty>{FEATURE_RISKS.productEmpty}</ArtifactEmpty>
          )}
          {specRisks.length === 0 && buildRisks.length === 0 ? (
            <ArtifactEmpty>{FEATURE_RISKS.bothEmpty}</ArtifactEmpty>
          ) : (
            <>
              <FeatureRiskLayer
                heading={FEATURE_RISKS.specHeading}
                risks={specRisks}
                criteria={
                  Array.isArray(specPacket?.payload_json?.acceptance_criteria)
                    ? (specPacket!.payload_json.acceptance_criteria as string[])
                    : []
                }
              />
              <FeatureRiskLayer heading={FEATURE_RISKS.buildHeading} risks={buildRisks} />
            </>
          )}
        </>
      )}

      {/* unit U14 (ADR 0192 §1/§3, VD7, Review Note 9): while §01 is pending_review the
          card carries the product's own §01 words plus honest framing — never a number,
          never an input, on a PR and a no-PR request alike. */}
      {section.key === "01" && status === "pending_review" && (
        <>
          {artifact?.text != null && (
            <BaselineArtifact sectionNumber={section.key} artifact={artifact} productHref={productHref} membersById={membersById} />
          )}
          <ArtifactEmpty>
            The value estimate is completed when the final go/no-go opens, where it is decided.
            {sessionLink && <> Follow the work in {sessionLink}.</>}
          </ArtifactEmpty>
        </>
      )}

      {section.key === "10" &&
        (builds.length > 0 ? (
          builds.map((buildEvidence) => (
            <div
              key={buildEvidence.run_id ?? buildEvidence.pr_url}
              className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3"
            >
              <p className="m-0 flex flex-wrap items-center gap-x-2 text-xs text-muted">
                <span>The build&apos;s test run</span>
                {buildEvidence.pr_number != null && (
                  <>
                    <span aria-hidden>·</span>
                    {buildEvidence.pr_url ? (
                      <a href={buildEvidence.pr_url} target="_blank" rel="noreferrer">
                        PR #{buildEvidence.pr_number}
                      </a>
                    ) : (
                      <span>PR #{buildEvidence.pr_number}</span>
                    )}
                  </>
                )}
                <span aria-hidden>·</span>
                <span>{buildEvidence.status}</span>
                {orgId && buildEvidence.run_id && (
                  <>
                    <span aria-hidden>·</span>
                    <Link to={`/orgs/${orgId}/runs/${buildEvidence.run_id}`}>Open the run</Link>
                  </>
                )}
              </p>
              {buildEvidence.report ? (
                <Clamped>
                  <Markdown>{buildEvidence.report}</Markdown>
                </Clamped>
              ) : (
                <ArtifactEmpty>The run recorded no report.</ArtifactEmpty>
              )}
            </div>
          ))
        ) : status === "waiting_for_build" ? (
          <ArtifactEmpty>
            No test results yet — the build produces them.{" "}
            {sessionLink ? <>Follow it in {sessionLink}.</> : "No session is attached to this request."}
          </ArtifactEmpty>
        ) : status === "waiting_for_pr" ? (
          <ArtifactEmpty>
            No test results — no pull request was given when this request opened. They arrive once a build run
            exists for a pull request.
          </ArtifactEmpty>
        ) : gate ? (
          <ArtifactEmpty>
            No build test run is attached to this sign-off — the build attaches it when it runs.{" "}
            {sessionLink ? <>Follow it in {sessionLink}.</> : "No session is attached to this request."}
          </ArtifactEmpty>
        ) : null)}

      {/* unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, or its failure
          marker — beside the build evidence above, never merged into it. Never a
          persona-keyed branch (ADR 0113 §4's one-card rule). */}
      {section.key === "10" && testPlan?.test_plan_error && (
        <ArtifactEmpty>
          {testPlan.test_plan_error.includes("no signed feature_spec") ? (
            TEST_PLAN.unsignedSpec
          ) : (
            <>
              {TEST_PLAN.errorPrefix} {testPlan.test_plan_error}
              <br />
              {TEST_PLAN.errorNote}
            </>
          )}
        </ArtifactEmpty>
      )}
      {section.key === "10" && testPlan && !testPlan.test_plan_error && (
        <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
          <p className="m-0 text-xs font-medium text-muted">{TEST_PLAN.panelLabel}</p>
          {testPlan.plain_summary && <p className="m-0 text-sm">{testPlan.plain_summary}</p>}
          {testPlan.coverage_notes && (
            <p className="m-0 text-sm">
              <strong>{TEST_PLAN.coverageNotesLabel}:</strong> {testPlan.coverage_notes}
            </p>
          )}
          {testPlan.cases && testPlan.cases.length > 0 && (
            <TestPlanByCriterion criteria={signedSpecCriteria(packets)} cases={testPlan.cases} />
          )}
        </div>
      )}
      {/* unit U30 (ADR 0187 §3, spec phase-b/73 `tasks/08`): the one case Approvals.tsx's
          own `test_coverage` card already names (`TEST_PLAN.noneYet`) but this card
          didn't — no packet and no failed `qe-draft` run means the QE agent hasn't run
          yet, never a bare gap. */}
      {section.key === "10" && gate && !testPlan && (
        <ArtifactEmpty>{TEST_PLAN.noneYet}</ArtifactEmpty>
      )}

      {showFeatureScore && (
        <FeatureScoreBlock
          dossier={dossier}
          canEdit={canAct}
          onAction={onAction}
          runHref={orgId && dossier.primary_run_id ? `/orgs/${orgId}/runs/${dossier.primary_run_id}` : null}
        />
      )}

      {gate && gate.status !== "pending" && resolved && (
        <p className="m-0 flex items-center gap-1.5 text-xs text-muted">
          {autoPayload && <Bot className="size-3.5 text-info" aria-hidden />}
          {resolved}
        </p>
      )}
      {section.key === "03" && !gate && status === "ratified" && (
        <p className="m-0 text-xs text-muted">
          There is no separate spec sign-off — the scope decision ratified this section.
        </p>
      )}

      {gate && autoPayload && (
        <Reveal label="Why the agent decided this">
          <p className="m-0 whitespace-pre-wrap">{autoPayload.rationale}</p>
        </Reveal>
      )}

      {closingGateOpen && <PrGoalReviews dossier={dossier} compact />}

      <EarlierLearnings dossier={dossier} stepKey={section.persona} live={isLive} membersById={membersById} />

      {gate && (
        <RecommendationsBlock
          approval={gate}
          recommendations={dossier.recommendations?.[gate.id] ?? []}
          membersById={membersById}
          onAction={onAction}
          promote={canAct && dossier.status === "open" ? { dossierId: dossier.id, promotedIds: promotedIdsOf(dossier) } : undefined}
        />
      )}

      {sentBack && status === "pending_review" && (
        <p className="m-0 text-sm text-muted">
          Sent back by {memberName(membersById.get(sentBack.by), sentBack.by)}: {sentBack.reason}
        </p>
      )}
      {/* phase-b/80 (VD3): informational only, kept as read-only text now the action
          footer these lines used to sit inside is gone. */}
      {waitingOnEarlier && (
        <p className="m-0 text-sm text-muted">{waitingForLabel(dossier, section.persona)}.</p>
      )}
      {waitingOnSomeone && (
        <p className="m-0 text-sm text-muted">Waiting on the {section.personaLabel.toLowerCase()} or an org admin.</p>
      )}
      {error && <p role="alert" className={ALERT}>{error}</p>}
    </div>
  );
}

function SectionCard({
  section,
  dossier,
  assignedToMe,
  isAdmin,
  membersById,
  packets,
  orgId,
  onAction,
}: {
  section: DossierSection;
  dossier: Dossier;
  assignedToMe: Set<string>;
  isAdmin: boolean;
  membersById: Map<string, OrgMember>;
  packets: Packet[];
  orgId: string | undefined;
  onAction: () => void;
}) {
  const status = dossier.sections[section.key];
  const assignedUserId = dossier.claims[section.persona];
  const iAmAssigned = assignedToMe.has(section.persona);
  const gate = findGateApproval(dossier.approvals, section.key);
  const isDirectRatify = directRatifySections(dossier).has(section.key);
  const canAct = iAmAssigned || isAdmin;

  // phase-b/17 (unit S6): the standing auto delegation for this persona, if any. An
  // assigned human or an admin can still act on an unresolved gate (VD6) — auto locks
  // no one out — so `canAct` is untouched.
  const autoDeleg = dossier.auto_delegations?.[section.persona];

  // phase-b/80 (ADR 0219 §1): the same "is this the live one" read `EarlierLearnings` and the
  // `StageStrip` already show on this page — reused here as the collapse/expand seed so there
  // is exactly one source of truth for it, not a second one derived for the toggle.
  const isLive = dossier.request_sequence?.sequenced
    ? sequenceStep(dossier, section.persona)?.state === "live"
    : isDirectRatify
      ? status === "pending_review"
      : gate?.status === "pending";
  const [expanded, setExpanded] = useState(() => isLive);

  return (
    <article id={`section-${section.key}`} className={CARD}>
      <header className={CARD_HEAD}>
        <DisclosureToggle
          open={expanded}
          onToggle={() => setExpanded((v) => !v)}
          className="h-auto min-w-48 flex-1 items-start justify-start gap-2 self-stretch whitespace-normal py-0 text-left"
          label={
            <span className="flex flex-col gap-0.5">
              <h3 className={CARD_TITLE}>{section.label}</h3>
              <span className="text-xs text-muted">Signed by the {section.personaLabel.toLowerCase()}</span>
            </span>
          }
        />
        <SectionStatusBadge status={status} />
        {/* ADR 0222: read-only, everywhere on the page — assigning is now a pop-up-only
            control (`SignoffPanel`), same as every other action on this request. */}
        {autoDeleg ? (
          <Tooltip
            content={`An agent decides for this role. Turned on by ${memberName(membersById.get(autoDeleg.enabled_by), autoDeleg.enabled_by)}.`}
          >
            <span tabIndex={0}>
              <Badge tone="info">
                <Bot aria-hidden />
                Auto
              </Badge>
            </span>
          </Tooltip>
        ) : (
          <span className="text-xs text-muted">
            {assignedUserId ? memberName(membersById.get(assignedUserId), assignedUserId) : "Unassigned"}
          </span>
        )}
      </header>

      {expanded && (
        <SectionCardBody
          section={section}
          dossier={dossier}
          packets={packets}
          gate={gate}
          artifact={dossier.section_artifacts?.[section.key]}
          interactive={false}
          orgId={orgId}
          membersById={membersById}
          canAct={canAct}
          onAction={onAction}
          error={null}
        />
      )}
    </article>
  );
}

// unit U54 (ADR 0262, spec phase-b/97 VD10/VD15): a sign-off in the large panel — the document
// (`SectionCardBody`, still the one render path, ADR 0113 §1) beside a rail that carries what is
// being signed and the two verbs. Each rail row shows only when its source exists. The verbs are
// the same calls the corner pop-up made: `ratifyDossierSection` / `sendBackDossierSection` for
// §11/§12, `DecisionActions` for a gated section. On a phone the rail is one summary line and
// the verbs move to the footer (`DecisionPanel` places `actions`).
function SignoffPanel({
  item,
  section,
  dossier,
  packets,
  isAdmin,
  members,
  membersById,
  orgId,
  items,
  drafts,
  setDrafts,
  onClose,
  onAction,
}: {
  item: RequestFlowItem;
  section: DossierSection;
  dossier: Dossier;
  packets: Packet[];
  isAdmin: boolean;
  members: OrgMember[];
  membersById: Map<string, OrgMember>;
  orgId: string | undefined;
  items: RequestFlowItem[];
  drafts: Record<string, string[]>;
  setDrafts: (update: (current: Record<string, string[]>) => Record<string, string[]>) => void;
  onClose: () => void;
  onAction: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sendingBack, setSendingBack] = useState(false);
  const [backReason, setBackReason] = useState("");

  const gate = findGateApproval(dossier.approvals, section.key);
  const artifact = dossier.section_artifacts?.[section.key];
  const status = dossier.sections[section.key];
  const canAct = item.canAct;
  // The closing go/no-go: §01 past its intake card — `ratified`, or `not_required` when the
  // PM signs it (same test as `showFeatureScore`). It has no send-back (ADR 0230 2026-10-03).
  const isClosingGoNoGo = section.key === "01" && status !== "pending_review";
  const isDirectRatify = directRatifySections(dossier).has(section.key);
  // unit A7 (ADR 0114 §4, VD10, spec phase-b/81 VD5): the same one-click recycle-reason
  // suggestions §03's card carried before S7 deleted them — re-derived here from the
  // current `feature_spec` packet, since nothing stores them anywhere else.
  const specPacket =
    section.key === "03" || section.key === "11" || section.key === "12" ? latestFeatureSpecPacket(packets) : undefined;
  const specAlternatives = Array.isArray(specPacket?.payload_json?.alternatives_considered)
    ? (specPacket!.payload_json.alternatives_considered as { alternative: string; why_not: string }[])
    : [];

  // VD15: each fact shows only when its source exists.
  const version = artifact?.version ?? gate?.current_artifact_versions?.[section.key] ?? (section.key === "03" ? specPacket?.version : undefined);
  const specRisks = Array.isArray(specPacket?.payload_json?.risks) ? (specPacket!.payload_json.risks as FeatureRisk[]) : [];
  const buildRisks =
    section.key === "11"
      ? [...(dossier.feature_brief?.appends ?? [])]
          .reverse()
          .find((a) => a.gate === "test_coverage" && Array.isArray(a.risks))?.risks ?? []
      : [];
  const risks = section.key === "11" ? [...specRisks, ...buildRisks] : section.key === "03" ? specRisks : [];
  // VD18: pending question items on this request in this sign-off's stage — the dock's own list.
  const openQuestions = item.stageKey ? items.filter((i) => i.kind === "question" && i.stageKey === item.stageKey).length : 0;

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const actions = !canAct ? null : isDirectRatify ? (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        <Button variant="success" loading={busy} onClick={() => run(() => ratifyDossierSection(dossier.id, section.key))}>
          <CheckCircle2 className="size-4" aria-hidden />
          Sign off
        </Button>
        {!sendingBack && (
          <Button variant="secondary" onClick={() => setSendingBack(true)}>
            Send back…
          </Button>
        )}
      </div>
      {sendingBack && (
        <div className="flex w-full flex-col gap-2">
          <textarea
            className="min-h-16 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm"
            placeholder="What needs to change before you can sign this?"
            aria-label="Reason for sending back"
            value={backReason}
            onChange={(e) => setBackReason(e.target.value)}
          />
          <div className="flex gap-2">
            <Button
              variant="danger"
              loading={busy}
              disabled={!backReason.trim()}
              onClick={() =>
                run(async () => {
                  await sendBackDossierSection(dossier.id, section.key, backReason.trim());
                  setSendingBack(false);
                  setBackReason("");
                })
              }
            >
              Send back
            </Button>
            <Button variant="secondary" onClick={() => setSendingBack(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </div>
  ) : (
    gate && (
      <DecisionActions
        approval={gate}
        onResolved={onAction}
        canDecide={canAct}
        approveLabel={
          isClosingGoNoGo ? "Approve (go/no-go)" : gate.type === "test_coverage" ? TEST_PLAN.approveLabel : "Approve"
        }
        allowSendBack={!isClosingGoNoGo}
        suggestedReasons={
          section.key === "03" && specAlternatives.length > 0
            ? specAlternatives.map((a) => ({ label: a.alternative, hint: a.why_not, reason: a.alternative }))
            : undefined
        }
      />
    )
  );

  return (
    <DecisionPanel
      item={item}
      subtitle={stageLabel(dossier, item.stageKey)}
      drafts={drafts}
      setDrafts={setDrafts}
      waitingNote={<NotYoursNote persona={section.persona} reason={item.waitingReason} />}
      footerExtra={
        <AssigneeFooter
          item={item}
          dossier={dossier}
          isAdmin={isAdmin}
          members={members}
          membersById={membersById}
          onAction={onAction}
        />
      }
      signoff={({ docRef }) => ({
        doc: (
          <SectionCardBody
            section={section}
            dossier={dossier}
            packets={packets}
            gate={gate}
            artifact={artifact}
            interactive={true}
            orgId={orgId}
            membersById={membersById}
            canAct={canAct}
            onAction={onAction}
            error={null}
          />
        ),
        summary: (
          <>
            You sign{version !== undefined ? ` — Version ${version}` : ""}
            {risks.length > 0 ? ` · ${risks.length} named risk${risks.length === 1 ? "" : "s"}` : ""}
            {openQuestions > 0 ? ` · ${openQuestions} open question${openQuestions === 1 ? "" : "s"}` : ""}
          </>
        ),
        rail: (
          <>
            {version !== undefined && (
              <div className="flex flex-col gap-0.5" data-rail-row="version">
                <p className="m-0 text-xs font-semibold text-fg">You sign</p>
                <p className="m-0 text-sm text-muted">Version {version}</p>
              </div>
            )}
            {risks.length > 0 && (
              <div className="flex flex-col gap-0.5" data-rail-row="risks">
                <p className="m-0 text-xs font-semibold text-fg">Risks</p>
                <p className="m-0 text-sm text-muted">{risks.length} named</p>
                <ul className="m-0 flex list-disc flex-col gap-0.5 pl-4 text-xs text-muted">
                  {risks.map((r, i) => (
                    <li key={i}>{r.risk}</li>
                  ))}
                </ul>
              </div>
            )}
            {openQuestions > 0 && (
              <div className="flex flex-col gap-0.5" data-rail-row="questions">
                <p className="m-0 text-xs font-semibold text-fg">Open questions</p>
                <p className="m-0 text-sm text-muted">{openQuestions}</p>
              </div>
            )}
            {actions && <div data-rail-row="actions">{actions}</div>}
            {error && <p role="alert" className={ALERT}>{error}</p>}
            <DocOutline scrollRef={docRef} />
          </>
        ),
        actions: (
          <>
            {actions}
            {error && <span role="alert" className="text-xs text-danger">{error}</span>}
          </>
        ),
      })}
      onClose={onClose}
      onSent={onAction}
    />
  );
}

// unit U54 (ADR 0262 §11, spec phase-b/97 VD): "Assigned to <name> · Change" in the footer of
// every question and sign-off — the one home of the assignee controls (the old in-body rows,
// the question and sign-off pickers, are gone). "Change" is admin-only (ADR
// 0050); everyone else sees the name. A question reuses `assignDossierPersona` exactly as before
// (it sets the persona claim *and* backfills the approval's `assigned_to`); a sign-off whose
// persona may be covered by an agent also offers the Auto checkbox.
function AssigneeFooter({
  item,
  dossier,
  isAdmin,
  members,
  membersById,
  onAction,
}: {
  item: RequestFlowItem;
  dossier: Dossier;
  isAdmin: boolean;
  members: OrgMember[];
  membersById: Map<string, OrgMember>;
  onAction: () => void;
}) {
  const [changing, setChanging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const persona = item.persona;
  if (!persona) return null;
  const autoDeleg = dossier.auto_delegations?.[persona];
  const autoEligible = item.kind === "signoff" && COVERED_AUTO_PERSONAS.has(persona);
  const resolvedUserId = item.assignedTo ?? dossier.claims[persona] ?? (item.kind === "question" ? orgAdminId(members) : null) ?? null;
  const name = autoDeleg
    ? "Auto"
    : resolvedUserId
      ? memberName(membersById.get(resolvedUserId), resolvedUserId)
      : "Unassigned";

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onAction();
      setChanging(false);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted" data-assignee-footer>
      <span>
        Assigned to <span className="font-medium text-fg">{name}</span>
      </span>
      {isAdmin && !changing && (
        <button
          type="button"
          className="cursor-pointer border-0 bg-transparent p-0 text-xs text-accent-fg underline-offset-2 hover:underline"
          onClick={() => setChanging(true)}
        >
          · Change
        </button>
      )}
      {isAdmin && changing && (
        <>
          {!autoDeleg && (
            <select
              aria-label={`Who answers as ${personaLabel(persona)}`}
              className={`${INPUT} h-7 max-w-44 py-0 text-xs`}
              disabled={busy}
              value={item.assignedTo ?? dossier.claims[persona] ?? ""}
              onChange={(e) => e.target.value && run(() => assignDossierPersona(dossier.id, persona, e.target.value))}
            >
              <option value="">— unassigned —</option>
              {members.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {memberName(m, m.user_id)}
                </option>
              ))}
            </select>
          )}
          {autoEligible && (
            <Tooltip content="Let an agent decide for this role when nobody else does.">
              <label className="flex cursor-pointer items-center gap-1">
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={Boolean(autoDeleg)}
                  onChange={(e) =>
                    run(() =>
                      e.target.checked
                        ? setAutoDelegation(dossier.id, persona)
                        : clearAutoDelegation(dossier.id, persona),
                    )
                  }
                />
                Auto
              </label>
            </Tooltip>
          )}
        </>
      )}
      {error && <span role="alert" className="text-danger">{error}</span>}
    </div>
  );
}

// VD2 + ADR 0222: shown exactly where the buttons would be when the viewer may not act on
// the item — `reason` (a request-level wait, e.g. background work or a missing artifact)
// takes priority over the plain persona-ownership line, since it explains something an
// admin needs to hear too, not just a non-holder.
function NotYoursNote({ persona, reason }: { persona: string; reason?: string }) {
  return (
    <p className="m-0 rounded-md border border-border bg-surface-sunken px-3 py-2 text-sm leading-relaxed text-muted">
      {reason ?? <>For {personaLabel(persona)} — only they or an admin can answer</>}
    </p>
  );
}

// unit U38 (ADR 0219 §2-§4, VD1) + unit U40 (ADR 0221 §1, spec phase-b/83 VD2) + unit U54
// (ADR 0262, spec phase-b/97 VD11): the dock is now only the *launcher* of the large panel
// (`DecisionPanel`). Docked bottom-right, mounted once inside `DossierPage` (no module-level or
// shared state, so two requests in two browser tabs never cross-contaminate). Its tabs are every
// open item on the request; a click on one opens the panel. Renders nothing while empty.
function RequestActionDock({
  items,
  activeId,
  setActiveId,
  collapsed,
  setCollapsed,
  onOpen,
}: {
  items: RequestFlowItem[];
  activeId: string | null;
  setActiveId: (update: (current: string | null) => string | null) => void;
  collapsed: boolean;
  setCollapsed: (update: (current: boolean) => boolean) => void;
  onOpen: (id: string) => void;
}) {
  const idKey = items.map((t) => t.id).join("|");
  const seenIdKey = useRef<string | null>(null);

  // phase-b/81 VD2's poll-safety requirement: the active tab survives a poll tick that
  // resolves a *different* tab, and is only reseated when the id set actually changed.
  useEffect(() => {
    if (seenIdKey.current === idKey) return;
    seenIdKey.current = idKey;
    setActiveId((current) => (current && items.some((t) => t.id === current) ? current : (items[0]?.id ?? null)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idKey]);

  if (items.length === 0) return null;
  const active = items.find((t) => t.id === activeId) ?? items[0];

  return (
    <div
      id="request-dock"
      className="fixed bottom-4 right-4 z-40 flex w-[min(26rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-lg border border-border bg-surface shadow-2"
    >
      <div className="flex items-center gap-1 px-2 py-1.5">
        {collapsed ? (
          <span className="flex-1 truncate px-1 text-xs font-medium text-muted">
            {items.length} open {items.length === 1 ? "item" : "items"}
          </span>
        ) : (
          <div className="flex flex-1 items-center gap-1 overflow-x-auto" role="tablist">
            {items.map((t) => (
              <button
                key={t.id}
                id={`dock-tab-${t.id}`}
                type="button"
                role="tab"
                aria-selected={t.id === active.id}
                title={t.label}
                onClick={() => {
                  setActiveId(() => t.id);
                  onOpen(t.id);
                }}
                className={`max-w-[12rem] shrink-0 truncate rounded-sm px-2.5 py-1 text-xs font-medium ${
                  t.id === active.id ? "bg-accent-soft text-accent-fg" : "text-muted hover:text-fg"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label={collapsed ? "Expand" : "Minimize"}
          onClick={() => setCollapsed((v) => !v)}
        >
          <ChevronDown className={`size-4 transition-transform ${collapsed ? "-rotate-90" : ""}`} aria-hidden />
        </Button>
      </div>
    </div>
  );
}

// unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the `feature_scope`
// gate (Business Stakeholder — the worth-it question), rendered beside §01, never at
// `level_1_decision` (VD7). Deliberately plain: no badge implying a threshold, no
// colour implying pass/fail — it is a number in front of a person who is deciding
// (ADR 0039, Review Note 7/9). The risk score renders on its own line, never combined
// into one figure (Review Note 8).
function FeatureScoreBlock({
  dossier,
  canEdit,
  onAction,
  runHref,
}: {
  dossier: Dossier;
  canEdit: boolean;
  onAction: () => void;
  runHref: string | null;
}) {
  const score: FeatureScore | null | undefined = dossier.feature_score;
  const risk: RiskScore | null | undefined = dossier.risk_score;
  const [reachInput, setReachInput] = useState(score?.reach != null ? String(score.reach) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  function submitReach() {
    const parsed = Number(reachInput);
    if (!reachInput.trim() || Number.isNaN(parsed)) {
      setError("Reach must be a number.");
      return;
    }
    run(() => editFeatureScore(dossier.id, { reach: parsed }));
  }

  function editField(field: "impact" | "confidence" | "effort", value: string) {
    const parsed = Number(value);
    if (Number.isNaN(parsed)) return;
    run(() => editFeatureScore(dossier.id, { [field]: parsed }));
  }

  if (!score) {
    return (
      <ArtifactEmpty>
        No value estimate yet — the pass that opens the request writes it.{" "}
        {runHref ? <Link to={runHref}>Open that run</Link> : "Preparing the request…"}
      </ArtifactEmpty>
    );
  }

  const sourceFor: Record<"impact" | "confidence" | "effort", "derived" | "human"> = {
    impact: score.impact_source,
    confidence: score.confidence_source,
    effort: score.effort_source,
  };
  const field = (label: string, key: "impact" | "confidence" | "effort") => (
    <label key={key} className="flex items-center gap-1.5 text-sm text-muted">
      {label}
      {canEdit ? (
        <input
          className={`${INPUT} w-16 py-1`}
          type="number"
          disabled={busy}
          defaultValue={score[key]}
          onBlur={(e) => e.target.value !== String(score[key]) && editField(key, e.target.value)}
        />
      ) : (
        <span className="font-medium text-fg">{score[key]}</span>
      )}
      <span className="text-xs text-faint">{sourceFor[key] === "human" ? "set by a person" : "estimated"}</span>
    </label>
  );

  return (
    <section className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
      <SubHeading>
        Value estimate
        <Tooltip content="Advice for the person deciding. It never blocks anything.">
          <span tabIndex={0} className="inline-flex cursor-help" aria-label="About the value estimate">
            <Info className="size-3.5" aria-hidden />
          </span>
        </Tooltip>
      </SubHeading>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <label className="flex items-center gap-1.5 text-sm text-muted">
          Reach
          {canEdit ? (
            <>
              <input
                className={`${INPUT} w-20 py-1`}
                type="number"
                disabled={busy}
                value={reachInput}
                onChange={(e) => setReachInput(e.target.value)}
              />
              <Button variant="secondary" size="sm" disabled={busy} onClick={submitReach}>
                Set reach
              </Button>
            </>
          ) : (
            <span className="font-medium text-fg">{score.reach ?? "not entered"}</span>
          )}
        </label>
        {field("Impact", "impact")}
        {field("Confidence", "confidence")}
        {field("Effort", "effort")}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm text-fg">
        {score.rice == null ? (
          <span className="text-muted">RICE needs a reach, which only a person can enter.</span>
        ) : (
          <span>
            RICE <strong className="tabular-nums">{score.rice}</strong>
          </span>
        )}
        {canEdit && (
          <Tooltip content="Re-estimates effort, confidence and impact. Reach is kept.">
            <Button variant="ghost" size="sm" disabled={busy} onClick={() => run(() => rescoreFeatureScore(dossier.id))}>
              Re-estimate
            </Button>
          </Tooltip>
        )}
      </div>
      {risk && (
        <p className="m-0 text-xs text-muted">
          Risk (scored separately): blast radius {risk.blast_radius}, severity {risk.severity_score} {risk.severity_label}
        </p>
      )}
      {/* unit U14 (ADR 0192 §1, VD6, Review Note 8): a no-PR request's Impact has no
          PR-diff basis to derive from — say so honestly, only when nobody set it by hand. */}
      {!dossier.pr_url && sourceFor.impact === "derived" && (
        <p className="m-0 text-xs text-muted">Impact has no PR-diff basis to derive from — set it yourself.</p>
      )}
      {error && <p role="alert" className={ALERT}>{error}</p>}
    </section>
  );
}

// The request's pull request links (ADR 0229 §1): every link shown, and a way to add,
// change or remove one by hand — any number, none required. A Claude Code build report adds
// its own. The server decides who may (assigned Tech Lead or admin).
// ADR 0230 §2/§6: the app's advisory review of each PR link against the request — shown in
// the Release readiness step and, compact, beside the closing go/no-go. It never holds
// the close. Only current links appear (the server drops a removed link's review).
function PrGoalReviews({ dossier, compact = false }: { dossier: Dossier; compact?: boolean }) {
  const links = dossier.pr_links ?? [];
  const reviews = dossier.pr_reviews ?? {};
  if (links.length === 0) return compact ? null : <p className="m-0 mb-3 text-sm text-muted">{PR_GOAL_REVIEW.noLinks}</p>;
  if (!links.some((l) => reviews[l.url])) return compact ? null : <p className="m-0 mb-3 text-sm text-muted">{PR_GOAL_REVIEW.none}</p>;
  return (
    <section className="mb-3 flex flex-col gap-2" data-testid="pr-goal-reviews">
      <SubHeading>{PR_GOAL_REVIEW.heading}</SubHeading>
      {!compact && <p className="m-0 text-xs text-muted">{PR_GOAL_REVIEW.lead}</p>}
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {links.map((l) => (
          <PrGoalReviewItem key={l.url} link={l} review={reviews[l.url]} compact={compact} />
        ))}
      </ul>
    </section>
  );
}

function PrGoalReviewItem({ link, review, compact }: { link: PrLinkEntry; review?: PrReview; compact: boolean }) {
  const name = link.number ? `PR #${link.number}${link.repo ? ` · ${link.repo.split("/").pop()}` : ""}` : link.url;
  const title = (
    <a href={link.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-sm font-medium">
      {name}
      <ExternalLink className="size-3" aria-hidden />
    </a>
  );
  if (!review) return <li className="flex flex-wrap items-center gap-2">{title}<span className="text-xs text-muted">{PR_GOAL_REVIEW.none}</span></li>;
  const inFlight = review.status === "queued" || review.status === "running";
  const hasResult = !!review.recommendation;
  return (
    <li className="flex flex-col gap-1.5">
      <span className="flex flex-wrap items-center gap-2">
        {title}
        {hasResult && (
          <Badge tone={review.recommendation === "ready" ? "success" : "warning"}>
            {review.recommendation === "ready" ? PR_GOAL_REVIEW.ready : PR_GOAL_REVIEW.notReady}
          </Badge>
        )}
        {inFlight && <Badge tone="neutral">{review.status === "queued" ? PR_GOAL_REVIEW.queued : PR_GOAL_REVIEW.running}</Badge>}
        {review.reviewed_at && <span className="text-xs text-muted">Reviewed {review.reviewed_at} UTC</span>}
      </span>
      {review.status === "failed" && (
        <p role="alert" className={`m-0 ${ALERT}`}>
          {PR_GOAL_REVIEW.failed}: {review.error}
        </p>
      )}
      {hasResult && review.summary && <p className="m-0 text-sm text-fg">{review.summary}</p>}
      {hasResult && !compact && (
        <>
          {review.criteria_source === "draft" && <p className="m-0 text-xs text-muted">{PR_GOAL_REVIEW.draftCriteria}</p>}
          {review.criteria_source === "none" && <p className="m-0 text-xs text-muted">{PR_GOAL_REVIEW.noCriteria}</p>}
          {(review.criteria ?? []).length > 0 && (
            <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
              {(review.criteria ?? []).map((c, i) => (
                <li key={i} className="flex flex-col">
                  <span>
                    <Badge tone={c.verdict === "met" ? "success" : c.verdict === "cant_tell" ? "neutral" : "warning"}>
                      {PR_GOAL_REVIEW.verdict[c.verdict]}
                    </Badge>{" "}
                    {c.criterion}
                  </span>
                  <span className="text-xs text-muted">{c.evidence}</span>
                </li>
              ))}
            </ul>
          )}
          {(review.changes ?? []).length > 0 && (
            <div className="flex flex-col gap-0.5">
              <span className="text-xs font-medium text-fg">{PR_GOAL_REVIEW.changes}</span>
              <ul className="m-0 list-disc pl-5 text-sm">
                {(review.changes ?? []).map((c, i) => <li key={i}>{c}</li>)}
              </ul>
            </div>
          )}
          {(review.not_read ?? []).length > 0 && (
            <p className="m-0 text-xs text-muted">{PR_GOAL_REVIEW.notRead}: {(review.not_read ?? []).join(", ")}</p>
          )}
          {review.comment?.error ? (
            <p className="m-0 text-xs text-muted">{PR_GOAL_REVIEW.commentFailed}: {review.comment.error}</p>
          ) : review.comment?.action ? (
            <p className="m-0 text-xs text-muted">
              {review.comment.url ? <a href={review.comment.url} target="_blank" rel="noreferrer">{PR_GOAL_REVIEW.commentPosted}</a> : PR_GOAL_REVIEW.commentPosted}
            </p>
          ) : null}
        </>
      )}
    </li>
  );
}

function PrLink({
  dossier,
  onSaved,
  reviewAgain = false,
}: {
  dossier: Dossier;
  onSaved: () => void;
  // ADR 0230 §5: the Implementation step's copy offers "Review again" beside each link.
  reviewAgain?: boolean;
}) {
  const links: PrLinkEntry[] =
    dossier.pr_links ?? (dossier.pr_url ? [{ url: dossier.pr_url, repo: "", number: 0, source: "request", added_at: "" }] : []);
  // `null` = not editing; "" = adding a new link; a URL = changing that link
  const [editing, setEditing] = useState<string | null>(null);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const open = dossier.status !== "closed";
  function send(call: Promise<Dossier>) {
    setBusy(true);
    setErr(null);
    call
      .then(() => {
        setEditing(null);
        onSaved();
      })
      .catch((e2) => setErr(e2 instanceof Error ? e2.message : String(e2)))
      .finally(() => setBusy(false));
  }
  function save(e: FormEvent) {
    e.preventDefault();
    send(
      editing
        ? setDossierPrUrl(dossier.id, value.trim(), "replace", editing)
        : setDossierPrUrl(dossier.id, value.trim(), "add"),
    );
  }
  function startEdit(url: string) {
    setValue(url);
    setEditing(url);
  }
  const releaseLive = dossier.request_sequence?.live_stage === "release_readiness";
  function againFor(url: string) {
    const review = dossier.pr_reviews?.[url];
    if (!reviewAgain || !open || (!review && !releaseLive)) return null;
    const inFlight = review?.status === "queued" || review?.status === "running";
    return (
      <Button
        variant="ghost"
        size="sm"
        disabled={busy || inFlight}
        onClick={() => {
          setBusy(true);
          setErr(null);
          reviewPrAgain(dossier.id, url)
            .then(() => onSaved())
            .catch((e2) => setErr(e2 instanceof Error ? e2.message : String(e2)))
            .finally(() => setBusy(false));
        }}
      >
        {inFlight ? PR_GOAL_REVIEW.running : PR_GOAL_REVIEW.reviewAgain}
      </Button>
    );
  }
  const form = (
    <form onSubmit={save} className="inline-flex flex-wrap items-center gap-1.5">
      <input
        className={`${INPUT} h-7 w-72 py-0 text-xs`}
        aria-label="Pull request link"
        placeholder="https://github.com/owner/repo/pull/123"
        value={value}
        disabled={busy}
        onChange={(e) => setValue(e.target.value)}
      />
      <Button type="submit" size="sm" loading={busy}>Save</Button>
      <Button variant="ghost" size="sm" disabled={busy} onClick={() => setEditing(null)}>Cancel</Button>
    </form>
  );
  return (
    <>
      {links.length === 0 && editing === null && <span>No pull request linked yet</span>}
      {links.map((l) =>
        editing === l.url ? (
          <span key={l.url}>{form}</span>
        ) : (
          <span key={l.url} className="inline-flex items-center gap-1">
            <a href={l.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5">
              {l.number ? `PR #${l.number}${l.repo ? ` · ${l.repo.split("/").pop()}` : ""}` : "View pull request"}
              <ExternalLink className="size-3" aria-hidden />
            </a>
            {open && (
              <>
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => startEdit(l.url)}>
                  Change
                </Button>
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => send(setDossierPrUrl(dossier.id, l.url, "remove"))}>
                  Remove
                </Button>
                {againFor(l.url)}
              </>
            )}
          </span>
        ),
      )}
      {editing === "" ? (
        form
      ) : (
        open && (
          <Button variant="ghost" size="sm" disabled={busy} onClick={() => startEdit("")}>
            {links.length ? "Add another link" : "Add the link"}
          </Button>
        )
      )}
      {err && <span role="alert" className={ALERT}>{err}</span>}
    </>
  );
}

// A list of plain names as chips.
function Chips({ items }: { items: string[] }) {
  if (items.length === 0) return <span className="text-sm text-faint">None</span>;
  return (
    <span className="flex flex-wrap gap-1.5">
      {items.map((t) => (
        <Badge key={t} tone="neutral" className="text-xs">
          {t}
        </Badge>
      ))}
    </span>
  );
}

// unit D8 (ADR 0094 §1/§2/§3): the level-1 dispatch gate on the FRONT of the dossier —
// the first of the two mandatory human touchpoints. Always opened, never self-answered.
// Once resolved it lists the per-repo hand-offs, and any `unknown consumers — human
// check` marker is carried through (Review Note 3).
function ScopePanel({
  dossier,
  isAdmin,
  identityUserId,
  membersById,
  onAction,
}: {
  dossier: Dossier;
  isAdmin: boolean;
  identityUserId: string | null | undefined;
  membersById: Map<string, OrgMember>;
  onAction: () => void;
}) {
  const gate = dossier.level_1 ?? null;
  const gatePayload = gate ? safeParse<Level1GatePayload>(gate.patch_data) : null;
  const dispatch = gatePayload?.dispatch ?? null;
  const handoffs = dossier.handoffs ?? [];
  // Level-1 is the Product Manager's, plus the org admin as substitute (ADR 0151 §1). The
  // requester-cannot-self-resolve rule (VD8) is enforced server-side
  // (`_require_not_requester`) and surfaces here as the ordinary error line.
  const canAct =
    isAdmin ||
    (!!identityUserId &&
      LEVEL_1_ELIGIBLE_PERSONAS.some((p) => dossier.claims[p] === identityUserId));

  // Spec phase-b/54 (ADR 0182 §4): the requester-admin cannot resolve their own request
  // (ADR 0151 §2); with no Product Manager slot assigned nobody else can either — say so.
  const iAmRequester =
    !!identityUserId &&
    !!dossier.requested_by &&
    (dossier.requested_by === identityUserId ||
      membersById.get(identityUserId)?.email === dossier.requested_by);
  const requesterDeadlock = iAmRequester && isAdmin && !dossier.claims.product_manager;
  // Opening is not resolving (Review Note 5): the requester-admin can re-open but never
  // resolve their own gate, so they see the deadlock message, not actions the server refuses.
  const canResolve = canAct && !requesterDeadlock;
  const waitingMessage = requesterDeadlock
    ? "You cannot resolve your own request — assign a Product Manager slot (Settings → persona slots)."
    : "Waiting on the product manager or an org admin.";
  // ADR 0185 §2 amendment: `open-dossier`'s LLM passes are still computing the persona set
  // and/or the sign-off order — the server already refuses an early approve, but showing
  // "ask 0 people" as clickable while the real count is still coming in is dishonest. Clears
  // on its own: this page already polls every 3s while the dossier is open.
  const stillComputing = Boolean(dossier.required_personas_pending || dossier.signoff_order_pending);
  const [reason, setReason] = useState("");
  const [sendingBack, setSendingBack] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [workKind, setWorkKind] = useState<WorkKind | "">("");
  useEffect(() => {
    setWorkKind(dispatch?.work_kind ?? dossier.work_kind ?? "");
  }, [dispatch?.work_kind, dossier.work_kind]);

  // unit D10 (ADR 0100 §3): the editable required-persona set. Seeded from the computed
  // `proposed` set; the signer adds or removes before approving.
  const proposed = dispatch?.required_personas?.proposed ?? [];
  const [ratified, setRatified] = useState<Set<string>>(new Set());
  const seededFor = useRef<string | null>(null);
  // ADR 0177 §1 / ADR 0241: the editable repo set. A repo is seeded ticked iff the join proposed it
  // (`dispatch.repos`) AND the brief names it (`brief_repos`); when no proposed repo is in the brief,
  // every proposed repo is ticked. Spec phase-b/90 VD6 (amended 2026-10-01, D3): with every proposed
  // repo ticked nothing is sent, so the server keeps the full keyword match and loses no touched
  // block (M4); any narrower set — the brief's untouched pre-ticks included — is sent.
  const dispatchRepos = dispatch?.repos ?? [];
  const briefRepos = gatePayload?.brief_repos;
  const usableRepos = dispatchRepos.filter((r) => briefRepos?.includes(r));
  const [repoSet, setRepoSet] = useState<Set<string>>(new Set());
  // The brief lands after the card first renders (the page polls every 3 s): re-seed once when
  // `brief_repos` first appears, and never over a PM's own edit.
  const repoSeededWithBrief = useRef(false);
  const repoEdited = useRef(false);
  useEffect(() => {
    if (!gate || gate.status !== "pending") return;
    const seedRepos = () => setRepoSet(new Set(usableRepos.length > 0 ? usableRepos : dispatchRepos));
    if (seededFor.current !== gate.id) {
      seededFor.current = gate.id;
      repoEdited.current = false;
      repoSeededWithBrief.current = briefRepos !== undefined;
      setRatified(new Set(proposed.map((p) => p.persona)));
      seedRepos();
    } else if (!repoSeededWithBrief.current && briefRepos !== undefined) {
      repoSeededWithBrief.current = true;
      if (!repoEdited.current) seedRepos();
    }
  }, [gate, proposed, dispatchRepos, briefRepos, usableRepos]);
  const toggleRepo = (r: string) => {
    repoEdited.current = true;
    setRepoSet((cur) => {
      const next = new Set(cur);
      next.has(r) ? next.delete(r) : next.add(r);
      return next;
    });
  };
  const briefNamedNone = usableRepos.length === 0;
  const reposToSend = () =>
    repoSet.size === dispatchRepos.length && dispatchRepos.every((r) => repoSet.has(r)) ? undefined : [...repoSet];
  // L1 (D4): repos read as `owner/name`, never a connection id or a URL (ADR 0070). The ids stay
  // the values sent; until the list loads (or if it fails) the id is the fallback label.
  const { orgId } = useParams<{ orgId: string }>();
  const [repoNames, setRepoNames] = useState<Map<string, string>>(new Map());
  useEffect(() => {
    if (!orgId) return;
    fetchRepoConnections(orgId)
      .then((conns) => setRepoNames(new Map(conns.map((c) => [c.id, repoLabel(c.remote_url)]))))
      .catch(() => setRepoNames(new Map()));
  }, [orgId]);
  const repoName = (id: string) => repoNames.get(id) ?? id;
  const blockNamesForRepo = (repo: string) => {
    const keys = new Set((dispatch?.realizations ?? []).filter((x) => x.repo_connection_id === repo).map((x) => x.block_key));
    return (dispatch?.blocks ?? []).filter((b) => keys.has(b.block_key)).map((b) => b.name ?? humaniseKey(b.block_key));
  };
  const noMatch = /matched no block/.test(dispatch?.note ?? "");
  const toggle = (p: string) =>
    setRatified((cur) => {
      const next = new Set(cur);
      next.has(p) ? next.delete(p) : next.add(p);
      return next;
    });
  const ratifiedSet = dossier.required_personas?.ratified ?? null;

  // ADR 0269: the editable stage path. Seeded from the server's own `skipped` (the intake
  // proposal, or the path a previous level-1 ratified); any stage may be ticked back. The
  // proposal can land after the card first renders, so re-seed until the signer edits.
  const stages = dossier.stages ?? [];
  const onPath = stages.filter((s) => !s.skipped).map((s) => s.key);
  const onPathKey = onPath.join(",");
  const [stageSet, setStageSet] = useState<Set<string>>(new Set());
  const stagesSeededFor = useRef<string | null>(null);
  const stagesEdited = useRef(false);
  useEffect(() => {
    if (!gate || gate.status !== "pending") return;
    if (stagesSeededFor.current !== gate.id) {
      stagesSeededFor.current = gate.id;
      stagesEdited.current = false;
    }
    if (!stagesEdited.current) setStageSet(new Set(onPathKey ? onPathKey.split(",") : []));
  }, [gate, onPathKey]);
  const toggleStage = (k: string) => {
    stagesEdited.current = true;
    // Ticking a stage on also ticks its people — else it passes with nobody to sign it.
    if (!stageSet.has(k)) {
      const people = stages.find((s) => s.key === k)?.personas ?? [];
      if (people.length > 0) setRatified((cur) => new Set([...cur, ...people]));
    }
    setStageSet((cur) => {
      const next = new Set(cur);
      next.has(k) ? next.delete(k) : next.add(k);
      return next;
    });
  };
  // ADR 0269 §6: a build needs a Design spec — Implementation without Design waits for ever.
  const implementationWithoutDesign = stageSet.has("implementation") && !stageSet.has("design");
  const designWithoutAnalysis = stageSet.has("design") && !stageSet.has("analysis");
  const stagesToSend = () =>
    stageSet.size === onPath.length && onPath.every((k) => stageSet.has(k)) ? undefined : [...stageSet];
  // A ticked person whose stage is unticked gets no gate (ADR 0220 §1) — so is not asked.
  const stageOfPersona = new Map(stages.flatMap((s) => (s.personas ?? []).map((p) => [p, s.key] as const)));
  const askCount = [...ratified].filter((p) => {
    const st = stageOfPersona.get(p);
    return !st || stageSet.has(st);
  }).length;

  async function run<T>(fn: () => Promise<T>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const pending = gate?.status === "pending";
  // The no-match note has its own state above the repo checkboxes (ADR 0177 §2), not this tooltip.
  const aboutScope = [noMatch ? null : dispatch?.note, dispatch?.required_personas?.over_inclusive_note]
    .filter(Boolean)
    .join(" ");

  return (
    <article id="scope" className={CARD}>
      <header className={CARD_HEAD}>
        <div className="flex min-w-48 flex-1 items-center gap-1.5">
          <h2 className={CARD_TITLE}>Scope and who signs off</h2>
          {aboutScope && (
            <Tooltip content={aboutScope}>
              <span tabIndex={0} className="inline-flex cursor-help text-faint" aria-label="About this scope">
                <Info className="size-3.5" aria-hidden />
              </span>
            </Tooltip>
          )}
        </div>
        {gate ? <GateStatusBadge status={gate.status} /> : <Badge tone="neutral"><CircleDashed aria-hidden />Not run yet</Badge>}
      </header>

      <div className={CARD_BODY}>
        {(dossier.request_text || dossier.requested_by) && (
          <section className="flex flex-col gap-1">
            {dossier.request_text && <p className="m-0 whitespace-pre-wrap text-sm leading-relaxed text-fg">{dossier.request_text}</p>}
            {dossier.requested_by && <span className="text-xs text-muted">Raised by {memberNameForEmail(membersById, dossier.requested_by)}</span>}
          </section>
        )}

        {gate && dispatch && (
          <>
            <dl className="m-0 grid gap-x-4 gap-y-2.5 text-sm sm:grid-cols-[10rem_1fr]">
              <dt className="text-muted">Parts it touches</dt>
              <dd className="m-0">
                <Chips items={dispatch.blocks.map((b) => b.name ?? humaniseKey(b.block_key))} />
              </dd>
              <dt className="text-muted">Shared interfaces</dt>
              <dd className="m-0">
                <Chips items={dispatch.seams.map((s) => humaniseKey(s.seam_key))} />
              </dd>
              <dt className="text-muted">Repositories</dt>
              <dd className="m-0 flex flex-col gap-1.5">
                {noMatch && (
                  <div className="flex flex-col gap-0.5 rounded-md bg-surface-sunken p-2 text-sm">
                    <span className="font-medium text-fg">Matched nothing — every repo proposed</span>
                    <span className="text-muted">
                      Approving as-is proposes every connected repo; un-tick what doesn't apply.
                    </span>
                  </div>
                )}
                {pending && canResolve ? (
                  <ul className="m-0 flex list-none flex-col gap-1 p-0">
                    {dispatchRepos.map((r) => (
                      <li key={r}>
                        <label className="flex cursor-pointer items-center gap-2 text-sm">
                          <input type="checkbox" checked={repoSet.has(r)} disabled={busy} onChange={() => toggleRepo(r)} />
                          <span className="text-fg">{repoName(r)}</span>
                          {!briefNamedNone && !usableRepos.includes(r) && (
                            <span className="text-muted">
                              {noMatch || blockNamesForRepo(r).length === 0
                                ? LEVEL_1_REPOS.notInBriefShort
                                : LEVEL_1_REPOS.notInBrief(blockNamesForRepo(r).join(", "))}
                            </span>
                          )}
                        </label>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Chips items={dispatch.repos.map(repoName)} />
                )}
                {pending && briefNamedNone && !stillComputing && (
                  <span className="text-xs text-muted">{LEVEL_1_REPOS.briefNamedNone}</span>
                )}
                {pending &&
                  (briefRepos ?? [])
                    .filter((r) => !dispatchRepos.includes(r))
                    .map((r) => (
                      <span key={`other-${r}`} className="text-xs text-muted">
                        {LEVEL_1_REPOS.briefOtherRepo(repoName(r))}
                      </span>
                    ))}
                {pending &&
                  (gatePayload?.brief_repos_unmatched ?? []).map((n) => (
                    <span key={`unmatched-${n}`} className="text-xs text-muted">
                      {LEVEL_1_REPOS.briefUnmatched(n)}
                    </span>
                  ))}
              </dd>
              <dt className="text-muted">Write-up sections</dt>
              <dd className="m-0">
                {dispatch.sections.length === 0 ? (
                  <span className="text-faint">None</span>
                ) : (
                  <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
                    {dispatch.sections.map((s) => (
                      <li key={s.arc42_section} className="text-fg">
                        {ARC42_SECTION_LABEL[s.arc42_section] ?? `Section ${s.arc42_section}`}
                        <span className="text-muted">
                          {" "}— {s.accountable_persona ? personaLabel(s.accountable_persona) : "nobody yet"}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </dd>
            </dl>

            {dispatch.unknown_consumer_seams.length > 0 && (
              <Tooltip
                content={dispatch.unknown_consumer_seams
                  .map((k) => {
                    const seam = dispatch.seams.find((s) => s.seam_key === k);
                    return `${humaniseKey(k)}: ${seam?.consumers_message ?? "unknown users — check by hand"}`;
                  })
                  .join("\n")}
              >
                <p tabIndex={0} className="m-0 flex items-start gap-2 text-sm text-warning">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  We could not confirm everything that uses{" "}
                  {dispatch.unknown_consumer_seams.map((k) => humaniseKey(k)).join(", ")}.
                </p>
              </Tooltip>
            )}

            <section className="flex flex-col gap-2">
              <SubHeading>Who needs to sign off</SubHeading>
              {dispatch.required_personas?.suggestion_error && (
                <p className="m-0 text-sm text-warning">
                  suggestion failed: {dispatch.required_personas.suggestion_error} — ratify by hand
                </p>
              )}
              {stillComputing && (
                <p className="m-0 flex items-center gap-2 text-sm text-muted">
                  <Loader className="size-3.5 animate-spin" aria-hidden />
                  Still working out who needs to sign off — this updates on its own.
                </p>
              )}
              {pending && canResolve ? (
                <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                  {REQUIRED_PERSONA_VOCAB.map((p) => {
                    const entry = proposed.find((e) => e.persona === p);
                    return (
                      <li key={p}>
                        <label className="flex cursor-pointer flex-wrap items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={ratified.has(p)}
                            disabled={busy || stillComputing}
                            onChange={() => toggle(p)}
                          />
                          <span className="font-medium text-fg">{personaLabel(p)}</span>
                          <span className="text-muted">{REQUIRED_PERSONA_GATE[p]}</span>
                          {entry ? (
                            <Tooltip content={entry.reason}>
                              <span tabIndex={0} className="inline-flex cursor-help text-faint" aria-label={`Why: ${entry.reason}`}>
                                <Info className="size-3.5" aria-hidden />
                              </span>
                            </Tooltip>
                          ) : (
                            <Badge tone="neutral">not suggested</Badge>
                          )}
                        </label>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
                  {(ratifiedSet ?? proposed.map((p) => p.persona)).map((p) => (
                    <li key={p} className="text-fg">
                      {personaLabel(p)}
                      <span className="text-muted"> — {REQUIRED_PERSONA_GATE[p] ?? "sign off"}</span>
                    </li>
                  ))}
                  {ratifiedSet !== null && ratifiedSet.length === 0 && (
                    <li className="text-muted">Nobody else — only the final go/no-go.</li>
                  )}
                </ul>
              )}
              {pending && canResolve && askCount === 0 && (
                <p className="m-0 text-xs text-muted">Nobody else signs; the feature goes straight to its final go/no-go.</p>
              )}
            </section>

            {stages.length > 0 && (
              <section className="flex flex-col gap-2">
                <SubHeading>Stages this request goes through</SubHeading>
                {pending && canResolve ? (
                  <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                    {stages.map((s) => {
                      const fixed = Boolean(s.fixed);
                      const notAsked = (s.personas ?? []).filter((p) => ratified.has(p));
                      return (
                        <li key={s.key}>
                          <label className="flex cursor-pointer flex-wrap items-center gap-2 text-sm">
                            <input
                              type="checkbox"
                              checked={fixed || stageSet.has(s.key)}
                              disabled={fixed || busy || stillComputing}
                              onChange={() => toggleStage(s.key)}
                            />
                            <span className="font-medium text-fg">{s.label}</span>
                            <span className="text-muted">{s.gate_question}</span>
                            {s.suggested === false && <Badge tone="neutral">not suggested</Badge>}
                            {!fixed && !stageSet.has(s.key) && notAsked.length > 0 && (
                              <span className="text-xs text-muted">
                                · {notAsked.map((p) => personaLabel(p)).join(", ")} will not be asked in this stage
                              </span>
                            )}
                          </label>
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
                    {stages.map((s) => (
                      <li key={s.key} className={s.skipped ? "text-faint" : "text-fg"}>
                        {s.label}
                        {s.skipped && <span className="text-muted"> — skipped</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )}

            {pending && canResolve && designWithoutAnalysis && (
              <p className="m-0 text-xs text-danger">Design needs the Analysis stage. Tick Analysis, or untick Design.</p>
            )}
            {pending && canResolve && implementationWithoutDesign && (
              <p className="m-0 text-xs text-danger">Implementation needs the Design stage. Tick Design, or untick Implementation.</p>
            )}

            {pending && canResolve && (dossier.work_kind || dispatch.work_kind) && (
              <label className="flex flex-wrap items-center gap-2 text-sm text-muted">
                Kind of work
                <select
                  className={`${INPUT} h-8 py-0`}
                  value={workKind}
                  disabled={busy}
                  onChange={(e) => setWorkKind(e.target.value as WorkKind)}
                >
                  {WORK_KINDS.map((k) => (
                    <option key={k.value} value={k.value}>
                      {k.label}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {gate.status !== "pending" && (
              <p className="m-0 text-xs text-muted">{resolverLabel(gate, membersById)}</p>
            )}

            <RecommendationsBlock
              approval={gate}
              recommendations={dossier.recommendations?.[gate.id] ?? []}
              membersById={membersById}
              onAction={onAction}
              promote={canAct && dossier.status === "open" ? { dossierId: dossier.id, promotedIds: promotedIdsOf(dossier) } : undefined}
            />
          </>
        )}

        {handoffs.length > 0 && (
          <Reveal label="What each repository received">
            <ul className="m-0 flex list-none flex-col gap-3 p-0">
              {handoffs.map((h) => (
                <li key={h.id} className="flex flex-col gap-1">
                  <Tooltip content={`Cut from building-blocks version ${h.section_05_version}.`}>
                    <strong tabIndex={0} className="w-fit text-sm text-fg">{repoName(h.repo_connection_id)}</strong>
                  </Tooltip>
                  <span className="text-xs text-muted">
                    Parts: {h.document.slice.blocks.map((b) => b.name ?? humaniseKey(b.block_key)).join(", ") || "none"}
                  </span>
                  {h.document.seam_contracts.map((sc) => (
                    <span key={sc.seam_key} className="text-xs text-muted">
                      {humaniseKey(sc.seam_key)}
                      {sc.identifier ? ` (${sc.identifier})` : ""} — owned by{" "}
                      {sc.owner_persona ? personaLabel(sc.owner_persona) : "nobody yet"}
                      {sc.consumers_state === "unknown" && (
                        <span className="text-warning"> · {sc.consumers_message ?? "unknown users — check by hand"}</span>
                      )}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
          </Reveal>
        )}

        {error && <p role="alert" className={ALERT}>{error}</p>}
      </div>

      {(!gate || !pending) && (
        <footer className={CARD_FOOT}>
          {canAct ? (
            <Button loading={busy} onClick={() => run(() => openLevel1Decision(dossier.id))}>
              Re-open the level-1 decision
            </Button>
          ) : (
            <p className="m-0 text-sm text-muted">{waitingMessage}</p>
          )}
        </footer>
      )}

      {gate && dispatch && pending && (
        <footer className={CARD_FOOT}>
          {!dossier.primary_run_id ? (
            // ADR 0185 amendment (step zero): scope is not decidable until the open-dossier pass lands.
            <p className="m-0 text-sm text-muted">Preparing the request…</p>
          ) : !canResolve ? (
            <p className="m-0 text-sm text-muted">{waitingMessage}</p>
          ) : sendingBack ? (
            <div className="flex flex-col gap-2">
              <label htmlFor={`scope-reason-${gate.id}`} className="text-sm font-medium text-fg">
                Why are you sending it back?
              </label>
              <textarea
                id={`scope-reason-${gate.id}`}
                className={`${INPUT} w-full resize-y`}
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <div className="flex items-center gap-2">
                <Button
                  variant="danger"
                  loading={busy}
                  disabled={!reason.trim()}
                  onClick={() => run(() => rejectApproval(gate.id, reason.trim()))}
                >
                  Send back
                </Button>
                <Button variant="ghost" onClick={() => setSendingBack(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="success"
                loading={busy}
                disabled={busy || stillComputing || implementationWithoutDesign || designWithoutAnalysis}
                onClick={() =>
                  run(() =>
                    approveApproval(
                      gate.id,
                      [...ratified],
                      (workKind || undefined) as WorkKind | undefined,
                      reposToSend(),
                      stagesToSend(),
                    ),
                  )
                }
              >
                <CheckCircle2 className="size-4" aria-hidden />
                {stillComputing ? (
                  "Working out who needs to sign off…"
                ) : (
                  <>
                    Approve scope · ask {askCount} {askCount === 1 ? "person" : "people"}
                    {repoSet.size === 0 && " · no repo executing"}
                  </>
                )}
              </Button>
              <Button variant="secondary" onClick={() => setSendingBack(true)}>
                Send back
              </Button>
            </div>
          )}
        </footer>
      )}
    </article>
  );
}

// unit D10 (ADR 0099 §1/§4, spec phase-d/19 `tasks/02`+`tasks/03`): this feature's
// typed hand-offs — type, provenance, signer and status — with a distinct treatment for a
// declared, reasoned absence, the declare-absent action with its mandatory reason, and
// the derived "missing or unsigned" label. Nothing here blocks anything (ADR 0039).
// Collapsed by default for every viewer; each item's contents render before its Sign
// button (ADR 0113 §1).
// spec phase-b/58 (ADR 0187 §3, VD6) + phase-b/59 (ADR 0188 §3): what is owed, readable without
// opening the card. One list — missing documents first, then yellow conditions on a document not
// already listed. The Evidence card and the close dialog share it; never a second copy.
function owedEvidenceLines(required: RequiredPacketsResponse | null, dossier: Dossier): string[] {
  const gaps = dossier.yellow?.yellow ? dossier.yellow.reasons : [];
  const missingTypes = (required?.entries ?? []).filter((e) => e.packet === null);
  const owedTypes = new Set(missingTypes.map((e) => e.type));
  return [
    ...missingTypes.map((e) => ({ type: e.type, persona: e.owing_persona, condition: "absent" as string })),
    ...gaps.filter((r) => !owedTypes.has(r.packet_type)).map((r) => ({ type: r.packet_type, persona: r.persona, condition: r.condition as string })),
  ].map((o) => `${evidenceLabel(o.type)}${o.persona ? ` (${personaLabel(o.persona)})` : ""} — ${EVIDENCE_GAP[o.condition] ?? o.condition}`);
}

function Evidence({
  dossier,
  packets,
  reloadPackets,
  onAction,
}: {
  dossier: Dossier;
  packets: Packet[];
  reloadPackets: () => void;
  onAction: () => void;
}) {
  const dossierId = dossier.id;
  const [open, setOpen] = useState(false);
  const [required, setRequired] = useState<RequiredPacketsResponse | null>(null);
  const [absentType, setAbsentType] = useState("");
  const [absentReason, setAbsentReason] = useState("");
  const [uploadType, setUploadType] = useState("");
  const [uploadBody, setUploadBody] = useState("");
  // ADR 0264 §3: the upload waits on the shape review's model call, so it shows it is working.
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  function reloadRequired() {
    fetchRequiredPackets(dossierId).then(setRequired).catch(() => setRequired(null));
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(reloadRequired, [dossierId]);

  const gaps = dossier.yellow?.yellow ? dossier.yellow.reasons : [];
  const missingTypes = (required?.entries ?? []).filter((e) => e.packet === null);
  const owed = owedEvidenceLines(required, dossier);
  const unsigned = packets.filter((p) => p.producer !== "absent" && p.status === "draft").length;

  function afterChange() {
    reloadPackets();
    reloadRequired();
    onAction();
  }

  function submitAbsent(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!absentType || !absentReason.trim()) {
      setErr("Pick a document and give a reason.");
      return;
    }
    declarePacketAbsent(absentType, dossierId, absentReason.trim())
      .then(() => {
        setAbsentType("");
        setAbsentReason("");
        afterChange();
      })
      .catch((e2) => setErr(String(e2)));
  }

  function submitUpload(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    let doc: Record<string, unknown>;
    try {
      doc = JSON.parse(uploadBody || "{}");
    } catch {
      setErr("The document must be valid JSON.");
      return;
    }
    if (!uploadType) {
      setErr("Pick which document this is.");
      return;
    }
    setUploading(true);
    uploadPacket(uploadType, dossierId, doc)
      .then(() => {
        setUploadType("");
        setUploadBody("");
        afterChange();
      })
      .catch((e2) => setErr(String(e2)))
      .finally(() => setUploading(false));
  }

  function sign(packetId: string) {
    setErr(null);
    signPacket(packetId).then(afterChange).catch((e2) => setErr(String(e2)));
  }

  const missingOptions = missingTypes.map((e) => (
    <option key={e.type} value={e.type}>
      {evidenceLabel(e.type)} ({personaLabel(e.owing_persona)})
    </option>
  ));

  return (
    <section id="evidence" className={CARD}>
      <header className={CARD_HEAD}>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="flex min-w-48 flex-1 cursor-pointer flex-wrap items-center gap-x-2 gap-y-0.5 border-0 bg-transparent p-0 text-left font-sans"
        >
          <ChevronDown className={`size-4 text-muted transition-transform ${open ? "" : "-rotate-90"}`} aria-hidden />
          <FileText className="size-4 text-muted" aria-hidden />
          <h2 className={CARD_TITLE}>Evidence</h2>
          <span className="text-sm text-muted">
            {packets.length} {packets.length === 1 ? "document" : "documents"}
            {unsigned > 0 ? `, ${unsigned} waiting for a signature` : ""}
          </span>
          {owed.length > 0 && <span className="basis-full pl-6 text-sm text-fg">Owed: {owed.join("; ")}</span>}
        </button>
        {gaps.length > 0 && (
          <Tooltip
            content={gaps
              .map((r) => `${evidenceLabel(r.packet_type)}${r.persona ? ` (${personaLabel(r.persona)})` : ""}: ${EVIDENCE_GAP[r.condition] ?? r.condition}`)
              .join("\n")}
          >
            <span tabIndex={0}>
              <Badge tone="warning">
                <AlertTriangle aria-hidden />
                {gaps.length} missing or unsigned
              </Badge>
            </span>
          </Tooltip>
        )}
      </header>

      {open && (
        <div className={CARD_BODY}>
          {packets.length === 0 && <p className="m-0 text-sm text-muted">No documents recorded for this feature yet.</p>}
          {packets.map((p) => {
            const review = (p.payload_json?.shape_review ?? null) as { verdict: string; fields: string[] } | null;
            return (
              <section key={p.id} className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="m-0 text-sm font-semibold text-fg">{evidenceLabel(p.type)}</h3>
                  {p.producer === "absent" ? (
                    <Badge tone="neutral">
                      <XCircle aria-hidden />
                      Won&apos;t be produced
                    </Badge>
                  ) : p.signed_by ? (
                    <Badge tone="success">
                      <CheckCircle2 aria-hidden />
                      Signed by {p.signed_by}
                    </Badge>
                  ) : (
                    <Badge tone={p.status === "draft" ? "warning" : "neutral"}>
                      <CircleEllipsis aria-hidden />
                      {p.status === "draft" ? "Not signed" : humaniseKey(p.status)}
                    </Badge>
                  )}
                  <span className="text-xs text-muted">
                    {p.producer === "customer_upload" ? "Uploaded by a person" : p.producer === "agent" ? "Written by an agent" : ""}
                    {p.producer === "customer_upload" &&
                      ` · check: ${review ? `${review.verdict}${review.fields.length ? ` (${review.fields.join(", ")})` : ""}` : "not done yet"}`}
                  </span>
                </div>
                {p.producer === "absent" ? (
                  typeof p.payload_json?.reason === "string" && (
                    <p className="m-0 text-sm text-muted">“{p.payload_json.reason}”</p>
                  )
                ) : (
                  <>
                    {/* unit S7 (ADR 0113 §1): the contents render before the Sign
                        control — a signer never sees a bare badge. */}
                    <PacketContents packet={p} />
                    {p.status === "draft" && (
                      <Button variant="success" size="sm" className="self-start" onClick={() => sign(p.id)}>
                        Sign
                      </Button>
                    )}
                  </>
                )}
              </section>
            );
          })}

          {missingTypes.length > 0 && (
            <Reveal label="Say a document won't be produced">
              <form className="flex flex-col gap-2" onSubmit={submitAbsent}>
                <select aria-label="Which document" className={INPUT} value={absentType} onChange={(e) => setAbsentType(e.target.value)}>
                  <option value="">Which document?</option>
                  {missingOptions}
                </select>
                <input
                  aria-label="Why"
                  className={INPUT}
                  type="text"
                  placeholder="Why (required)"
                  value={absentReason}
                  onChange={(e) => setAbsentReason(e.target.value)}
                />
                <Button type="submit" variant="secondary" size="sm" className="self-start">
                  Record it
                </Button>
              </form>
            </Reveal>
          )}

          {missingTypes.length > 0 && (
            <Reveal label="Upload a document you wrote">
              <form className="flex flex-col gap-2" onSubmit={submitUpload}>
                <select aria-label="Which document" className={INPUT} value={uploadType} onChange={(e) => setUploadType(e.target.value)}>
                  <option value="">Which document?</option>
                  {missingOptions}
                </select>
                <textarea
                  aria-label="Document as JSON"
                  className={`${INPUT} font-mono text-xs`}
                  placeholder='As JSON, e.g. {"summary": "…"}'
                  value={uploadBody}
                  onChange={(e) => setUploadBody(e.target.value)}
                  rows={3}
                />
                <span className="text-xs text-muted">A quick check marks it usable or thin. Uploading never signs it.</span>
                <Button type="submit" variant="secondary" size="sm" className="self-start" disabled={uploading}>
                  {uploading ? "Reviewing the document…" : "Upload"}
                </Button>
              </form>
            </Reveal>
          )}
          {err && <p role="alert" className={ALERT}>{err}</p>}
        </div>
      )}
    </section>
  );
}

// The persona gates that ratify something OTHER than an arc42 section, so the section
// cards above — which find a gate by section key — could never show them (added 2026-09-18).
// `ux_intent` and `security_review` are conditional on the ratified set (ADR 0100 §3,
// ADR 0109 §1); `ui_review` opens at build time when the diff is UI-touching (ADR 0109
// §3). A status overview only — the controls for any pending one are in "Decisions" below
// (spec phase-b/56, ADR 0184 §2: every request-bound gate is decided on this page).
const SECTIONLESS_GATES: { type: string; persona: string; ratifies: string }[] = [
  { type: "ux_intent", persona: "ux_designer", ratifies: "The intended look and behaviour, before the build" },
  { type: "security_review", persona: "security_compliance", ratifies: "The security and compliance rules it must keep" },
  { type: "ui_review", persona: "ux_designer", ratifies: "What the build actually changed on screen" },
];

// The context a question card carries above its own content: what earlier steps learned, the
// feature brief (labelled as unsigned context, ADR 0113) and the brief log. `RequestDecisionCard`
// renders it inline; `DecisionPanel` folds it at the bottom of a question thread (ADR 0262).
function QuestionContext({
  approval,
  dossier,
  membersById,
}: {
  approval: Approval;
  dossier: Dossier;
  membersById: Map<string, OrgMember>;
}) {
  // unit U30 (ADR 0195 §1, ADR 0214 §5, spec phase-b/73 VD13): §01/§03's brief lead joins
  // the level-1 gate's own already-computed dispatch — same source, never re-derived.
  const briefDispatch = dossier.level_1
    ? safeParse<{ dispatch: Level1Dispatch }>(dossier.level_1.patch_data)?.dispatch ?? null
    : null;
  return (
    <>
      {GATE_STEP[approval.type] && (
        <EarlierLearnings
          dossier={dossier}
          stepKey={GATE_STEP[approval.type]}
          live={
            dossier.request_sequence?.sequenced
              ? sequenceStep(dossier, approval.persona ?? "")?.state === "live" ||
                !!dossier.request_sequence.live_steps?.some((s) => s.key === GATE_STEP[approval.type])
              : true
          }
          membersById={membersById}
        />
      )}
      {/* unit U30 (ADR 0214 §5, spec phase-b/73 VD13): the feature brief, labelled as
          unsigned context, above the signed content `ApprovalCard` itself renders — every
          request-bound gate carries "what earlier steps learned" (`FeatureBriefLogView`
          below) already; `ux_intent`/`security_review` lacked the brief itself. */}
      {(approval.type === "ux_intent" || approval.type === "security_review") && (
        <div className="flex flex-col gap-1">
          <p className="m-0 text-xs font-medium text-muted">Unsigned context — not part of what you sign</p>
          <FeatureBriefLead
            brief={dossier.feature_brief}
            briefError={dossier.feature_brief_error}
            sectionArtifacts={dossier.section_artifacts}
            dispatch={briefDispatch}
          />
        </div>
      )}
      <FeatureBriefLogView entries={dossier.feature_brief_log} />
    </>
  );
}

// unit U38 (ADR 0219 §2-§5, spec phase-b/81 VD6 EC3): one gate's card — `EarlierLearnings`,
// the `ux_intent`/`security_review` unsigned-context brief, the log, then `ApprovalCard`
// itself — the pop-up's question tab body. unit U40 (spec phase-b/83 VD2-VD3): reached only
// from `RequestActionDock` now; `canAct` comes from `requestFlowController`, not computed here.
function RequestDecisionCard({
  approval,
  dossier,
  packets,
  membersById,
  canAct,
  waitingReason,
  onAction,
}: {
  approval: Approval;
  dossier: Dossier;
  packets: Packet[];
  membersById: Map<string, OrgMember>;
  canAct: boolean;
  waitingReason: string | undefined;
  onAction: () => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <QuestionContext approval={approval} dossier={dossier} membersById={membersById} />
      <ApprovalCard
        approval={approval}
        mode="page"
        canDecide={canAct}
        onResolved={onAction}
        members={membersById}
        productId={null}
        productIdFailed={false}
        acceptanceCriteria={signedSpecCriteria(packets)}
      />
      {!canAct && !approval.resolved_at && (
        <NotYoursNote persona={approval.persona ?? ""} reason={waitingReason} />
      )}
    </div>
  );
}

// Spec phase-b/56 (ADR 0184 §2) + unit U40 (ADR 0221 §1, spec phase-b/83 VD3): the page
// carries no controls — every open question on the request is a read-only row here, and is
// answered from the corner pop-up (`RequestActionDock`). `id="decisions"` stays: the Inbox,
// Home and Activity rows link to it (`requestPath`).
function RequestDecisions({ dossier, items }: { dossier: Dossier; items: RequestFlowItem[] }) {
  const questions = items.filter((i): i is Extract<RequestFlowItem, { kind: "question" }> => i.kind === "question");
  if (questions.length === 0) return null;
  return (
    <section id="decisions" className={CARD}>
      <header className={CARD_HEAD}>
        <h2 className={`${CARD_TITLE} flex-1`}>Decisions</h2>
        <span className="text-xs text-muted">Answered from the pop-up in the corner</span>
      </header>
      <ul className={`${CARD_BODY} m-0 list-none`}>
        {questions.map((q) => {
          const stage = stageLabel(dossier, q.stageKey);
          return (
            <li key={q.id} className="flex flex-col gap-0.5">
              <span className="text-sm font-medium text-fg">{q.label}</span>
              <span className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-muted">
                <span>For {personaLabel(q.persona)}</span>
                {stage && (
                  <>
                    <span aria-hidden>·</span>
                    <span>About: {stage}</span>
                  </>
                )}
                <span aria-hidden>·</span>
                <span>{relativeTime(q.approval.created_at)}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function OtherSignOffs({
  dossier,
  membersById,
  types,
}: {
  dossier: Dossier;
  membersById: Map<string, OrgMember>;
  // the stage's own section-less gate types, as the server serves them (`stages[].gate_types`)
  types: string[];
}) {
  const rows = SECTIONLESS_GATES.filter((g) => types.includes(g.type)).map((g) => ({
    ...g,
    gate: dossier.approvals.find((a: Approval) => a.type === g.type),
  })).filter((r): r is typeof r & { gate: Approval } => Boolean(r.gate));

  if (rows.length === 0) return null;

  return (
    <section className={CARD}>
      <header className={CARD_HEAD}>
        <h2 className={`${CARD_TITLE} flex-1`}>Other sign-offs</h2>
      </header>
      <ul className={`${CARD_BODY} m-0 list-none`}>
        {rows.map(({ type, persona, ratifies, gate }) => (
          <li key={type} className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <GateStatusBadge status={gate.status} />
            <span className="text-sm font-medium text-fg">{personaLabel(persona)}</span>
            <span className="text-sm text-muted">{ratifies}</span>
            {gate.status === "pending" && gate.assigned_to && (
              <span className="text-xs text-faint">
                waiting on {memberName(membersById.get(gate.assigned_to), gate.assigned_to)}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

// Step 10: next-steps handoffs once a dossier closes — links only. VS Code (spec 07) and
// Slack (spec 08) aren't built yet, so those are stated honestly rather than linking to a
// route that doesn't exist.
function NextStepsHandoffs({ orgId }: { orgId: string }) {
  return (
    <section className={CARD}>
      <header className={CARD_HEAD}>
        <h2 className={CARD_TITLE}>What&apos;s next</h2>
      </header>
      <ul className={`${CARD_BODY} m-0 list-disc pl-10 text-sm`}>
        <li>
          <Link to={`/orgs/${orgId}/settings/team`}>Invite a teammate</Link> to this org.
        </li>
        <li className="text-muted">The VS Code extension isn&apos;t available in this build yet.</li>
        <li className="text-muted">Approving from Slack isn&apos;t available in this build yet.</li>
      </ul>
    </section>
  );
}

function stepLabel(persona: string): string {
  return persona === "product_manager" ? "Agree the scope" : `${personaLabel(persona)} sign-off`;
}

function waitingForLabel(dossier: Dossier, persona: string): string {
  const step = sequenceStep(dossier, persona);
  if (!step || step.state === "skipped") return "Not one of this request's sign-offs";
  const key = step.waiting_for;
  if (!key) return "Not yet its turn";
  if (key === "level_1") return "Waiting for the scope decision";
  // spec phase-b/82 (ADR 0220 §1): an upcoming turn waits on a stage, not a person.
  const stage = dossier.stages?.find((s) => s.key === key);
  return stage ? `Waiting for the ${stage.label} stage` : `Waiting for the ${personaLabel(key).toLowerCase()}`;
}

function stageStripItems(dossier: Dossier, live: string | undefined): StageItem[] {
  return (dossier.stages ?? []).map((s) => ({
    key: s.key,
    label: s.label,
    state: s.skipped ? "skipped" : s.passed ? "done" : s.key === live ? "current" : "todo",
    note: s.skipped ? "Skipped for this request" : undefined,
  }));
}

// One stage's block: read-only, the live one open, any viewer toggles any block. Its content
// stays mounted while collapsed so a "Waiting on you" link into it still resolves — the
// block opens itself when the page's hash points inside it.
// ADR 0258 §2/§3: the live stage stopped with nothing running and nobody to act. One plain
// line, and one action when the step can be started again from the gate before it.
function StallNotice({ dossierId, stall, onDone }: { dossierId: string; stall: RequestStall; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function restart() {
    setBusy(true);
    setError(null);
    try {
      await restartStalledStage(dossierId);
      onDone();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-border pt-3" role="status">
      <p className="m-0 text-sm text-fg">
        This step has stopped: {stall.reason}.{" "}
        {stall.can_restart ? "Nothing is running and nobody needs to act." : "It cannot be restarted from here."}
      </p>
      {stall.can_restart && (
        <Button size="sm" loading={busy} onClick={restart}>
          Restart this step
        </Button>
      )}
      {error && <p role="alert" className="m-0 w-full text-xs text-danger">{error}</p>}
    </div>
  );
}

function StageBlock({
  stage,
  live,
  empty,
  children,
}: {
  stage: RequestStageInfo;
  live: boolean;
  empty: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(live);
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    function reveal() {
      const hash = window.location.hash;
      if (hash.length > 1 && ref.current?.querySelector(`[id="${CSS.escape(hash.slice(1))}"]`)) setOpen(true);
    }
    reveal();
    window.addEventListener("hashchange", reveal);
    return () => window.removeEventListener("hashchange", reveal);
  }, []);
  return (
    <section ref={ref} id={`stage-${stage.key}`} className="mb-4 rounded-lg border border-border bg-surface-sunken/40">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
        <DisclosureToggle
          open={open}
          onToggle={() => setOpen((v) => !v)}
          className="h-auto min-w-48 flex-1 items-start justify-start gap-2 self-stretch whitespace-normal py-0 text-left"
          label={
            <span className="flex flex-col gap-0.5">
              <h2 className="m-0 text-md font-semibold leading-tight text-fg">{stage.label}</h2>
              <span className="text-xs text-muted">{stage.gate_question}</span>
            </span>
          }
        />
        {stage.skipped ? (
          <Badge tone="neutral">Skipped for this request</Badge>
        ) : stage.passed ? (
          <Badge tone="success">
            <CheckCircle2 aria-hidden />
            Passed
          </Badge>
        ) : live ? (
          <Badge tone="accent">
            <CircleEllipsis aria-hidden />
            In progress
          </Badge>
        ) : (
          <Badge tone="neutral">Not yet</Badge>
        )}
      </header>
      <div hidden={!open} className="px-4 pb-1">
        {empty ? <p className="m-0 mb-3 text-sm text-muted">Nothing to show at this stage yet.</p> : children}
      </div>
    </section>
  );
}

// What is waiting on the viewer here — their own assignments, which is data, not a
// rendering branch: every member sees the same page, filled with their own turn
// (the same rule as the Inbox's "assigned to you", ADR 0163 §4). unit U40 (spec phase-b/83
// VD3): only the level-1 "Agree the scope" link is computed here; the viewer's sign-offs and
// questions are the controller's `mine` items, rendered beside it and opened in the pop-up.
// 2026-09-28: the admin counts too (the scope panel's own `canAct`, ADR 0151 §1), and the
// requester never does — the server's `_require_not_requester` — so the link matches both
// the scope panel's live buttons and the Inbox's `your_turn`.
function yourTurn(
  dossier: Dossier,
  viewer: { userId: string | null | undefined; email: string | null | undefined; isAdmin: boolean },
): { label: string; href: string }[] {
  const { userId, email, isAdmin } = viewer;
  if (!userId) return [];
  const level1 = dossier.level_1;
  const iAmRequester = !!dossier.requested_by && (dossier.requested_by === userId || dossier.requested_by === email);
  if (
    level1?.status === "pending" &&
    !!dossier.primary_run_id &&
    !iAmRequester &&
    (isAdmin || level1.assigned_to === userId || LEVEL_1_ELIGIBLE_PERSONAS.some((p) => dossier.claims[p] === userId))
  ) {
    return [{ label: "Agree the scope", href: "#scope" }];
  }
  return [];
}

// ADR 0186: an admin can close a request by hand — for an old or stuck one that will never reach
// its go/no-go. A reason is required; it is recorded and the request moves to Features as closed.
// ADR 0211 §3: also the Inbox row's "Close for good" — there `onCancel` is passed, the form
// opens at once, bare (no card), and Cancel hands back to the row.
export function CloseRequest({
  dossier,
  onAction,
  onCancel,
}: {
  dossier: Dossier;
  onAction: () => void;
  onCancel?: () => void;
}) {
  const { org_id: orgId } = useIdentity();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // ADR 0188 §3 / Review Note 4: the owed list is read once, when the dialog opens, and that
  // exact list is what is shown and sent — never recomputed at submit.
  const [owed, setOwed] = useState<string[]>([]);
  const [acknowledged, setAcknowledged] = useState(false);
  function openDialog() {
    setOwed(owedEvidenceLines(null, dossier));
    setAcknowledged(false);
    setOpen(true);
    fetchRequiredPackets(dossier.id)
      .then((r) => {
        setOwed(owedEvidenceLines(r, dossier));
        setAcknowledged(false); // a tick applies to the list it was given beside
      })
      .catch(() => {});
  }
  useEffect(() => {
    if (onCancel) openDialog();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await closeDossier(dossier.id, reason.trim(), owed, acknowledged);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const body = (
    <>
        {!open ? (
          <div>
            <Button variant="secondary" onClick={openDialog}>Close without shipping…</Button>
          </div>
        ) : (
          <>
            <p className="m-0 text-sm text-muted">
              Every step still waiting is withdrawn and the request moves to Features as closed. This can&apos;t be undone.
            </p>
            {owed.length > 0 && (
              <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken px-3 py-2 text-sm">
                <span className="text-fg">Owed: {owed.join("; ")}</span>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={acknowledged}
                    onChange={(e) => setAcknowledged(e.target.checked)}
                  />
                  I know these documents are missing
                </label>
                {onCancel ? (
                  <Link to={`${requestPath(orgId, dossier.id)}#evidence`} className="text-accent underline">Declare an absence properly in Evidence</Link>
                ) : (
                  <a href="#evidence" className="text-accent underline">Declare an absence properly in Evidence</a>
                )}
              </div>
            )}
            <textarea
              className="min-h-20 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm"
              placeholder="Why is this being closed?"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              aria-label="Reason for closing"
            />
            <div className="flex gap-2">
              <Button loading={busy} disabled={!reason.trim() || (owed.length > 0 && !acknowledged)} onClick={submit}>Close request</Button>
              <Button variant="secondary" onClick={() => (onCancel ? onCancel() : setOpen(false))}>Cancel</Button>
            </div>
          </>
        )}
        {error && <p role="alert" className={ALERT}>{error}</p>}
    </>
  );
  if (onCancel) return <div className="flex flex-col gap-3">{body}</div>;
  return (
    <section className={CARD}>
      <div className={`${CARD_BODY} pt-4`}>
        <h2 className="m-0 text-sm font-medium text-muted">Close this request</h2>
        {body}
      </div>
    </section>
  );
}

export default function DossierPage() {
  const { orgId, dossierId } = useParams<{ orgId: string; dossierId: string }>();
  const identity = useIdentity();
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [reconnecting, setReconnecting] = useState(false);
  // unit S7 (ADR 0113 §1/VD9): fetched once here so `Evidence` and the section-03 card
  // (`latestFeatureSpecPacket`) share one request instead of each fetching its own.
  const [packets, setPackets] = useState<Packet[]>([]);
  // unit U40 (spec phase-b/83 VD2): the pop-up's open tab and collapsed state live here, in
  // this page instance (never module-level), so a "Waiting on you" link can open a tab.
  const [dockActiveId, setDockActiveId] = useState<string | null>(null);
  const [dockCollapsed, setDockCollapsed] = useState(false);
  // ADR 0262: the panel opens only on a click (`openInDock`); drafts survive Later (VD20) in this page instance.
  const [panelOpenId, setPanelOpenId] = useState<string | null>(null);
  const [panelDrafts, setPanelDrafts] = useState<Record<string, string[]>>({});
  // Set during render below the early returns; read here, above them, so the hook order never changes.
  const panelItemExists = useRef(true);
  useEffect(() => {
    if (panelOpenId && !panelItemExists.current) setPanelOpenId(null);
  });

  // ADR 0264 §1: once this request is on screen, a refresh that fails for a passing reason keeps
  // it and says "Reconnecting…"; a first load, a 401 or a 404 still shows its own error state.
  function read(): Promise<void> {
    if (!dossierId) return Promise.resolve();
    const shown = dossier?.id === dossierId;
    return fetchDossier(dossierId)
      .then((d) => {
        setDossier(d);
        setError(null);
        setReconnecting(false);
      })
      .catch((e) => {
        if (shown && isTransientError(e)) setReconnecting(true);
        else setError(e);
        throw e;
      })
      .finally(() => setLoading(false));
  }

  function load() {
    read().catch(() => undefined);
  }

  function loadPackets() {
    if (!dossierId) return;
    fetchPackets("dossier", dossierId).then(setPackets).catch(() => setPackets([]));
  }

  useEffect(() => {
    load();
    loadPackets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dossierId]);

  useEffect(() => {
    // The roster (member-open, Review Note 9) resolves a user_id to a name for both the
    // admin <select> and the read-only assignee — fetched once per page.
    if (orgId) fetchOrgMembers(orgId).then(setMembers).catch(() => setMembers([]));
  }, [orgId]);

  // Spec phase-b/99 VD6: an empty key is an approval change — it may be this request's.
  useLiveRead(read, (kind, key) => kind === "request" && (key === dossierId || key === ""), dossier?.status === "open", 3000);

  if (loading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  if (!dossier) return <ErrorState error="Feature not found" />;

  const isAdmin = identity.role === "admin";
  const membersById = new Map(members.map((m) => [m.user_id, m]));
  const assignedToMe = new Set(
    Object.entries(dossier.claims)
      .filter(([, userId]) => userId === identity.user_id)
      .map(([persona]) => persona)
  );
  // Spec phase-b/55 (ADR 0183): the system-written `<Kind>: …` heading — never edited here,
  // and never blank (the server derives the fallback for a request that predates it).
  const title = dossier.heading ?? "Request";
  const turn = yourTurn(dossier, { userId: identity.user_id, email: identity.email, isAdmin });
  // unit U40 (ADR 0221 §1, spec phase-b/83 VD1): the one read of what this viewer can act on
  // and where — the pop-up, the read-only Decisions rows and "Waiting on you" all use it.
  const flow = requestFlowController(dossier, { userId: identity.user_id, assignedToMe, isAdmin });
  // The card lists exactly what the pop-up offers to click (`canAct`), so the two never disagree.
  const actionable = flow.items.filter((i) => i.canAct);
  function openInDock(id: string) {
    setDockActiveId(id);
    setDockCollapsed(false);
    setPanelOpenId(id);
  }
  function closePanel() {
    const id = panelOpenId;
    setPanelOpenId(null);
    if (id) window.requestAnimationFrame(() => document.getElementById(`dock-tab-${id}`)?.focus());
  }
  const panelItem = panelOpenId ? flow.items.find((i) => i.id === panelOpenId) : undefined;
  // An item that leaves the list (signed, answered by someone else) closes its panel for good — it must not
  // reopen by itself if the same id comes back (ADR 0262: only a click opens it).
  panelItemExists.current = !panelOpenId || !!panelItem;

  return (
    <div className="max-w-[960px]">
      <Link
        to={`/orgs/${orgId}/settings`}
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted no-underline hover:text-fg hover:no-underline"
      >
        <ArrowLeft className="size-3.5" aria-hidden />
        Settings
      </Link>
      {reconnecting && (
        <p role="status" className="m-0 mb-2 text-xs text-muted">
          {RECONNECTING}
        </p>
      )}
      <header className="mb-5 flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">{title}</h1>
          {dossier.status === "open" ? (
            <Badge tone="accent">
              <CircleEllipsis aria-hidden />
              In progress
            </Badge>
          ) : (
            <Badge tone="neutral">
              <CheckCircle2 aria-hidden />
              Closed
            </Badge>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
          {dossier.work_kind && <span>{WORK_KINDS.find((k) => k.value === dossier.work_kind)?.label ?? humaniseKey(dossier.work_kind)}</span>}
          {dossier.work_kind && <span aria-hidden>·</span>}
          <span>Opened {formatDateTime(dossier.opened_at)}</span>
          {dossier.closed_at && (
            <>
              <span aria-hidden>·</span>
              <span>Closed {formatDateTime(dossier.closed_at)}</span>
            </>
          )}
          <span aria-hidden>·</span>
          <PrLink dossier={dossier} onSaved={load} />
          {orgId && dossier.primary_run_id && (
            <>
              <span aria-hidden>·</span>
              <Link to={`/orgs/${orgId}/runs/${dossier.primary_run_id}`}>Run details</Link>
            </>
          )}
          {orgId && dossier.session_id && (
            <>
              <span aria-hidden>·</span>
              <Link to={`/orgs/${orgId}/sessions/${dossier.session_id}`}>Session transcript</Link>
            </>
          )}
          {dossier.product_id && <RecordIncidentButton productId={dossier.product_id} />}
        </div>
        {dossier.heading_error && (
          <p className="m-0 text-xs text-muted">
            The short heading could not be written ({dossier.heading_error}) — the first words of the request stand in.
          </p>
        )}
      </header>

      {(dossier.stages?.length ?? 0) > 0 && (
        <div className="mb-5 rounded-lg border border-border bg-surface px-5 py-4 shadow-1" aria-label="The stages">
          <StageStrip items={stageStripItems(dossier, flow.liveStageKey)} />
          {dossier.stall && <StallNotice dossierId={dossier.id} stall={dossier.stall} onDone={load} />}
        </div>
      )}

      {/* ADR 0219 §2-§4 + unit U40 (ADR 0221 §1, spec phase-b/83 VD3/VD9 as amended
          2026-09-28): the items the viewer can click right now, each opening its tab in the
          pop-up; the level-1 "Agree the scope" link (`yourTurn`) still scrolls to the scope
          panel. Always shown — with nothing clickable it says so. */}
      <section id="waiting-on-you" className="mb-5 flex flex-col gap-3 rounded-lg border border-accent/30 bg-accent-soft px-4 py-3">
        <h2 className="m-0 text-md font-semibold text-accent-fg">Waiting on you</h2>
        {turn.length === 0 && actionable.length === 0 ? (
          <p className="m-0 text-sm text-muted">{WAITING_ON_YOU_NONE}</p>
        ) : (
          <p className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-fg">
            {turn.map((t) => (
              <a key={t.href} href={t.href} className="inline-flex items-center gap-1 font-medium">
                {t.label}
                <ArrowRight className="size-3.5" aria-hidden />
              </a>
            ))}
            {actionable.map((i) => (
              <a
                key={i.id}
                href="#request-dock"
                onClick={(e) => {
                  e.preventDefault();
                  openInDock(i.id);
                }}
                className="inline-flex items-center gap-1 font-medium"
              >
                {i.label}
                <ArrowRight className="size-3.5" aria-hidden />
              </a>
            ))}
          </p>
        )}
      </section>

      {(dossier.stages ?? []).map((stage) => {
        const stageSections = dossierSections(dossier).filter((section) => section.stage === stage.key);
        const stageGateTypes = stage.gate_types ?? [];
        const hasGates = stageGateTypes.some((t) => dossier.approvals.some((a) => a.type === t));
        return (
        <StageBlock
          key={stage.key}
          stage={stage}
          live={stage.key === flow.liveStageKey}
          empty={
            stage.key !== "triage" &&
            stage.key !== "implementation" &&
            stage.key !== "release_readiness" &&
            stageSections.length === 0 &&
            !hasGates &&
            !((stage.key === "analysis" || stage.key === "design") && hasRunInputsPanel(dossier, packets, stage.key))
          }
        >
          {stage.key === "triage" && (
            <ScopePanel
              dossier={dossier}
              isAdmin={isAdmin}
              identityUserId={identity.user_id}
              membersById={membersById}
              onAction={load}
            />
          )}
          {stage.key === "implementation" && (
            <p className="m-0 mb-3 flex flex-wrap items-center gap-x-2 text-sm text-muted">
              <PrLink dossier={dossier} onSaved={load} reviewAgain />
            </p>
          )}
          {stage.key === "release_readiness" && <PrGoalReviews dossier={dossier} />}
          {(stage.key === "analysis" || stage.key === "design") && (
            <RunInputsPanel dossier={dossier} packets={packets} phase={stage.key} />
          )}
          {stageSections.map((section) => (
              <SectionCard
                key={section.key}
                section={section}
                dossier={dossier}
                assignedToMe={assignedToMe}
                isAdmin={isAdmin}
                membersById={membersById}
                packets={packets}
                orgId={orgId}
                onAction={load}
              />
            ))}
          {hasGates && <OtherSignOffs dossier={dossier} membersById={membersById} types={stageGateTypes} />}
        </StageBlock>
        );
      })}

      <RequestDecisions dossier={dossier} items={flow.items} />

      {/* unit U38 (ADR 0219 §2-§4) + unit U40 (ADR 0221 §1, spec phase-b/83 VD2): every open
          question and sign-off on this request, answered from one docked pop-up — the page's
          only action surface (the scope panel excepted). Fixed-position, so where it sits in
          this tree does not matter. */}
      <RequestActionDock
        items={flow.items}
        activeId={dockActiveId}
        setActiveId={setDockActiveId}
        collapsed={dockCollapsed}
        setCollapsed={setDockCollapsed}
        onOpen={openInDock}
      />
      {panelItem && panelItem.kind === "signoff" && (
        <SignoffPanel
          key={panelItem.id}
          item={panelItem}
          section={panelItem.section}
          dossier={dossier}
          packets={packets}
          isAdmin={isAdmin}
          members={members}
          membersById={membersById}
          orgId={orgId}
          items={flow.items}
          drafts={panelDrafts}
          setDrafts={setPanelDrafts}
          onClose={closePanel}
          onAction={load}
        />
      )}
      {panelItem && panelItem.kind === "question" && (
        <DecisionPanel
          key={panelItem.id}
          item={panelItem}
          subtitle={stageLabel(dossier, panelItem.stageKey)}
          drafts={panelDrafts}
          setDrafts={setPanelDrafts}
          folded={<QuestionContext approval={panelItem.approval} dossier={dossier} membersById={membersById} />}
          body={
            <RequestDecisionCard
              approval={panelItem.approval}
              dossier={dossier}
              packets={packets}
              membersById={membersById}
              canAct={panelItem.canAct}
              waitingReason={panelItem.waitingReason}
              onAction={load}
            />
          }
          waitingNote={<NotYoursNote persona={panelItem.persona} reason={panelItem.waitingReason} />}
          footerExtra={
            <AssigneeFooter
              item={panelItem}
              dossier={dossier}
              isAdmin={isAdmin}
              members={members}
              membersById={membersById}
              onAction={load}
            />
          }
          onClose={closePanel}
          onSent={() => {
            setPanelOpenId(null);
            load();
          }}
        />
      )}

      {(dossier.session_notes?.length ?? 0) > 0 && (
        <section id="session-notes" className={CARD}>
          <header className={CARD_HEAD}>
            <h2 className={CARD_TITLE}>Updates from the local session</h2>
          </header>
          <ul className={`${CARD_BODY} m-0 list-none`}>
            {(dossier.session_notes ?? []).map((n) => (
              <li key={n.id} className="text-sm">
                {n.kind !== "note" && (
                  <span className={`mr-2 font-semibold ${n.kind === "blocker" ? "text-danger" : "text-muted"}`}>
                    {n.kind === "blocker" ? "Blocked" : "Progress"}
                  </span>
                )}
                <span className="whitespace-pre-wrap">{n.text}</span>
                <div className="text-xs text-muted">
                  {n.author_email ?? "a local session"} · {formatDateTime(n.created_at)}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {dossier.status === "open" && (dossier.learnings?.length ?? 0) > 0 && (
        <section id="learnings" className={CARD}>
          <header className={CARD_HEAD}>
            <h2 className={CARD_TITLE}>What was learned so far</h2>
          </header>
          <div className={CARD_BODY}>
            <LearningsList entries={dossier.learnings ?? []} membersById={membersById} />
          </div>
        </section>
      )}

      <Evidence dossier={dossier} packets={packets} reloadPackets={loadPackets} onAction={load} />

      {isAdmin && dossier.status === "open" && <CloseRequest dossier={dossier} onAction={load} />}

      {dossier.status === "closed" && (
        <section id="learned" className={CARD}>
          <header className={CARD_HEAD}>
            <h2 className={CARD_TITLE}>What was learned</h2>
          </header>
          <div className={CARD_BODY}>
            {dossier.digest_markdown ? (
              <Markdown>{stripFrontmatter(dossier.digest_markdown)}</Markdown>
            ) : (
              <p className="m-0 text-sm text-muted">No summary was written for this request.</p>
            )}
          </div>
        </section>
      )}

      {dossier.status === "closed" && orgId && <NextStepsHandoffs orgId={orgId} />}
    </div>
  );
}
