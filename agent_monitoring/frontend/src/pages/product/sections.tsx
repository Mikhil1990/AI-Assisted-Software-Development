import { useEffect, useState } from "react";
import { BookOpen, MessageSquarePlus, MessageSquareText } from "lucide-react";
import {
  ApiError,
  approveApproval,
  createProductNote,
  fetchProductBaselineSection,
  rejectApproval,
  withdrawProductNote,
  type BaselineSectionDetail,
  type BaselineSectionRow,
} from "../../api";
import { ARC42_SECTION_LABEL, CODE_CHECKED, personaLabel, SECTION_RATIFICATION } from "../../copy";
import { formatDateTime } from "../../format";
import type { Approval, ProductQuestion } from "../../types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Clamped, INPUT } from "../../components/card-parts";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import Markdown from "../../components/Markdown";
import SectionDelta from "../../components/SectionDelta";
import { SECTION_OWNERSHIP } from "./sectionOwnership";
import { LINE } from "./ui";

export function sectionLabel(arc42Section: string): string {
  return ARC42_SECTION_LABEL[arc42Section] ?? `Section ${arc42Section}`;
}

// spec phase-b/95 VD7: the section's last code check, as one line (never colour alone).
export function codeCheckedLine(row: { code_checked_at?: string | null }): string {
  return row.code_checked_at ? `${CODE_CHECKED.since} ${formatDateTime(row.code_checked_at)}` : CODE_CHECKED.never;
}

// A section's state as one word on a badge (ADR 0145: never colour alone). A stale
// signature is its own word and never reads as "not signed" (ADR 0039).
export function sectionState(
  row: BaselineSectionRow,
  gate: Approval | undefined,
): { word: string; tone: "success" | "warning" | "info" | "neutral" } {
  if (row.has_stale_ratification) return { word: "Needs re-signing", tone: "warning" };
  if (gate) return { word: "Waiting for sign-off", tone: "info" };
  if (row.status === "ratified") return { word: "Signed", tone: "success" };
  return { word: "Drafted", tone: "neutral" };
}

// ADR 0151 §2 narrowed ADR 0074's self-service sign-off: the server (`_require_gate_owner`)
// lets only the section's persona slot holder — who is the assignee — or an org admin sign.
// The buttons are hidden from everyone else, who would only get a 403.
export function waitingOnSomeoneElse(gate: Approval | undefined, isAdmin: boolean, currentUserId: string | null) {
  return !!gate && !isAdmin && gate.assigned_to !== currentUserId;
}

// The server's own answer (`patch_data.assignee_is_substitute`, written when the request
// opened). `null` for a request opened before it was recorded — no stand-in claim then.
export function gateAssigneeIsSubstitute(gate: Approval): boolean | null {
  try {
    const flag = JSON.parse(gate.patch_data ?? "{}").assignee_is_substitute;
    return typeof flag === "boolean" ? flag : null;
  } catch {
    return null;
  }
}

// "Waiting for <name> (<Persona>)" for the slot holder, "…, standing in for <Persona>" only
// for the admin covering an empty slot.
export function waitingForText(gate: Approval, nameFor: (userId: string) => string): string {
  const name = gate.assigned_to ? nameFor(gate.assigned_to) : "nobody yet";
  const base = `${SECTION_RATIFICATION.waitingFor} ${name}`;
  const substitute = gateAssigneeIsSubstitute(gate);
  if (!gate.persona || !gate.assigned_to || substitute === null) return base;
  const persona = personaLabel(gate.persona);
  return substitute ? `${base}, ${SECTION_RATIFICATION.standingInFor} ${persona}` : `${base} (${persona})`;
}

// An admin who is not the one the request waits on is told they may sign anyway.
export function adminMaySign(gate: Approval | undefined, isAdmin: boolean, currentUserId: string | null) {
  return !!gate && isAdmin && gate.assigned_to !== currentUserId;
}

// D4 (ADR 0144 §3): a derived section's text is read-only on Product — this only reads it,
// through the route the sign-off card already uses, and never offers a write. Rendered as
// markdown (`skipHtml`, unit S7) and clipped with *Show all*.
export function SectionText({ productId, arc42Section }: { productId: string; arc42Section: string }) {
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
  if (!detail?.text?.trim()) return <p className={LINE}>This section is empty.</p>;
  return (
    <Clamped>
      <Markdown>{detail.text}</Markdown>
    </Clamped>
  );
}

// unit U5 (ADR 0145 §2, VD6): notes only ever reach these three drafted sections — each
// has clarifications in its input document (`product_import.py::_load_product_inputs`).
// §05 and §11 draft from documents that carry no clarifications, so they get a sentence
// instead of a box (closed decision — never a box on any other section, never in the
// full write-up).
export const NOTE_SECTIONS = new Set(["01", "03", "12"]);
export const SECTION_NOTE_HINT: Record<string, string> = {
  "05": "Changes when you re-label parts in step 2.",
  "11": "Changes when a repository gains an incident write-up.",
};

