import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import {
  createApiToken,
  createCloudGrant,
  createOrg,
  createRepoConnection,
  deleteCloudGrant,
  deleteRepoConnection,
  ensureOrgProductProfile,
  fetchCloudGrants,
  fetchCloudGrantTemplate,
  fetchApiTokens,
  fetchBaseline,
  type BaselineSectionRow,
  fetchNotificationPreferences,
  fetchOnboarding,
  fetchOntology,
  fetchProductProfile,
  fetchProfileCompleteness,
  fetchOrgMembers,
  fetchRepoConnections,
  fetchRuntimeConfig,
  fetchSchedules,
  inviteMember,
  openDossier,
  productRulesAction,
  reindexRepo,
  renameOrg,
  revokeApiToken,
  setScheduleEnabled,
  startOnboarding,
  updateCloudGrant,
  updateNotificationPreference,
  updateRuntimeConfig,
  validateCloudGrant,
} from "../api";
import ConfirmDialog from "../components/ConfirmDialog";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { formatDateTime, relativeTime } from "../format";
import { useIdentity } from "../identity";
import type {
  ApiToken,
  CloudGrant,
  CloudGrantTemplate,
  CloudGrantValidation,
  MintedApiToken,
  NotificationPreference,
  OnboardingChecklist,
  Ontology,
  OntologyCategory,
  ProfileAnswer,
  ProfileCompleteness,
  OrgMember,
  RepoConnection,
  RuntimeConfig,
  Schedule,
} from "../types";

const CLOUD_BINDING_FIELD: Record<string, keyof RuntimeConfig> = {
  azure: "key_vault_uri",
  aws: "secrets_manager_arn",
  gcp: "secret_manager_project",
};
const CLOUD_BINDING_LABEL: Record<string, string> = {
  azure: "Key Vault URI",
  aws: "Secrets Manager ARN",
  gcp: "Secret Manager project id",
};

const NOTIFICATION_EVENT_TYPES = [
  { event_type: "approval", channel: "email", label: "Approval requests", defaultFrequency: "immediate" },
];

const CHECKLIST_STEP_LABELS: Record<string, string> = {
  repo_reachable: "Repository reachable",
  map_built: "Codebase map built",
  product_rules: "Product rules",
  docs_bridge: "Docs bridge indexed",
};

function stepIcon(step: { status: string; error?: string; found?: boolean } | undefined) {
  if (!step) return <span className="step-icon todo"><CircleDashed size={14} /></span>;
  if (step.status === "error") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  if ("found" in step && step.found === false) return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  return step.status === "done"
    ? <span className="step-icon done"><CheckCircle2 size={14} /></span>
    : <span className="step-icon todo"><CircleDashed size={14} /></span>;
}

function stepDetail(name: string, step: { error?: string; found?: boolean; files?: number; edges?: number; endpoints?: number; entities?: number; docs_indexed?: number; sections_indexed?: number; mentions_indexed?: number }): string {
  if (step.error) return step.error;
  if (name === "map_built" && step.files !== undefined) {
    return `${step.files} file(s), ${step.edges} edge(s), ${step.endpoints} endpoint(s), ${step.entities} entit${step.entities === 1 ? "y" : "ies"}`;
  }
  if (name === "product_rules") {
    return step.found ? "found" : "none found — start from a template, or skip";
  }
  if (name === "docs_bridge" && step.docs_indexed !== undefined) {
    return `${step.docs_indexed} doc(s), ${step.sections_indexed} section(s), ${step.mentions_indexed} link(s)`;
  }
  return "";
}

// Admin-only control gating (VD5, ADR 0045 / spec phase-b/10). These are cosmetic —
// every gated action is already server-enforced by `_require_org_admin`; a non-admin
// who reached the endpoint anyway would get 403. `me.role` is the caller's role in the
// *current* org.
function OnboardingPanel({ orgId, repoId, isAdmin }: { orgId: string; repoId: string; isAdmin: boolean }) {
  const [checklist, setChecklist] = useState<OnboardingChecklist | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [starting, setStarting] = useState(false);
  const [productRulesBusy, setProductRulesBusy] = useState(false);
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
    const running = checklist?.status === "running";
    if (running && pollRef.current === null) {
      pollRef.current = window.setInterval(load, 2000);
    } else if (!running && pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checklist?.status]);

  async function handleStart() {
    const alreadyOnboarded = checklist && checklist.status !== "not_started";
    setStarting(true);
    setError(null);
    try {
      // First run uses /onboard; an already-onboarded repo's "Re-index" button uses the
      // dedicated /reindex route (Step 8) — same underlying job either way (D6).
      if (alreadyOnboarded) {
        await reindexRepo(orgId, repoId);
      } else {
        await startOnboarding(orgId, repoId);
      }
      load();
    } catch (e) {
      setError(e);
    } finally {
      setStarting(false);
    }
  }

  async function handleProductRules(action: "template" | "skip") {
    setProductRulesBusy(true);
    try {
      await productRulesAction(orgId, repoId, action);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setProductRulesBusy(false);
    }
  }

  const productRulesStep = checklist?.steps.product_rules;
  const productRulesMissing = productRulesStep?.status === "done" && productRulesStep.found === false;

  return (
    <div className="onboarding-panel">
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        {isAdmin && (
          <button className="btn btn-primary" disabled={starting || checklist?.status === "running"} onClick={handleStart}>
            {checklist?.status === "running" ? "Onboarding…" : checklist && checklist.status !== "not_started" ? "Re-index" : "Onboard"}
          </button>
        )}
        {checklist && checklist.status !== "not_started" && <span className="hint">status: {checklist.status}</span>}
        {checklist?.stale && <span className="hint" style={{ color: "var(--yellow)" }}>stale — a push arrived since the last successful reindex</span>}
        {checklist?.last_reindexed_at && (
          <span className="hint">last reindexed {relativeTime(checklist.last_reindexed_at)}</span>
        )}
      </div>
      {checklist && checklist.status !== "not_started" && (
        <ul className="onboarding-checklist">
          {Object.keys(CHECKLIST_STEP_LABELS).map((name) => {
            const step = checklist.steps[name];
            return (
              <li key={name}>
                {stepIcon(step)} {CHECKLIST_STEP_LABELS[name]}
                {step && <span className="hint" style={{ margin: 0 }}> — {stepDetail(name, step)}</span>}
              </li>
            );
          })}
        </ul>
      )}
      {isAdmin && productRulesMissing && !checklist?.has_product_rules_override && (
        <div className="settings-row">
          <span className="hint">Product rules missing — degrades quality but never blocks onboarding.</span>
          <button className="btn btn-sm" disabled={productRulesBusy} onClick={() => handleProductRules("template")}>
            Start from a template
          </button>
          <button className="btn btn-sm btn-ghost" disabled={productRulesBusy} onClick={() => handleProductRules("skip")}>
            Skip
          </button>
        </div>
      )}
      {checklist?.has_product_rules_override && (
        <p className="hint">
          A starter product-rules.md is queued — it will be applied on the next onboard/re-index run.
        </p>
      )}

      {/* unit X3 / ADR 0070 §5 (tasks/03 Step 4): a stored URL still carrying an embedded token. */}
      {checklist?.credential_in_url && (
        <div className="settings-row" style={{ color: "var(--red)" }}>
          <AlertTriangle size={14} />
          <span className="hint" style={{ color: "var(--red)", margin: 0 }}>
            This repo's stored URL contains an embedded credential. Rotate that token with your
            git provider, then disconnect and re-connect the repo using a plain URL — inject
            credentials per-provider, never in the URL.
          </span>
        </div>
      )}

      {/* unit D6 (tasks/03 Step 3): the hard prerequisites and their live state. */}
      {checklist?.prerequisites && checklist.prerequisites.length > 0 && (
        <>
          <p className="hint" style={{ margin: "10px 0 4px" }}>Before an onboard can succeed</p>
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
        </>
      )}

      {/* unit X3 / ADR 0070 §4 (tasks/03 Step 6): a `local` connection runs onboarding on the
          customer's own runtime — show the exact command. A `hosted` one shows nothing. */}
      {checklist?.execution_mode === "local" && checklist.local_onboard_command && (
        <div style={{ margin: "8px 0 0" }}>
          <p className="hint" style={{ margin: "0 0 2px" }}>
            Run this on the machine that hosts your runtime:
          </p>
          <pre className="code-block" style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>
            {checklist.local_onboard_command}
          </pre>
        </div>
      )}
    </div>
  );
}

