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
import { useCallback, useEffect, useMemo, useRef, useState, type MutableRefObject } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, CircleDashed, CircleDot, Lock } from "lucide-react";
import { Tree, type NodeRendererProps, type RowRendererProps, type TreeApi } from "react-arborist";
import {
  answerProductQuestion,
  approveApproval,
  ApiError,
  createProductNote,
  ensureOrgProductProfile,
  fetchApprovals,
  fetchCriticalClarificationProposals,
  fetchJob,
  fetchOnboarding,
  fetchOntology,
  fetchOrgMembers,
  fetchProductBaseline,
  fetchProductBaselineSection,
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
  rejectApproval,
  renameProduct,
  startGithubInstall,
  startOnboarding,
  startUnderstanding,
  withdrawProductNote,
  type BaselineSectionDetail,
  type BaselineSectionRow,
  type ImportConflictRow,
  type ProductBlock,
  type ProductSeam,
} from "../api";
import { ARC42_SECTION_LABEL, optionLabel, personaLabel, SECTION_RATIFICATION } from "../copy";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { formatDateTime } from "../format";
import { useIdentity } from "../identity";
import { memberName, membersById } from "../members";
import type {
  Approval,
  CriticalClarificationProposal,
  OnboardingChecklist,
  Ontology,
  OntologyField,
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
import {
  autoProposalKeys,
  deriveUnderstandingStage,
  openSectionGates,
  type NextAction,
  type Stage,
  type StageKey,
  type UnderstandingJourney,
} from "./understanding";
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
// D4 (Step 0 decision 3, ADR 0144 §3): a derived section's text is read-only here — no
// route, no client function, and no edit control. `fetchProductBaselineSection` already
// exists for the sign-off card (unit S7); this just calls it lazily, on open, instead of
// only at signing time. Never offers a write — that is exactly what ADR 0144 §1 refuses.
function SectionTextPanel({ productId, arc42Section }: { productId: string; arc42Section: string }) {
  const [detail, setDetail] = useState<BaselineSectionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchProductBaselineSection(productId, arc42Section)
      .then(setDetail)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [productId, arc42Section]);

  if (loading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  return (
    <pre className="hint" style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontFamily: "inherit" }}>
      {detail?.text}
    </pre>
  );
}

// unit U5 (ADR 0145 §2, VD6): notes only ever reach these three drafted sections —
// each has clarifications in its input document (`product_import.py::_load_product_inputs`).
// §05 and §11 draft from documents that carry no clarifications, so they get a
// sentence instead of a box (Review Note 6 of ADR 0145's own review, closed decision —
// never a box on any other section, never in `VisionSections.tsx`).
const NOTE_SECTIONS = new Set(["01", "03", "12"]);
const SECTION_NOTE_HINT: Record<string, string> = {
  "05": "Changes when you re-label parts in step 2.",
  "11": "Changes when a repository gains an incident write-up.",
};