// unit U5 (ADR 0145 §2, VD5/VD7): one section's active notes, plus *Suggest a change*,
// which opens the box that writes a new one. Local busy/error state, so a rejected save on
// one section never blanks another.
export function NoteBox({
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
  const [open, setOpen] = useState(false);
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
      setOpen(false);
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
    <div className="flex flex-col gap-2">
      {notes.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {notes.map((n) => (
            <li
              key={n.id}
              className="flex items-start gap-2 rounded-md border border-border bg-surface-sunken px-3 py-2 text-sm"
            >
              <MessageSquareText className="mt-0.5 size-3.5 shrink-0 text-muted" aria-hidden />
              <span className="min-w-0 flex-1 text-fg">
                {n.answer_text}
                <span className="text-xs text-muted">
                  {" — "}
                  {n.answered_by ? nameFor(n.answered_by) : "someone"}
                  {n.answered_at ? `, ${formatDateTime(n.answered_at)}` : ""}
                </span>
              </span>
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => handleWithdraw(n.id)}>
                Withdraw
              </Button>
            </li>
          ))}
        </ul>
      )}
      {open ? (
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`note-text-${section}`} className="text-xs font-medium text-muted">
            What should change in this section?
          </label>
          <textarea
            id={`note-text-${section}`}
            className={`${INPUT} min-h-20 w-full resize-y`}
            rows={3}
            maxLength={2000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={busy}
          />
          <div className="flex items-center gap-2">
            <Button size="sm" disabled={busy || !text.trim()} onClick={handleSave}>
              Save suggestion
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => {
                setOpen(false);
                setText("");
              }}
            >
              Cancel
            </Button>
            <span className="ml-auto text-xs text-faint tabular-nums">{text.length}/2000</span>
          </div>
        </div>
      ) : (
        <Button variant="secondary" size="sm" className="self-start" onClick={() => setOpen(true)}>
          <MessageSquarePlus className="size-3.5" aria-hidden />
          Suggest a change
        </Button>
      )}
      {error ? <ErrorState error={error} /> : null}
    </div>
  );
}

