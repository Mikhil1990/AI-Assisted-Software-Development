// Product location (unit U1, ADR 0129): what the platform has learned about the product,
// which is org-scoped (one product per org, ADR 0077) — not filed under Settings, and not
// repeated per connected repo (VD3). Same for every member; no role or persona branch here.
//
// U1 moves existing panels and reads an existing route. Unit U2 (ADR 0134, spec
// phase-b/40) adds the journey on top: four derived stages and one next action (VD1/VD4,
// `tasks/04`), and the profile answer form (VD5, `tasks/05`). Both read routes that
// already exist — no new API field, route or migration (Review Note 9).
//
// Unit U3 (`tasks/05`, ADR 0140 §5 / ADR 0141 §1 / ADR 0138, VD14) rebuilds the middle
// of this page. **There are no questionnaire rows here any more**: the profile category
// panel and its per-field question form are deleted outright, and what a person now does
// on Product is label the parts tree and answer the AI's questions. The page order
// is VD14's, exactly: strip → "Your repos" → the code-changed banner → parts tree →
// Questions for you → architecture description → import → connections → vision.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, CircleDot } from "lucide-react";
import {
  answerProductQuestion,
  ensureOrgProductProfile,
  fetchApprovals,
  fetchOnboarding,
  fetchOrgMembers,
  fetchProductBaseline,
  fetchProductBlocks,
  fetchProductProfile,
  fetchProductQuestions,
  fetchProductSeams,
  fetchProfileCompleteness,
  fetchRepoConnections,
  fetchRuntimeConfig,
  importProduct,
  openSectionRatification,
  postProfileAnswer,
  reindexRepo,
  startGithubInstall,
  startOnboarding,
  startUnderstanding,
  type BaselineSectionRow,
  type ImportConflictRow,
  type ProductBlock,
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
  PartItem,
  ProductFolder,
  ProductProfile,
  ProductQuestion,
  OrgMember,
  ProfileAnswer,
  ProfileCompleteness,
  RepoConnection,
  RepoReadiness,
  RuntimeConfig,
} from "../types";
import { BenchmarkPanel } from "./Settings/BenchmarkPanel";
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

// unit U1, narrowed by ADR 0138 (`tasks/05` Step 7): **one** link, whatever the repo
// count. Every per-repo link opened the same product-wide page — the route resolves the
// org's product and ignores which repo id got it there — so N links were N copies of one
// page. The repo id is still in the path because the route keeps it; it is picked from
// any connected repo and deliberately not shown, because the page it opens does not
// belong to that repo.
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
        <p style={{ margin: 0 }}>
          <Link to={`/orgs/${orgId}/repos/${repos[0].id}/vision-sections`}>
            Product vision — for a product you haven't built yet
          </Link>
        </p>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// unit U3 (`tasks/05`) — everything below, down to `Product()` itself.
// ---------------------------------------------------------------------------

// `owner/name` from a remote URL (Step 4). Taken as the last two path segments, which
// drops the host *and* any credential a stored URL still carries in its userinfo
// (unit X3's `credential_in_url`) — this string is rendered, so it must not be a place
// a PAT can surface.
function repoLabel(remoteUrl: string): string {
  const cleaned = remoteUrl.replace(/\.git$/, "").replace(/\/+$/, "");
  const segments = cleaned.split("/").filter(Boolean);
  return segments.length >= 2 ? segments.slice(-2).join("/") : cleaned;
}

// VD2's status line. `repos` is the server's own readiness (computed in
// `_runtime_config_body`), never recomputed here — Settings and Product cannot disagree
// about how many repositories are read.
function YourRepos({ orgId, readiness }: { orgId: string; readiness: RepoReadiness | null }) {
  if (!readiness) return null;
  const total = readiness.declared ?? readiness.connected;
  return (
    <section className="card">
      <h2>Your repos</h2>
      <p className="hint" style={{ margin: 0 }}>
        {readiness.read} of {total} {total === 1 ? "repository" : "repositories"} read
        {readiness.declared == null ? " — nobody has said how many make up this product yet" : ""}
      </p>
      {!readiness.all_read && (
        <p style={{ margin: "6px 0 0" }}>
          <Link to={`/orgs/${orgId}/settings`}>Manage in Settings</Link>
        </p>
      )}
    </section>
  );
}

