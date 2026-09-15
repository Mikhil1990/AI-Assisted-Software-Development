// Product location (unit U1, ADR 0129): what the platform has learned about the product,
// which is org-scoped (one product per org, ADR 0077) — not filed under Settings, and not
// repeated per connected repo (VD3). Same for every member; no role or persona branch here.
//
// U1 moves existing panels and reads an existing route. Unit U2 (ADR 0134, spec
// phase-b/40) adds the journey on top: four derived stages and one next action (VD1/VD4,
// `tasks/04`), and the profile answer form (VD5, `tasks/05`). Both read routes that
// already exist — no new API field, route or migration (Review Note 9).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, CircleDot } from "lucide-react";
import {
  ensureOrgProductProfile,
  fetchApprovals,
  fetchOnboarding,
  fetchOrgMembers,
  fetchProductBaseline,
  fetchProductBlocks,
  fetchProductProfile,
  fetchProductRealizations,
  fetchProductSeams,
  fetchProfileCompleteness,
  fetchRepoConnections,
  fetchRuntimeConfig,
  importProduct,
  openSectionRatification,
  reindexRepo,
  startGithubInstall,
  startOnboarding,
  type BaselineSectionRow,
  type ImportConflictRow,
  type ProductBlock,
  type ProductBlockRealization,
  type ProductSeam,
} from "../api";
import { ARC42_SECTION_LABEL, personaLabel, SECTION_RATIFICATION } from "../copy";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { useIdentity } from "../identity";
import { memberName, membersById } from "../members";
import type {
  Approval,
  OnboardingChecklist,
  OrgMember,
  ProductProfile,
  ProfileAnswer,
  ProfileCompleteness,
  RepoConnection,
} from "../types";
import { BenchmarkPanel } from "./Settings/BenchmarkPanel";
import { ProductProfilePanel } from "./Settings/ProductProfilePanel";
import { deriveUnderstandingStage, openSectionGates, type Stage, type UnderstandingJourney } from "./understanding";
import { SECTION_OWNERSHIP } from "./VisionSections";

