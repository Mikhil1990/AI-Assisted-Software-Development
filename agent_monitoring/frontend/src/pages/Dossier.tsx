import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, CircleDashed, CircleEllipsis, Loader } from "lucide-react";
import {
  addRecommendation,
  approveApproval,
  assignDossierPersona,
  clearAutoDelegation,
  fetchDossier,
  fetchOrgMembers,
  openLevel1Decision,
  rejectApproval,
  ratifyDossierSection,
  setAutoDelegation,
} from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { formatDateTime } from "../format";
import { useIdentity } from "../identity";
import type {
  Approval,
  AutoDecisionPayload,
  Dossier,
  DossierHandoff,
  DossierSectionStatus,
  Level1Dispatch,
  OrgMember,
  Recommendation,
} from "../types";

// phase-b/17 (unit S6, ADR 0053 §3): auto coverage is available only for the three
// approvals-backed persona gates. Mirrors the backend `COVERED_AUTO_PERSONAS`.
const COVERED_AUTO_PERSONAS = new Set(["business_stakeholder", "product_manager", "qa_test_owner"]);

function safeParse<T>(raw: string | null): T | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

// The five fixed arc42 sections a dossier amends (D5) — never a generic Section graph.
const SECTIONS: { key: string; label: string; persona: string; personaLabel: string }[] = [
  { key: "01", label: "01 — Product Understanding", persona: "business_stakeholder", personaLabel: "Business Stakeholder" },
  { key: "03", label: "03 — Change Impact", persona: "product_manager", personaLabel: "Product Manager" },
  { key: "12", label: "12 — Glossary", persona: "domain_expert", personaLabel: "Domain Expert" },
  { key: "11", label: "11 — Risks", persona: "tech_lead", personaLabel: "Tech Lead" },
  { key: "10", label: "10 — Feature Build test-run evidence", persona: "qa_test_owner", personaLabel: "QA / Test Owner" },
];

// Sections 11/12 ratify via a plain status flip (POST .../sections/{s}/ratify — no
// blocking `approvals` row, D5). Sections 01/03/10 ratify only by resolving their
// `approvals`-backed gate (feature_scope/feature_spec/test_coverage).
const DIRECT_RATIFY_SECTIONS = new Set(["11", "12"]);

function memberName(member: OrgMember | undefined, fallback: string): string {
  if (!member) return fallback;
  return member.display_name || member.email || member.user_id;
}