function prereqIcon(status: string) {
  if (status === "ok") return <span className="step-icon done"><CheckCircle2 size={14} /></span>;
  if (status === "missing") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  if (status === "warn") return <span className="step-icon warn"><AlertTriangle size={14} /></span>;
  return <span className="step-icon todo"><CircleDashed size={14} /></span>;
}

// Unit D1 (ADR 0047 / ADR 0035): the Product Architecture Baseline for a connected repo —
// each arc42 section a built agent has derived, with its version and a visually distinct
// observed/ratified badge. Display-only: the section_ratification gate is opened and
// resolved through the existing approval inbox, not here.
function BaselinePanel({ orgId, repoId }: { orgId: string; repoId: string }) {
  const [rows, setRows] = useState<BaselineSectionRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    fetchBaseline(orgId, repoId).then(setRows).catch(setError);
  }, [orgId, repoId]);

  if (error || !rows || rows.length === 0) return null;

  return (
    <div className="baseline-panel">
      <p className="hint" style={{ margin: "10px 0 4px" }}>Architecture baseline</p>
      <ul className="onboarding-checklist">
        {rows.map((s) => (
          <li key={s.arc42_section}>
            arc42 §{s.arc42_section}
            <span className="hint" style={{ margin: "0 0 0 6px" }}>v{s.version}</span>{" "}
            <span className={`badge ${s.status === "ratified" ? "badge-succeeded" : "badge-queued"}`}>
              <span className="badge-dot" />
              {s.status}
            </span>
            {s.status === "ratified" && s.ratified_against_version != null && (
              <span className="hint" style={{ margin: "0 0 0 6px" }}>
                against v{s.ratified_against_version}
              </span>
            )}
            {s.has_stale_ratification && (
              <span className="badge badge-failed" style={{ margin: "0 0 0 6px" }} title="A signed ratification is stale — the section has changed since it was signed (unit D3)">
                <span className="badge-dot" />
                ⚠ stale — ratified against v{s.ratified_against_version ?? "?"}, now v{s.version}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

// Unit D6 (phase-d/13 tasks/03, ADR 0071 §7 / ADR 0077): the onboarding-interview
// product profile for this org — one category checklist with per-category progress,
// what is still missing (by plain-language label, never field_key), and whether a
// category awaits a signature. Progress comes straight from
// GET …/profile/completeness (VD7) — never computed here. Ratification happens in the
// approval inbox; this panel only links to it (N10).
function ProductProfilePanel({ orgId }: { orgId: string }) {
  const [ontology, setOntology] = useState<Ontology | null>(null);
  const [completeness, setCompleteness] = useState<ProfileCompleteness | null>(null);
  const [answers, setAnswers] = useState<ProfileAnswer[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await ensureOrgProductProfile(orgId);
        const [ont, comp, prof] = await Promise.all([
          fetchOntology(orgId),
          fetchProfileCompleteness(orgId, profile.id),
          fetchProductProfile(orgId, profile.id),
        ]);
        if (cancelled) return;
        setOntology(ont);
        setCompleteness(comp);
        setAnswers(prof.answers ?? []);
      } catch (e) {
        if (!cancelled) setError(e);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  if (error) return null;
  if (!ontology || !completeness) return null;

  const answerByKey = new Map(answers.map((a) => [a.field_key, a]));
  const overallPct = Math.round(completeness.overall * 100);

  function categoryState(cat: OntologyCategory): { label: string; cls: string } {
    const required = cat.fields.filter((f) => f.required);
    if (required.length === 0) return { label: "no required fields", cls: "badge" };
    const stats = completeness!.by_category[cat.key];
    const answered = stats?.answered ?? 0;
    if (answered === 0) return { label: "not started", cls: "badge badge-queued" };
    if (answered < (stats?.total ?? required.length)) return { label: "in progress", cls: "badge badge-queued" };
    const allRatified = required.every((f) => answerByKey.get(f.key)?.status === "ratified");
    return allRatified
      ? { label: "ratified", cls: "badge badge-succeeded" }
      : { label: "awaiting your signature", cls: "badge badge-failed" };
  }

  const missingLabels = (catKey: string) => {
    const cat = ontology.categories.find((c) => c.key === catKey);
    if (!cat) return [];
    return completeness.missing_required
      .map((k) => cat.fields.find((f) => f.key === k)?.label)
      .filter((x): x is string => Boolean(x));
  };

  return (
    <div className="baseline-panel">
      <p className="hint" style={{ margin: "10px 0 4px" }}>
        Product profile — {overallPct}% of required questions answered
      </p>
      <ul className="onboarding-checklist">
        {ontology.categories.map((cat) => {
          const stats = completeness.by_category[cat.key];
          const st = categoryState(cat);
          const missing = missingLabels(cat.key);
          return (
            <li key={cat.key}>
              {cat.label}{" "}
              <span className="hint" style={{ margin: 0 }}>
                {stats ? `${stats.answered}/${stats.total}` : "0/0"}
              </span>{" "}
              <span className={st.cls}>
                <span className="badge-dot" />
                {st.label}
              </span>
              {st.label === "awaiting your signature" && (
                <Link
                  to={`/orgs/${orgId}/approvals`}
                  style={{ margin: "0 0 0 6px", fontSize: 12 }}
                >
                  open the approval inbox
                </Link>
              )}
              {missing.length > 0 && (
                <div className="hint" style={{ margin: "2px 0 0 20px" }}>
                  still needed: {missing.join(", ")}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function OrgSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const currentOrg = identity.orgs.find((o) => o.id === identity.org_id);
  const [name, setName] = useState(currentOrg?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);

  async function handleSave() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await renameOrg(identity.org_id, name.trim());
      setSaved(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Organization</h2>
      {error ? <ErrorState error={error} /> : null}
      {isAdmin ? (
        <>
          <div className="settings-row">
            <input
              className="input"
              type="text"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setSaved(false);
              }}
            />
            <button className="btn" disabled={busy || !name.trim() || name.trim() === currentOrg?.name} onClick={handleSave}>
              {busy ? "Saving…" : "Rename"}
            </button>
          </div>
          {saved && <p className="hint">Saved.</p>}
        </>
      ) : (
        <p className="settings-row">{currentOrg?.name}</p>
      )}

      <CreateOrgControl />
    </section>
  );
}

function CreateOrgControl() {
  const [newOrgName, setNewOrgName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [created, setCreated] = useState(false);

  async function handleCreate() {
    if (!newOrgName.trim()) return;
    setBusy(true);
    setError(null);
    setCreated(false);
    try {
      await createOrg(newOrgName.trim());
      setNewOrgName("");
      setCreated(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h3>Create another organization</h3>
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        <input className="input" type="text" placeholder="New org name" value={newOrgName} onChange={(e) => setNewOrgName(e.target.value)} />
        <button className="btn" disabled={busy || !newOrgName.trim()} onClick={handleCreate}>
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
      {created && (
        <p className="hint">
          Created, and you&apos;re a member. Use the org switcher in the sidebar to switch into it.
        </p>
      )}
    </>
  );
}

function MembersSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [inviteError, setInviteError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchOrgMembers(identity.org_id)
      .then(setMembers)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleInvite() {
    if (!email.trim()) return;
    setBusy(true);
    setInviteError(null);
    try {
      await inviteMember(identity.org_id, email.trim());
      setEmail("");
      load();
    } catch (e) {
      setInviteError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Members</h2>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : members.length === 0 ? (
        <EmptyState message="No members yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Email</th>
              <th>Name</th>
              <th>Joined</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.user_id}>
                <td>{m.email}</td>
                <td className="cell-muted">{m.display_name ?? "—"}</td>
                <td className="cell-muted num">{formatDateTime(m.joined_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {isAdmin && (
        <>
          <h3>Invite a teammate</h3>
          <p className="hint">
            They must have signed in at least once (to any org) before they can be added here — an invite is an
            immediate membership grant, not a pending state.
          </p>
          {inviteError ? <ErrorState error={inviteError} /> : null}
          <div className="settings-row">
            <input className="input" type="email" placeholder="teammate@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className="btn" disabled={busy || !email.trim()} onClick={handleInvite}>
              {busy ? "Inviting…" : "Invite"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function ReposSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const navigate = useNavigate();
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [remoteUrl, setRemoteUrl] = useState("");
  const [provider, setProvider] = useState("github");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [dossierBusy, setDossierBusy] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchRepoConnections(identity.org_id)
      .then(setRepos)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, [identity.org_id]);

  async function handleConnect() {
    if (!remoteUrl.trim()) return;
    setBusy(true);
    setCreateError(null);
    try {
      await createRepoConnection(identity.org_id, { provider, remote_url: remoteUrl.trim() });
      setRemoteUrl("");
      load();
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect(repoId: string) {
    setBusy(true);
    try {
      await deleteRepoConnection(identity.org_id, repoId);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  // Opens the guided first-run dossier (D5) against the repo as a whole — no PR yet,
  // so sections 11/10 come back "waiting for a PR" (Before-you-start #7), which the
  // Dossier page renders as a real partial state.
  async function handleOpenDossier(repoId: string) {
    setDossierBusy(repoId);
    try {
      const dossier = await openDossier(identity.org_id, repoId);
      navigate(`/orgs/${identity.org_id}/dossiers/${dossier.id}`);
    } catch (e) {
      setError(e);
    } finally {
      setDossierBusy(null);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Connected repos</h2>
      <ProductProfilePanel orgId={identity.org_id} />
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : repos.length === 0 ? (
        <EmptyState message="No repos connected yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Provider</th>
              <th>Remote</th>
              <th>Branch</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {repos.map((r) => (
              <Fragment key={r.id}>
                <tr>
                  <td>{r.provider}</td>
                  <td className="cell-muted">{r.remote_url}</td>
                  <td className="cell-muted">{r.default_branch ?? "—"}</td>
                  <td>
                    <span className="row-controls">
                      <button className="btn btn-sm" disabled={dossierBusy === r.id} onClick={() => handleOpenDossier(r.id)}>
                        {dossierBusy === r.id ? "Opening…" : "Open Dossier"}
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={() => navigate(`/orgs/${identity.org_id}/repos/${r.id}/vision-sections`)}
                      >
                        Vision Sections
                      </button>
                      {isAdmin && (
                        <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => handleDisconnect(r.id)}>
                          Disconnect
                        </button>
                      )}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td colSpan={4}>
                    <OnboardingPanel orgId={identity.org_id} repoId={r.id} isAdmin={isAdmin} />
                    <BaselinePanel orgId={identity.org_id} repoId={r.id} />
                  </td>
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      )}

      {isAdmin && (
        <>
          <h3>Connect a repo</h3>
          {createError ? <ErrorState error={createError} /> : null}
          <div className="settings-row">
            <select className="select" style={{ flex: "0 0 auto" }} value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="github">GitHub</option>
              <option value="gitlab">GitLab</option>
              <option value="bitbucket">Bitbucket</option>
            </select>
            <input
              className="input"
              type="text"
              placeholder="https://github.com/org/repo"
              value={remoteUrl}
              onChange={(e) => setRemoteUrl(e.target.value)}
            />
            <button className="btn btn-primary" disabled={busy || !remoteUrl.trim()} onClick={handleConnect}>
              {busy ? "Connecting…" : "Connect"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function TokensSection() {
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [minted, setMinted] = useState<MintedApiToken | null>(null);
  const [copied, setCopied] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    fetchApiTokens()
      .then(setTokens)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function handleCreate() {
    if (!name.trim()) return;
    setBusy(true);
    setCreateError(null);
    try {
      const token = await createApiToken(name.trim());
      setMinted(token);
      setCopied(false);
      setName("");
      load();
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(tokenId: string) {
    setBusy(true);
    try {
      await revokeApiToken(tokenId);
      if (minted?.id === tokenId) setMinted(null);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleCopy() {
    if (!minted) return;
    try {
      await navigator.clipboard.writeText(minted.token);
      setCopied(true);
    } catch {
      // Clipboard access can be denied by the browser — the plaintext stays visible
      // to select/copy by hand either way.
    }
  }

  return (
    <section className="card settings-section">
      <h2>API tokens</h2>
      <p className="hint">
        Paste a token into the VS Code extension&apos;s secret storage to authenticate it (ADR 0020). It
        authenticates like a signed-in browser session; revoking it here takes effect on its very next
        request.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {minted && (
        <div className="token-reveal">
          <p>
            <strong>{minted.name}</strong> created. Copy it now — <strong>you will not see this again</strong>.
          </p>
          <div className="settings-row">
            <code className="token-plaintext">{minted.token}</code>
            <button className="btn btn-sm" onClick={handleCopy}>{copied ? "Copied!" : "Copy"}</button>
          </div>
        </div>
      )}

      {loading ? (
        <Loading />
      ) : tokens.length === 0 ? (
        <EmptyState message="No tokens minted yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Prefix</th>
              <th>Created</th>
              <th>Last used</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tokens.map((t) => (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td>
                  <code>{t.prefix}…</code>
                </td>
                <td className="cell-muted num">{formatDateTime(t.created_at)}</td>
                <td className="cell-muted num">{t.last_used_at ? relativeTime(t.last_used_at) : "never"}</td>
                <td>
                  <span className={`badge ${t.revoked_at ? "badge-cancelled" : "badge-succeeded"}`}>
                    <span className="badge-dot" />
                    {t.revoked_at ? "Revoked" : "Active"}
                  </span>
                </td>
                <td>
                  {!t.revoked_at && (
                    <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => handleRevoke(t.id)}>
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Mint a new token</h3>
      {createError ? <ErrorState error={createError} /> : null}
      <div className="settings-row">
        <input className="input" type="text" placeholder="e.g. laptop VS Code" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn" disabled={busy || !name.trim()} onClick={handleCreate}>
          {busy ? "Minting…" : "Mint token"}
        </button>
      </div>
    </section>
  );
}

// Phase 4 spec 03 task 04 — the schedule visibility view. `next_fire_at`/`last_job_status`/
// `last_run_id` are computed server-side by `agent_monitoring/api.py::_enrich_schedule`
// (same value `SchedulerLoop` itself acts on), not re-derived here — a client-side cron
// re-implementation could drift from what the loop actually does.
function SchedulesSection() {
  const identity = useIdentity();
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchSchedules()
      .then(setSchedules)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function handleToggle(schedule: Schedule) {
    setBusyId(schedule.schedule_id);
    setError(null);
    try {
      const updated = await setScheduleEnabled(schedule.schedule_id, !schedule.enabled);
      setSchedules((prev) => prev.map((s) => (s.schedule_id === updated.schedule_id ? updated : s)));
    } catch (e) {
      setError(e);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Schedules</h2>
      <p className="hint">
        Recurring `agent-cli` actions (cron, action, args). A firing submits a job through the
        same queue as any manual run — it appears in Activity like any other, with no
        special-casing.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : schedules.length === 0 ? (
        <EmptyState message="No schedules yet." />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Cron</th>
              <th>Next fire</th>
              <th>Last fired</th>
              <th>Last job</th>
              <th>Overlap policy</th>
              <th>Enabled</th>
            </tr>
          </thead>
          <tbody>
            {schedules.map((schedule) => (
              <tr key={schedule.schedule_id}>
                <td>{schedule.name}</td>
                <td>
                  <code>{schedule.cron}</code>
                </td>
                <td className="cell-muted num">{formatDateTime(schedule.next_fire_at)}</td>
                <td className="cell-muted num">{schedule.last_fired_at ? relativeTime(schedule.last_fired_at) : "never"}</td>
                <td>
                  {schedule.last_job_status ? (
                    schedule.last_run_id ? (
                      <Link to={`/orgs/${identity.org_id}/runs/${schedule.last_run_id}`}>
                        <StatusBadge status={schedule.last_job_status} />
                      </Link>
                    ) : (
                      <StatusBadge status={schedule.last_job_status} />
                    )
                  ) : (
                    "—"
                  )}
                </td>
                <td className="cell-muted">{schedule.overlap_policy}</td>
                <td>
                  <label className="toggle" aria-label={schedule.enabled ? "Disable schedule" : "Enable schedule"}>
                    <input
                      type="checkbox"
                      checked={schedule.enabled}
                      disabled={busyId === schedule.schedule_id}
                      onChange={() => handleToggle(schedule)}
                    />
                    <span className="toggle-track" />
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function NotificationPreferencesSection() {
  const [prefs, setPrefs] = useState<NotificationPreference[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchNotificationPreferences()
      .then(setPrefs)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  function frequencyFor(eventType: string, channel: string, fallback: string): string {
    const row = prefs.find((p) => p.event_type === eventType && p.channel === channel);
    return row ? row.frequency : fallback;
  }

  async function handleChange(eventType: string, channel: string, frequency: string) {
    const key = `${eventType}:${channel}`;
    setBusyKey(key);
    setError(null);
    try {
      const updated = await updateNotificationPreference(eventType, channel, frequency);
      setPrefs(updated);
    } catch (e) {
      setError(e);
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Notifications</h2>
      <p className="hint">
        No row means the default (immediate for approvals, digest otherwise). A change here persists
        immediately and applies to future events — it does not affect anything already sent or queued.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {loading ? (
        <Loading />
      ) : (
        <table>
          <thead>
            <tr>
              <th>Event</th>
              <th>Channel</th>
              <th>Frequency</th>
            </tr>
          </thead>
          <tbody>
            {NOTIFICATION_EVENT_TYPES.map(({ event_type, channel, label, defaultFrequency }) => {
              const key = `${event_type}:${channel}`;
              const frequency = frequencyFor(event_type, channel, defaultFrequency);
              return (
                <tr key={key}>
                  <td>{label}</td>
                  <td>{channel}</td>
                  <td>
                    <select
                      className="select"
                      value={frequency}
                      disabled={busyKey === key}
                      onChange={(e) => handleChange(event_type, channel, e.target.value)}
                    >
                      <option value="immediate">Immediate</option>
                      <option value="digest">Digest</option>
                      <option value="off">Off</option>
                    </select>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

// unit P7 (ADR 0065): the org's runtime routing config — what the execution runtime needs
// to route a job (deployment model, cloud target, secret-store binding *reference*, GitHub
// App installation id, ADO org/project). Replaces a hand-edited config/tenants.json entry.
// Admin-only to edit (ADR 0045); every member sees the values (ADR 0037). The binding is a
// reference the runtime resolves through a secret store — never paste a credential here.
function RuntimeConfigSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const [deploymentModel, setDeploymentModel] = useState("B");
  const [cloudProvider, setCloudProvider] = useState("");
  const [binding, setBinding] = useState("");
  const [installationId, setInstallationId] = useState("");
  const [adoOrg, setAdoOrg] = useState("");
  const [adoProject, setAdoProject] = useState("");

  function hydrate(c: RuntimeConfig) {
    setConfig(c);
    setDeploymentModel(c.deployment_model);
    setCloudProvider(c.cloud_provider ?? "");
    setBinding(
      (c.cloud_provider && (c[CLOUD_BINDING_FIELD[c.cloud_provider]] as string | null)) ?? ""
    );
    setInstallationId(c.github_installation_id != null ? String(c.github_installation_id) : "");
    setAdoOrg(c.ado_organization ?? "");
    setAdoProject(c.ado_project ?? "");
  }

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchRuntimeConfig(identity.org_id)
      .then(hydrate)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [identity.org_id]);

  async function handleSave() {
    setBusy(true);
    setSaveError(null);
    setSaved(false);
    const body: Record<string, string | number | null> = {
      deployment_model: deploymentModel,
      cloud_provider: cloudProvider || null,
      key_vault_uri: null,
      secrets_manager_arn: null,
      secret_manager_project: null,
      github_installation_id: installationId.trim() ? Number(installationId.trim()) : null,
      ado_organization: adoOrg.trim() || null,
      ado_project: adoProject.trim() || null,
    };
    if (cloudProvider && binding.trim()) {
      body[CLOUD_BINDING_FIELD[cloudProvider]] = binding.trim();
    }
    try {
      hydrate(await updateRuntimeConfig(identity.org_id, body));
      setSaved(true);
    } catch (e) {
      setSaveError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Runtime routing config</h2>
      <p className="hint">
        How the execution runtime routes a job for this org: deployment model, cloud target,
        and the secret-store <em>reference</em> it resolves credentials through. This is not a
        place for a credential — enter a Key Vault URI, a Secrets Manager ARN, or a GCP project id.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : !isAdmin ? (
        <table>
          <tbody>
            <tr><td>Deployment model</td><td className="cell-muted">{config?.deployment_model}</td></tr>
            <tr><td>Cloud provider</td><td className="cell-muted">{config?.cloud_provider ?? "—"}</td></tr>
            <tr>
              <td>Secret-store binding</td>
              <td className="cell-muted">
                {config?.cloud_provider
                  ? (config[CLOUD_BINDING_FIELD[config.cloud_provider]] as string | null) ?? "—"
                  : "—"}
              </td>
            </tr>
            <tr><td>GitHub installation id</td><td className="cell-muted">{config?.github_installation_id ?? "—"}</td></tr>
            <tr><td>Azure DevOps org / project</td><td className="cell-muted">{config?.ado_organization ?? "—"} / {config?.ado_project ?? "—"}</td></tr>
          </tbody>
        </table>
      ) : (
        <>
          {saveError ? <ErrorState error={saveError} /> : null}
          <div className="settings-row">
            <label>Deployment model</label>
            <select className="select" value={deploymentModel} onChange={(e) => { setDeploymentModel(e.target.value); setSaved(false); }}>
              <option value="A">A</option>
              <option value="B">B</option>
              <option value="A-prime">A-prime</option>
            </select>
          </div>
          <div className="settings-row">
            <label>Cloud provider</label>
            <select
              className="select"
              value={cloudProvider}
              onChange={(e) => { setCloudProvider(e.target.value); setBinding(""); setSaved(false); }}
            >
              <option value="">— none —</option>
              <option value="azure">azure</option>
              <option value="aws">aws</option>
              <option value="gcp">gcp</option>
            </select>
          </div>
          {cloudProvider && (
            <div className="settings-row">
              <label>{CLOUD_BINDING_LABEL[cloudProvider]}</label>
              <input
                className="input"
                type="text"
                placeholder={cloudProvider === "azure" ? "https://your-vault.vault.azure.net/" : cloudProvider === "aws" ? "arn:aws:secretsmanager:…" : "my-gcp-project-id"}
                value={binding}
                onChange={(e) => { setBinding(e.target.value); setSaved(false); }}
              />
            </div>
          )}
          <div className="settings-row">
            <label>GitHub App installation id</label>
            <input className="input" type="text" inputMode="numeric" value={installationId} onChange={(e) => { setInstallationId(e.target.value); setSaved(false); }} />
          </div>
          <div className="settings-row">
            <label>Azure DevOps organization</label>
            <input className="input" type="text" value={adoOrg} onChange={(e) => { setAdoOrg(e.target.value); setSaved(false); }} />
          </div>
          <div className="settings-row">
            <label>Azure DevOps project</label>
            <input className="input" type="text" value={adoProject} onChange={(e) => { setAdoProject(e.target.value); setSaved(false); }} />
          </div>
          <div className="settings-row">
            <button className="btn" disabled={busy} onClick={handleSave}>
              {busy ? "Saving…" : "Save runtime config"}
            </button>
          </div>
          {saved && <p className="hint">Saved.</p>}
        </>
      )}
    </section>
  );
}

// ============================ unit R12 — Connect cloud ============================
// spec phase-b/30 tasks/05. The panel where the product's central security claim is
// either made legible or lost: we hold NO customer credential (ADR 0078), the customer
// creates the trust in their own console, and disconnecting here revokes nothing.
//
// Everything below that looks like a design choice is a finding from a live run against
// a real third-party account — see docs/help/{aws-cloud-connect-field-record,
// gcp-cloud-connector-field-report,azure-cloud-connector-field-report}.md.

// What the customer must delete in their OWN console. Deleting our row revokes nothing
// (VD7), and this text is a UI obligation, not just an API one: an admin who is told
// "disconnected" while a live trust relationship keeps standing has been misinformed by
// us. Shown on the confirm dialog, BEFORE the delete fires — not only in the response.
export const CLOUD_REVOCATION_STEP: Record<string, string> = {
  aws: "delete the CloudFormation stack (or the IAM role and the IAM OIDC identity provider) in your AWS account",
  gcp: "delete the Workload Identity Pool provider and the service account in your GCP project",
  azure: "delete the enterprise application in your Entra tenant",
};

// The one command / console path that actually cuts access, per cloud. AWS field record
// F8: the customer holds the real revocation and needs nothing from us — but that only
// counts if they know it.
const CLOUD_REVOCATION_COMMAND: Record<string, string> = {
  aws: "aws cloudformation delete-stack --stack-name vyomgrid-cloud-grant",
  gcp: "gcloud iam workload-identity-pools delete vyomgrid --location=global",
  azure: "az ad sp delete --id <the enterprise application's object id>",
};

// The feature scopes each cloud can express — mirrors CLOUD_GRANT_FEATURE_SCOPES in
// agent_monitoring/api.py. `pipeline_read` is **AWS-only** and Azure/GCP render it NOT AT
// ALL rather than disabled (ADR 0078 §5, spec Review Note 7): Azure Pipelines is ADO+PAT
// and GitHub Actions is a GitHub App token, so neither is on a cloud IAM plane and
// neither ever will be. A greyed-out checkbox would promise a capability that cannot exist.
const CLOUD_SCOPES: Record<string, { key: string; label: string; hint: string }[]> = {
  aws: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "read logs and error signals for an incident we were notified about" },
    { key: "pipeline_read", label: "Pipeline read", hint: "read CodePipeline / CodeBuild history — AWS only" },
  ],
  gcp: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "read Cloud Logging and Error Reporting for an incident we were notified about" },
  ],
  azure: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "query a Log Analytics workspace for an incident we were notified about" },
  ],
};

const CLOUD_LABEL: Record<string, string> = { aws: "AWS", gcp: "Google Cloud", azure: "Azure" };
const CLOUD_ORDER = ["aws", "gcp", "azure"];

// The security claim, stated once and reused wherever an artifact is shown. Step 3 of the
// task file: never present the artifact as something we run.
export const CLOUD_NEVER_RUN_COPY =
  "You run this in your own console. This platform never executes it, never asks for a " +
  "credential, and never holds one — the trust you create is a relationship your cloud " +
  "grants to our identity, and you can withdraw it at any time without telling us.";

// AWS field record F6 / GCP §6.6 / Azure §6.5: `checked: false` is the EXPECTED answer on
// a correctly least-privileged grant, because the check needs a permission the closed role
// list deliberately does not ask for. Three visual states, never two.
export const CLOUD_UNVERIFIABLE_COPY =
  "We could not read your IAM configuration — which is correct, because we did not ask " +
  "for permission to. This is the expected result on a least-privilege grant.";

// Azure field report §6.1 / §2.7: ARM takes ~45–90 seconds to propagate role assignments.
// A first failing validate inside that window is not evidence of a misconfiguration, and
// presenting it as final sends an admin hunting a mistake that does not exist.
export const CLOUD_PROPAGATION_COPY =
  "Role assignments and IAM changes can take up to about 90 seconds to take effect. " +
  "This first result may simply be too early — wait a moment and try again before " +
  "changing anything.";

// Azure field report §6.4 / VD6a: there is no minted audience on Azure, and saying so is
// a better answer than an empty field. What isolates an Azure customer is real, just
// different — so state the real thing.
const AZURE_ISOLATION_COPY =
  "Azure has no audience for you to pin, and that is deliberate: this leg federates " +
  "through a managed identity in our own tenant on Entra's fixed exchange audience " +
  "(ADR 0080). What isolates your tenant is your tenant boundary, your admin's " +
  "authorization of our application, and the role assignments you made — all of which " +
  "you control and can revoke without us.";

const AWS_ROLE_ARN_RE = /^arn:aws:iam::\d{12}:role\/.+$/;
const GCP_PROVIDER_RE =
  /^projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/]+\/providers\/[^/]+$/;
const GCP_SA_EMAIL_RE = /^[a-z0-9][a-z0-9-]*@[a-z0-9-]+\.iam\.gserviceaccount\.com$/;
const GUID_RE = /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

// AWS field record F2: "How do I get the Role ARN?" was asked out loud by an expert user
// who had just deployed the stack, because CloudFormation opens on Events, not Outputs.
// Every one of these three is a likely paste, so each gets its own message rather than a
// generic "invalid" several minutes later at validate time.
function awsRoleArnProblem(value: string): string | null {
  const v = value.trim();
  if (!v) return null;
  if (AWS_ROLE_ARN_RE.test(v)) return null;
  if (/^\d{12}$/.test(v)) return "That is your AWS account id, not the role ARN.";
  if (/^arn:aws:cloudformation:/.test(v))
    return "That is the stack's ARN. Open the stack's Outputs tab and copy the RoleArn value.";
  if (!v.startsWith("arn:"))
    return "That looks like a role name. Open the stack → Outputs tab and copy the full RoleArn.";
  return "That is not an IAM role ARN — it should look like arn:aws:iam::123456789012:role/…";
}

function gcpProviderProblem(value: string): string | null {
  const v = value.trim();
  if (!v || GCP_PROVIDER_RE.test(v)) return null;
  if (GCP_SA_EMAIL_RE.test(v)) return "That is the service-account email — it belongs in the field below.";
  return "Expected projects/<number>/locations/global/workloadIdentityPools/<pool>/providers/<provider>";
}

function gcpEmailProblem(value: string): string | null {
  const v = value.trim();
  if (!v || GCP_SA_EMAIL_RE.test(v)) return null;
  if (GCP_PROVIDER_RE.test(v)) return "That is the provider resource name — it belongs in the field above.";
  return "Expected <name>@<project>.iam.gserviceaccount.com";
}

function guidProblem(value: string, what: string): string | null {
  const v = value.trim();
  if (!v || GUID_RE.test(v)) return null;
  return `${what} should be a GUID (8-4-4-4-12 hex characters).`;
}

// Which step of the handshake this grant is actually at. GCP field report §6.1: the grant
// row already models the whole flow, so the panel reads its step from the row rather than
// from local UI state — a customer who closes the tab between "run the script" and "paste
// back" (which is the normal case, not an edge case: AWS field record F1) returns to the
// step they were on, with the same artifact and, crucially, the same audience.
type GrantStep = "none" | "deploy" | "verify" | "connected";

function grantStep(cloud: string, g: CloudGrant | undefined): GrantStep {
  if (!g) return "none";
  if (g.status === "active") return "connected";
  const refs =
    cloud === "aws"
      ? Boolean(g.aws_role_arn)
      : cloud === "gcp"
        ? Boolean(g.gcp_workload_identity_provider && g.gcp_service_account_email)
        : Boolean(g.azure_tenant_id && g.azure_subscription_id && g.azure_resource_group);
  return refs ? "verify" : "deploy";
}

function grantBadge(g: CloudGrant | undefined): { label: string; cls: string } {
  if (!g) return { label: "not connected", cls: "badge" };
  if (g.status === "active") return { label: "connected", cls: "badge badge-succeeded" };
  if (g.status === "invalid") return { label: "not verified", cls: "badge badge-failed" };
  if (g.status === "revoked") return { label: "revoked", cls: "badge badge-failed" };
  return { label: "awaiting setup", cls: "badge badge-queued" };
}

function CopyBlock({ text, filename }: { text: string; filename?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="cloud-artifact">
      <pre>{text}</pre>
      <div className="settings-row" style={{ gap: 8 }}>
        <button
          className="btn"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(text);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 2000);
            } catch {
              setCopied(false);
            }
          }}
        >
          {copied ? "Copied" : "Copy"}
        </button>
        {filename && (
          <button
            className="btn"
            onClick={() => {
              const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
              const a = document.createElement("a");
              a.href = url;
              a.download = filename;
              a.click();
              URL.revokeObjectURL(url);
            }}
          >
            Download {filename}
          </button>
        )}
      </div>
    </div>
  );
}

// The validate report. Three states per check, and the write-capable warning hoisted out
// of the warnings list entirely.
function ValidationReport({
  result,
  attempts,
}: {
  result: CloudGrantValidation;
  attempts: number;
}) {
  // Azure field report §6.6: VD5(d) means a grant carrying Contributor comes back ACTIVE
  // — the happy path — with the warning riding alongside it. A green "Connected ✓" with
  // this filed into a collapsed section buries the one message that matters most, on the
  // one grant where ADR 0057's read-and-propose guarantee is actually void. The validator
  // repeats these roles in their own field so the UI never has to parse prose for them.
  const writeCapable = result.write_capable_roles ?? [];
  const otherWarnings = result.warnings.filter((w) => !w.startsWith("WRITE ACCESS GRANTED"));
  const failed = result.status !== "active";

  return (
    <div className="cloud-validation">
      {writeCapable.length > 0 && (
        <div className="urgency-banner">
          <strong>Write access granted — {writeCapable.join(", ")}.</strong> This platform
          only ever reads and proposes; it never applies a change to your cloud. A
          write-capable role grants far more than we will ever use, and removing it costs
          you nothing. The connection is active because your own IAM is the authority on
          what you choose to grant.
        </div>
      )}
      {failed && attempts <= 1 && <p className="hint">{CLOUD_PROPAGATION_COPY}</p>}
      {failed && result.last_error && (
        <div className="error-banner" style={{ marginTop: 8 }}>
          <span>{result.last_error}</span>
        </div>
      )}
      <ul className="onboarding-checklist">
        {result.checks.map((c) => {
          const state = !c.checked ? "unverified" : c.ok ? "passed" : "failed";
          return (
            <li key={c.check}>
              <span className={`step-icon ${state === "failed" ? "warn" : ""}`}>
                {state === "passed" ? (
                  <CheckCircle2 size={14} />
                ) : state === "unverified" ? (
                  <CircleDashed size={14} />
                ) : (
                  <AlertTriangle size={14} />
                )}
              </span>{" "}
              {c.check}{" "}
              <span
                className={
                  state === "passed"
                    ? "badge badge-succeeded"
                    : state === "unverified"
                      ? "badge badge-queued"
                      : "badge badge-failed"
                }
              >
                <span className="badge-dot" />
                {state === "passed" ? "passed" : state === "unverified" ? "could not verify" : "failed"}
              </span>
              <div className="hint" style={{ margin: "2px 0 0 20px" }}>{c.detail}</div>
              {state === "unverified" && (
                <div className="hint" style={{ margin: "2px 0 0 20px" }}>
                  {CLOUD_UNVERIFIABLE_COPY}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {otherWarnings.map((w) => (
        <p key={w} className="hint cloud-warning">
          {w}
        </p>
      ))}
    </div>
  );
}

function CloudGrantCard({
  cloud,
  grant,
  isAdmin,
  gcpProject,
  onChanged,
}: {
  cloud: string;
  grant: CloudGrant | undefined;
  isAdmin: boolean;
  gcpProject: string | null;
  onChanged: () => void;
}) {
  const identity = useIdentity();
  const step = grantStep(cloud, grant);
  const badge = grantBadge(grant);

  const [scopes, setScopes] = useState<string[]>(["infra_read"]);
  const [template, setTemplate] = useState<CloudGrantTemplate | null>(null);
  const [validation, setValidation] = useState<CloudGrantValidation | null>(null);
  const [attempts, setAttempts] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  // Paste-back / pre-artifact reference fields.
  const [roleArn, setRoleArn] = useState("");
  const [provider, setProvider] = useState("");
  const [saEmail, setSaEmail] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [subscriptionId, setSubscriptionId] = useState("");
  const [resourceGroup, setResourceGroup] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");

  useEffect(() => {
    if (grant) setScopes(grant.feature_scopes.length ? grant.feature_scopes : ["infra_read"]);
  }, [grant?.feature_scopes.join(",")]);

  // The artifact is fetched whenever the grant exists and is not yet connected — that is
  // what makes re-entry work (AWS field record F1). It never re-creates the grant, so it
  // never mints a second audience, which would invalidate a stack the customer already
  // deployed.
  useEffect(() => {
    if (!grant || !isAdmin || step === "connected") {
      setTemplate(null);
      return;
    }
    let cancelled = false;
    fetchCloudGrantTemplate(identity.org_id, cloud)
      .then((t) => !cancelled && setTemplate(t))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [identity.org_id, cloud, grant?.updated_at, isAdmin, step]);

  async function run<T>(fn: () => Promise<T>, after?: (r: T) => void) {
    setBusy(true);
    setError(null);
    try {
      const r = await fn();
      after?.(r);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const azureRefs = {
    azure_tenant_id: tenantId.trim() || null,
    azure_subscription_id: subscriptionId.trim() || null,
    azure_resource_group: resourceGroup.trim() || null,
    azure_log_analytics_workspace_id: workspaceId.trim() || null,
  };
  // Azure field report §6.3: `render_azure_grant_template` falls back to
  // YOUR_SUBSCRIPTION_ID / YOUR_RESOURCE_GROUP placeholders when the grant does not carry
  // them, and `--scope` is exactly where a hand-edit becomes a silent over-grant or a
  // confusing 403. So Azure collects its three references FIRST and renders a
  // copy-paste-ready block second — the reverse of the AWS and GCP order.
  const azureFormReady =
    GUID_RE.test(tenantId.trim()) && GUID_RE.test(subscriptionId.trim()) && resourceGroup.trim().length > 0;

  const scopeOptions = CLOUD_SCOPES[cloud];

  return (
    <div className="cloud-grant-card">
      <div className="cloud-grant-head">
        <strong>{CLOUD_LABEL[cloud]}</strong>
        <span className={badge.cls}>
          <span className="badge-dot" />
          {badge.label}
        </span>
        {grant?.last_validated_at && (
          <span className="hint" style={{ margin: 0 }}>
            last verified {relativeTime(grant.last_validated_at)}
          </span>
        )}
        {grant && grant.feature_scopes.length > 0 && (
          <span className="hint" style={{ margin: 0 }}>
            {grant.feature_scopes.join(", ")}
          </span>
        )}
      </div>

      {/* A member sees state and nothing else — ADR 0045 gates mutation, not visibility. */}
      {!isAdmin ? (
        <p className="hint">
          {grant
            ? grant.status === "active"
              ? "Connected. An org admin manages this connection."
              : "Setup is not finished. An org admin manages this connection."
            : "Not connected. An org admin can connect this cloud."}
          {grant?.status === "invalid" && grant.last_error ? ` Last error: ${grant.last_error}` : ""}
        </p>
      ) : (
        <>
          {error ? <ErrorState error={error} /> : null}

          {/* ---------------- step 1 — choose scopes (and, on Azure, the references) --- */}
          {step === "none" && (
            <>
              <p className="hint">
                Pick what this platform may read. Each scope maps to exactly the API calls
                the agents make — nothing broader is ever requested, and the artifact below
                is generated from this list.
              </p>
              {scopeOptions.map((s) => (
                <label key={s.key} className="cloud-scope">
                  <input
                    type="checkbox"
                    checked={scopes.includes(s.key)}
                    onChange={(e) =>
                      setScopes((prev) =>
                        e.target.checked ? [...prev, s.key] : prev.filter((k) => k !== s.key)
                      )
                    }
                  />
                  <span>
                    {s.label} <span className="hint" style={{ margin: 0 }}>— {s.hint}</span>
                  </span>
                </label>
              ))}
              {cloud === "azure" && (
                <>
                  <p className="hint">
                    Azure needs three references before the commands are worth copying — the
                    role assignment is scoped to exactly this resource group, so a
                    hand-edited scope string is where an over-grant would sneak in.
                  </p>
                  <div className="settings-row">
                    <label>Directory (tenant) ID</label>
                    <input className="input" value={tenantId} onChange={(e) => setTenantId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                  </div>
                  {guidProblem(tenantId, "The tenant ID") && <p className="hint cloud-warning">{guidProblem(tenantId, "The tenant ID")}</p>}
                  <div className="settings-row">
                    <label>Subscription ID</label>
                    <input className="input" value={subscriptionId} onChange={(e) => setSubscriptionId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                  </div>
                  {guidProblem(subscriptionId, "The subscription ID") && <p className="hint cloud-warning">{guidProblem(subscriptionId, "The subscription ID")}</p>}
                  <div className="settings-row">
                    <label>Resource group</label>
                    <input className="input" value={resourceGroup} onChange={(e) => setResourceGroup(e.target.value)} placeholder="rg-my-workload" />
                  </div>
                  {scopes.includes("observability_read") && (
                    <div className="settings-row">
                      <label>Log Analytics workspace ID</label>
                      <input className="input" value={workspaceId} onChange={(e) => setWorkspaceId(e.target.value)} placeholder="workspace GUID" />
                    </div>
                  )}
                </>
              )}
              {cloud === "gcp" && (
                <p className="hint">
                  Before you start, check that the project has billing linked and that you
                  can manage IAM in it — the script fails partway through otherwise, and
                  neither is something we can check for you, because we have no access yet.
                  {gcpProject
                    ? ` The script will target ${gcpProject}, from this org's runtime routing config.`
                    : " Set your GCP project in Runtime routing config above, or edit PROJECT_ID at the top of the generated script."}
                </p>
              )}
              {cloud === "aws" && (
                <p className="hint">
                  The region this platform reads in is set by your operator for the whole
                  deployment, not here. If your resources live outside <code>us-east-1</code>,
                  say so before verifying — the trust works in any region, but the reads are
                  regional.
                </p>
              )}
              <div className="settings-row">
                <button
                  className="btn"
                  disabled={busy || scopes.length === 0 || (cloud === "azure" && !azureFormReady)}
                  onClick={() =>
                    run(async () => {
                      await createCloudGrant(identity.org_id, cloud, scopes);
                      if (cloud === "azure") await updateCloudGrant(identity.org_id, cloud, azureRefs);
                    })
                  }
                >
                  {busy ? "Working…" : `Connect ${CLOUD_LABEL[cloud]}`}
                </button>
              </div>
            </>
          )}

          {/* ---------------- step 2 — run the artifact in YOUR console --------------- */}
          {(step === "deploy" || step === "verify") && (
            <>
              <p className="hint cloud-claim">{CLOUD_NEVER_RUN_COPY}</p>
              {cloud === "azure" ? (
                <p className="hint">{AZURE_ISOLATION_COPY}</p>
              ) : (
                grant?.audience && (
                  <p className="hint">
                    Your connection's audience is <code>{grant.audience}</code>. Your cloud
                    pins it, so a token minted for any other customer is rejected by your own
                    trust policy before it reaches anything of yours.
                  </p>
                )
              )}
              {template && (
                <>
                  <ol className="cloud-steps">
                    {template.instructions.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ol>
                  {cloud === "aws" && template.template && (
                    <CopyBlock text={template.template} filename={template.filename} />
                  )}
                  {cloud === "gcp" && template.gcloud && (
                    <CopyBlock text={template.gcloud} filename={template.filename} />
                  )}
                  {cloud === "azure" && template.commands && (
                    <>
                      <p className="hint">
                        This block provisions our application in your tenant and assigns the
                        roles below. The first command grants access to nothing on its own —
                        it only makes the application known to your directory. There is no
                        "click to authorize" page for this, and there deliberately cannot be:
                        our application requests no API permissions at all, so Entra has
                        nothing to render a consent screen for.
                      </p>
                      <CopyBlock text={template.commands} filename={template.filename} />
                    </>
                  )}
                </>
              )}

              {/* -------- step 3 — paste back what THEIR console produced ------------- */}
              {cloud === "aws" && (
                <>
                  <div className="settings-row">
                    <label>Role ARN</label>
                    <input
                      className="input"
                      value={roleArn || grant?.aws_role_arn || ""}
                      onChange={(e) => setRoleArn(e.target.value)}
                      placeholder="arn:aws:iam::123456789012:role/VyomGridFederatedReadRole"
                    />
                  </div>
                  <p className="hint">
                    CloudFormation opens on the Events tab — the value you need is on the
                    stack's <strong>Outputs</strong> tab, as <code>RoleArn</code>.
                  </p>
                  {awsRoleArnProblem(roleArn) && <p className="hint cloud-warning">{awsRoleArnProblem(roleArn)}</p>}
                  <div className="settings-row">
                    <button
                      className="btn"
                      disabled={busy || !AWS_ROLE_ARN_RE.test(roleArn.trim())}
                      onClick={() => run(() => updateCloudGrant(identity.org_id, cloud, { aws_role_arn: roleArn.trim() }))}
                    >
                      Save role ARN
                    </button>
                  </div>
                </>
              )}
              {cloud === "gcp" && (
                <>
                  <div className="settings-row">
                    <label>Workload Identity provider</label>
                    <input
                      className="input"
                      value={provider || grant?.gcp_workload_identity_provider || ""}
                      onChange={(e) => setProvider(e.target.value)}
                      placeholder="projects/123456789/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid"
                    />
                  </div>
                  {gcpProviderProblem(provider) && <p className="hint cloud-warning">{gcpProviderProblem(provider)}</p>}
                  <div className="settings-row">
                    <label>Service-account email</label>
                    <input
                      className="input"
                      value={saEmail || grant?.gcp_service_account_email || ""}
                      onChange={(e) => setSaEmail(e.target.value)}
                      placeholder="vyomgrid-read@my-project.iam.gserviceaccount.com"
                    />
                  </div>
                  {gcpEmailProblem(saEmail) && <p className="hint cloud-warning">{gcpEmailProblem(saEmail)}</p>}
                  <div className="settings-row">
                    <button
                      className="btn"
                      disabled={busy || !GCP_PROVIDER_RE.test(provider.trim()) || !GCP_SA_EMAIL_RE.test(saEmail.trim())}
                      onClick={() =>
                        run(() =>
                          updateCloudGrant(identity.org_id, cloud, {
                            gcp_workload_identity_provider: provider.trim(),
                            gcp_service_account_email: saEmail.trim(),
                          })
                        )
                      }
                    >
                      Save the two values
                    </button>
                  </div>
                </>
              )}
            </>
          )}

          {/* ---------------- step 4 — verify (the ONLY path to connected) ------------ */}
          {(step === "verify" || step === "connected") && (
            <div className="settings-row">
              <button
                className="btn"
                disabled={busy}
                onClick={() =>
                  run(
                    () => validateCloudGrant(identity.org_id, cloud),
                    (r) => {
                      setValidation(r);
                      setAttempts((n) => n + 1);
                    }
                  )
                }
              >
                {busy ? "Checking…" : step === "connected" ? "Re-check now" : "Verify connection"}
              </button>
            </div>
          )}
          {validation && <ValidationReport result={validation} attempts={attempts} />}
          {!validation && grant?.status === "invalid" && grant.last_error && (
            <div className="error-banner" style={{ marginTop: 8 }}>
              <span>{grant.last_error}</span>
            </div>
          )}

          {/* ---------------- disconnect (VD7 — a UI obligation) --------------------- */}
          {grant && (
            <div className="settings-row">
              <button className="btn btn-danger" disabled={busy} onClick={() => setConfirmDelete(true)}>
                Disconnect {CLOUD_LABEL[cloud]}
              </button>
            </div>
          )}
          <ConfirmDialog
            open={confirmDelete}
            title={`Disconnect ${CLOUD_LABEL[cloud]}?`}
            body={
              `This removes this platform's record of the connection. It does NOT revoke access. ` +
              `Your ${CLOUD_LABEL[cloud]} account keeps trusting us until you ` +
              `${CLOUD_REVOCATION_STEP[cloud]} — only you can do that, and it takes effect ` +
              `immediately: ${CLOUD_REVOCATION_COMMAND[cloud]}`
            }
            confirmLabel="Remove our record"
            onCancel={() => setConfirmDelete(false)}
            onConfirm={() => {
              setConfirmDelete(false);
              setValidation(null);
              setAttempts(0);
              run(() => deleteCloudGrant(identity.org_id, cloud));
            }}
          />
        </>
      )}
    </div>
  );
}

function ConnectCloudSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [grants, setGrants] = useState<CloudGrant[] | null>(null);
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchCloudGrants(identity.org_id)
      .then((r) => !cancelled && setGrants(r.grants))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [identity.org_id, nonce]);

  useEffect(() => {
    let cancelled = false;
    fetchRuntimeConfig(identity.org_id)
      .then((c) => !cancelled && setConfig(c))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [identity.org_id]);

  const byCloud = new Map((grants ?? []).map((g) => [g.cloud, g]));

  return (
    <section className="card settings-section">
      <h2>Connect cloud</h2>
      <p className="hint">
        Read-only access to your own Azure, AWS or Google Cloud, granted by you, in your
        console, with no credential anywhere. This platform reads and proposes; it never
        applies a change to your cloud.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {grants === null && !error ? (
        <Loading />
      ) : (
        CLOUD_ORDER.map((cloud) => (
          <CloudGrantCard
            key={cloud}
            cloud={cloud}
            grant={byCloud.get(cloud)}
            isAdmin={isAdmin}
            gcpProject={config?.secret_manager_project ?? null}
            onChanged={() => setNonce((n) => n + 1)}
          />
        ))
      )}
    </section>
  );
}

export default function Settings() {
  return (
    <div>
      <PageHeader
        title="Settings"
        description="Organization, members, connected repos, API tokens, schedules, and notifications."
      />
      <OrgSection />
      <MembersSection />
      <ReposSection />
      <RuntimeConfigSection />
      <ConnectCloudSection />
      <TokensSection />
      <SchedulesSection />
      <NotificationPreferencesSection />
    </div>
  );
}