// unit U1 (ADR 0129 VD3/VD6): the architecture description, read once for the whole
// product from `GET /products/{id}/baseline` — never per repo, never re-derived here.
// unit U2 (`tasks/04` Step 2, Review Note 4): still one read — the page owns it now and
// passes the rows down, so the stage strip and this section cannot disagree about them.
//
// unit U2 (`tasks/06` Step 1, ADR 0134 §2/§3, VD7): each row's own action —
// *Ask for sign-off* on an unrequested section, *Re-sign* on a stale one (the same call),
// or "Waiting for <assignee>" once a gate is open, with a substitute note when the
// section's accountable persona has no org-wide slot. `openGates` is the derivation's own
// map (Review Note 1: one source, never a second scan of `approvals`).
function ArchitectureDescription({
  rows,
  error,
  openGates,
  nameFor,
  busy,
  onAsk,
}: {
  rows: BaselineSectionRow[] | null;
  error: unknown;
  openGates: Map<string, Approval>;
  nameFor: (userId: string) => string;
  busy: boolean;
  onAsk: (sectionId: string, persona: string) => void;
}) {
  function sectionAction(row: BaselineSectionRow) {
    const gate = openGates.get(row.id);
    if (gate) {
      const assigneeName = gate.assigned_to ? nameFor(gate.assigned_to) : "nobody yet";
      const isSubstitute = !!gate.persona && gate.persona !== "sre_ops";
      return (
        <p className="hint" style={{ margin: "4px 0 0" }}>
          Waiting for {assigneeName}
          {isSubstitute && gate.persona ? ` — ${SECTION_RATIFICATION.substituteFor} ${personaLabel(gate.persona)}` : ""}
        </p>
      );
    }
    if (row.status === "ratified" && !row.has_stale_ratification) return null;
    const slot = SECTION_OWNERSHIP.find((s) => s.key === row.arc42_section);
    if (!slot) return null;
    return (
      <button
        className="btn btn-sm"
        style={{ margin: "4px 0 0" }}
        disabled={busy}
        onClick={() => onAsk(row.id, slot.persona)}
      >
        {row.has_stale_ratification ? "Re-sign" : "Ask for sign-off"}
      </button>
    );
  }

  return (
    <section className="card">
      <h2>Architecture description</h2>
      {error ? (
        <ErrorState error={error} />
      ) : !rows ? (
        <Loading />
      ) : rows.length === 0 ? (
        <p className="hint">Not drafted yet — it's written the first time a repository is set up.</p>
      ) : (
        <ul className="onboarding-checklist">
          {rows.map((s) => (
            <li key={s.arc42_section}>
              {ARC42_SECTION_LABEL[s.arc42_section] ?? `Section ${s.arc42_section}`}
              <span className="hint" style={{ margin: "0 0 0 6px" }}>v{s.version}</span>{" "}
              <span className={`badge ${s.status === "ratified" ? "badge-succeeded" : "badge-queued"}`}>
                <span className="badge-dot" />
                {s.status === "ratified" ? "signed" : "draft"}
              </span>
              {s.status === "ratified" && s.ratified_against_version != null && (
                <span className="hint" style={{ margin: "0 0 0 6px" }}>
                  against v{s.ratified_against_version}
                </span>
              )}
              {s.has_stale_ratification && (
                <span
                  className="badge badge-failed"
                  style={{ margin: "0 0 0 6px" }}
                  title="This was signed off, and the section has changed since — the sign-off is out of date"
                >
                  <span className="badge-dot" />
                  ⚠ stale — signed against v{s.ratified_against_version ?? "?"}, now v{s.version}
                </span>
              )}
              {sectionAction(s)}
            </li>
          ))}
        </ul>
      )}
      {/* unit U2 (ADR 0134 §5, VD11): said once, plainly — never an empty card for what
          isn't built yet (Review Note 1: no card for a vision-only artifact, no
          sections 02/04–11 card either). */}
      {rows && rows.length > 0 && (
        <p className="hint" style={{ marginTop: 8 }}>Other sections are not drafted automatically yet.</p>
      )}
    </section>
  );
}