function statusLabel(status: DossierSectionStatus | undefined): string {
  switch (status) {
    case "ratified":
      return "Ratified";
    case "pending_review":
      return "Pending review";
    case "waiting_for_pr":
      return "Waiting for a PR";
    case "waiting_for_build":
      return "Waiting for a Feature Build run";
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
  return `Resolved by ${name}${isSubstitute ? " (substitute)" : ""}`;
}

// unit S4 (ADR 0037 / ADR 0062): recommendations are advice on a pending decision — from
// anyone in the org, never a signature. Rendered as a distinct block (not a sign-off
// line), and the gate stays `pending` no matter how many are attached: the resolution
// path never reads them.
function RecommendationsBlock({
  gate,
  recommendations,
  membersById,
  onAction,
}: {
  gate: Approval;
  recommendations: Recommendation[];
  membersById: Map<string, OrgMember>;
  onAction: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRecommend = gate.status === "pending";

  async function handleAdd() {
    if (!draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await addRecommendation(gate.id, draft.trim());
      setDraft("");
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dossier-recommendations" style={{ marginTop: 8, paddingLeft: 8, borderLeft: "2px solid var(--border)" }}>
      {recommendations.map((r) => (
        <div key={r.id} className="settings-row" style={{ alignItems: "baseline" }}>
          <span className="hint">💬 Recommendation</span>
          <span className="hint">
            {memberName(membersById.get(r.author_user_id), r.author_email || r.author_user_id)} ·{" "}
            {formatDateTime(r.created_at)}
          </span>
          <span style={{ fontStyle: "italic" }}>{r.body}</span>
        </div>
      ))}
      {recommendations.length === 0 && (
        <div className="hint">No recommendations yet.</div>
      )}
      {canRecommend && (
        <div className="settings-row">
          <input
            className="input"
            type="text"
            placeholder="Add a recommendation (advice, not a sign-off)"
            value={draft}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className="btn" disabled={busy || !draft.trim()} onClick={handleAdd}>
            Add recommendation
          </button>
        </div>
      )}
      {error && <div className="error-banner">{error}</div>}
    </div>
  );
}

function SectionRow({
  section,
  dossier,
  assignedToMe,
  isAdmin,
  members,
  membersById,
  onAction,
}: {
  section: (typeof SECTIONS)[number];
  dossier: Dossier;
  assignedToMe: Set<string>;
  isAdmin: boolean;
  members: OrgMember[];
  membersById: Map<string, OrgMember>;
  onAction: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");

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

  async function handleApproveGate() {
    if (!gate) return;
    setBusy(true);
    setError(null);
    try {
      await approveApproval(gate.id);
      onAction();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleRejectGate() {
    if (!gate) return;
    if (!reason.trim()) {
      setError("A reject reason is required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await rejectApproval(gate.id, reason);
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
          gate={gate}
          recommendations={dossier.recommendations?.[gate.id] ?? []}
          membersById={membersById}
          onAction={onAction}
        />
      )}

      {error && <div className="error-banner">{error}</div>}

      {canActDirectly && (
        <div className="approval-actions">
          <button className="btn btn-success" disabled={busy} onClick={handleRatify}>
            Ratify
          </button>
        </div>
      )}

      {canActOnGate && (
        <div className="approval-actions">
          <button className="btn btn-success" disabled={busy} onClick={handleApproveGate}>
            {section.key === "01" && status === "ratified" ? "Approve (go/no-go)" : "Approve"}
          </button>
          <input
            className="input"
            type="text"
            placeholder="Reason for rejecting"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <button className="btn btn-danger" disabled={busy} onClick={handleRejectGate}>
            Reject
          </button>
        </div>
      )}

      {!canAct && status !== "unstarted" && status !== "waiting_for_pr" && status !== "waiting_for_build" && (
        <p className="hint">
          Only the assigned {section.personaLabel} or an org admin can act on this section.
        </p>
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
  const canAct = isAdmin || (!!identityUserId && dossier.claims["architect"] === identityUserId);

  const [desc, setDesc] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
            <p className="hint">Only the assigned Architect or an org admin can run it.</p>
          )}
        </>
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
            <span className="hint">· over-inclusive: level 2 filters this</span>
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
                .map((s) => `${s.arc42_section} → ${s.accountable_persona ?? "?"}`)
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
              gate={gate}
              recommendations={dossier.recommendations?.[gate.id] ?? []}
              membersById={membersById}
              onAction={onAction}
            />
          )}

          {gate.status === "pending" && canAct && (
            <div className="approval-actions">
              <button
                className="btn btn-success"
                disabled={busy}
                onClick={() => run(() => approveApproval(gate.id))}
              >
                Approve dispatch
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
            <p className="hint">Only the assigned Architect or an org admin can resolve this.</p>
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

export default function DossierPage() {
  const { orgId, dossierId } = useParams<{ orgId: string; dossierId: string }>();
  const identity = useIdentity();
  const navigate = useNavigate();
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const pollRef = useRef<number | null>(null);

  function load() {
    if (!dossierId) return;
    fetchDossier(dossierId)
      .then(setDossier)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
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
  if (!dossier) return <ErrorState error="Dossier not found" />;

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
        title="Feature Dossier"
        description="The five arc42 sections this feature amends, and the persona gates that ratify them."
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
          onAction={load}
        />
      ))}

      {dossier.status === "closed" && orgId && <NextStepsHandoffs orgId={orgId} />}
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
