import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, CircleDashed, CircleEllipsis, Loader } from "lucide-react";
import {
  approveApproval,
  assignDossierPersona,
  clearAutoDelegation,
  declarePacketAbsent,
  editFeatureScore,
  fetchDossier,
  fetchOrgMembers,
  fetchPackets,
  fetchRequiredPackets,
  openLevel1Decision,
  ratifyDossierSection,
  rejectApproval,
  rescoreFeatureScore,
  setAutoDelegation,
  signPacket,
  uploadPacket,
} from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import DecisionActions from "../components/DecisionActions";
import RecommendationsBlock from "../components/RecommendationsBlock";
import PacketContents from "../components/PacketContents";
import { memberName } from "../members";
import {
  ARC42_SECTION_LABEL,
  DOSSIER_SECTION_LABEL,
  REQUIRED_PERSONA_GATE as REQUIRED_PERSONA_GATE_COPY,
  SECTION_STATUS_LABEL,
  personaLabel,
} from "../copy";
import { WORK_KINDS } from "../components/RaiseRequestModal";
import { PageHeader } from "../components/ui";
import { formatDateTime } from "../format";
import { useIdentity } from "../identity";
import type {
  Approval,
  AutoDecisionPayload,
  Dossier,
  DossierHandoff,
  DossierSectionStatus,
  FeatureScore,
  Level1Dispatch,
  OrgMember,
  Packet,
  RequiredPacketsResponse,
  RiskScore,
  WorkKind,
} from "../types";

// phase-b/17 (unit S6, ADR 0053 §3): auto coverage is available only for the
// approvals-backed persona gates. Mirrors the backend `COVERED_AUTO_PERSONAS` — the PM left
// it with its `feature_spec` gate (ADR 0151 §1).
const COVERED_AUTO_PERSONAS = new Set(["business_stakeholder", "qa_test_owner"]);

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

function safeParse<T>(raw: string | null): T | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

// The five fixed arc42 sections a dossier amends (D5) — never a generic Section graph.
// `key` is sent to the API unchanged. `label` leads with what the section is about and
// `ref` carries the arc42 number as a secondary chip, so the numbering stays available to
// the people who use it without being the first thing everyone else has to decode.
const SECTIONS: {
  key: string;
  label: string;
  ref: string;
  persona: string;
  personaLabel: string;
}[] = [
  { key: "01", ...DOSSIER_SECTION_LABEL["01"], persona: "business_stakeholder" },
  { key: "03", ...DOSSIER_SECTION_LABEL["03"], persona: "product_manager" },
  { key: "12", ...DOSSIER_SECTION_LABEL["12"], persona: "domain_expert" },
  { key: "11", ...DOSSIER_SECTION_LABEL["11"], persona: "tech_lead" },
  { key: "10", ...DOSSIER_SECTION_LABEL["10"], persona: "qa_test_owner" },
].map((s) => ({ ...s, personaLabel: personaLabel(s.persona) }));

// Sections 11/12 ratify via a plain status flip (POST .../sections/{s}/ratify — no
// blocking `approvals` row, D5). Sections 01/03/10 ratify only by resolving their
// `approvals`-backed gate (feature_scope/feature_spec/test_coverage).
const DIRECT_RATIFY_SECTIONS = new Set(["11", "12"]);

function statusLabel(status: DossierSectionStatus | undefined): string {
  switch (status) {
    case "ratified":
    case "pending_review":
    case "waiting_for_pr":
    case "waiting_for_build":
      return SECTION_STATUS_LABEL[status];
    case "unstarted":
    default:
      return "Not started";
  }
}

function statusIcon(status: DossierSectionStatus | undefined) {
  if (status === "ratified") return <CheckCircle2 size={15} color="var(--green)" />;
  if (status === "pending_review") return <CircleEllipsis size={15} color="var(--yellow)" />;
  if (status === "waiting_for_pr" || status === "waiting_for_build")
    return <Loader size={15} color="var(--text-faint)" />;
  return <CircleDashed size={15} color="var(--text-faint)" />;
}

function findGateApproval(approvals: Approval[], sectionKey: string): Approval | undefined {
  const typeForSection: Record<string, string> = { "01": "feature_scope", "03": "feature_spec", "10": "test_coverage" };
  const type = typeForSection[sectionKey];
  if (!type) return undefined;
  // The closing feature_scope gate (section 01's second approval) is matched by picking
  // the most recent pending one, then falling back to the most recent overall.
  const candidates = approvals.filter((a) => a.type === type);
  if (candidates.length === 0) return undefined;
  const pending = candidates.filter((a) => a.status === "pending");
  return (pending[pending.length - 1] ?? candidates[candidates.length - 1]);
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
    return `Decided by auto — delegated by ${admin} · ${payload.model}`;
  }
  const who = membersById.get(a.resolved_by);
  const name = memberName(who, a.resolved_by);
  const isSubstitute = who?.role === "admin" && a.resolved_by !== a.assigned_to;
  return `Resolved by ${name}${isSubstitute ? " — standing in for the assignee" : ""}`;
}