// unit U1: one link per connected repo to the existing vision-sections route — unchanged
// route, unchanged behavior, only a new place to find it (VD3).
function ProductVisionLinks({ orgId, repos }: { orgId: string; repos: RepoConnection[] }) {
  return (
    <section className="card">
      <h2>Product vision</h2>
      {repos.length === 0 ? (
        <p className="hint">
          Connect a repo in <Link to={`/orgs/${orgId}/settings`}>Settings → Connected repos</Link> to see
          its product vision.
        </p>
      ) : (
        <ul className="onboarding-checklist">
          {repos.map((r) => (
            <li key={r.id}>
              <Link to={`/orgs/${orgId}/repos/${r.id}/vision-sections`}>
                Product vision — for a product you haven't built yet
              </Link>
              <span className="hint" style={{ margin: "0 0 0 6px" }}>{r.remote_url}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// `tasks/04` Step 3: "Text and icons, not colour alone" — every marker carries an icon
// *and* the state in words, so the strip reads the same to someone who cannot tell the
// colours apart.
const STAGE_MARKER: Record<Stage["state"], { icon: JSX.Element; word: string; cls: string }> = {
  done: { icon: <CheckCircle2 size={15} />, word: "done", cls: "done" },
  // A static marker, not a spinner: a current stage is often waiting on a person for days,
  // and a spinner says the machine is busy.
  current: { icon: <CircleDot size={15} />, word: "in progress", cls: "current" },
  todo: { icon: <CircleDashed size={15} />, word: "not started", cls: "todo" },
  failed: { icon: <AlertTriangle size={15} />, word: "failed", cls: "warn" },
};

// unit U2 (ADR 0134 §1/§2, VD1/VD4): the four stages and the one thing to do next.
// Nothing here approves anything — *Review profile answers* scrolls to the form,
// *Sign the profile* hands the decision to the Inbox (Review Note 2).
function StageStrip({
  journey,
  orgId,
  isAdmin,
  busy,
  onAction,
  onReviewAnswers,
  onAskForSignoff,
}: {
  journey: UnderstandingJourney;
  orgId: string;
  isAdmin: boolean;
  busy: boolean;
  onAction: (kind: string, repoId?: string) => void;
  onReviewAnswers: () => void;
  onAskForSignoff: () => void;
}) {
  const navigate = useNavigate();
  const { stages, nextAction } = journey;

  function renderAction() {
    if (nextAction.kind === "none") {
      if (nextAction.waitingOn && nextAction.waitingOn.length > 0) {
        return <p className="hint" style={{ margin: 0 }}>Waiting for sign-off by {nextAction.waitingOn.join(", ")}</p>;
      }
      return null;
    }
    // `tasks/06` Step 1: opens every drafted, unrequested section at once — the same
    // `openSectionRatification` call each row's own button makes.
    if (nextAction.kind === "ask_for_signoff") {
      return (
        <button className="btn btn-sm btn-primary" disabled={busy} onClick={onAskForSignoff}>
          {nextAction.label}
        </button>
      );
    }
    if (nextAction.adminOnly && !isAdmin) {
      return <p className="hint" style={{ margin: 0 }}>{nextAction.memberHint}</p>;
    }
    if (nextAction.kind === "local_command") {
      // phase-b/38's command and its token mint live on the connection in Settings —
      // reused, never re-implemented here (Review Note 3).
      return (
        <Link className="btn btn-sm btn-primary" to={`/orgs/${orgId}/settings`}>
          Set up from your own machine
        </Link>
      );
    }
    if (nextAction.kind === "connect_repo") {
      return (
        <Link className="btn btn-sm btn-primary" to={`/orgs/${orgId}/settings`}>
          Connect a repository
        </Link>
      );
    }
    if (nextAction.kind === "review_answers") {
      return (
        <button className="btn btn-sm btn-primary" onClick={onReviewAnswers}>
          {nextAction.label}
        </button>
      );
    }
    if (nextAction.kind === "sign_profile") {
      return (
        <button
          className="btn btn-sm btn-primary"
          onClick={() => navigate(`/orgs/${orgId}/approvals?type=profile_ratification`)}
        >
          Sign the profile
        </button>
      );
    }
    return (
      <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => onAction(nextAction.kind, nextAction.repoId)}>
        {nextAction.label}
      </button>
    );
  }

  const action = renderAction();

  return (
    <section className="card">
      <h2>How well we understand your product</h2>
      <ol className="stage-strip">
        {stages.map((s) => {
          const marker = STAGE_MARKER[s.state];
          return (
            <li key={s.key} className={`stage-step stage-${s.state}`}>
              <span className={`step-icon ${marker.cls}`}>{marker.icon}</span>
              <span className="stage-label">{s.label}</span>
              <span className="hint stage-state" style={{ margin: 0 }}>{marker.word}</span>
              <span className="hint stage-detail" style={{ margin: 0 }}>{s.detail}</span>
              {s.needsReSigning && (
                <span className="badge badge-failed" style={{ margin: "2px 0 0" }}>
                  <span className="badge-dot" />
                  needs re-signing
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {action && <div className="settings-row" style={{ marginTop: 8 }}>{action}</div>}
    </section>
  );
}

// unit U2 (`tasks/06` Step 3, ADR 0134 §3/VD8): plain words for the server's own
// resolution actions — never a re-derived list, so a new action the server starts
// returning shows up as its raw wire value rather than silently vanishing.
const RESOLUTION_LABEL: Record<string, string> = {
  keep_existing: "Keep what's there",
  take_proposed: "Use the new one",
  merge: "Combine them",
  new_block: "Keep both as separate parts",
};

function conflictRowKey(row: ImportConflictRow): string {
  return row.block_key ?? row.seam_key ?? "";
}

function conflictRowLabel(row: ImportConflictRow): JSX.Element {
  const existingName = typeof row.existing.name === "string" ? row.existing.name : conflictRowKey(row);
  const proposedName = typeof row.proposed.name === "string" ? row.proposed.name : conflictRowKey(row);
  const noun = row.kind === "seam" ? "connection" : "part";
  return (
    <>
      A {noun} called <strong>{existingName}</strong> already exists. The new scan found{" "}
      <strong>{proposedName}</strong>.
    </>
  );
}

// `new_block` takes a name; the server stores it as a block key, so the key is derived
// from the name rather than asking a person to invent one.
function keyFromName(name: string): string {
  return name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}

// unit U2 (`tasks/06` Step 3, ADR 0134 §3, VD8): the product import, admin-only on the
// server (403 otherwise) and synchronous — no job, no polling (Review Note 8). Renders
// once the `repositories` answer exists, until this admin's own visit has finished one
// import — see the `justImported` note below for why that is not simply "no blocks".
function ImportPanel({
  productId,
  isAdmin,
  repositoriesAnswered,
  blocks,
  onImported,
}: {
  productId: string;
  isAdmin: boolean;
  repositoriesAnswered: boolean;
  blocks: ProductBlock[];
  onImported: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [conflicts, setConflicts] = useState<ImportConflictRow[] | null>(null);
  const [choices, setChoices] = useState<Record<string, { action: string; target_block_key: string }>>({});
  // The parts a merge can land on: the import's own list when it returns one, else the
  // roster the page already read.
  const [mergeTargets, setMergeTargets] = useState<ProductBlock[]>([]);
  // The import is idempotent and re-runnable (it re-derives everything fresh on every
  // call, ADR 0095 §2) — gating on the server's `hasBlocks` alone would hide the panel
  // the moment a conflict's *other*, non-conflicting repos write their blocks, stranding
  // the conflict rows mid-resolution (Evaluation Criterion 4: a block can already exist
  // before the first import even runs). Hidden once *this* admin, in *this* visit, has
  // actually finished one (Step 3's "no blocks exist" precondition, read as "nothing
  // imported this visit yet") — never re-derived from `hasBlocks` once that has happened.
  const [justImported, setJustImported] = useState(false);

  if (!isAdmin || !repositoriesAnswered || justImported) return null;

  async function runImport(resolutions?: Record<string, { action: string; target_block_key?: string }>) {
    setBusy(true);
    setError(null);
    try {
      const result = await importProduct(productId, resolutions ? { resolutions } : {});
      if (result.conflicts.length > 0) {
        setConflicts(result.conflicts);
        setMergeTargets(result.existing_blocks ?? blocks);
        const next: Record<string, { action: string; target_block_key: string }> = {};
        for (const row of result.conflicts) next[conflictRowKey(row)] = { action: row.options[0], target_block_key: "" };
        setChoices(next);
      } else {
        setConflicts(null);
        setJustImported(true);
        onImported();
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  function handleContinue() {
    const resolutions: Record<string, { action: string; target_block_key?: string }> = {};
    for (const row of conflicts ?? []) {
      const key = conflictRowKey(row);
      const choice = choices[key];
      if (!choice) continue;
      resolutions[key] = { action: choice.action };
      if (choice.action === "merge") resolutions[key].target_block_key = choice.target_block_key;
      if (choice.action === "new_block") resolutions[key].target_block_key = keyFromName(choice.target_block_key);
    }
    runImport(resolutions);
  }

  return (
    <section className="card">
      <h2>Import your product</h2>
      {error ? <ErrorState error={error} /> : null}
      {!conflicts ? (
        <>
          <p className="hint">
            Reads the repositories you confirmed and builds the first parts-and-connections list from
            them.
          </p>
          <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => runImport()}>
            {busy ? "Importing…" : "Import your product"}
          </button>
        </>
      ) : (
        <>
          <p className="hint">
            One part already exists under a name that doesn't match what was just found. Choose what to
            do with each one, then continue.
          </p>
          <ul className="onboarding-checklist">
            {conflicts.map((row) => {
              const key = conflictRowKey(row);
              const choice = choices[key] ?? { action: row.options[0], target_block_key: "" };
              const needsTarget = choice.action === "merge" || choice.action === "new_block";
              return (
                <li key={key}>
                  <p>{conflictRowLabel(row)}</p>
                  {row.error && <p className="hint">{row.error}</p>}
                  <div className="settings-row">
                    <select
                      className="select"
                      value={choice.action}
                      onChange={(e) =>
                        setChoices((prev) => ({ ...prev, [key]: { ...choice, action: e.target.value } }))
                      }
                    >
                      {row.options.map((opt) => (
                        <option key={opt} value={opt}>
                          {RESOLUTION_LABEL[opt] ?? opt}
                        </option>
                      ))}
                    </select>
                    {needsTarget && choice.action === "merge" && (
                      <select
                        className="select"
                        aria-label="Combine into"
                        value={choice.target_block_key}
                        onChange={(e) =>
                          setChoices((prev) => ({ ...prev, [key]: { ...choice, target_block_key: e.target.value } }))
                        }
                      >
                        <option value="">Combine into…</option>
                        {mergeTargets.map((b) => (
                          <option key={b.block_key} value={b.block_key}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                    )}
                    {needsTarget && choice.action === "new_block" && (
                      <input
                        className="input"
                        placeholder="Name for the new part"
                        value={choice.target_block_key}
                        onChange={(e) =>
                          setChoices((prev) => ({ ...prev, [key]: { ...choice, target_block_key: e.target.value } }))
                        }
                      />
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          <button className="btn btn-sm btn-primary" disabled={busy} onClick={handleContinue}>
            {busy ? "Continuing…" : "Continue"}
          </button>
        </>
      )}
    </section>
  );
}

// unit U2 (`tasks/06` Step 4, ADR 0134 §5, VD10): the roster, read-only, hidden entirely
// when there is nothing in it yet — no edit control here, that stays wherever the roster
// is authored.
function BlocksAndSeams({
  blocks,
  seams,
  realizations,
  repos,
}: {
  blocks: ProductBlock[];
  seams: ProductSeam[];
  realizations: ProductBlockRealization[];
  repos: RepoConnection[];
}) {
  if (blocks.length === 0) return null;
  const reposByBlock = new Map<string, string[]>();
  for (const r of realizations) {
    const repo = repos.find((rp) => rp.id === r.repo_connection_id);
    const list = reposByBlock.get(r.block_key) ?? [];
    list.push(repo?.remote_url ?? r.repo_connection_id);
    reposByBlock.set(r.block_key, list);
  }
  return (
    <section className="card">
      <h2>Parts of your product</h2>
      <ul className="onboarding-checklist">
        {blocks.map((b) => {
          const blockRepos = Array.from(new Set(reposByBlock.get(b.block_key) ?? []));
          return (
            <li key={b.block_key}>
              {b.name} <span className="hint">({b.block_key})</span>
              {blockRepos.length > 0 && <span className="hint"> · {blockRepos.join(", ")}</span>}
            </li>
          );
        })}
      </ul>
      {seams.length > 0 && (
        <>
          <h2 style={{ marginTop: 16 }}>Connections between parts</h2>
          <ul className="onboarding-checklist">
            {seams.map((s) => (
              <li key={s.seam_key}>
                {s.identifier}{" "}
                <span className="hint">
                  — provided by {s.provider_block_key} · {s.consumers.length} consumer
                  {s.consumers.length === 1 ? "" : "s"}
                </span>
                {s.consumers_state === "unknown" && <span className="hint"> · {s.consumers_message}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export default function Product() {
  const identity = useIdentity();
  const orgId = identity.org_id;
  const isAdmin = identity.role === "admin";
  const [productId, setProductId] = useState<string | null>(null);
  const [profile, setProfile] = useState<ProductProfile | null>(null);
  const [repos, setRepos] = useState<RepoConnection[]>([]);
  const [orgInstallationId, setOrgInstallationId] = useState<number | null>(null);
  const [onboarding, setOnboarding] = useState<Record<string, OnboardingChecklist | undefined>>({});
  const [completeness, setCompleteness] = useState<ProfileCompleteness | null>(null);
  const [answers, setAnswers] = useState<ProfileAnswer[]>([]);
  const [baseline, setBaseline] = useState<BaselineSectionRow[] | null>(null);
  const [baselineError, setBaselineError] = useState<unknown>(null);
  const [approvals, setApprovals] = useState<Approval[] | null>(null);
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  const [blocks, setBlocks] = useState<ProductBlock[]>([]);
  const [seams, setSeams] = useState<ProductSeam[]>([]);
  const [realizations, setRealizations] = useState<ProductBlockRealization[]>([]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const profileRef = useRef<HTMLDivElement | null>(null);

  // The profile-side reads the strip and the answer form share. `tasks/05` Step 5
  // re-runs this after every save, so the stage can advance in the same breath.
  const reloadProfile = useCallback(
    async (pid: string) => {
      const [comp, prof] = await Promise.all([
        fetchProfileCompleteness(orgId, pid),
        fetchProductProfile(orgId, pid),
      ]);
      setCompleteness(comp);
      setAnswers(prof.answers ?? []);
    },
    [orgId],
  );

  // unit U2 (`tasks/06` Step 3/4): the roster reads alongside everything else the
  // journey reads — one place the page can go stale from, never two.
  const reloadRoster = useCallback(async (pid: string) => {
    await Promise.all([
      fetchProductBlocks(pid).then(setBlocks).catch(() => undefined),
      fetchProductSeams(pid).then(setSeams).catch(() => undefined),
      fetchProductRealizations(pid).then(setRealizations).catch(() => undefined),
    ]);
  }, []);

  const reloadJourney = useCallback(
    async (pid: string) => {
      await Promise.all([
        reloadProfile(pid),
        fetchProductBaseline(pid).then(setBaseline).catch(setBaselineError),
        fetchApprovals().then(setApprovals).catch(() => setApprovals([])),
        reloadRoster(pid),
      ]);
    },
    [reloadProfile, reloadRoster],
  );

  useEffect(() => {
    let cancelled = false;
    setProductId(null);
    setBaseline(null);
    setApprovals(null);
    ensureOrgProductProfile(orgId)
      .then((p) => {
        if (cancelled) return;
        setProductId(p.id);
        setProfile(p);
        return reloadJourney(p.id);
      })
      .catch(() => undefined);
    fetchRepoConnections(orgId)
      .then((r) => {
        if (!cancelled) setRepos(r);
      })
      .catch(() => undefined);
    fetchRuntimeConfig(orgId)
      .then((c) => {
        if (!cancelled) setOrgInstallationId(c.github_installation_id);
      })
      .catch(() => undefined);
    fetchOrgMembers(orgId)
      .then((list) => {
        if (!cancelled) setMembers(membersById(list));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [orgId, reloadJourney]);

  // `tasks/04` Step 2: each connection's checklist, polled while any of them is queued
  // or running — the same two states OnboardingPanel polls on (phase-b/40 VD2), so a
  // job that has only been enqueued still moves the strip on its own.
  const loadOnboarding = useCallback(() => {
    repos.forEach((r) => {
      fetchOnboarding(orgId, r.id)
        .then((c) => setOnboarding((prev) => ({ ...prev, [r.id]: c })))
        .catch(() => undefined);
    });
  }, [orgId, repos]);

  useEffect(loadOnboarding, [loadOnboarding]);

  const inFlight = repos.some((r) => {
    const status = onboarding[r.id]?.status;
    return status === "queued" || status === "running";
  });

  useEffect(() => {
    if (!inFlight) return;
    const timer = window.setInterval(() => {
      loadOnboarding();
      if (productId) reloadJourney(productId).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [inFlight, loadOnboarding, productId, reloadJourney]);

  const nameFor = useCallback((userId: string) => memberName(members.get(userId), userId), [members]);

  const journey = useMemo(
    () =>
      deriveUnderstandingStage({
        repos,
        orgInstallationId,
        onboarding,
        completeness,
        answers,
        baseline,
        approvals,
        nameFor,
      }),
    [repos, orgInstallationId, onboarding, completeness, answers, baseline, approvals, nameFor],
  );

  // unit U2 (`tasks/06` Step 1): the same map the derivation itself builds — Product and
  // the strip never disagree about which sections are waiting on a signer.
  const openGates = useMemo(() => openSectionGates(approvals ?? []), [approvals]);

  // VD4: the strip's actions are the ones the repo row already owns — the same
  // `startGithubInstall` / `startOnboarding` / `reindexRepo` calls, not a second
  // implementation of setup (Review Note 3).
  async function handleAction(kind: string, repoId?: string) {
    if (!repoId) return;
    setBusy(true);
    setActionError(null);
    try {
      if (kind === "finish_installing") {
        const { install_url } = await startGithubInstall(orgId, repoId);
        window.location.assign(install_url);
        return;
      }
      if (kind === "set_up") await startOnboarding(orgId, repoId);
      if (kind === "rescan") await reindexRepo(orgId, repoId);
      loadOnboarding();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U2 (`tasks/06` Step 1, Review Note 2): *opens* a `section_ratification` and
  // nothing else — the section stays `observed` until the signer approves it from the
  // Inbox. One section at a time, from its own row's button.
  async function handleAskOne(sectionId: string, persona: string) {
    setBusy(true);
    setActionError(null);
    try {
      await openSectionRatification(sectionId, persona);
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U2 (`tasks/06` Step 1): the strip's Drafted action — every drafted section with
  // no open gate, asked at once.
  async function handleAskAllSignoffs() {
    if (!baseline) return;
    const targets = baseline.filter((r) => r.status !== "ratified" && !openGates.has(r.id));
    setBusy(true);
    setActionError(null);
    try {
      await Promise.all(
        targets.map((r) => {
          const slot = SECTION_OWNERSHIP.find((s) => s.key === r.arc42_section);
          return slot ? openSectionRatification(r.id, slot.persona) : Promise.resolve();
        }),
      );
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U2 (`tasks/06` Step 3, VD8): the import's own precondition — a confirmed
  // (non-`auto`) `repositories` answer. Mirrors the server's own check
  // (`product_import.py::_repositories_answer`), never re-derives it differently.
  const repositoriesAnswered = answers.some((a) => a.field_key === "repositories" && a.produced_by !== "auto");

  return (
    <div>
      <PageHeader
        title="Product"
        description="What the platform has learned about your product, and what still needs a person."
      />

      {actionError ? <ErrorState error={actionError} /> : null}
      <StageStrip
        journey={journey}
        orgId={orgId}
        isAdmin={isAdmin}
        busy={busy}
        onAction={handleAction}
        onReviewAnswers={() => profileRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
        onAskForSignoff={handleAskAllSignoffs}
      />

      <div ref={profileRef}>
        <ProductProfilePanel
          orgId={orgId}
          profile={profile}
          completeness={completeness}
          answers={answers}
          isAdmin={isAdmin}
          onAnswered={() => (productId ? reloadJourney(productId) : Promise.resolve())}
        />
      </div>
      <ArchitectureDescription
        rows={baseline}
        error={baselineError}
        openGates={openGates}
        nameFor={nameFor}
        busy={busy}
        onAsk={handleAskOne}
      />
      {productId && (
        <ImportPanel
          productId={productId}
          isAdmin={isAdmin}
          repositoriesAnswered={repositoriesAnswered}
          blocks={blocks}
          onImported={() => reloadRoster(productId)}
        />
      )}
      <BlocksAndSeams blocks={blocks} seams={seams} realizations={realizations} repos={repos} />
      <BenchmarkPanel orgId={orgId} />
      <ProductVisionLinks orgId={orgId} repos={repos} />
    </div>
  );
}
