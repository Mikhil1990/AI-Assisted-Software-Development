import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, CircleDashed, CircleEllipsis, Loader } from "lucide-react";
import {
  approveApproval,
  claimDossierPersona,
  fetchDossier,
  rejectApproval,
  ratifyDossierSection,
} from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { formatDateTime } from "../format";
import { useIdentity } from "../identity";
import type { Approval, Dossier, DossierSectionStatus } from "../types";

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

function SectionRow({
  section,
  dossier,
  myClaims,
  onAction,
}: {
  section: (typeof SECTIONS)[number];
  dossier: Dossier;
  myClaims: Set<string>;
  onAction: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  const status = dossier.sections[section.key];
  const claimedBy = dossier.claims[section.persona];
  const iHaveClaimed = myClaims.has(section.persona);
  const gate = findGateApproval(dossier.approvals, section.key);
  const isDirectRatify = DIRECT_RATIFY_SECTIONS.has(section.key);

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

  const canActDirectly = isDirectRatify && status === "pending_review" && iHaveClaimed;
  const canActOnGate = !isDirectRatify && gate && gate.status === "pending" && iHaveClaimed;

  return (
    <div className="card dossier-section-card">
      <div className="settings-row">
        <span>{statusIcon(status)}</span>
        <strong>{section.label}</strong>
        <span className="hint">— {statusLabel(status)}</span>
      </div>
      <div className="settings-row">
        <span className="hint">
          {section.personaLabel}: {claimedBy ? `claimed (${iHaveClaimed ? "you" : claimedBy})` : "unclaimed"}
        </span>
      </div>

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

      {!iHaveClaimed && !claimedBy && status !== "unstarted" && status !== "waiting_for_pr" && status !== "waiting_for_build" && (
        <p className="hint">Claim the {section.personaLabel} slot above to act on this section.</p>
      )}
    </div>
  );
}

export default function DossierPage() {
  const { orgId, dossierId } = useParams<{ orgId: string; dossierId: string }>();
  const identity = useIdentity();
  const navigate = useNavigate();
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [claimBusy, setClaimBusy] = useState<string | null>(null);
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
    const running = dossier?.status === "open";
    if (running && pollRef.current === null) {
      pollRef.current = window.setInterval(load, 3000);
    } else if (!running && pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dossier?.status]);

  async function handleClaim(persona: string) {
    if (!dossierId) return;
    setClaimBusy(persona);
    try {
      await claimDossierPersona(dossierId, persona);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setClaimBusy(null);
    }
  }

  if (loading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  if (!dossier) return <ErrorState error="Dossier not found" />;

  const myClaims = new Set(
    Object.entries(dossier.claims)
      .filter(([, userId]) => userId === identity.user_id)
      .map(([persona]) => persona)
  );
  const unclaimedPersonas = SECTIONS.filter((s) => !dossier.claims[s.persona]).map((s) => s);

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

        {unclaimedPersonas.length > 0 && dossier.status === "open" && (
          <div className="settings-row">
            <span className="hint">Claim a persona slot:</span>
            {unclaimedPersonas.map((s) => (
              <button
                key={s.persona}
                className="btn btn-sm"
                disabled={claimBusy === s.persona}
                onClick={() => handleClaim(s.persona)}
              >
                {claimBusy === s.persona ? "Claiming…" : s.personaLabel}
              </button>
            ))}
          </div>
        )}
      </div>

      {SECTIONS.map((section) => (
        <SectionRow key={section.key} section={section} dossier={dossier} myClaims={myClaims} onAction={load} />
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