// Step 4's body. unit U2 (`tasks/06`, ADR 0134 §2/§3, VD7): each row's own action — *Ask
// for sign-off* on an unrequested section, *Re-sign* on a stale one (the same call), or
// "Waiting for …" once a gate is open. `openGates` is the derivation's own map (one source,
// never a second scan of `approvals`).
export function ArchitectureDescription({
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
  isAdmin,
  currentUserId,
  onOpenSignoff,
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
  isAdmin: boolean;
  currentUserId: string | null;
  onOpenSignoff: () => void;
}) {
  function sectionAction(row: BaselineSectionRow) {
    const gate = openGates.get(row.id);
    if (gate) {
      return (
        <span className="text-xs text-muted">
          {waitingForText(gate, nameFor)}
          {adminMaySign(gate, isAdmin, currentUserId) && (
            <>
              {" · "}
              <button
                type="button"
                className="cursor-pointer border-0 bg-transparent p-0 text-xs text-accent-fg underline underline-offset-2"
                onClick={onOpenSignoff}
              >
                {SECTION_RATIFICATION.adminCanSign}
              </button>
            </>
          )}
        </span>
      );
    }
    if (row.status === "ratified" && !row.has_stale_ratification) return null;
    const slot = SECTION_OWNERSHIP.find((s) => s.key === row.arc42_section);
    if (!slot) return null;
    return (
      <Button variant="secondary" size="sm" disabled={busy} onClick={() => onAsk(row.id, slot.persona)}>
        {row.has_stale_ratification ? "Re-sign" : "Ask for sign-off"}
      </Button>
    );
  }

  if (error) return <ErrorState error={error} />;
  if (!rows) return <Loading />;
  if (rows.length === 0) return <p className={LINE}>Nothing is drafted yet. It is written once your code is read.</p>;
  return (
    <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-md border border-border p-0">
      {rows.map((s) => {
        const state = sectionState(s, openGates.get(s.id));
        const isOpen = openSection === s.arc42_section;
        return (
          <li key={s.arc42_section} id={`section-${s.arc42_section}`} className="flex flex-col gap-2.5 px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-fg">{sectionLabel(s.arc42_section)}</span>
              <Badge tone={state.tone}>{state.word}</Badge>
              <span className="ml-auto flex flex-wrap items-center gap-2">
                {sectionAction(s)}
                <Button
                  variant="ghost"
                  size="sm"
                  aria-expanded={isOpen}
                  onClick={() => onToggleSection(isOpen ? null : s.arc42_section)}
                >
                  <BookOpen className="size-3.5" aria-hidden />
                  {isOpen ? "Hide" : "Read"}
                </Button>
              </span>
            </div>
            <p className="m-0 text-xs text-muted">{codeCheckedLine(s)}</p>
            {isOpen && productId && <SectionText productId={productId} arc42Section={s.arc42_section} />}
            {NOTE_SECTIONS.has(s.arc42_section) && productId ? (
              <NoteBox
                productId={productId}
                section={s.arc42_section}
                notes={notesBySection.get(s.arc42_section) ?? []}
                nameFor={nameFor}
                onChanged={onNotesChanged}
              />
            ) : SECTION_NOTE_HINT[s.arc42_section] ? (
              <p className="m-0 text-xs text-muted">{SECTION_NOTE_HINT[s.arc42_section]}</p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

// unit U5 (ADR 0145 §3, VD11): one section's inline sign-off decision — the same
// `approve`/`reject` calls the Inbox uses, through the existing routes, never a new
// approval type. Local state so a stale-on-arrival refusal (ADR 0047) or a send-back on
// one section never disturbs another's row. *Send back* opens its reason field first, as
// the Inbox's decision bar does.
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
  const [sendingBack, setSendingBack] = useState(false);
  const [rowBusy, setRowBusy] = useState(false);
  const [error, setError] = useState<{ message: string; stale: boolean } | null>(null);
  const [resolution, setResolution] = useState<{ kind: "approved" } | { kind: "rejected"; hadNotes: boolean } | null>(
    null,
  );

  const slot = SECTION_OWNERSHIP.find((s) => s.key === row.arc42_section);
  const state = sectionState(row, gate);
  const blockedForMe = waitingOnSomeoneElse(gate, isAdmin, currentUserId);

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
      setSendingBack(false);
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

  const disabled = rowBusy || busy;

  return (
    <li className="flex flex-col gap-2.5 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium text-fg">{sectionLabel(row.arc42_section)}</span>
        <Badge tone={state.tone}>{state.word}</Badge>
        {slot && <span className="text-xs text-muted">Signer: {slot.personaLabel}</span>}
        <span className="ml-auto flex flex-wrap items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => onReadIt(row.arc42_section)}>
            <BookOpen className="size-3.5" aria-hidden />
            Read it
          </Button>
          {gate ? (
            blockedForMe ? (
              <span className="text-xs text-muted">{waitingForText(gate, nameFor)}</span>
            ) : (
              <>
                {adminMaySign(gate, isAdmin, currentUserId) && (
                  <span className="text-xs text-muted">{SECTION_RATIFICATION.adminCanSign}</span>
                )}
                <Button variant="secondary" size="sm" disabled={disabled} onClick={() => setSendingBack((v) => !v)}>
                  Send back
                </Button>
                <Button variant="success" size="sm" disabled={disabled} onClick={handleApprove}>
                  Sign it off
                </Button>
              </>
            )
          ) : row.status === "ratified" && !row.has_stale_ratification ? null : slot ? (
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => onAsk(row.id, slot.persona)}>
              {row.has_stale_ratification ? "Re-sign" : "Ask for sign-off"}
            </Button>
          ) : null}
        </span>
      </div>
      {gate && <SectionDelta approvalId={gate.id} />}
      {gate && sendingBack && !blockedForMe && (
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor={`send-back-${row.id}`}>
            Why are you sending it back?
          </label>
          <input
            id={`send-back-${row.id}`}
            className={`${INPUT} min-w-0 flex-1`}
            placeholder="Why are you sending it back?"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            disabled={disabled}
          />
          <Button variant="danger" size="sm" disabled={disabled || !reason.trim()} onClick={handleReject}>
            Send back
          </Button>
        </div>
      )}
      {resolution?.kind === "approved" && <p className="m-0 text-sm text-success">Signed off.</p>}
      {resolution?.kind === "rejected" && (
        <div className="flex flex-col gap-2">
          <p className="m-0 text-sm text-muted">
            {resolution.hadNotes
              ? "Sent back. Your suggestion on this section was withdrawn; redraft to get a version without it."
              : "Sent back."}
          </p>
          {resolution.hadNotes && rerun}
        </div>
      )}
      {error && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-danger-border bg-danger-soft px-3 py-2 text-sm text-danger">
          <span className="min-w-0 flex-1">{error.message}</span>
          {error.stale && (
            <Button variant="secondary" size="sm" onClick={handleAskAgain}>
              Ask again
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

// unit U5 (ADR 0145 §3, VD11): step 5's inline decisions, one row per drafted section —
// including a section with no open gate, which keeps *Ask for sign-off*. The Inbox card is
// not reused; this calls the same `approve`/`reject` routes directly.
export function SectionSignoffList({
  rows,
  error,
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
  error: unknown;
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
  if (error) return <ErrorState error={error} />;
  if (!rows) return <Loading />;
  if (rows.length === 0) return <p className={LINE}>Nothing is drafted yet, so there is nothing to sign.</p>;
  return (
    <ul className="m-0 flex list-none flex-col divide-y divide-border rounded-md border border-border p-0">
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
