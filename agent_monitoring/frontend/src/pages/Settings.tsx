import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import {
  createApiToken,
  createOrg,
  createRepoConnection,
  deleteRepoConnection,
  ensureOrgProductProfile,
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
  updateNotificationPreference,
  updateRuntimeConfig,
} from "../api";
import ConnectCloudSection from "../components/ConnectCloud";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import EmptyState from "../components/EmptyState";
import StatusBadge from "../components/StatusBadge";
import { PageHeader } from "../components/ui";
import { formatDateTime, relativeTime } from "../format";
import { useIdentity } from "../identity";
import type {
  ApiToken,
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