// unit S7 (ADR 0113 §1/VD9): the latest non-superseded `feature_spec` packet, if any —
// section 03's row renders its contents through the shared `PacketContents`. "Latest"
// among non-superseded: packets are returned newest-first is not guaranteed, so pick the
// highest `version`.
function latestFeatureSpecPacket(packets: Packet[]): Packet | undefined {
  const candidates = packets.filter((p) => p.type === "feature_spec" && p.status !== "superseded");
  if (candidates.length === 0) return undefined;
  return candidates.reduce((best, p) => (p.version > best.version ? p : best));
}

function SectionRow({
  section,
  dossier,
  assignedToMe,
  isAdmin,
  members,
  membersById,
  packets,
  onAction,
}: {
  section: (typeof SECTIONS)[number];
  dossier: Dossier;
  assignedToMe: Set<string>;
  isAdmin: boolean;
  members: OrgMember[];
  membersById: Map<string, OrgMember>;
  packets: Packet[];
  onAction: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const status = dossier.sections[section.key];
  const assignedUserId = dossier.claims[section.persona];
  const iAmAssigned = assignedToMe.has(section.persona);
  const gate = findGateApproval(dossier.approvals, section.key);
  const isDirectRatify = DIRECT_RATIFY_SECTIONS.has(section.key);
  const canAct = iAmAssigned || isAdmin;

  // phase-b/17 (unit S6): the standing auto delegation for this persona, if any. An
  // assigned human or an admin can still act on an unresolved gate (VD6) — auto locks
  // no one out — so `canAct` is untouched.
  const autoDeleg = dossier.auto_delegations?.[section.persona];
  const autoEligible = COVERED_AUTO_PERSONAS.has(section.persona);

  async function handleToggleAuto(enable: boolean) {
    setBusy(true);
    setError(null);
    try {
      if (enable) await setAutoDelegation(dossier.id, section.persona);
      else await clearAutoDelegation(dossier.id, section.persona);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleAssign(userId: string) {
    if (!userId) return; // S3 has no "unassign" route — ignore the blank option (known limitation, VD3 "minimal")
    setBusy(true);
    setError(null);
    try {
      await assignDossierPersona(dossier.id, section.persona, userId);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleRatify() {
    setBusy(true);
    setError(null);
    try {
      await ratifyDossierSection(dossier.id, section.key);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const canActDirectly = isDirectRatify && status === "pending_review" && canAct;
  const canActOnGate = !isDirectRatify && gate && gate.status === "pending" && canAct;
  const resolved = resolverLabel(gate ?? ({} as Approval), membersById);
  const parsedPayload = gate ? safeParse<AutoDecisionPayload>(gate.patch_data) : null;
  const autoPayload = parsedPayload?.auto === true ? parsedPayload : null;
  // unit A7 (ADR 0114 §4, VD10): section 03's own `feature_spec` packet is the source for
  // the same one-click recycle-reason suggestions the Inbox card offers — one shape, two
  // surfaces (Step 4).
  const specPacket = section.key === "03" ? latestFeatureSpecPacket(packets) : undefined;
  const specAlternatives = Array.isArray(specPacket?.payload_json?.alternatives_considered)
    ? (specPacket!.payload_json.alternatives_considered as { alternative: string; why_not: string }[])
    : [];

  return (
    <div className="card dossier-section-card">
      <div className="settings-row">
        <span>{statusIcon(status)}</span>
        <strong>{section.label}</strong>
        <span className="hint">— {statusLabel(status)}</span>
      </div>
      <div className="settings-row">
        <span className="hint">{section.personaLabel}:</span>
        {autoDeleg ? (
          <span className="hint">
            ⚙️ Auto — enabled by{" "}
            {memberName(membersById.get(autoDeleg.enabled_by), autoDeleg.enabled_by)}
          </span>
        ) : isAdmin ? (
          <select
            className="input"
            disabled={busy}
            value={assignedUserId ?? ""}
            onChange={(e) => handleAssign(e.target.value)}
          >
            <option value="">— unassigned —</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {memberName(m, m.user_id)}
              </option>
            ))}
          </select>
        ) : (
          <span className="hint">
            Assigned: {assignedUserId ? memberName(membersById.get(assignedUserId), assignedUserId) : "unassigned"}
          </span>
        )}
        {isAdmin && autoEligible && (
          <label className="hint" style={{ display: "flex", alignItems: "center", gap: 4 }}>
            <input
              type="checkbox"
              disabled={busy}
              checked={Boolean(autoDeleg)}
              onChange={(e) => handleToggleAuto(e.target.checked)}
            />
            Auto
          </label>
        )}
      </div>

      {gate && gate.status !== "pending" && resolved && (
        <div className="settings-row">
          <span className="hint" style={autoPayload ? { color: "var(--yellow)" } : undefined}>
            {autoPayload ? "⚙️ " : ""}
            {resolved}
          </span>
        </div>
      )}

      {gate && autoPayload && (
        <details className="settings-row" style={{ display: "block" }}>
          <summary className="hint">Model recommendation</summary>
          <p className="hint" style={{ whiteSpace: "pre-wrap" }}>{autoPayload.rationale}</p>
        </details>
      )}

      {gate && (
        <RecommendationsBlock
          approval={gate}
          recommendations={dossier.recommendations?.[gate.id] ?? []}
          membersById={membersById}
          onAction={onAction}
        />
      )}

      {error && <div className="error-banner">{error}</div>}

      {section.key === "01" && (
        <FeatureScoreBlock dossier={dossier} canEdit={canAct} onAction={onAction} />
      )}

      {section.key === "03" && !gate && status === "ratified" && (
        <p className="hint">Signed off with the product manager's approval of the feature.</p>
      )}

      {section.key === "03" && (
        <div className="card">
          <strong className="hint">The spec</strong>
          {specPacket ? (
            <PacketContents packet={specPacket} />
          ) : (
            <p className="hint">No spec has been produced for this feature yet.</p>
          )}
        </div>
      )}

      {canActDirectly && (
        <div className="approval-actions">
          <button className="btn btn-success" disabled={busy} onClick={handleRatify}>
            Sign off
          </button>
        </div>
      )}

      {canActOnGate && gate && (
        <DecisionActions
          approval={gate}
          onResolved={onAction}
          approveLabel={section.key === "01" && status === "ratified" ? "Approve (go/no-go)" : "Approve"}
          suggestedReasons={
            section.key === "03" && specAlternatives.length > 0
              ? specAlternatives.map((a) => ({ label: a.alternative, hint: a.why_not, reason: a.alternative }))
              : undefined
          }
        />
      )}

      {!canAct && status !== "unstarted" && status !== "waiting_for_pr" && status !== "waiting_for_build" && (
        <p className="hint">
          Only the assigned {section.personaLabel} or an org admin can act on this section.
        </p>
      )}
    </div>
  );
}

// unit D12 tasks/03/04 (ADR 0102 §4/§5): the advisory RICE score at the `feature_scope`
// gate (Business Stakeholder — the worth-it question), rendered beside §01, never at
// `level_1_decision` (VD7). Deliberately plain: no badge implying a threshold, no
// colour implying pass/fail, no ordering — it is a number in front of a person who is
// deciding, and that is the entirety of its job (ADR 0039, Review Note 7/9). The risk
// score renders in its own block, never combined into one figure (Review Note 8).
function FeatureScoreBlock({
  dossier,
  canEdit,
  onAction,
}: {
  dossier: Dossier;
  canEdit: boolean;
  onAction: () => void;
}) {
  const score: FeatureScore | null | undefined = dossier.feature_score;
  const risk: RiskScore | null | undefined = dossier.risk_score;
  const [reachInput, setReachInput] = useState(score?.reach != null ? String(score.reach) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitReach() {
    const parsed = Number(reachInput);
    if (!reachInput.trim() || Number.isNaN(parsed)) {
      setError("Reach must be a number.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await editFeatureScore(dossier.id, { reach: parsed });
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function editField(field: "impact" | "confidence" | "effort", value: string) {
    const parsed = Number(value);
    if (Number.isNaN(parsed)) return;
    setBusy(true);
    setError(null);
    try {
      await editFeatureScore(dossier.id, { [field]: parsed });
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleRescore() {
    setBusy(true);
    setError(null);
    try {
      await rescoreFeatureScore(dossier.id);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (!score) {
    return (
      <div className="card">
        <p className="hint">No feature score yet — it is computed once Change Impact has run.</p>
      </div>
    );
  }

  const sourceFor: Record<"impact" | "confidence" | "effort", "derived" | "human"> = {
    impact: score.impact_source,
    confidence: score.confidence_source,
    effort: score.effort_source,
  };
  const field = (label: string, key: "impact" | "confidence" | "effort") => (
    <span className="hint" key={key}>
      {label}: {canEdit ? (
        <input
          className="input"
          style={{ width: 48, display: "inline-block" }}
          type="number"
          disabled={busy}
          defaultValue={score[key]}
          onBlur={(e) => e.target.value !== String(score[key]) && editField(key, e.target.value)}
        />
      ) : (
        score[key]
      )}{" "}
      <em>({sourceFor[key]})</em>
    </span>
  );

  return (
    <div className="card">
      <strong className="hint">Feature value — advisory, never a gate</strong>
      <div className="settings-row">
        <span className="hint">
          Reach:{" "}
          {canEdit ? (
            <>
              <input
                className="input"
                style={{ width: 64, display: "inline-block" }}
                type="number"
                disabled={busy}
                value={reachInput}
                onChange={(e) => setReachInput(e.target.value)}
              />{" "}
              <button className="btn" disabled={busy} onClick={submitReach}>
                Set Reach
              </button>
            </>
          ) : (
            (score.reach ?? "not entered")
          )}
        </span>
        {field("Impact", "impact")}
        {field("Confidence", "confidence")}
        {field("Effort", "effort")}
      </div>
      <p className="hint">
        {score.rice == null
          ? "RICE has no value until a human enters Reach — there is no default."
          : `RICE = ${score.rice} (advisory — a number in front of a decision, not a gate)`}
      </p>
      {canEdit && (
        <button className="btn" disabled={busy} onClick={handleRescore} title="Re-derives Effort/Confidence/Impact fresh; Reach carries forward unchanged.">
          Re-derive
        </button>
      )}
      {error && <div className="error-banner">{error}</div>}
      {risk && (
        <div className="settings-row" style={{ marginTop: 8 }}>
          <span className="hint">
            Risk (Change Impact, separate score): blast radius {risk.blast_radius}, severity {risk.severity_score}{" "}
            {risk.severity_label}
          </span>
        </div>
      )}
    </div>
  );
}

// unit D8 (ADR 0094 §1/§2/§3): the level-1 dispatch gate on the FRONT of the dossier —
// the first of the two mandatory human touchpoints. Always opened, never self-answered.
// Once resolved it renders the per-repo hand-offs with their §05 version stamp, and any
// `unknown consumers — human check` marker is carried through verbatim (Review Note 3).
function Level1Panel({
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
  const dispatch = gate
    ? safeParse<{ dispatch: Level1Dispatch }>(gate.patch_data)?.dispatch ?? null
    : null;
  const handoffs: DossierHandoff[] = dossier.handoffs ?? [];
  // Level-1 is the Product Manager's, plus the org admin as substitute (ADR 0151 §1). The requester-cannot-
  // self-resolve rule (VD8) is enforced server-side (`_require_not_requester`) and
  // surfaces here as the ordinary error banner on a rejected approve/reject, since
  // `requested_by` may be an email the SPA's own identity does not carry.
  const canAct =
    isAdmin ||
    (!!identityUserId &&
      LEVEL_1_ELIGIBLE_PERSONAS.some((p) => dossier.claims[p] === identityUserId));

  const [desc, setDesc] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [workKind, setWorkKind] = useState<WorkKind | "">("");
  useEffect(() => {
    setWorkKind(dispatch?.work_kind ?? dossier.work_kind ?? "");
  }, [dispatch?.work_kind, dossier.work_kind]);

  // unit D10 (ADR 0100 §3): the architect's editable required-persona set. Seeded from
  // the computed `proposed` set; the architect adds or removes before approving.
  const proposed = dispatch?.required_personas?.proposed ?? [];
  const [ratified, setRatified] = useState<Set<string>>(new Set());
  const seededFor = useRef<string | null>(null);
  useEffect(() => {
    if (gate && gate.status === "pending" && seededFor.current !== gate.id) {
      seededFor.current = gate.id;
      setRatified(new Set(proposed.map((p) => p.persona)));
    }
  }, [gate, proposed]);
  const toggle = (p: string) =>
    setRatified((cur) => {
      const next = new Set(cur);
      next.has(p) ? next.delete(p) : next.add(p);
      return next;
    });
  const ratifiedSet = dossier.required_personas?.ratified ?? null;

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

  return (
    <div className="card settings-section">
      <div className="settings-row">
        <strong>Level-1 decision</strong>
        <span className="hint">
          — which blocks &amp; seams this feature touches, which repos execute it, who signs.
          Over-inclusive by design; each repo re-decides locally.
        </span>
      </div>

      {!gate && (
        <>
          <p className="hint">
            Not yet run. A human sits in every level-1 decision — it never self-answers.
          </p>
          {canAct ? (
            <div className="approval-actions">
              <textarea
                className="input"
                rows={3}
                placeholder="Describe the feature"
                value={desc}
                disabled={busy}
                onChange={(e) => setDesc(e.target.value)}
              />
              <button
                className="btn"
                disabled={busy || !desc.trim()}
                onClick={() => run(() => openLevel1Decision(dossier.id, desc.trim()))}
              >
                Run level-1 decision
              </button>
            </div>
          ) : (
            <p className="hint">
              Only an assigned Architect, Product manager, Tech lead — or an org admin — can
              run it.
            </p>
          )}
        </>
      )}

      {(dossier.request_text || dossier.work_kind || dossier.requested_by) && (
        <div className="settings-section" style={{ marginTop: 8 }}>
          <strong className="hint">The request</strong>
          {dossier.requested_by && (
            <p className="hint">Raised by {dossier.requested_by}</p>
          )}
          {dossier.request_text && <p>{dossier.request_text}</p>}
        </div>
      )}

      {gate && dispatch && (
        <>
          <div className="settings-row">
            <span className={`badge ${gate.status === "pending" ? "badge-running" : ""}`}>
              <span className="badge-dot" />
              {gate.status}
            </span>
            {gate.status !== "pending" && (
              <span className="hint">{resolverLabel(gate, membersById)}</span>
            )}
            <span className="hint">· a wide first pass — the next step narrows it</span>
          </div>
          <p className="hint">{dispatch.note}</p>
          <ul>
            <li className="hint">
              Blocks: {dispatch.blocks.map((b) => b.block_key).join(", ") || "—"}
            </li>
            <li className="hint">
              Seams: {dispatch.seams.map((s) => s.seam_key).join(", ") || "—"}
            </li>
            <li className="hint">
              Sections &amp; signer:{" "}
              {dispatch.sections
                .map(
                  (s) =>
                    `${ARC42_SECTION_LABEL[s.arc42_section] ?? `Section ${s.arc42_section}`}` +
                    ` → ${s.accountable_persona ? personaLabel(s.accountable_persona) : "nobody yet"}`
                )
                .join(", ") || "—"}
            </li>
            <li className="hint">Repos that execute: {dispatch.repos.join(", ") || "—"}</li>
          </ul>
          {dispatch.unknown_consumer_seams.length > 0 && (
            <div className="error-banner">
              {dispatch.unknown_consumer_seams.map((k) => {
                const seam = dispatch.seams.find((s) => s.seam_key === k);
                return (
                  <div key={k}>
                    {k}: {seam?.consumers_message ?? "unknown consumers — human check"}
                  </div>
                );
              })}
            </div>
          )}

          {gate && (
            <RecommendationsBlock
              approval={gate}
              recommendations={dossier.recommendations?.[gate.id] ?? []}
              membersById={membersById}
              onAction={onAction}
            />
          )}

          <div className="settings-section" style={{ marginTop: 8 }}>
            <strong className="hint">Who needs to sign off on this feature</strong>
            {dispatch.required_personas?.over_inclusive && (
              <p className="hint">
                This list is deliberately wide — remove anyone whose sign-off this feature
                does not actually need.{" "}
                {dispatch.required_personas.over_inclusive_note ?? ""}
              </p>
            )}
            {gate.status === "pending" && canAct ? (
              <>
                {REQUIRED_PERSONA_VOCAB.map((p) => {
                  const entry = proposed.find((e) => e.persona === p);
                  return (
                    <label key={p} className="settings-row" style={{ gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={ratified.has(p)}
                        disabled={busy}
                        onChange={() => toggle(p)}
                      />
                      <span>{personaLabel(p)}</span>
                      <span className="hint">
                        → {REQUIRED_PERSONA_GATE[p]}
                        {entry ? ` · ${entry.reason}` : " · not proposed — add if needed"}
                      </span>
                    </label>
                  );
                })}
                {ratified.size === 0 && (
                  <p className="hint">
                    Empty set — no persona gates open; the dossier proceeds to the close-time
                    go/no-go alone (the dependency-bump path).
                  </p>
                )}
              </>
            ) : (
              <ul>
                {(ratifiedSet ?? proposed.map((p) => p.persona)).map((p) => (
                  <li key={p} className="hint">
                    {p} → {REQUIRED_PERSONA_GATE[p] ?? "gate"}
                  </li>
                ))}
                {ratifiedSet !== null && ratifiedSet.length === 0 && (
                  <li className="hint">empty — zero persona gates opened</li>
                )}
              </ul>
            )}
          </div>

          {gate.status === "pending" && canAct && (dossier.work_kind || dispatch.work_kind) && (
            <div className="settings-row" style={{ gap: 6 }}>
              <span className="hint">Kind (correct if the requester got it wrong):</span>
              <select
                className="input"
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
            </div>
          )}

          {gate.status === "pending" && canAct && (
            <div className="approval-actions">
              <button
                className="btn btn-success"
                disabled={busy}
                onClick={() =>
                  run(() =>
                    approveApproval(gate.id, [...ratified], (workKind || undefined) as WorkKind | undefined)
                  )
                }
              >
                Approve dispatch &amp; ratify {ratified.size} persona{ratified.size === 1 ? "" : "s"}
              </button>
              <input
                className="input"
                type="text"
                placeholder="Reason for rejecting"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <button
                className="btn btn-danger"
                disabled={busy || !reason.trim()}
                onClick={() => run(() => rejectApproval(gate.id, reason.trim()))}
              >
                Reject
              </button>
            </div>
          )}
          {gate.status === "pending" && !canAct && (
            <p className="hint">
              Only an assigned Architect, Product manager, Tech lead — or an org admin — can
              resolve this.
            </p>
          )}
        </>
      )}

      {handoffs.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <strong className="hint">Per-repo hand-offs (stored once, at approval)</strong>
          {handoffs.map((h) => (
            <div key={h.id} className="dossier-recommendations" style={{ marginTop: 8, paddingLeft: 8, borderLeft: "2px solid var(--border)" }}>
              <div className="settings-row">
                <strong>{h.repo_connection_id}</strong>
                <span className="hint">cut from §05 v{h.section_05_version}</span>
              </div>
              <div className="hint">
                Blocks: {h.document.slice.blocks.map((b) => b.block_key).join(", ") || "—"}
              </div>
              {h.document.seam_contracts.map((sc) => (
                <div key={sc.seam_key} className="hint">
                  Seam {sc.seam_key}
                  {sc.identifier ? ` (${sc.identifier})` : ""} — owner {sc.owner_persona ?? "?"}
                  {sc.consumers_state === "unknown" && (
                    <span style={{ color: "var(--red)" }}>
                      {" "}
                      · {sc.consumers_message ?? "unknown consumers — human check"}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {error && <div className="error-banner">{error}</div>}
    </div>
  );
}

// unit D10 (ADR 0099 §1/§4, spec phase-d/19 `tasks/02`+`tasks/03`): a listing of this
// dossier's typed packets — type, version, provenance, signer and status — with a
// distinct treatment for `producer='absent'` (a declared, reasoned absence, not a gap),
// the declare-absent action with its mandatory reason, and the derived yellow label.
// Nothing here blocks anything (ADR 0039).
function PacketInspector({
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
  const [required, setRequired] = useState<RequiredPacketsResponse | null>(null);
  const [absentType, setAbsentType] = useState("");
  const [absentReason, setAbsentReason] = useState("");
  const [uploadType, setUploadType] = useState("");
  const [uploadBody, setUploadBody] = useState("");
  const [err, setErr] = useState<string | null>(null);

  function reloadRequired() {
    fetchRequiredPackets(dossierId).then(setRequired).catch(() => setRequired(null));
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(reloadRequired, [dossierId]);

  const yellow = dossier.yellow;
  const missingTypes = (required?.entries ?? []).filter((e) => e.packet === null);

  function submitAbsent(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!absentType || !absentReason.trim()) {
      setErr("Pick a packet type and give a reason.");
      return;
    }
    declarePacketAbsent(absentType, dossierId, absentReason.trim())
      .then(() => {
        setAbsentType("");
        setAbsentReason("");
        reloadPackets();
        reloadRequired();
        onAction();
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
      setErr("Pick a packet type to upload.");
      return;
    }
    uploadPacket(uploadType, dossierId, doc)
      .then(() => {
        setUploadType("");
        setUploadBody("");
        reloadPackets();
        reloadRequired();
        onAction();
      })
      .catch((e2) => setErr(String(e2)));
  }

  function sign(packetId: string) {
    setErr(null);
    signPacket(packetId)
      .then(() => {
        reloadPackets();
        reloadRequired();
        onAction();
      })
      .catch((e2) => setErr(String(e2)));
  }

  return (
    <div className="card settings-section">
      <div className="settings-row">
        <strong>Packets</strong>
        <span className="hint">— every typed hand-off recorded for this feature.</span>
      </div>

      {yellow?.yellow && (
        <div
          className="settings-row"
          title={yellow.reasons
            .map((r) => `${r.packet_type} (${r.persona ?? "—"}): ${r.condition}`)
            .join("\n")}
        >
          <span className="badge">yellow</span>
          <span className="hint">
            {yellow.reasons.length} input{yellow.reasons.length === 1 ? "" : "s"} missing,
            unsigned, or thin — surfaced only; it blocks nothing.
          </span>
        </div>
      )}

      {packets.map((p) => {
        const review = (p.payload_json?.shape_review ?? null) as
          | { verdict: string; fields: string[] }
          | null;
        return (
          <div key={p.id} className="settings-section">
            <div className="settings-row">
              <span className="badge">{p.type}</span>
              <span className="hint">v{p.version}</span>
              {p.producer === "absent" ? (
                <span className="hint">
                  declared absent{typeof p.payload_json?.reason === "string" ? ` — "${p.payload_json.reason}"` : ""}
                  {p.signed_by ? ` by ${p.signed_by}` : ""}
                </span>
              ) : (
                <>
                  <span className="hint">producer: {p.producer}</span>
                  {p.producer === "customer_upload" && (
                    <span className="hint" title={review?.fields?.join(", ") || undefined}>
                      review:{" "}
                      {review
                        ? `${review.verdict}${review.fields.length ? ` (${review.fields.join(", ")})` : ""}`
                        : "not reviewed"}
                    </span>
                  )}
                  <span className="hint">{p.signed_by ? `signed by ${p.signed_by}` : p.status}</span>
                </>
              )}
            </div>
            {/* unit S7 (ADR 0113 §1): the payload renders before the Sign control — a
                signer never sees a bare badge. Absent packets carry nothing to show. */}
            {p.producer !== "absent" && <PacketContents packet={p} />}
            {p.producer !== "absent" && p.status === "draft" && (
              <button type="button" onClick={() => sign(p.id)}>
                Sign
              </button>
            )}
          </div>
        );
      })}

      {missingTypes.length > 0 && (
      <form className="settings-row" onSubmit={submitAbsent}>
        <span className="hint">Declined to produce a step?</span>
        <select value={absentType} onChange={(e) => setAbsentType(e.target.value)}>
          <option value="">— packet type —</option>
          {missingTypes.map((e) => (
            <option key={e.type} value={e.type}>
              {e.type} ({e.owing_persona})
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="reason (required)"
          value={absentReason}
          onChange={(e) => setAbsentReason(e.target.value)}
        />
        <button type="submit">Declare absent</button>
      </form>
      )}

      {missingTypes.length > 0 && (
      <form className="settings-row" onSubmit={submitUpload}>
        <span className="hint">Produced the document yourself? Upload it —</span>
        <select value={uploadType} onChange={(e) => setUploadType(e.target.value)}>
          <option value="">— packet type —</option>
          {missingTypes.map((e) => (
            <option key={e.type} value={e.type}>
              {e.type} ({e.owing_persona})
            </option>
          ))}
        </select>
        <textarea
          placeholder='document as JSON, e.g. {"summary": "…"}'
          value={uploadBody}
          onChange={(e) => setUploadBody(e.target.value)}
          rows={3}
        />
        <button type="submit">Upload</button>
        <span className="hint">
          A bounded review flags it usable / thin / missing fields — it never signs. Only
          the <strong>Sign</strong> action above ratifies a packet.
        </span>
      </form>
      )}
      {err && <div className="error-banner">{err}</div>}
    </div>
  );
}

export default function DossierPage() {
  const { orgId, dossierId } = useParams<{ orgId: string; dossierId: string }>();
  const identity = useIdentity();
  const navigate = useNavigate();
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const pollRef = useRef<number | null>(null);
  // unit S7 (ADR 0113 §1/VD9): fetched once here so `PacketInspector` and the section-03
  // row (`latestFeatureSpecPacket`) share one request instead of each fetching its own.
  const [packets, setPackets] = useState<Packet[]>([]);

  function load() {
    if (!dossierId) return;
    fetchDossier(dossierId)
      .then(setDossier)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  function loadPackets() {
    if (!dossierId) return;
    fetchPackets("dossier", dossierId).then(setPackets).catch(() => setPackets([]));
  }

  useEffect(() => {
    load();
    loadPackets();
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dossierId]);

  useEffect(() => {
    // The roster (member-open, Review Note 9) resolves a user_id to a name for both the
    // admin <select> and the non-admin read-only line — fetched once per page.
    if (orgId) fetchOrgMembers(orgId).then(setMembers).catch(() => setMembers([]));
  }, [orgId]);

  useEffect(() => {
    const running = dossier?.status === "open";
    if (running && pollRef.current === null) {
      pollRef.current = window.setInterval(load, 3000);
    } else if (!running && pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dossier?.status]);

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

  return (
    <div>
      <PageHeader
        title="Feature"
        description="What this feature changes, and who signs off on each part."
        actions={
          <button className="btn" onClick={() => navigate(`/orgs/${orgId}/settings`)}>
            Back to Settings
          </button>
        }
      />
      <div className="card settings-section">
        <div className="settings-row">
          <span className={`badge ${dossier.status === "open" ? "badge-running" : ""}`}>
            <span className="badge-dot" />
            {dossier.status}
          </span>
          {dossier.pr_url && (
            <a href={dossier.pr_url} target="_blank" rel="noreferrer">
              {dossier.pr_url}
            </a>
          )}
          <span className="hint">Opened {formatDateTime(dossier.opened_at)}</span>
          {dossier.closed_at && <span className="hint">Closed {formatDateTime(dossier.closed_at)}</span>}
        </div>
        {dossier.status === "open" && (
          <div className="settings-row">
            <span className="hint">
              {isAdmin
                ? "Assign each persona slot to an org member below."
                : "Persona slots are assigned by an org admin."}
            </span>
          </div>
        )}
      </div>

      <Level1Panel
        dossier={dossier}
        isAdmin={isAdmin}
        identityUserId={identity.user_id}
        membersById={membersById}
        onAction={load}
      />

      {SECTIONS.map((section) => (
        <SectionRow
          key={section.key}
          section={section}
          dossier={dossier}
          assignedToMe={assignedToMe}
          isAdmin={isAdmin}
          members={members}
          membersById={membersById}
          packets={packets}
          onAction={load}
        />
      ))}

      <SectionlessGates dossier={dossier} membersById={membersById} />

      <PacketInspector dossier={dossier} packets={packets} reloadPackets={loadPackets} onAction={load} />

      {dossier.status === "closed" && orgId && <NextStepsHandoffs orgId={orgId} />}
    </div>
  );
}

// The persona gates that ratify something OTHER than an arc42 section, so `SECTIONS`
// above — which finds a gate by section key — could never show them (added 2026-09-18).
// `ux_intent` and `security_review` are conditional on the ratified set (ADR 0100 §3,
// ADR 0109 §1); `ui_review` opens at build time when the diff is UI-touching (ADR 0109
// §3). Until now a signer on this page saw five section rows and no sign that UX or
// Security were owed anything at all — the dossier was not a complete picture of its own
// required set. Read-only by design: these resolve in the Inbox like every other gate,
// and this page does not duplicate that (one place to act, ADR 0113's "a signer sees what
// they sign" is about completeness here, not a second Approve button).
const SECTIONLESS_GATES: { type: string; persona: string; ratifies: string }[] = [
  { type: "ux_intent", persona: "ux_designer", ratifies: "the feature's UX intent, before the build runs" },
  { type: "security_review", persona: "security_compliance", ratifies: "the feature's non-negotiable constraints" },
  { type: "ui_review", persona: "ux_designer", ratifies: "the diff the build actually produced" },
];

function SectionlessGates({
  dossier,
  membersById,
}: {
  dossier: Dossier;
  membersById: Map<string, OrgMember>;
}) {
  const rows = SECTIONLESS_GATES.map((g) => ({
    ...g,
    gate: dossier.approvals.find((a: Approval) => a.type === g.type),
  })).filter((r) => r.gate);

  if (rows.length === 0) return null;

  return (
    <div className="card settings-section">
      <div className="settings-row">
        <strong>Sign-offs with no write-up section</strong>
        <span className="hint">
          — these ratify the feature itself rather than a part of the write-up, so they
          have no row above. Resolve them in the Inbox.
        </span>
      </div>
      {rows.map(({ type, persona, ratifies, gate }) => (
        <div key={type} className="settings-row" style={{ marginTop: 8 }}>
          {/* approved → green tick, pending → yellow "in review", and anything else
              (rejected, withdrawn, killed) falls through to the neutral dashed circle
              rather than borrowing one of the other two and reading as progress. */}
          {statusIcon(
            gate!.status === "approved"
              ? "ratified"
              : gate!.status === "pending"
                ? "pending_review"
                : undefined,
          )}
          <strong>{personaLabel(persona)}</strong>
          <span className="hint">— {ratifies}</span>
          <span className="hint">
            {gate!.status === "pending"
              ? `waiting on ${personaLabel(gate!.persona)}${
                  gate!.assigned_to
                    ? ` (${memberName(membersById.get(gate!.assigned_to), gate!.assigned_to)})`
                    : ""
                }`
              : gate!.status}
          </span>
        </div>
      ))}
    </div>
  );
}

// Step 10: next-steps handoffs once a dossier closes — links only, per the task text
// ("those specs' own flows are out of scope here"). VS Code (spec 07) and Slack (spec
// 08) aren't built yet, so those are stated honestly rather than linking to a route
// that doesn't exist.
function NextStepsHandoffs({ orgId }: { orgId: string }) {
  return (
    <div className="card settings-section">
      <h2>What&apos;s next</h2>
      <ul>
        <li>
          <a href={`/app/orgs/${orgId}/settings`}>Invite a teammate</a> to this org.
        </li>
        <li className="hint">Install the VS Code extension — not yet available in this build.</li>
        <li className="hint">Connect Slack for approvals — not yet available in this build.</li>
      </ul>
    </div>
  );
}