// ADR 0141 §2: a push re-reads the code map and nothing else, so the product's
// understanding can legitimately lag the code. This says so, and offers the only thing
// that fixes it — the click (ADR 0141 §3). Admin-only, matching the route's own 403.
function CodeChangedBanner({
  show,
  isAdmin,
  busy,
  onRerun,
}: {
  show: boolean;
  isAdmin: boolean;
  busy: boolean;
  onRerun: () => void;
}) {
  if (!show) return null;
  return (
    <section className="card product-banner">
      <h2>Code changed since we last understood your product</h2>
      <p className="hint">
        Reading your code again keeps impact checks current; it does not re-read what the product
        <em> is</em>. That happens when someone asks for it.
      </p>
      {isAdmin ? (
        <button className="btn btn-sm btn-primary" disabled={busy} onClick={onRerun}>
          Re-run understanding
        </button>
      ) : (
        <p className="hint" style={{ margin: 0 }}>An admin can re-run this.</p>
      )}
    </section>
  );
}

// ADR 0141 §1's four roles, plus the absence of one. "no label" is stored as the item
// simply not being there — there is no fifth role, and an unlabelled node is not an
// answer about that node.
const PART_ROLES = ["backend", "frontend", "database", "other"] as const;

function nodeKey(repoUrl: string, path: string): string {
  return `${repoLabel(repoUrl)}::${path}`;
}

// A stored `remote_url` may still carry a credential in its userinfo (unit X3). The
// label never shows one, and neither does anything we write back into `parts`.
function cleanRemoteUrl(url: string): string {
  return url.replace(/^([a-zA-Z][\w+.-]*:\/\/)[^/@]*@/, "$1");
}

function parsePartItems(answer: ProfileAnswer | undefined): PartItem[] {
  if (!answer?.value_json) return [];
  try {
    const parsed = JSON.parse(answer.value_json);
    if (!Array.isArray(parsed)) return [];
    return (parsed as PartItem[]).filter((i) => i && typeof i.repo_url === "string");
  } catch {
    // An "I don't know" answer stores a sentinel, not a list — never throw out of a
    // render because of what is in one stored value.
    return [];
  }
}