// unit U5 (ADR 0145 §2, VD5/VD7): one section's active notes plus the box that
// writes a new one. Local busy/error state, like `ApprovalCard` — a rejected save
// on one section's note must not blank the whole architecture description.
function NoteBox({
  productId,
  section,
  notes,
  nameFor,
  onChanged,
}: {
  productId: string;
  section: string;
  notes: ProductQuestion[];
  nameFor: (userId: string) => string;
  onChanged: () => Promise<void>;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function handleSave() {
    const trimmed = text.trim();
    if (!trimmed) return;
    setBusy(true);
    setError(null);
    try {
      await createProductNote(productId, section, trimmed);
      setText("");
      await onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleWithdraw(noteId: string) {
    setBusy(true);
    setError(null);
    try {
      await withdrawProductNote(productId, noteId);
      await onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="note-box" style={{ margin: "6px 0 0" }}>
      {notes.map((n) => (
        <p key={n.id} className="hint" style={{ margin: "2px 0" }}>
          {n.answer_text}
          {" — "}
          {n.answered_by ? nameFor(n.answered_by) : "someone"}
          {n.answered_at ? `, ${formatDateTime(n.answered_at)}` : ""}{" "}
          <button className="btn btn-sm" disabled={busy} onClick={() => handleWithdraw(n.id)}>
            Withdraw
          </button>
        </p>
      ))}
      <label className="hint" htmlFor={`note-text-${section}`} style={{ display: "block" }}>
        Suggest a change
      </label>
      <textarea
        id={`note-text-${section}`}
        className="input"
        rows={2}
        maxLength={2000}
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={busy}
      />
      <div className="hint">{text.length}/2000</div>
      <button className="btn btn-sm" disabled={busy || !text.trim()} onClick={handleSave}>
        Save note
      </button>
      {error ? <ErrorState error={error} /> : null}
    </div>
  );
}

function ArchitectureDescription({
  rows,
  error,
  openGates,
  nameFor,
  busy,
  onAsk,
  productId,
  openSection,
  onToggleSection,
  notesBySection,
  onNotesChanged,
}: {
  rows: BaselineSectionRow[] | null;
  error: unknown;
  openGates: Map<string, Approval>;
  nameFor: (userId: string) => string;
  busy: boolean;
  onAsk: (sectionId: string, persona: string) => void;
  productId: string | null;
  openSection: string | null;
  onToggleSection: (section: string | null) => void;
  notesBySection: Map<string, ProductQuestion[]>;
  onNotesChanged: () => Promise<void>;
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
              <button
                className="btn btn-sm"
                style={{ margin: "4px 0 0 6px" }}
                onClick={() => onToggleSection(openSection === s.arc42_section ? null : s.arc42_section)}
              >
                {openSection === s.arc42_section ? "Hide" : "Read"}
              </button>
              {sectionAction(s)}
              {openSection === s.arc42_section && productId && (
                <SectionTextPanel productId={productId} arc42Section={s.arc42_section} />
              )}
              {NOTE_SECTIONS.has(s.arc42_section) && productId ? (
                <NoteBox
                  productId={productId}
                  section={s.arc42_section}
                  notes={notesBySection.get(s.arc42_section) ?? []}
                  nameFor={nameFor}
                  onChanged={onNotesChanged}
                />
              ) : SECTION_NOTE_HINT[s.arc42_section] ? (
                <p className="hint" style={{ margin: "4px 0 0" }}>{SECTION_NOTE_HINT[s.arc42_section]}</p>
              ) : null}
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

// unit U5 (ADR 0145 §3, VD11): one section's inline sign-off decision — the same
// `approve`/`reject` calls the Inbox uses, through the existing routes, never a new
// approval type. Local state so a stale-on-arrival refusal (ADR 0047) or a send-back
// on one section never disturbs another's row (Review Note 5/1).
function SectionSignoffRow({
  row,
  gate,
  isAdmin,
  currentUserId,
  nameFor,
  hasNotes,
  busy,
  rerun,
  onAsk,
  onReadIt,
  onReloaded,
}: {
  row: BaselineSectionRow;
  gate: Approval | undefined;
  isAdmin: boolean;
  currentUserId: string | null;
  nameFor: (userId: string) => string;
  hasNotes: boolean;
  busy: boolean;
  rerun: JSX.Element;
  onAsk: (sectionId: string, persona: string) => void;
  onReadIt: (section: string) => void;
  onReloaded: () => Promise<void>;
}) {
  const [reason, setReason] = useState("");
  const [rowBusy, setRowBusy] = useState(false);
  const [error, setError] = useState<{ message: string; stale: boolean } | null>(null);
  const [resolution, setResolution] = useState<{ kind: "approved" } | { kind: "rejected"; hadNotes: boolean } | null>(
    null,
  );

  const slot = SECTION_OWNERSHIP.find((s) => s.key === row.arc42_section);
  const label = ARC42_SECTION_LABEL[row.arc42_section] ?? `Section ${row.arc42_section}`;
  // unit S7/D4 (ADR 0074): self-service for every persona except `sre_ops` — the
  // server's own `_require_section_ratification_approver` — so the client hint that
  // hides the buttons only applies to that one persona, and only for someone who is
  // neither the assignee nor an org admin.
  const waitingOnSomeoneElse =
    !!gate && gate.persona === "sre_ops" && !!gate.assigned_to && gate.assigned_to !== currentUserId && !isAdmin;

  async function handleApprove() {
    if (!gate) return;
    setRowBusy(true);
    setError(null);
    try {
      await approveApproval(gate.id);
      setResolution({ kind: "approved" });
      await onReloaded();
    } catch (e) {
      const stale = e instanceof ApiError && e.status === 409;
      setError({ message: e instanceof Error ? e.message : String(e), stale });
    } finally {
      setRowBusy(false);
    }
  }

  async function handleReject() {
    if (!gate || !reason.trim()) return;
    setRowBusy(true);
    setError(null);
    const hadNotes = hasNotes;
    try {
      await rejectApproval(gate.id, reason.trim());
      setReason("");
      setResolution({ kind: "rejected", hadNotes });
      await onReloaded();
    } catch (e) {
      setError({ message: e instanceof Error ? e.message : String(e), stale: false });
    } finally {
      setRowBusy(false);
    }
  }

  function handleAskAgain() {
    setError(null);
    onAsk(row.id, slot?.persona ?? "");
  }

  return (
    <li key={row.id}>
      {label}{" "}
      <button className="btn btn-sm" onClick={() => onReadIt(row.arc42_section)}>
        Read it
      </button>
      {gate ? (
        waitingOnSomeoneElse ? (
          <p className="hint" style={{ margin: "4px 0 0" }}>
            Waiting for sign-off by {gate.assigned_to ? nameFor(gate.assigned_to) : "nobody yet"}
          </p>
        ) : (
          <div style={{ margin: "4px 0 0" }}>
            <button
              className="btn btn-sm btn-primary"
              disabled={rowBusy || busy}
              onClick={handleApprove}
            >
              Sign it off
            </button>{" "}
            <input
              className="input"
              style={{ display: "inline-block", width: "auto" }}
              placeholder="Reason (required to send back)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              disabled={rowBusy || busy}
            />{" "}
            <button
              className="btn btn-sm"
              disabled={rowBusy || busy || !reason.trim()}
              onClick={handleReject}
            >
              Send back
            </button>
          </div>
        )
      ) : row.status === "ratified" && !row.has_stale_ratification ? null : slot ? (
        <button className="btn btn-sm" style={{ margin: "4px 0 0" }} disabled={busy} onClick={() => onAsk(row.id, slot.persona)}>
          {row.has_stale_ratification ? "Re-sign" : "Ask for sign-off"}
        </button>
      ) : null}
      {resolution?.kind === "approved" && (
        <p className="hint" style={{ margin: "4px 0 0" }}>Signed off.</p>
      )}
      {resolution?.kind === "rejected" && (
        <div style={{ margin: "4px 0 0" }}>
          <p className="hint">
            {resolution.hadNotes
              ? "Sent back. Your note on this section was withdrawn — redraft to get a version without it."
              : "Sent back."}
          </p>
          {resolution.hadNotes && rerun}
        </div>
      )}
      {error && (
        <div className="error-banner" style={{ margin: "4px 0 0" }}>
          {error.message}
          {error.stale && (
            <>
              {" "}
              <button className="btn btn-sm" onClick={handleAskAgain}>Ask again</button>
            </>
          )}
        </div>
      )}
    </li>
  );
}

// unit U5 (ADR 0145 §3, VD11): step 5's inline decisions, one row per drafted
// section — including a section with no open gate, which keeps today's *Ask for
// sign-off* (VD11's own wording). `Approvals.tsx`'s Inbox card is not reused and
// not edited; this calls the same `approve`/`reject` routes directly.
function SectionSignoffList({
  rows,
  openGates,
  isAdmin,
  currentUserId,
  nameFor,
  notesBySection,
  busy,
  rerun,
  onAsk,
  onReadIt,
  onReloaded,
}: {
  rows: BaselineSectionRow[] | null;
  openGates: Map<string, Approval>;
  isAdmin: boolean;
  currentUserId: string | null;
  nameFor: (userId: string) => string;
  notesBySection: Map<string, ProductQuestion[]>;
  busy: boolean;
  rerun: JSX.Element;
  onAsk: (sectionId: string, persona: string) => void;
  onReadIt: (section: string) => void;
  onReloaded: () => Promise<void>;
}) {
  if (!rows || rows.length === 0) {
    return <p className="hint">Nothing drafted yet — sign-off opens once a section exists.</p>;
  }
  return (
    <ul className="onboarding-checklist">
      {rows.map((row) => (
        <SectionSignoffRow
          key={row.id}
          row={row}
          gate={openGates.get(row.id)}
          isAdmin={isAdmin}
          currentUserId={currentUserId}
          nameFor={nameFor}
          hasNotes={(notesBySection.get(row.arc42_section)?.length ?? 0) > 0}
          busy={busy}
          rerun={rerun}
          onAsk={onAsk}
          onReadIt={onReadIt}
          onReloaded={onReloaded}
        />
      ))}
    </ul>
  );
}

// unit U1, narrowed by ADR 0138 (`tasks/05` Step 7): **one** link, whatever the repo
// count. Every per-repo link opened the same product-wide page — the route resolves the
// org's product and ignores which repo id got it there — so N links were N copies of one
// page. The repo id is still in the path because the route keeps it; it is picked from
// any connected repo and deliberately not shown, because the page it opens does not
// belong to that repo.
function ProductVisionLinks({
  orgId,
  repos,
  error,
}: {
  orgId: string;
  repos: RepoConnection[];
  error: unknown;
}) {
  return (
    <section className="card">
      <h2>Product vision</h2>
      {error ? (
        <ErrorState error={error} />
      ) : repos.length === 0 ? (
        <p className="hint">
          Connect a repo in <Link to={`/orgs/${orgId}/settings`}>Settings → Connected repos</Link> to see
          its product vision.
        </p>
      ) : (
        <p style={{ margin: 0 }}>
          <Link to={`/orgs/${orgId}/repos/${repos[0].id}/vision-sections`}>
            Product vision — all twelve arc42 sections, read or author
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
//
// D1 (2026-09-17): a failed `GET .../runtime-config` used to take this card off the page
// entirely, which reads as "there is nothing to say about your repos". Every panel on
// this page that can render empty can now also render broken, told apart in the panel
// that owns the read — the shape `ArchitectureDescription` already used.
function YourRepos({
  orgId,
  readiness,
  error,
}: {
  orgId: string;
  readiness: RepoReadiness | null;
  error: unknown;
}) {
  if (error) {
    return (
      <section className="card">
        <h2>Your repos</h2>
        <ErrorState error={error} />
      </section>
    );
  }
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
// unit U4 (ADR 0142 §6, VD11): what the button says while its job is live — the poll
// in Product.tsx drives `jobStatus` through queued/running to a terminal state.
// ADR 0157 §5: the label is the action, never the outcome. It used to return "Done" on
// `succeeded` and hold it until the page unmounted — a terminal-state word, on a button that
// starts a job, on the one step a person was trying to finish. `Queued…`/`Running…` stay:
// they describe this button's own live job and are what it reads while disabled. A terminal
// status belongs in `rerunStatusLine` below, not on the control.
function rerunButtonLabel(jobStatus: string | null): string {
  if (jobStatus === "queued") return "Queued…";
  if (jobStatus === "running") return "Running…";
  return "Re-run understanding";
}

function rerunStatusLine(jobStatus: string | null): string | null {
  if (jobStatus === "succeeded") return "Last run finished.";
  // The job's own `error` still surfaces through the page-level `actionError` banner.
  if (jobStatus === "failed") return "The last run failed.";
  return null;
}

// D11 (2026-09-17, decided in the 2026-09-17 Step 0 entry): this banner used to be the
// *only* control that could start an understanding run, and it renders on
// `code_changed_since_understood` — a flag computed from code, never from answers. So a
// person could answer every question and find no control that applied them. **The
// Questions card owns the control now, unconditionally for an admin**, and this banner
// keeps only what is its own: the statement that code moved on. One owner, so the two can
// never render two buttons doing the same thing.
function CodeChangedBanner({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <section className="card product-banner">
      <h2>Code changed since we last understood your product</h2>
      <p className="hint" style={{ margin: 0 }}>
        Reading your code again keeps impact checks current; it does not re-read what the product
        <em> is</em>. That happens when someone asks for it — <em>Re-run understanding</em>, under
        Questions for you below.
      </p>
    </section>
  );
}

// D11/D13: the one control that applies a person's answers, and the sentence that says
// what it uses. Admin-only, matching the route's own 403 (`POST
// /api/products/{id}/understanding`).
function RerunUnderstanding({
  isAdmin,
  busy,
  jobStatus,
  onRerun,
}: {
  isAdmin: boolean;
  busy: boolean;
  jobStatus: string | null;
  onRerun: () => void;
}) {
  if (!isAdmin) {
    return <p className="hint" style={{ margin: "8px 0 0" }}>An admin can re-run this.</p>;
  }
  const jobLive = jobStatus === "queued" || jobStatus === "running";
  const status = rerunStatusLine(jobStatus);
  return (
    <div style={{ marginTop: 8 }}>
      <button className="btn btn-sm btn-primary" disabled={busy || jobLive} onClick={onRerun}>
        {rerunButtonLabel(jobStatus)}
      </button>
      {status && (
        <p className="hint" style={{ margin: "4px 0 0" }} role="status">
          {status}
        </p>
      )}
      <p className="hint" style={{ margin: "4px 0 0" }}>
        Uses your answers and the current code to work out what your product is, and writes new
        questions if any are left.
      </p>
    </div>
  );
}

// ADR 0141 §1's eight roles (widened from four by the 2026-09-18 amendment), plus the
// absence of one. "no label" is stored as the item simply not being there — there is no
// ninth role, and an unlabelled node is not an answer about that node.
const PART_ROLES = [
  "backend",
  "frontend",
  "database",
  "deploy",
  "docs",
  "tests",
  "config",
  "other",
] as const;

function nodeKey(repoUrl: string, path: string): string {
  return `${repoLabel(repoUrl)}::${path}`;
}

// unit U4 (ADR 0142 §2, VD5): whether one item counts as still a suggestion. Absent
// `produced_by` reads as `auto` — pre-U4 items and the AI's own proposals never set it.
function isAutoItem(item: PartItem | undefined): boolean {
  return !!item && item.produced_by !== "human";
}

// A stored `remote_url` may still carry a credential in its userinfo (unit X3). The
// label never shows one, and neither does anything we write back into `parts`.
function cleanRemoteUrl(url: string): string {
  return url.replace(/^([a-zA-Z][\w+.-]*:\/\/)[^/@]*@/, "$1");
}

// ADR 0157 §3: one stored answer's value, as stored — JSON-encoded (ADR 0071 §5). Same
// never-throw-out-of-a-render rule as `parsePartItems` below; a value we cannot parse falls
// back to the raw string rather than hiding the proposal that is blocking the step.
function parseAnswerValue(answer: ProfileAnswer | undefined): unknown {
  if (!answer?.value_json) return null;
  try {
    return JSON.parse(answer.value_json);
  } catch {
    return answer.value_json;
  }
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

// One node's label: the chip that says what it is, the select that changes it, and
// (unit U4, VD5) its own Confirm when the item is still `auto` — confirming one node no
// longer confirms the whole tree (Review Note 2 is now about the POST shape, not the
// confirm granularity).
function PartLabel({
  nodeName,
  role,
  auto,
  busy,
  onChange,
  onConfirm,
}: {
  nodeName: string;
  role: string | null;
  auto: boolean;
  busy: boolean;
  onChange: (role: string) => void;
  onConfirm: () => void;
}) {
  return (
    <span className="parts-label">
      {/* P1: the select already carries the value — the chip would just repeat it, so it
          shows only for `auto`, where "suggested" is information the select doesn't carry. */}
      {role && auto && (
        <span className="badge badge-queued">
          <span className="badge-dot" />
          {role} · suggested
        </span>
      )}
      <select
        className="select"
        aria-label={`Label for ${nodeName}`}
        value={role ?? ""}
        disabled={busy}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{role ? "Remove label" : "no label"}</option>
        {PART_ROLES.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      {role && auto && (
        <button
          className="btn btn-sm"
          aria-label={`Confirm ${nodeName}`}
          disabled={busy}
          onClick={onConfirm}
        >
          Confirm
        </button>
      )}
    </span>
  );
}

// unit U4 (ADR 0142 §5, VD8/VD9): the node shape `react-arborist` renders. One
// top-level entry per connected repo (the product itself stays a static label above
// the tree, as it always rendered — an inert header, not something to expand or
// collapse). Folders nest by splitting `path` on "/" — never by `depth === 1` /
// `depth === 2` (Review Note 4's sibling defect: the report is three levels deep now,
// and this component must not re-impose a cap of its own). A repo with nothing to show
// (not read / folders absent / folders `[]`) gets one synthesized "message" leaf
// instead of a folder subtree — VD6's three states, told apart from the *raw* checklist,
// never from a `?? []` that would erase the absent/empty distinction (Review Note 5).
type PartsNodeKind = "repo" | "folder" | "message";

interface PartsTreeNode {
  id: string;
  kind: PartsNodeKind;
  name: string;
  repoUrl: string;
  path: string;
  folderCount?: number;
  levelCount?: number;
  truncated?: boolean;
  totalFolders?: number;
  message?: string;
  reReadLink?: boolean;
  children?: PartsTreeNode[];
}

function buildFolderNodes(repoUrl: string, folders: ProductFolder[]): PartsTreeNode[] {
  const byPath = new Map<string, PartsTreeNode>();
  for (const folder of folders) {
    if (byPath.has(folder.path)) continue;
    byPath.set(folder.path, {
      id: nodeKey(repoUrl, folder.path),
      kind: "folder",
      name: folder.path.split("/").pop() ?? folder.path,
      repoUrl,
      path: folder.path,
    });
  }
  const roots: PartsTreeNode[] = [];
  for (const folder of folders) {
    const node = byPath.get(folder.path);
    if (!node) continue;
    const slash = folder.path.lastIndexOf("/");
    const parent = slash === -1 ? null : byPath.get(folder.path.slice(0, slash));
    if (parent) (parent.children ??= []).push(node);
    else roots.push(node);
  }
  return roots;
}

// D6: the tree's filter rule, named once — the zero-result message and react-arborist's
// own `searchMatch` have to agree, or the tree can be empty while the page says it isn't.
function folderMatches(node: PartsTreeNode, term: string): boolean {
  return node.kind === "folder" && node.path.toLowerCase().includes(term.toLowerCase());
}

function countMatches(nodes: PartsTreeNode[] | undefined, term: string): number {
  if (!nodes) return 0;
  return nodes.reduce((n, node) => n + (folderMatches(node, term) ? 1 : 0) + countMatches(node.children, term), 0);
}

function countTreeNodes(nodes: PartsTreeNode[] | undefined): number {
  if (!nodes) return 0;
  return nodes.reduce((sum, n) => sum + 1 + countTreeNodes(n.children), 0);
}

// P3: the user's exact confusion — a labelled folder gives no sign that a folder below
// it can carry its own (narrower) label. This only checks presence, never picks a
// winner between an ancestor and a descendant label — that precedence is a product
// decision nobody has made (Step 0 of the review), not something to invent here.
function hasLabelledDescendant(node: PartsTreeNode, byNode: Map<string, PartItem>): boolean {
  if (!node.children) return false;
  return node.children.some(
    (child) =>
      (child.kind === "folder" && !!byNode.get(nodeKey(child.repoUrl, child.path))?.role) ||
      hasLabelledDescendant(child, byNode),
  );
}

// One row: the chevron (internal nodes only), the name, the per-repo "N folders · D
// levels" header and truncation note (repo nodes only), and the label + per-node
// Confirm (repo and folder nodes — a message leaf carries neither).
function PartsTreeRow({
  node,
  style,
  orgId,
  byNode,
  savingKey,
  onLabelChange,
  onConfirm,
}: NodeRendererProps<PartsTreeNode> & {
  orgId: string;
  byNode: Map<string, PartItem>;
  // D8: the node currently being saved, not a tree-wide flag — saving one label used to
  // disable every control on every row.
  savingKey: string | null;
  onLabelChange: (repoUrl: string, path: string, role: string) => void;
  onConfirm: (repoUrl: string, path: string) => void;
}) {
  const data = node.data;

  if (data.kind === "message") {
    return (
      <div style={style} className="parts-row">
        <span className="parts-chevron-spacer" />
        <span className="hint">
          {data.message}
          {data.reReadLink && (
            <>
              {" "}
              <Link to={`/orgs/${orgId}/settings`}>Re-read this repository</Link>
            </>
          )}
        </span>
      </div>
    );
  }

  const key = nodeKey(data.repoUrl, data.path);
  const item = byNode.get(key);
  const busy = savingKey === key;
  const nodeName = data.kind === "repo" ? data.name : `${repoLabel(data.repoUrl)}/${data.path}`;

  return (
    <div style={style} className="parts-row">
      {node.isInternal ? (
        <button
          type="button"
          className="parts-chevron"
          aria-label={node.isOpen ? `Collapse ${nodeName}` : `Expand ${nodeName}`}
          onClick={() => node.toggle()}
        >
          {node.isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
      ) : (
        <span className="parts-chevron-spacer" />
      )}
      <span className={data.kind === "repo" ? "parts-name parts-root-name" : "parts-name"}>
        {data.name}
      </span>
      {data.kind === "repo" && data.folderCount != null && (
        <span className="hint parts-folder-count">
          {data.folderCount} {data.folderCount === 1 ? "folder" : "folders"} · {data.levelCount}{" "}
          {data.levelCount === 1 ? "level" : "levels"}
          {data.truncated ? ` · showing the first ${data.folderCount} of ${data.totalFolders} folders` : ""}
        </span>
      )}
      {!!item?.role && hasLabelledDescendant(data, byNode) && (
        <span
          className="hint parts-ancestor-hint"
          title="Folders below can carry their own label — that label is what applies to them."
          aria-label="Folders below can carry their own label"
        >
          ⓘ
        </span>
      )}
      <PartLabel
        nodeName={nodeName}
        role={item?.role ?? null}
        auto={isAutoItem(item)}
        busy={busy}
        onChange={(role) => onLabelChange(data.repoUrl, data.path, role)}
        onConfirm={() => onConfirm(data.repoUrl, data.path)}
      />
    </div>
  );
}

// unit U4 (VD8): react-arborist's own row is the actually-focused, tabIndex(-1) DOM
// node — an ANCESTOR of the `<select>`/Confirm button our own `NodeRenderer` returns,
// not a sibling. Its container intercepts a bare Tab there and jumps focus straight
// past the whole tree (`getFocusable` explicitly excludes everything inside it) —
// fine for a tree with no inline controls, but VD8 promises the per-row `<select>`
// "stays an ordinary focusable form control", and U3 tasks/05 criterion 9's
// Tab-to-select sequence must not regress. Stopping the bubble *here*, on the row
// itself rather than on our nested content, lets the browser's default Tab order run
// inside the row instead of being hijacked.
function PartsTreeRowWrapper<T>({ node, innerRef, attrs, children }: RowRendererProps<T>) {
  return (
    <div
      {...attrs}
      ref={innerRef}
      onFocus={(e) => e.stopPropagation()}
      onClick={node.handleClick}
      onKeyDown={(e) => {
        if (e.key === "Tab") e.stopPropagation();
      }}
    >
      {children}
    </div>
  );
}

// ADR 0141 §1: the tree's labels are *labels*. **Nothing here reaches indexing,
// `scan_root` or `build_map`** (Review Note 1/3): changing a label posts the `parts`
// answer and nothing else, and the whole repository is always read whatever the tree
// says. unit U4 (VD7): the caller no longer gates this component on `all_read` — it
// renders for whatever repos are already read; the questions section keeps that gate.
function ProductPartsTree({
  orgId,
  productName,
  repos,
  reposError,
  onboarding,
  onboardingErrors,
  partsAnswer,
  onSave,
  onSkipTree,
}: {
  orgId: string;
  productName: string;
  repos: RepoConnection[];
  reposError: unknown;
  onboarding: Record<string, OnboardingChecklist | undefined>;
  onboardingErrors: Record<string, unknown>;
  partsAnswer: ProfileAnswer | undefined;
  onSave: (items: PartItem[]) => Promise<void>;
  /** unit U5 (VD13, Review Note 9): moves focus past the tree to step 3's row — never
   * just a scroll, so a keyboard user's focus doesn't stay stranded inside the tree. */
  onSkipTree: () => void;
}) {
  const [filter, setFilter] = useState("");
  // D8: a save's outcome belongs in this card — `actionError` renders under the page
  // header, four cards above a box that scrolls on its own, so a 403 or 422 on a label
  // change was simply never seen.
  const [saveError, setSaveError] = useState<unknown>(null);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const treeRef = useRef<TreeApi<PartsTreeNode> | undefined>(undefined);

  const items = useMemo(() => parsePartItems(partsAnswer), [partsAnswer]);
  const byNode = useMemo(() => {
    const map = new Map<string, PartItem>();
    for (const item of items) map.set(nodeKey(item.repo_url, item.path ?? ""), item);
    return map;
  }, [items]);

  // A label change *is* answering the `parts` fact (ADR 0141 §1), so it posts the whole
  // value — `parts` is one answer row, not a row per part (Review Note 2). "no label"
  // removes the item. unit U4 (VD5): a hand-set label is never a suggestion.
  async function save(key: string, next: PartItem[]) {
    setSavingKey(key);
    setSaveError(null);
    try {
      await onSave(next);
    } catch (e) {
      setSaveError(e);
    } finally {
      setSavingKey(null);
    }
  }

  function setRole(repoUrl: string, path: string, role: string) {
    const key = nodeKey(repoUrl, path);
    const next = items.filter((i) => nodeKey(i.repo_url, i.path ?? "") !== key);
    if (role) {
      const existing = byNode.get(key);
      next.push({
        ...(existing ?? {}),
        repo_url: cleanRemoteUrl(repoUrl),
        path,
        role,
        produced_by: "human",
      });
    }
    save(key, next);
  }

  // unit U4 (VD5): confirms exactly the one item at this node — every other item's
  // `produced_by` is left exactly as it was, and the whole value is still one POST.
  function confirmItem(repoUrl: string, path: string) {
    const key = nodeKey(repoUrl, path);
    const next = items.map((i) =>
      nodeKey(i.repo_url, i.path ?? "") === key ? { ...i, produced_by: "human" as const } : i,
    );
    save(key, next);
  }

  const data = useMemo<PartsTreeNode[]>(
    () =>
      repos.map((repo) => {
        const checklist = onboarding[repo.id];
        const mapBuilt = checklist?.steps?.map_built;
        const read = checklist?.status === "succeeded";
        const rawFolders = mapBuilt?.folders;

        let children: PartsTreeNode[];
        let folderCount: number | undefined;
        let levelCount: number | undefined;
        let truncated: boolean | undefined;
        let totalFolders: number | undefined;

        if (checklist === undefined && onboardingErrors[repo.id] != null) {
          // D1/D5: a checklist we could not read is not "not read yet" — that was the
          // page stating a fact it had discarded the evidence for.
          children = [
            {
              id: `${repo.id}::unreadable`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "We couldn't check this repository — reload to try again.",
            },
          ];
        } else if (!read) {
          children = [
            {
              id: `${repo.id}::not-read`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "not read yet",
            },
          ];
        } else if (rawFolders === undefined) {
          // VD6: absent means "not captured yet", not "nothing here" — the cheap fix is
          // a Re-read (ADR 0141 §3), offered right here rather than left implicit.
          children = [
            {
              id: `${repo.id}::absent`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "We haven't captured this repository's folders yet.",
              reReadLink: true,
            },
          ];
        } else if (rawFolders.length === 0) {
          children = [
            {
              id: `${repo.id}::empty`,
              kind: "message",
              name: "",
              repoUrl: repo.remote_url,
              path: "",
              message: "This repository has no sub-folders to label — label the whole repository above.",
            },
          ];
        } else {
          children = buildFolderNodes(repo.remote_url, rawFolders);
          folderCount = rawFolders.length;
          levelCount = rawFolders.reduce((max, f) => Math.max(max, f.depth), 0);
          truncated = !!mapBuilt?.folders_truncated;
          totalFolders = mapBuilt?.folders_total;
        }

        return {
          id: repo.id,
          kind: "repo",
          name: repoLabel(repo.remote_url),
          repoUrl: repo.remote_url,
          path: "",
          folderCount,
          levelCount,
          truncated,
          totalFolders,
          children,
        } satisfies PartsTreeNode;
      }),
    [repos, onboarding, onboardingErrors],
  );

  const rowHeight = 30;
  const nodeCount = useMemo(
    () => data.reduce((sum, repoNode) => sum + 1 + countTreeNodes(repoNode.children), 0),
    [data],
  );
  // P5: this box scrolls inside a page that already scrolls — raising the cap means a
  // small-to-medium tree sizes to its own content instead of nesting a scrollbar. A cap
  // stays because ADR 0142 allows up to 800 folders, where an uncapped tree is worse.
  const treeHeight = Math.min(720, Math.max(rowHeight, nodeCount * rowHeight));
  const term = filter.trim();
  const noMatches = term.length > 0 && countMatches(data, term) === 0;

  return (
    <section className="card">
      <h2>Your product's parts</h2>
      <p className="hint">
        Labels tell us which part of your product each folder is — they scope how your architecture
        description and product understanding are written. They never change what we read: the whole
        repository is always read.
      </p>
      {/* D8: the save's own outcome, in the card the save was made in. */}
      {saveError ? <ErrorState error={saveError} /> : null}
      {reposError ? (
        <ErrorState error={reposError} />
      ) : repos.length === 0 ? (
        <p className="hint" style={{ margin: 0 }}>No repository is connected yet.</p>
      ) : (
        <>
          <a
            href="#skip-parts-tree-target"
            className="skip-link"
            onClick={(e) => {
              e.preventDefault();
              onSkipTree();
            }}
          >
            Skip the parts tree
          </a>
          <span className="parts-root">{productName}</span>
          <div className="parts-chrome settings-row" style={{ margin: "8px 0" }}>
            {/* D9: expanding and collapsing are view operations — they were gated on the
                label-save flag, so a network write blocked them for no reason. */}
            <button className="btn btn-sm" onClick={() => treeRef.current?.openAll()}>
              Expand all
            </button>
            <button className="btn btn-sm" onClick={() => treeRef.current?.closeAll()}>
              Collapse all
            </button>
            <input
              className="input"
              placeholder="Filter by folder path…"
              aria-label="Filter by folder path"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          {noMatches ? (
            <p className="hint" style={{ margin: 0 }}>No folders match &ldquo;{term}&rdquo;.</p>
          ) : (
          <Tree<PartsTreeNode>
            ref={treeRef}
            data={data}
            openByDefault
            width="100%"
            height={treeHeight}
            rowHeight={rowHeight}
            indent={20}
            renderRow={PartsTreeRowWrapper}
            disableDrag
            disableDrop
            disableMultiSelection
            aria-label={`${productName} parts`}
            searchTerm={filter}
            searchMatch={(node, searchTerm) => folderMatches(node.data, searchTerm)}
          >
            {(nodeProps) => (
              <PartsTreeRow
                {...nodeProps}
                orgId={orgId}
                byNode={byNode}
                savingKey={savingKey}
                onLabelChange={setRole}
                onConfirm={confirmItem}
              />
            )}
          </Tree>
          )}
        </>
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
            {optionLabel(option, undefined, question.fact_key ?? undefined)}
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

// ADR 0157 §3: one `auto` proposal on a required field, offered for confirming. Until this
// existed the understanding run could propose `product_name`/`product_description` and no
// control anywhere in the SPA could turn that proposal into an answer, so step 3 could not
// be finished (the parts tree covers `parts`, the clarify-critical box only fires for a
// field already in `unresolved_critical`).
//
// A sibling of `QuestionCard`, not a reuse of it: that component's props are a
// `ProductQuestion` row and an `onAnswer(questionId, …)`, and a proposal has no question row.
// The card shape, the classes and `optionLabel` are shared; the answer route is the same
// `POST /api/profile/answers`. No Dismiss — on a question it is a question-row status change
// whose only profile effect is `unknown=True` (ADR 0155 §3), so here it would duplicate
// *I don't know* exactly.
function ProposalCard({
  field,
  fieldKey,
  value,
  onAnswer,
}: {
  // `null` when `GET /api/ontology` failed — the card still renders (it is the blocker),
  // named by its raw key with a free-text input, rather than hiding what stops the step.
  field: OntologyField | null;
  fieldKey: string;
  value: unknown;
  onAnswer: (fieldKey: string, body: { value?: unknown; unknown?: boolean }) => Promise<void>;
}) {
  const [changing, setChanging] = useState(false);
  const [choice, setChoice] = useState("");
  const [other, setOther] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const options = field?.enum_values ?? [];
  const label = field?.label ?? fieldKey;
  const shown = typeof value === "string" ? value : JSON.stringify(value);

  async function send(body: { value?: unknown; unknown?: boolean }) {
    setBusy(true);
    setError(null);
    try {
      await onAnswer(fieldKey, body);
    } catch (e) {
      // `cloud_provider` writes through to `org_runtime_config`, so a member's Confirm
      // comes back 403 — shown on the card that made the call, the way `QuestionCard`
      // already does, and the proposal stays.
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const replacement = options.length > 0 ? (choice === "__other__" ? other.trim() : choice) : text.trim();

  return (
    <li className="question-card">
      <p className="question-text" style={{ margin: 0 }}>
        {label}
      </p>
      <p style={{ margin: "4px 0 0" }}>
        {options.length > 0 ? optionLabel(shown, field?.option_labels, fieldKey) : shown}{" "}
        <span className="hint">— we worked this out from your code; is it right?</span>
      </p>
      {changing && (
        <fieldset className="question-options" style={{ marginTop: 8 }}>
          <legend className="hint">What should it be?</legend>
          {options.map((option) => (
            <label key={option} className="question-option">
              <input
                type="radio"
                name={`proposal-${fieldKey}`}
                checked={choice === option}
                disabled={busy}
                onChange={() => setChoice(option)}
              />{" "}
              {optionLabel(option, field?.option_labels, fieldKey)}
            </label>
          ))}
          {options.length > 0 && (
            <label className="question-option">
              <input
                type="radio"
                name={`proposal-${fieldKey}`}
                checked={choice === "__other__"}
                disabled={busy}
                onChange={() => setChoice("__other__")}
              />{" "}
              Other
            </label>
          )}
          {options.length > 0 ? (
            choice === "__other__" && (
              <input
                className="input"
                aria-label="Your own answer"
                value={other}
                disabled={busy}
                onChange={(e) => setOther(e.target.value)}
              />
            )
          ) : (
            <input
              className="input"
              aria-label={label}
              value={text}
              disabled={busy}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </fieldset>
      )}
      {error ? <ErrorState error={error} /> : null}
      <div className="settings-row">
        {changing ? (
          <>
            <button
              className="btn btn-sm btn-primary"
              disabled={busy || replacement.length === 0}
              onClick={() => send({ value: replacement })}
            >
              Save
            </button>
            <button className="link-button" disabled={busy} onClick={() => setChanging(false)}>
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              className="btn btn-sm btn-primary"
              disabled={busy}
              onClick={() => send({ value })}
            >
              Confirm
            </button>
            <button className="link-button" disabled={busy} onClick={() => setChanging(true)}>
              Change
            </button>
          </>
        )}
        <span className="hint">·</span>
        <button className="link-button" disabled={busy} onClick={() => send({ unknown: true })}>
          I don&apos;t know
        </button>
      </div>
    </li>
  );
}

// D13 (2026-09-17): "Questions start once every repository is read." used to be the one
// sentence behind five distinguishable situations. All five are told apart here, from
// reads the page already has — `repos.all_read`/`read`/`declared` and `last_understood_at`
// both ride on `GET .../runtime-config`, so no new field and no new route (the "your
// answers are newer than the last run" badge would need one, and is deliberately not
// built — see the 2026-09-17 Step 0 entry).
//
// The two that share wording are "the pass never ran" and "the pass failed": nothing
// stored tells them apart, and the honest thing to say is the same either way — we have
// no questions for you yet, here is the control that works them out. A failed run of
// *this* page's own making still surfaces its error through the job poll.
function ProductQuestions({
  questions,
  hasAnsweredAny,
  repos,
  readiness,
  readinessError,
  lastUnderstoodAt,
  error,
  orgId,
  resolvedCritical,
  criticalFieldName,
  proposals,
  onAnswerField,
  rerun,
  onAnswer,
}: {
  questions: ProductQuestion[] | null;
  // Whether any question has ever reached answered/dismissed — the signal that tells
  // "never interviewed" apart from "just finished answering, derivation not run yet"
  // when `lastUnderstoodAt` is still null in both cases.
  hasAnsweredAny: boolean;
  repos: RepoConnection[];
  readiness: RepoReadiness | null;
  readinessError: unknown;
  lastUnderstoodAt: string | null;
  error: unknown;
  orgId: string;
  // ADR 0155: fact-bound questions resolved via "I don't know"/dismiss whose field is
  // still critical and unresolved — the per-question yellow marker's data.
  resolvedCritical: ProductQuestion[];
  criticalFieldName: (fieldKey: string) => string;
  // ADR 0157 §3/§4: the `auto` proposals that keep step 3 open (`autoProposalKeys`), joined
  // to the ontology for their label and enum options. Same set the step header counts.
  proposals: { fieldKey: string; field: OntologyField | null; value: unknown }[];
  onAnswerField: (fieldKey: string, body: { value?: unknown; unknown?: boolean }) => Promise<void>;
  rerun: JSX.Element;
  onAnswer: (
    id: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ) => Promise<string | null>;
}) {
  const ordered = useMemo(
    () =>
      [...(questions ?? [])].sort((a, b) => {
        const rank = (MOMENT_RANK[a.moment] ?? 9) - (MOMENT_RANK[b.moment] ?? 9);
        return rank !== 0 ? rank : a.created_at.localeCompare(b.created_at);
      }),
    [questions],
  );
  // ADR 0148: an answer that landed on "other" comes back with a warning. The answered
  // question leaves the open queue on the reload, unmounting its card — so the warning is
  // held here, above the list, until the next answer.
  const [lastWarning, setLastWarning] = useState<{ question: string; text: string } | null>(null);

  async function answer(
    id: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ) {
    setLastWarning(null);
    const question = ordered.find((q) => q.id === id)?.question ?? "";
    const warning = await onAnswer(id, body);
    if (warning) setLastWarning({ question, text: warning });
  }

  function body() {
    // 1 — we could not read the queue. Never "No open questions."
    if (error) return <ErrorState error={error} />;
    // 1b — the readiness this card gates on is the one thing we could not read. Falling
    // through to the gated branch below would print "0 of 0 repositories read", which is
    // the same defect one step along: a count stated from a fetch that failed.
    if (readinessError) {
      return (
        <p className="hint" style={{ margin: 0 }}>
          We couldn&apos;t check which repositories are read — reload to try again.
        </p>
      );
    }
    if (!readiness) return <Loading />;
    // 2 — gated: say which repositories, and where to fix the count that gates it.
    if (!readiness.all_read) {
      const total = readiness.declared ?? readiness.connected;
      return (
        <>
          <p className="hint" style={{ margin: 0 }}>
            {readiness.read} of {total} {total === 1 ? "repository" : "repositories"} read —
            questions start once every repository is read.
          </p>
          <p style={{ margin: "6px 0 0" }}>
            <Link to={`/orgs/${orgId}/settings`}>Connect or re-read repositories in Settings</Link>
          </p>
        </>
      );
    }
    if (questions === null) return <Loading />;
    // ADR 0157 §3: the proposals render above the open queue and in **every** state below,
    // including "no open questions" — that state with unconfirmed proposals is exactly the
    // reported bug (the step said "3 to confirm" over a body that offered nothing to
    // confirm). `rerun` is hoisted out of the branches so it still renders exactly once.
    return (
      <>
        {proposals.length > 0 && (
          <>
            <p className="hint" style={{ margin: 0 }}>
              We worked these out from your code. Confirm each one, or change it.
            </p>
            <ul className="question-list">
              {proposals.map((p) => (
                <ProposalCard
                  key={p.fieldKey}
                  field={p.field}
                  fieldKey={p.fieldKey}
                  value={p.value}
                  onAnswer={onAnswerField}
                />
              ))}
            </ul>
          </>
        )}
        {questionsBody()}
        {rerun}
      </>
    );
  }

  // The open queue alone — the five states D13 tells apart, unchanged except that `rerun`
  // now hangs off `body()` above rather than being repeated in each branch.
  function questionsBody() {
    if (ordered.length === 0) {
      // 3/4/4b — read, but understanding hasn't been derived. Three different pasts
      // produce the same `!lastUnderstoodAt`, and they read differently to a person:
      // no run has ever happened, one failed, or one just happened and every question
      // it asked has already been answered (`hasAnsweredAny`) but derivation hasn't run
      // over those answers yet.
      if (!lastUnderstoodAt) {
        if (hasAnsweredAny) {
          return (
            <p className="hint" style={{ margin: 0 }}>
              Every question is answered — understanding hasn&apos;t been worked out from
              them yet.
            </p>
          );
        }
        return (
          <p className="hint" style={{ margin: 0 }}>
            Every repository is read — we haven't worked out any questions yet.
          </p>
        );
      }
      // 5 — a run happened and legitimately had nothing to ask. With proposals above, this
      // sentence is no longer the whole body, so it no longer reads as "nothing to do".
      if (proposals.length > 0) return null;
      return (
        <p className="hint" style={{ margin: 0 }}>
          Read and understood — no open questions.
        </p>
      );
    }
    return (
      <ul className="question-list">
        {ordered.map((q) => (
          <QuestionCard key={q.id} question={q} repos={repos} onAnswer={answer} />
        ))}
      </ul>
    );
  }

  return (
    <section className="card" id="product-questions">
      <h2>Questions for you</h2>
      {lastWarning ? (
        <p className="hint" role="status" style={{ color: "#8a6d00", margin: "0 0 8px" }}>
          &ldquo;{lastWarning.question}&rdquo; — {lastWarning.text}
        </p>
      ) : null}
      {body()}
      {resolvedCritical.length > 0 ? (
        <ul className="question-list" style={{ marginTop: 12 }}>
          {resolvedCritical.map((q) => {
            const name = criticalFieldName(q.fact_key ?? "");
            return (
              <li key={q.id} className="question-card">
                <span className="hint">{q.question}</span>{" "}
                <span
                  className="badge badge-pending_approval"
                  title={`This affects ${name} — it may not work as expected.`}
                >
                  <span className="badge-dot" />
                  needs attention
                </span>
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}

// unit U5 (ADR 0145 §1, VD2): every marker carries an icon *and* the state in words, so
// the list reads the same to someone who cannot tell the colours apart. `blocked` reuses
// the pattern Steps 0–4 already used for the other four.
const STAGE_MARKER: Record<Stage["state"], { icon: JSX.Element; word: string; cls: string }> = {
  done: { icon: <CheckCircle2 size={15} />, word: "done", cls: "done" },
  // A static marker, not a spinner: a current step is often waiting on a person for days,
  // and a spinner says the machine is busy.
  current: { icon: <CircleDot size={15} />, word: "in progress", cls: "current" },
  todo: { icon: <CircleDashed size={15} />, word: "not started", cls: "todo" },
  blocked: { icon: <Lock size={15} />, word: "blocked", cls: "todo" },
  failed: { icon: <AlertTriangle size={15} />, word: "failed", cls: "warn" },
};

// unit U5 (VD4): one action per step, rendered inside that step's own body — the same
// branches `StageStrip` used to render once for the whole page (ADR 0134 §3/VD8), now
// called once per step that still has one (`review`'s is always `none` this session —
// session C builds it, VD6).
function StepAction({
  action,
  orgId,
  isAdmin,
  busy,
  onAction,
  onAskForSignoff,
}: {
  action: NextAction;
  orgId: string;
  isAdmin: boolean;
  busy: boolean;
  onAction: (kind: string, repoId?: string) => void;
  onAskForSignoff: () => void;
}) {
  if (action.kind === "none") {
    if (action.waitingOn && action.waitingOn.length > 0) {
      return <p className="hint" style={{ margin: "8px 0 0" }}>Waiting for sign-off by {action.waitingOn.join(", ")}</p>;
    }
    return null;
  }
  if (action.kind === "ask_for_signoff") {
    return (
      <button className="btn btn-sm btn-primary" style={{ marginTop: 8 }} disabled={busy} onClick={onAskForSignoff}>
        {action.label}
      </button>
    );
  }
  if (action.adminOnly && !isAdmin) {
    return <p className="hint" style={{ margin: "8px 0 0" }}>{action.memberHint}</p>;
  }
  if (action.kind === "connect_repo") {
    return (
      <Link className="btn btn-sm btn-primary" style={{ marginTop: 8 }} to={`/orgs/${orgId}/settings`}>
        Connect a repository
      </Link>
    );
  }
  if (action.kind === "sign_profile") {
    return (
      <Link className="btn btn-sm btn-primary" style={{ marginTop: 8 }} to={`/orgs/${orgId}/approvals?type=profile_ratification`}>
        Sign the profile
      </Link>
    );
  }
  return (
    <button
      className="btn btn-sm btn-primary"
      style={{ marginTop: 8 }}
      disabled={busy}
      onClick={() => onAction(action.kind, action.repoId)}
    >
      {action.label}
    </button>
  );
}

// unit U5 (ADR 0145 §1, VD4): the stepper **is** the page — one ordered list of five
// rows, the open one rendering its body from today's reused components. Supersedes
// `StageStrip`, the four-stage strip above eight stacked cards (ADR 0134 §1).
function StepList({
  journey,
  activeKey,
  onToggle,
  stepRefs,
  renderBody,
  orgId,
  isAdmin,
  busy,
  onAction,
  onAskForSignoff,
}: {
  journey: UnderstandingJourney;
  activeKey: StageKey | null;
  onToggle: (key: StageKey) => void;
  stepRefs: MutableRefObject<Partial<Record<StageKey, HTMLButtonElement | null>>>;
  renderBody: (key: StageKey) => JSX.Element | null;
  orgId: string;
  isAdmin: boolean;
  busy: boolean;
  onAction: (kind: string, repoId?: string) => void;
  onAskForSignoff: () => void;
}) {
  const { stages } = journey;

  return (
    <section className="card">
      <ol className="step-list">
        {stages.map((s, idx) => {
          const marker = STAGE_MARKER[s.state];
          const blocked = s.state === "blocked";
          const isOpen = activeKey === s.key;
          return (
            <li key={s.key} className={`step-row step-${s.state}${isOpen ? " step-open" : ""}`}>
              <button
                type="button"
                className="step-header"
                aria-expanded={isOpen}
                aria-disabled={blocked}
                ref={(el) => {
                  stepRefs.current[s.key] = el;
                }}
                onClick={() => {
                  if (!blocked) onToggle(s.key);
                }}
              >
                <span className="step-number">{idx + 1}</span>
                <span className={`step-icon ${marker.cls}`}>{marker.icon}</span>
                <span className="step-label">{s.label}</span>
                <span className="hint step-state">{marker.word}</span>
                <span className="hint step-detail">{s.detail}</span>
                {s.needsReSigning && (
                  <span className="badge badge-failed">
                    <span className="badge-dot" />
                    needs re-signing
                  </span>
                )}
                {s.hasUnresolvedCritical && (
                  <span
                    className="badge badge-pending_approval"
                    title="Some features may not work as expected — see below"
                  >
                    <span className="badge-dot" />
                    needs attention
                  </span>
                )}
              </button>
              {isOpen && (
                <div className="step-body">
                  {renderBody(s.key)}
                  {/* unit U5 (VD11, tasks/03): `signoff`'s own body now renders every
                      decision — Ask for sign-off, Sign it off, Send back, Waiting for —
                      inline per section (`SectionSignoffList`), so the derivation's
                      single global `action` would only ever duplicate the first one. */}
                  {s.key !== "answer" && s.key !== "review" && s.key !== "signoff" && (
                    <StepAction
                      action={s.action}
                      orgId={orgId}
                      isAdmin={isAdmin}
                      busy={busy}
                      onAction={onAction}
                      onAskForSignoff={onAskForSignoff}
                    />
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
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
function ConnectionsBetweenParts({ seams, error }: { seams: ProductSeam[]; error: unknown }) {
  // D1: no card when there is genuinely nothing (unchanged) — but a failed read is not
  // "nothing", so it gets the card and says so.
  if (error) {
    return (
      <section className="card">
        <h2>Connections between parts</h2>
        <ErrorState error={error} />
      </section>
    );
  }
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
  // ADR 0155: the authored ontology, read once for its field labels/consumed_by — the
  // one source for the yellow-warning names, never a second hardcoded copy of them.
  // Degrades silently on failure (labels fall back to the raw field key, see `fieldMeta`).
  const [ontology, setOntology] = useState<Ontology | null>(null);
  // ADR 0155 — the free-text clarification box on the banner: one note, its proposed
  // resolutions (after "Get suggestions"), which of them are checked, and busy/error state.
  const [clarifyText, setClarifyText] = useState("");
  const [clarifyProposals, setClarifyProposals] = useState<CriticalClarificationProposal[] | null>(null);
  const [clarifyChecked, setClarifyChecked] = useState<Set<string>>(new Set());
  const [clarifyBusy, setClarifyBusy] = useState(false);
  const [clarifyUnavailable, setClarifyUnavailable] = useState(false);
  const [clarifyError, setClarifyError] = useState<unknown>(null);
  const [baseline, setBaseline] = useState<BaselineSectionRow[] | null>(null);
  const [baselineError, setBaselineError] = useState<unknown>(null);
  const [approvals, setApprovals] = useState<Approval[] | null>(null);
  // D1 (2026-09-17): one error state per read, owned by the panel that renders that read.
  // Before this, every one of these rejections was discarded and the panel went on to
  // state a fact it had no basis for ("No open questions.", "No repository is connected
  // yet."). `blocks` and `members` are deliberately still swallowed below — neither
  // failure produces a claim a person could mistake for a fact.
  const [profileError, setProfileError] = useState<unknown>(null);
  const [reposError, setReposError] = useState<unknown>(null);
  const [runtimeError, setRuntimeError] = useState<unknown>(null);
  const [approvalsError, setApprovalsError] = useState<unknown>(null);
  const [questionsError, setQuestionsError] = useState<unknown>(null);
  const [seamsError, setSeamsError] = useState<unknown>(null);
  // Per connection, because one repo's checklist failing says nothing about the others'.
  // `understanding.ts` takes this map too (D5) — without it a repo whose checklist could
  // not be read fell into none of its four buckets and the strip stalled with no action.
  const [onboardingErrors, setOnboardingErrors] = useState<Record<string, unknown>>({});
  const [members, setMembers] = useState<Map<string, OrgMember>>(new Map());
  const [blocks, setBlocks] = useState<ProductBlock[]>([]);
  const [seams, setSeams] = useState<ProductSeam[]>([]);
  // unit U3 (VD9): the open-question queue. `null` = not read yet, so the card can say
  // "loading" rather than claiming there are none.
  const [questions, setQuestions] = useState<ProductQuestion[] | null>(null);
  // unit U5 (VD6/VD9, tasks/03): every question row, any status — the note box needs
  // withdrawn/answered notes to render and withdraw, and the out-of-date signal needs
  // every answered-or-dismissed row's `answered_at`. Loaded alongside `questions`
  // (the open queue), never instead of it (D1's own error state).
  const [allQuestions, setAllQuestions] = useState<ProductQuestion[] | null>(null);
  const [allQuestionsError, setAllQuestionsError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  // unit U4 (ADR 0142 §6, VD11): the re-run job, polled while `queued`/`running`. Not
  // persisted anywhere — a page reload loses it, which the spec accepts rather than
  // building checkpointing (VD12).
  const [understandingJob, setUnderstandingJob] = useState<{ jobId: string; status: string } | null>(null);
  // unit U5 (VD4): the step a person opened by hand overrides the derivation's own
  // `openStep` (the first step neither `done` nor `blocked`) until they open another.
  const [manualOpen, setManualOpen] = useState<StageKey | null>(null);
  // unit U5 (VD11): which section's text step 5's "Read it" opened in step 4 —
  // lifted out of `ArchitectureDescription` so step 5 can drive it.
  const [openArc42Section, setOpenArc42Section] = useState<string | null>(null);
  const stepRefs = useRef<Partial<Record<StageKey, HTMLButtonElement | null>>>({});
  // unit U5 (VD15): admin-only inline rename, above the step list.
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameValue, setRenameValue] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [renameError, setRenameError] = useState<unknown>(null);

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
      // A failed block read only shrinks ImportPanel's merge-target list, which falls
      // back to this same state — it never becomes a sentence a person reads as a fact.
      fetchProductBlocks(pid).then(setBlocks).catch(() => undefined),
      fetchProductSeams(pid)
        .then((rows) => {
          setSeams(rows);
          setSeamsError(null);
        })
        .catch(setSeamsError),
    ]);
  }, []);

  // unit U3 (`tasks/05` Step 5): the questions and the readiness/banner payload reload
  // with everything else, so answering the last question can advance the strip in the
  // same breath rather than on the next visit.
  const reloadJourney = useCallback(
    async (pid: string) => {
      await Promise.all([
        reloadProfile(pid),
        fetchProductBaseline(pid)
          .then((rows) => {
            setBaseline(rows);
            setBaselineError(null);
          })
          .catch(setBaselineError),
        fetchApprovals()
          .then((rows) => {
            setApprovals(rows);
            setApprovalsError(null);
          })
          .catch(setApprovalsError),
        reloadRoster(pid),
        fetchProductQuestions(pid)
          .then((rows) => {
            setQuestions(rows);
            setQuestionsError(null);
          })
          .catch(setQuestionsError),
        // unit U5 (VD6/VD9): every question, any status — status: null omits the
        // query parameter. Its own error state; a failed read here degrades the
        // note box and the out-of-date signal, never the open-questions queue above.
        fetchProductQuestions(pid, null)
          .then((rows) => {
            setAllQuestions(rows);
            setAllQuestionsError(null);
          })
          .catch(setAllQuestionsError),
        fetchRuntimeConfig(orgId)
          .then((c) => {
            setRuntimeConfig(c);
            setRuntimeError(null);
          })
          .catch(setRuntimeError),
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
    setAllQuestions(null);
    setProfileError(null);
    setReposError(null);
    ensureOrgProductProfile(orgId)
      .then((p) => {
        if (cancelled) return;
        setProductId(p.id);
        setProfile(p);
        return reloadJourney(p.id);
      })
      // Without a product id nothing downstream can even be asked for, so this one is
      // the page's own error, not one panel's — the architecture description reads it
      // too, or it would spin forever waiting for a baseline nobody will fetch.
      .catch((e) => {
        if (!cancelled) setProfileError(e);
      });
    fetchRepoConnections(orgId)
      .then((r) => {
        if (!cancelled) setRepos(r);
      })
      .catch((e) => {
        if (!cancelled) setReposError(e);
      });
    // A failed member read renders user ids instead of names — degraded, never a false
    // statement about the product, so it stays swallowed.
    fetchOrgMembers(orgId)
      .then((list) => {
        if (!cancelled) setMembers(membersById(list));
      })
      .catch(() => undefined);
    // ADR 0155: a failed ontology read only means the yellow-warning names fall back to
    // raw field keys — never a false statement, so swallowed like the member read above.
    fetchOntology(orgId)
      .then((o) => {
        if (!cancelled) setOntology(o);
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
        .then((c) => {
          setOnboarding((prev) => ({ ...prev, [r.id]: c }));
          setOnboardingErrors((prev) => (prev[r.id] == null ? prev : { ...prev, [r.id]: null }));
        })
        .catch((e) => setOnboardingErrors((prev) => ({ ...prev, [r.id]: e })));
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

  // unit U4 (ADR 0142 §6, VD11): same interval shape as the onboarding poll above —
  // reused, not reinvented. Stops on terminal status and on unmount; the journey
  // refetches exactly once, when the job finishes.
  useEffect(() => {
    if (!understandingJob || (understandingJob.status !== "queued" && understandingJob.status !== "running")) {
      return;
    }
    const jobId = understandingJob.jobId;
    const timer = window.setInterval(() => {
      fetchJob(jobId)
        .then((job) => {
          setUnderstandingJob({ jobId, status: job.status });
          if (job.status === "succeeded" && productId) {
            reloadJourney(productId).catch(() => undefined);
          } else if (job.status === "failed") {
            setActionError(job.error ?? "Understanding failed.");
          }
        })
        .catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [understandingJob, productId, reloadJourney]);

  const nameFor = useCallback((userId: string) => memberName(members.get(userId), userId), [members]);

  // ADR 0155: `field_key -> label` from the authored ontology — the one source for a
  // critical field's human name in the tooltip, badge and banner (never a second
  // hardcoded copy of the same 11 names).
  const fieldLabels = useMemo(() => {
    const map = new Map<string, string>();
    for (const cat of ontology?.categories ?? []) {
      for (const f of cat.fields) map.set(f.key, f.label);
    }
    return map;
  }, [ontology]);
  const criticalFieldName = useCallback(
    (fieldKey: string) => fieldLabels.get(fieldKey) ?? fieldKey,
    [fieldLabels],
  );
  const unresolvedCritical = completeness?.unresolved_critical ?? [];

  // ADR 0157 §3/§4: the `auto` proposals that keep step 3 open, joined to the ontology for
  // each field's label and enum options. `autoProposalKeys` is the same derivation
  // `answerWork` counts, so the header's "N to confirm" and these cards cannot disagree.
  const fieldByKey = useMemo(() => {
    const map = new Map<string, OntologyField>();
    for (const cat of ontology?.categories ?? []) {
      for (const f of cat.fields) map.set(f.key, f);
    }
    return map;
  }, [ontology]);
  const proposals = useMemo(
    () =>
      autoProposalKeys(completeness, answers).map((key) => ({
        fieldKey: key,
        field: fieldByKey.get(key) ?? null,
        value: parseAnswerValue(answers.find((a) => a.field_key === key)),
      })),
    [completeness, answers, fieldByKey],
  );

  // ADR 0157 §3: Confirm, Change and "I don't know" are all one route — the same
  // `POST /api/profile/answers` every other interview answer uses, so enum normalization,
  // write-through and its admin gate apply unchanged. Throws so the card that made the call
  // renders the error itself (a member's 403 on `cloud_provider`).
  async function handleAnswerField(
    fieldKey: string,
    body: { value?: unknown; unknown?: boolean },
  ): Promise<void> {
    if (!profile) return;
    await postProfileAnswer({ product_profile_id: profile.id, field_key: fieldKey, ...body });
    if (productId) await reloadJourney(productId);
  }

  // unit U5 (ADR 0145 §2, VD6): active (`status === "answered"`) notes, grouped by the
  // section they're on — `evidence` is `arc42_section:NN` (session A). Only `moment ===
  // "note"` rows: a person's real answered clarifying question never shows up here
  // (Review Note 2 of ADR 0145's own review is the server-side twin of this filter).
  const notesBySection = useMemo(() => {
    const map = new Map<string, ProductQuestion[]>();
    for (const q of allQuestions ?? []) {
      if (q.moment !== "note" || q.status !== "answered") continue;
      const section = q.evidence?.split(":")[1];
      if (!section) continue;
      const list = map.get(section) ?? [];
      list.push(q);
      map.set(section, list);
    }
    return map;
  }, [allQuestions]);

  // unit U5 (VD9 follow-up): tells "never interviewed" apart from "just answered every
  // clarifying question, derivation hasn't run yet" when `last_understood_at` is still
  // null in both cases (same `allQuestions` this file already loads for `draftStale`,
  // scoped to interview moments — a note answered alone shouldn't read as "answered").
  const hasAnsweredAny = useMemo(
    () =>
      (allQuestions ?? []).some(
        (q) => q.moment in MOMENT_RANK && (q.status === "answered" || q.status === "dismissed"),
      ),
    [allQuestions],
  );

  // unit U5 (VD9): "your draft is older than your answers" — the newest `answered_at`
  // over every question row that is `answered` or `dismissed` (a note counts; so does a
  // withdrawn note, since withdrawing is itself a later fact) is later than
  // `last_understood_at`. `null` `last_understood_at` means understanding has never run,
  // which `review`'s own `blocked` state already covers — never stale before a first run.
  const draftStale = useMemo(() => {
    const lastUnderstoodAt = runtimeConfig?.last_understood_at ?? null;
    if (!lastUnderstoodAt || !allQuestions) return false;
    let newest: string | null = null;
    for (const q of allQuestions) {
      if (q.status !== "answered" && q.status !== "dismissed") continue;
      if (q.answered_at && (!newest || q.answered_at > newest)) newest = q.answered_at;
    }
    return !!newest && newest > lastUnderstoodAt;
  }, [allQuestions, runtimeConfig]);

  // unit U3 (ADR 0140 §5, VD6): the *Confirmed* stage now also needs every clarifying
  // question closed. `understanding.ts` has taken `openQuestionCount` since `tasks/03`;
  // this is the first caller that passes a real one instead of its 0 default.
  // unit U5 (VD3): `reposAllRead`/`lastUnderstoodAt` are data `Product.tsx` already
  // holds on `runtimeConfig`, passed in rather than re-derived in the pure module.
  // `draftStale` (VD9) is computed above, this session's own addition.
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
        checklistErrors: onboardingErrors,
        reposAllRead: runtimeConfig?.repos?.all_read ?? false,
        lastUnderstoodAt: runtimeConfig?.last_understood_at ?? null,
        draftStale,
      }),
    [
      repos,
      runtimeConfig,
      onboarding,
      onboardingErrors,
      completeness,
      answers,
      baseline,
      approvals,
      nameFor,
      questions,
      draftStale,
    ],
  );

  // unit U5 (VD4): a person may open any non-blocked step; the derivation's own
  // `openStep` is the default until they do.
  const activeKey = manualOpen ?? journey.openStep;

  // unit U2 (`tasks/06` Step 1): the same map the derivation itself builds — Product and
  // the strip never disagree about which sections are waiting on a signer.
  const openGates = useMemo(() => openSectionGates(approvals ?? []), [approvals]);

  // VD4: the strip's actions are the ones the repo row already owns — the same
  // `startGithubInstall` / `startOnboarding` / `reindexRepo` calls, not a second
  // implementation of setup (Review Note 3).
  async function handleAction(kind: string, repoId?: string) {
    // D5: re-reading the checklists is the fix for a failed *read*, and it is not about
    // one repo — so it runs before the guard every per-repo action needs.
    if (kind === "retry_checklist") {
      loadOnboarding();
      return;
    }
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
  //
  // D8: this throws rather than setting `actionError`. The page-level banner renders four
  // cards above a tree that scrolls in its own box, so a rejected label save was invisible
  // — `ProductPartsTree` catches and renders it where the save was made, the way
  // `QuestionCard` already does.
  async function handleSaveParts(items: PartItem[]) {
    if (!profile) return;
    await postProfileAnswer({ product_profile_id: profile.id, field_key: "parts", value: items });
    if (productId) await reloadJourney(productId);
  }

  // unit U3 (`tasks/05` Step 5, VD8): answer, "I don't know", or dismiss — all one
  // route. Throws on failure so the card that made the call shows the error itself (a
  // member's 403 on a settings-changing question, Review Note 5).
  async function handleAnswerQuestion(
    questionId: string,
    body: { option?: string; text?: string; unknown?: boolean; dismiss?: boolean },
  ): Promise<string | null> {
    if (!productId) return null;
    // ADR 0148: the resolved question may carry a `warning` (an enum answer that landed
    // on "other") — passed back so the card that asked shows it.
    const res = await answerProductQuestion(productId, questionId, body);
    await reloadJourney(productId);
    return res.warning ?? null;
  }

  // ADR 0155: propose answers for the still-unresolved critical fields from one free-text
  // note. Never writes — `handleConfirmClarifications` below applies what the person
  // accepts through the existing `postProfileAnswer`.
  async function handleGetClarificationSuggestions() {
    if (!productId || !clarifyText.trim()) return;
    setClarifyBusy(true);
    setClarifyError(null);
    setClarifyUnavailable(false);
    try {
      const res = await fetchCriticalClarificationProposals(orgId, productId, clarifyText.trim());
      setClarifyProposals(res.proposals);
      setClarifyUnavailable(res.unavailable);
      setClarifyChecked(new Set(res.proposals.map((p) => p.field_key)));
    } catch (e) {
      setClarifyError(e);
    } finally {
      setClarifyBusy(false);
    }
  }

  // The typed/derived text becomes the field's real answer (not a side note) — the same
  // `postProfileAnswer` any other interview answer uses, so write-through and enum
  // normalization apply exactly as they do anywhere else.
  async function handleConfirmClarifications() {
    if (!profile || !clarifyProposals) return;
    setClarifyBusy(true);
    setClarifyError(null);
    try {
      const accepted = clarifyProposals.filter((p) => clarifyChecked.has(p.field_key));
      for (const p of accepted) {
        await postProfileAnswer({ product_profile_id: profile.id, field_key: p.field_key, value: p.value });
      }
      setClarifyText("");
      setClarifyProposals(null);
      setClarifyChecked(new Set());
      if (productId) await reloadJourney(productId);
    } catch (e) {
      setClarifyError(e);
    } finally {
      setClarifyBusy(false);
    }
  }

  // ADR 0141 §3: the click. Enqueues the cross-repo pass + derivation; admin-only on the
  // server, so a member never sees the button that calls this. Unit U4 (VD11): keeps the
  // job id instead of discarding it, and polls it via the effect above rather than
  // refetching the journey immediately — the journey refetches once, on success.
  async function handleRerunUnderstanding() {
    if (!productId) return;
    setBusy(true);
    setActionError(null);
    try {
      const job = await startUnderstanding(productId);
      setUnderstandingJob({ jobId: job.job_id, status: job.status });
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  // unit U5 (ADR 0146 §3, VD14/VD15): admin-only, PATCHes `product_profiles.name` only —
  // the org name is untouched (session A's route). Updates `profile` in place so the
  // step list's heading and the parts tree root both show the new name without a reload.
  async function handleRenameProduct() {
    if (!productId) return;
    const trimmed = renameValue.trim();
    if (!trimmed) return;
    setRenameBusy(true);
    setRenameError(null);
    try {
      const updated = await renameProduct(productId, trimmed);
      setProfile(updated);
      setRenameOpen(false);
    } catch (e) {
      setRenameError(e);
    } finally {
      setRenameBusy(false);
    }
  }

  // unit U5 (VD4): today's reused components, unchanged, as each step's body. `review`
  // gets the note box (VD6) and the out-of-date signal (VD9); `signoff` gets the inline
  // per-section decisions (VD11) — this session's own addition.
  // Review Note 7: the same `RerunUnderstanding` element, wherever it renders — one job,
  // one poll (`understandingJob` lives once, above, in `Product()`).
  const rerunControl = (
    <RerunUnderstanding
      isAdmin={isAdmin}
      busy={busy}
      jobStatus={understandingJob?.status ?? null}
      onRerun={handleRerunUnderstanding}
    />
  );

  function renderStepBody(key: StageKey): JSX.Element | null {
    switch (key) {
      case "connect":
        return <YourRepos orgId={orgId} readiness={runtimeConfig?.repos ?? null} error={runtimeError} />;
      case "read":
        return (
          <>
            <CodeChangedBanner show={!!runtimeConfig?.code_changed_since_understood} />
            <ProductPartsTree
              orgId={orgId}
              productName={profile?.name ?? "Your product"}
              repos={repos}
              reposError={reposError}
              onboarding={onboarding}
              onboardingErrors={onboardingErrors}
              partsAnswer={partsAnswer}
              onSave={handleSaveParts}
              onSkipTree={() => stepRefs.current.answer?.focus()}
            />
          </>
        );
      case "answer":
        return (
          <ProductQuestions
            questions={questions}
            hasAnsweredAny={hasAnsweredAny}
            repos={repos}
            readiness={runtimeConfig?.repos ?? null}
            readinessError={runtimeError}
            lastUnderstoodAt={runtimeConfig?.last_understood_at ?? null}
            error={questionsError}
            orgId={orgId}
            resolvedCritical={(allQuestions ?? []).filter(
              (q) =>
                (q.status === "answered" || q.status === "dismissed") &&
                !!q.fact_key &&
                unresolvedCritical.includes(q.fact_key),
            )}
            criticalFieldName={criticalFieldName}
            proposals={proposals}
            onAnswerField={handleAnswerField}
            rerun={
              <RerunUnderstanding
                isAdmin={isAdmin}
                busy={busy}
                jobStatus={understandingJob?.status ?? null}
                onRerun={handleRerunUnderstanding}
              />
            }
            onAnswer={handleAnswerQuestion}
          />
        );
      case "review":
        return (
          <>
            {draftStale && (
              <div className="section-delta">
                <p className="hint" style={{ margin: 0 }}>
                  Your draft is older than your latest answers or notes.
                </p>
                {rerunControl}
              </div>
            )}
            <ArchitectureDescription
              rows={baseline}
              // D1: no product id means no baseline will ever be asked for, so this would
              // otherwise spin forever on a failure it has no way to name.
              error={baselineError ?? profileError}
              openGates={openGates}
              nameFor={nameFor}
              busy={busy}
              onAsk={handleAskOne}
              productId={productId}
              openSection={openArc42Section}
              onToggleSection={setOpenArc42Section}
              notesBySection={notesBySection}
              onNotesChanged={() => (productId ? reloadJourney(productId) : Promise.resolve())}
            />
            {allQuestionsError ? <ErrorState error={allQuestionsError} /> : null}
          </>
        );
      case "signoff":
        // unit U5 (VD11): each drafted section's own inline decision — Sign it off /
        // Send back through the existing approve/reject routes, or today's Ask for
        // sign-off where no gate is open yet. Replaces the single global `signoff`
        // action `StepAction` used to render (excluded above in `StepList`).
        return (
          <SectionSignoffList
            rows={baseline}
            openGates={openGates}
            isAdmin={isAdmin}
            currentUserId={identity.user_id}
            nameFor={nameFor}
            notesBySection={notesBySection}
            busy={busy}
            rerun={rerunControl}
            onAsk={handleAskOne}
            onReadIt={(section) => {
              setManualOpen("review");
              setOpenArc42Section(section);
            }}
            onReloaded={() => (productId ? reloadJourney(productId) : Promise.resolve())}
          />
        );
      default:
        return null;
    }
  }

  return (
    <div>
      <PageHeader
        title="Product"
        description="What the platform has learned about your product, and what still needs a person."
      />

      {actionError ? <ErrorState error={actionError} /> : null}
      {/* D1: the page is derived from eight reads at once, so it says when any of them
          failed rather than quietly deriving a step from what did load. */}
      {profileError ? <ErrorState error={profileError} /> : null}
      {reposError || runtimeError || approvalsError ? (
        <p className="hint cloud-warning">
          We couldn&apos;t load everything this page is derived from — what&apos;s below may be
          incomplete. Reload to try again.
        </p>
      ) : null}

      {/* ADR 0155: a standing notice, not just a moment-of-dismissal toast — visible any
          time a critical field is dismissed/"I don't know"-ed, until it gets a real
          answer (directly, or through the clarification box below). */}
      {unresolvedCritical.length > 0 ? (
        <section className="card product-banner">
          <p className="hint cloud-warning" style={{ margin: 0 }}>
            Some features may not work as expected:{" "}
            {unresolvedCritical.map(criticalFieldName).join(", ")}
          </p>
          <div style={{ marginTop: 10 }}>
            <textarea
              className="input"
              style={{ width: "100%", minHeight: 60 }}
              placeholder="Add anything that clarifies these — e.g. which cloud you use, your Slack workspace…"
              value={clarifyText}
              disabled={clarifyBusy}
              onChange={(e) => setClarifyText(e.target.value)}
            />
            <div className="settings-row" style={{ marginTop: 6 }}>
              <button
                className="btn btn-sm btn-primary"
                disabled={clarifyBusy || !clarifyText.trim()}
                onClick={handleGetClarificationSuggestions}
              >
                Get suggestions
              </button>
            </div>
            {clarifyError ? <ErrorState error={clarifyError} /> : null}
            {clarifyUnavailable ? (
              <p className="hint" style={{ margin: "6px 0 0" }}>
                We couldn&apos;t analyze this right now — try again in a moment.
              </p>
            ) : null}
            {clarifyProposals && clarifyProposals.length === 0 && !clarifyUnavailable ? (
              <p className="hint" style={{ margin: "6px 0 0" }}>
                That didn&apos;t match any of the items above — try being more specific.
              </p>
            ) : null}
            {clarifyProposals && clarifyProposals.length > 0 ? (
              <div style={{ marginTop: 8 }}>
                <ul className="question-list">
                  {clarifyProposals.map((p) => (
                    <li key={p.field_key} className="question-card">
                      <label className="question-option">
                        <input
                          type="checkbox"
                          checked={clarifyChecked.has(p.field_key)}
                          disabled={clarifyBusy}
                          onChange={(e) =>
                            setClarifyChecked((prev) => {
                              const next = new Set(prev);
                              if (e.target.checked) next.add(p.field_key);
                              else next.delete(p.field_key);
                              return next;
                            })
                          }
                        />{" "}
                        <strong>{p.label}</strong>: {p.value}
                      </label>
                    </li>
                  ))}
                </ul>
                <button
                  className="btn btn-sm btn-primary"
                  disabled={clarifyBusy || clarifyChecked.size === 0}
                  onClick={handleConfirmClarifications}
                >
                  Confirm
                </button>
              </div>
            ) : null}
          </div>
        </section>
      ) : null}

      {/* unit U5 (VD15, ADR 0146 §3): the product's own name — a separate fact from the
          org's, seeded once, renamed only here, admin-only. */}
      <div className="settings-row" style={{ alignItems: "center", margin: "8px 0" }}>
        <h2 style={{ margin: 0 }}>{profile?.name ?? "Your product"}</h2>
        {isAdmin && !renameOpen && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setRenameValue(profile?.name ?? "");
              setRenameError(null);
              setRenameOpen(true);
            }}
          >
            Rename
          </button>
        )}
      </div>
      {isAdmin && renameOpen && (
        <div className="settings-row" style={{ alignItems: "center", margin: "0 0 8px" }}>
          <label className="sr-only" htmlFor="product-rename-input">
            Product name
          </label>
          <input
            id="product-rename-input"
            className="input"
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            disabled={renameBusy}
          />
          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={renameBusy || renameValue.trim().length === 0}
            onClick={handleRenameProduct}
          >
            Save
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={renameBusy}
            onClick={() => setRenameOpen(false)}
          >
            Cancel
          </button>
          {renameError ? <ErrorState error={renameError} /> : null}
        </div>
      )}

      {/* unit U5 (ADR 0145 §1, VD4): the stepper is the page — connect → read → answer →
          review the draft → sign it off, one step open at a time. */}
      <StepList
        journey={journey}
        activeKey={activeKey}
        onToggle={(key) => setManualOpen(key)}
        stepRefs={stepRefs}
        renderBody={renderStepBody}
        orgId={orgId}
        isAdmin={isAdmin}
        busy={busy}
        onAction={handleAction}
        onAskForSignoff={handleAskAllSignoffs}
      />

      {/* unit U5 (VD4): everything that isn't one of the five steps, unchanged, collapsed
          by default. */}
      <details className="card">
        <summary>More about your product</summary>
        {productId && (
          <ImportPanel
            productId={productId}
            isAdmin={isAdmin}
            repositoriesAnswered={repositoriesAnswered}
            blocks={blocks}
            onImported={() => reloadRoster(productId)}
          />
        )}
        <ConnectionsBetweenParts seams={seams} error={seamsError} />
        <BenchmarkPanel orgId={orgId} />
        <ProductVisionLinks orgId={orgId} repos={repos} error={reposError} />
      </details>
    </div>
  );
}