function parseJsonList(raw: string | null | undefined): string[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

// One node's label: the chip that says what it is, and the select that changes it.
// Review Note 2: an `auto` `parts` answer is the AI's proposal, so its chips say
// "suggested" and completeness does not count them — `produced_by` lives on the answer,
// so this is one flag for the whole tree, not per node.
function PartLabel({
  nodeName,
  role,
  suggested,
  busy,
  onChange,
}: {
  nodeName: string;
  role: string | null;
  suggested: boolean;
  busy: boolean;
  onChange: (role: string) => void;
}) {
  return (
    <span className="parts-label">
      {role && (
        <span className={`badge ${suggested ? "badge-queued" : "badge-succeeded"}`}>
          <span className="badge-dot" />
          {role}
          {suggested ? " · suggested" : ""}
        </span>
      )}
      <select
        className="select"
        aria-label={`Label for ${nodeName}`}
        value={role ?? ""}
        disabled={busy}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">no label</option>
        {PART_ROLES.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
    </span>
  );
}

// ADR 0141 §1: one tree — product → each connected repo → its folders — and the labels
// on it are *labels*. **Nothing here reaches indexing, `scan_root` or `build_map`**
// (Review Note 1): changing a label posts the `parts` answer and nothing else, and the
// whole repository is always read whatever the tree says.
//
// Native `<details>`/`<summary>` throughout, as `tasks/05` Step 4 prefers: expanding is
// a browser behaviour rather than a keydown handler we would have to get right, and the
// selects are ordinary focusable form controls inside the disclosure body.
function ProductPartsTree({
  productName,
  repos,
  onboarding,
  partsAnswer,
  allRead,
  busy,
  onSave,
}: {
  productName: string;
  repos: RepoConnection[];
  onboarding: Record<string, OnboardingChecklist | undefined>;
  partsAnswer: ProfileAnswer | undefined;
  allRead: boolean;
  busy: boolean;
  onSave: (items: PartItem[]) => void;
}) {
  const items = useMemo(() => parsePartItems(partsAnswer), [partsAnswer]);
  const byNode = useMemo(() => {
    const map = new Map<string, PartItem>();
    for (const item of items) map.set(nodeKey(item.repo_url, item.path ?? ""), item);
    return map;
  }, [items]);
  // One flag for the whole tree: an `auto` answer is every label in it still a guess.
  // `produced_by` is stored per answer, and `parts` is one answer row — so a person
  // confirming anywhere in the tree confirms all of it, which the button says plainly
  // rather than pretending to a per-repo granularity the store cannot hold.
  const suggested = partsAnswer?.produced_by === "auto";

  function roleAt(repoUrl: string, path: string): string | null {
    return byNode.get(nodeKey(repoUrl, path))?.role ?? null;
  }

  // A label change *is* answering the `parts` fact (ADR 0141 §1), so it posts the whole
  // value — `parts` is one answer row, not a row per part. "no label" removes the item.
  function setRole(repoUrl: string, path: string, role: string) {
    const key = nodeKey(repoUrl, path);
    const next = items.filter((i) => nodeKey(i.repo_url, i.path ?? "") !== key);
    if (role) {
      const existing = byNode.get(key);
      next.push({ ...(existing ?? {}), repo_url: cleanRemoteUrl(repoUrl), path, role });
    }
    onSave(next);
  }

  if (!allRead) {
    return (
      <section className="card">
        <h2>Your product's parts</h2>
        <p className="hint" style={{ margin: 0 }}>
          The parts tree appears once every repository is read.
        </p>
      </section>
    );
  }

  return (
    <section className="card">
      <h2>Your product's parts</h2>
      <p className="hint">
        What each part is. Labels never change what we read — the whole repository is always read.
      </p>
      {repos.length === 0 ? (
        <p className="hint" style={{ margin: 0 }}>No repository is connected yet.</p>
      ) : (
        <ul className="parts-tree">
          <li>
            <span className="parts-root">{productName}</span>
            <ul>
              {repos.map((repo) => {
                const checklist = onboarding[repo.id];
                const folders: ProductFolder[] = checklist?.steps?.map_built?.folders ?? [];
                const read = checklist?.status === "succeeded" || folders.length > 0;
                const name = repoLabel(repo.remote_url);
                const depthOne = folders.filter((f) => f.depth === 1);
                const repoHasSuggestion =
                  suggested && items.some((i) => repoLabel(i.repo_url) === name);
                return (
                  <li key={repo.id}>
                    <details open>
                      <summary>
                        <span className="parts-name">{name}</span>
                      </summary>
                      <div className="parts-body">
                        <PartLabel
                          nodeName={name}
                          role={roleAt(repo.remote_url, "")}
                          suggested={suggested}
                          busy={busy}
                          onChange={(role) => setRole(repo.remote_url, "", role)}
                        />
                        {repoHasSuggestion && (
                          <p style={{ margin: "6px 0 0" }}>
                            <button className="btn btn-sm" disabled={busy} onClick={() => onSave(items)}>
                              Confirm suggested labels
                            </button>{" "}
                            <span className="hint">
                              Confirms every suggestion in the tree — they are stored as one answer.
                            </span>
                          </p>
                        )}
                        {!read ? (
                          <p className="hint" style={{ margin: "6px 0 0" }}>not read yet</p>
                        ) : (
                          <ul>
                            {depthOne.map((folder) => {
                              const children = folders.filter(
                                (f) => f.depth === 2 && f.path.startsWith(`${folder.path}/`),
                              );
                              const label = (
                                <PartLabel
                                  nodeName={`${name}/${folder.path}`}
                                  role={roleAt(repo.remote_url, folder.path)}
                                  suggested={suggested}
                                  busy={busy}
                                  onChange={(role) => setRole(repo.remote_url, folder.path, role)}
                                />
                              );
                              if (children.length === 0) {
                                return (
                                  <li key={folder.path} className="parts-leaf">
                                    <span className="parts-name">{folder.path}</span>
                                    {label}
                                  </li>
                                );
                              }
                              // Open by default when this folder or anything under it
                              // already carries a label — a label you have to hunt for
                              // behind a disclosure is a label nobody checks.
                              const labelledInside =
                                roleAt(repo.remote_url, folder.path) != null ||
                                children.some((c) => roleAt(repo.remote_url, c.path) != null);
                              return (
                                <li key={folder.path}>
                                  <details open={labelledInside}>
                                    <summary>
                                      <span className="parts-name">{folder.path}</span>
                                    </summary>
                                    <div className="parts-body">
                                      {label}
                                      <ul>
                                        {children.map((child) => (
                                          <li key={child.path} className="parts-leaf">
                                            <span className="parts-name">{child.path}</span>
                                            <PartLabel
                                              nodeName={`${name}/${child.path}`}
                                              role={roleAt(repo.remote_url, child.path)}
                                              suggested={suggested}
                                              busy={busy}
                                              onChange={(role) => setRole(repo.remote_url, child.path, role)}
                                            />
                                          </li>
                                        ))}
                                      </ul>
                                    </div>
                                  </details>
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </div>
                    </details>
                  </li>
                );
              })}
            </ul>
          </li>
        </ul>
      )}
    </section>
  );
}

// ADR 0140 §2: the AI writes the questions, a person answers them. Newest moment first
// — a question about a repository just added is more urgent than one about the product
// as a whole, which in turn beats one about a single repository's first read.
const MOMENT_RANK: Record<string, number> = { new_repo: 0, cross_repo: 1, repo: 2 };

function QuestionCard({
  question,
  repos,
  onAnswer,
}: {
  question: ProductQuestion;
  repos: RepoConnection[];
  onAnswer: (
    id: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ) => Promise<void>;
}) {
  const [choice, setChoice] = useState("");
  const [other, setOther] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const options = parseJsonList(question.options_json);
  const sources = parseJsonList(question.source_repo_ids_json)
    .map((id) => repos.find((r) => r.id === id))
    .filter((r): r is RepoConnection => !!r)
    .map((r) => repoLabel(r.remote_url));

  async function send(body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean }) {
    setBusy(true);
    setError(null);
    try {
      await onAnswer(question.id, body);
    } catch (e) {
      // Review Note 5: a member answering a question that changes workspace settings
      // gets the server's 403 and the question stays open — shown here, not swallowed.
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const answerable = choice === "__other__" ? other.trim().length > 0 : choice.length > 0;

  return (
    <li className="question-card">
      <fieldset className="question-options">
        <legend className="question-text">{question.question}</legend>
        {options.map((option) => (
          <label key={option} className="question-option">
            <input
              type="radio"
              name={`question-${question.id}`}
              checked={choice === option}
              disabled={busy}
              onChange={() => setChoice(option)}
            />{" "}
            {option}
          </label>
        ))}
        <label className="question-option">
          <input
            type="radio"
            name={`question-${question.id}`}
            checked={choice === "__other__"}
            disabled={busy}
            onChange={() => setChoice("__other__")}
          />{" "}
          Other
        </label>
        {choice === "__other__" && (
          <input
            className="input"
            aria-label="Your own answer"
            value={other}
            disabled={busy}
            onChange={(e) => setOther(e.target.value)}
          />
        )}
      </fieldset>
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        <button
          className="btn btn-sm btn-primary"
          disabled={busy || !answerable}
          onClick={() => send(choice === "__other__" ? { text: other.trim() } : { option: choice })}
        >
          Save
        </button>
        <button className="link-button" disabled={busy} onClick={() => send({ unknown: true })}>
          I don't know
        </button>
        <span className="hint">·</span>
        <button className="link-button" disabled={busy} onClick={() => send({ dismiss: true })}>
          Dismiss
        </button>
      </div>
      {sources.length > 0 && (
        <p className="hint" style={{ margin: "4px 0 0" }}>from: {sources.join(", ")}</p>
      )}
    </li>
  );
}

function ProductQuestions({
  questions,
  repos,
  allRead,
  onAnswer,
}: {
  questions: ProductQuestion[] | null;
  repos: RepoConnection[];
  allRead: boolean;
  onAnswer: (
    id: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ) => Promise<void>;
}) {
  const ordered = useMemo(
    () =>
      [...(questions ?? [])].sort((a, b) => {
        const rank = (MOMENT_RANK[a.moment] ?? 9) - (MOMENT_RANK[b.moment] ?? 9);
        return rank !== 0 ? rank : a.created_at.localeCompare(b.created_at);
      }),
    [questions],
  );

  return (
    <section className="card" id="product-questions">
      <h2>Questions for you</h2>
      {!allRead ? (
        <p className="hint" style={{ margin: 0 }}>Questions start once every repository is read.</p>
      ) : questions === null ? (
        <Loading />
      ) : ordered.length === 0 ? (
        <p className="hint" style={{ margin: 0 }}>No open questions.</p>
      ) : (
        <ul className="question-list">
          {ordered.map((q) => (
            <QuestionCard key={q.id} question={q} repos={repos} onAnswer={onAnswer} />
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
  onAnswerQuestions,
  onAskForSignoff,
}: {
  journey: UnderstandingJourney;
  orgId: string;
  isAdmin: boolean;
  busy: boolean;
  onAction: (kind: string, repoId?: string) => void;
  onAnswerQuestions: () => void;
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
    // unit U3 (ADR 0140 §5): *Answer questions* is the one action here now — it scrolls
    // to the queue below rather than opening anything. `review_answers` is the same
    // gesture under its pre-U3 name, kept so an older derivation still lands somewhere.
    if (nextAction.kind === "answer_questions" || nextAction.kind === "review_answers") {
      return (
        <button className="btn btn-sm btn-primary" onClick={onAnswerQuestions}>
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
//
// unit U3 (VD14): the *Parts of your product* block list is gone from Product — the
// parts a person cares about are the tree above, and the imported block roster said the
// same thing a second, differently-shaped way. **The seams list stays**: connections
// between parts are not in the tree and have no other home on this page.
function ConnectionsBetweenParts({ seams }: { seams: ProductSeam[] }) {
  if (seams.length === 0) return null;
  return (
    <section className="card">
      <h2>Connections between parts</h2>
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
  // unit U3 (`tasks/05` Steps 2/3): the whole runtime config, not just the install id —
  // `repos` readiness and the two banner fields ride on the same payload (VD2/VD14), and
  // the SPA never recomputes any of them.
  const [runtimeConfig, setRuntimeConfig] = useState<RuntimeConfig | null>(null);
  const [onboarding, setOnboarding] = useState<Record<string, OnboardingChecklist | undefined>>({});
  const [completeness, setCompleteness] = useState<ProfileCompleteness | null>(null);
  const [answers, setAnswers] = useState<ProfileAnswer[]>([]);
  const [baseline, setBaseline] = useState<BaselineSectionRow[] | null>(null);
  const [baselineError, setBaselineError] = useState<unknown>(null);
  const [approvals, setApprovals] = useState<Approval[] | null>(null);
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  const [blocks, setBlocks] = useState<ProductBlock[]>([]);
  const [seams, setSeams] = useState<ProductSeam[]>([]);
  // unit U3 (VD9): the open-question queue. `null` = not read yet, so the card can say
  // "loading" rather than claiming there are none.
  const [questions, setQuestions] = useState<ProductQuestion[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const questionsRef = useRef<HTMLDivElement | null>(null);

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
  // journey reads — one place the page can go stale from, never two. unit U3 dropped the
  // block-realization read with the block list it was the only reader of (VD14).
  const reloadRoster = useCallback(async (pid: string) => {
    await Promise.all([
      fetchProductBlocks(pid).then(setBlocks).catch(() => undefined),
      fetchProductSeams(pid).then(setSeams).catch(() => undefined),
    ]);
  }, []);

  // unit U3 (`tasks/05` Step 5): the questions and the readiness/banner payload reload
  // with everything else, so answering the last question can advance the strip in the
  // same breath rather than on the next visit.
  const reloadJourney = useCallback(
    async (pid: string) => {
      await Promise.all([
        reloadProfile(pid),
        fetchProductBaseline(pid).then(setBaseline).catch(setBaselineError),
        fetchApprovals().then(setApprovals).catch(() => setApprovals([])),
        reloadRoster(pid),
        fetchProductQuestions(pid).then(setQuestions).catch(() => setQuestions([])),
        fetchRuntimeConfig(orgId).then(setRuntimeConfig).catch(() => undefined),
      ]);
    },
    [orgId, reloadProfile, reloadRoster],
  );

  useEffect(() => {
    let cancelled = false;
    setProductId(null);
    setBaseline(null);
    setApprovals(null);
    setQuestions(null);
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

  // unit U3 (ADR 0140 §5, VD6): the *Confirmed* stage now also needs every clarifying
  // question closed. `understanding.ts` has taken `openQuestionCount` since `tasks/03`;
  // this is the first caller that passes a real one instead of its 0 default.
  const journey = useMemo(
    () =>
      deriveUnderstandingStage({
        repos,
        orgInstallationId: runtimeConfig?.github_installation_id ?? null,
        onboarding,
        completeness,
        answers,
        baseline,
        approvals,
        nameFor,
        openQuestionCount: questions?.length ?? 0,
      }),
    [repos, runtimeConfig, onboarding, completeness, answers, baseline, approvals, nameFor, questions],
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
  // (non-`auto`) answer. Mirrors the server's own check
  // (`product_import.py::_repositories_answer`), never re-derives it differently.
  //
  // unit U3 (ADR 0140 §1, VD5): that field is `parts` now, not `repositories` — the
  // server's check moved with migration `0055` and this one has to move with it, or the
  // Import panel never appears again for a v3 profile.
  const partsAnswer = answers.find((a) => a.field_key === "parts");
  const repositoriesAnswered = !!partsAnswer && partsAnswer.produced_by !== "auto";

  // unit U3 (`tasks/05` Step 4): one label change is one `parts` answer, posted with
  // `produced_by: "interview"` by `postProfileAnswer`. **No job is enqueued** — labels
  // never trigger a read (ADR 0141 §1, Review Note 1).
  async function handleSaveParts(items: PartItem[]) {
    if (!profile) return;
    setBusy(true);
    setActionError(null);
    try {
      await postProfileAnswer({ product_profile_id: profile.id, field_key: "parts", value: items });
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U3 (`tasks/05` Step 5, VD8): answer, "I don't know", or dismiss — all one
  // route. Throws on failure so the card that made the call shows the error itself (a
  // member's 403 on a settings-changing question, Review Note 5).
  async function handleAnswerQuestion(
    questionId: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ) {
    if (!productId) return;
    await answerProductQuestion(productId, questionId, body);
    await reloadJourney(productId);
  }

  // ADR 0141 §3: the click. Enqueues the cross-repo pass + derivation; admin-only on the
  // server, so a member never sees the button that calls this.
  async function handleRerunUnderstanding() {
    if (!productId) return;
    setBusy(true);
    setActionError(null);
    try {
      await startUnderstanding(productId);
      await reloadJourney(productId);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Product"
        description="What the platform has learned about your product, and what still needs a person."
      />

      {actionError ? <ErrorState error={actionError} /> : null}
      {/* VD14's order, exactly: strip → your repos → the code-changed banner → the parts
          tree → questions → architecture → import → connections → vision. */}
      <StageStrip
        journey={journey}
        orgId={orgId}
        isAdmin={isAdmin}
        busy={busy}
        onAction={handleAction}
        onAnswerQuestions={() => questionsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
        onAskForSignoff={handleAskAllSignoffs}
      />
      <YourRepos orgId={orgId} readiness={runtimeConfig?.repos ?? null} />
      <CodeChangedBanner
        show={!!runtimeConfig?.code_changed_since_understood}
        isAdmin={isAdmin}
        busy={busy}
        onRerun={handleRerunUnderstanding}
      />
      <ProductPartsTree
        productName={profile?.name ?? "Your product"}
        repos={repos}
        onboarding={onboarding}
        partsAnswer={partsAnswer}
        allRead={!!runtimeConfig?.repos?.all_read}
        busy={busy}
        onSave={handleSaveParts}
      />
      <div ref={questionsRef}>
        <ProductQuestions
          questions={questions}
          repos={repos}
          allRead={!!runtimeConfig?.repos?.all_read}
          onAnswer={handleAnswerQuestion}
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
      <ConnectionsBetweenParts seams={seams} />
      <BenchmarkPanel orgId={orgId} />
      <ProductVisionLinks orgId={orgId} repos={repos} />
    </div>
  );
}
