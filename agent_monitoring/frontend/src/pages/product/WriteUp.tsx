import { useEffect, useState } from "react";
import { FileText, PenLine } from "lucide-react";
import { fetchBaselineSection, openSectionRatification, saveBaselineSection, type BaselineSectionRow } from "../../api";
import { VISION_SECTION_SUBMIT } from "../../copy";
import type { Approval } from "../../types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Clamped, INPUT } from "../../components/card-parts";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import Markdown from "../../components/Markdown";
import { useToast } from "../../components/Toast";
import { SECTION_OWNERSHIP } from "./sectionOwnership";
import { codeCheckedLine, sectionLabel, sectionState } from "./sections";
import { CARD, CARD_BODY, CARD_HEAD, CARD_TITLE, LINE } from "./ui";

type Slot = (typeof SECTION_OWNERSHIP)[number];

function isAuthored(producedBy: string | null): boolean {
  return !!producedBy && producedBy.startsWith("authored:");
}

// ADR 0144 §1: a row whose `produced_by` is set and not `authored:*` is currently derived
// from the code — the server refuses a hand-overwrite of it (409), so no editor is offered.
function isDerived(row: BaselineSectionRow | undefined): boolean {
  return !!row && !!row.produced_by && !isAuthored(row.produced_by);
}

// One section's text, read through the repo-scoped route this page has always used.
// Keyed on the row's version by the caller, so a save shows the new text.
function SectionExcerpt({ orgId, repoId, slotKey }: { orgId: string; repoId: string; slotKey: string }) {
  const [text, setText] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchBaselineSection(orgId, repoId, slotKey)
      .then((d) => setText(d.text))
      .catch(setError)
      .finally(() => setLoading(false));
  }, [orgId, repoId, slotKey]);

  if (error) return <ErrorState error={error} />;
  if (loading) return <Loading />;
  if (!text?.trim()) return <p className={LINE}>This section is empty.</p>;
  return (
    <Clamped>
      <Markdown>{text}</Markdown>
    </Clamped>
  );
}

// The authoring box for a section nobody derives yet (unit D5, ADR 0076). Same routes as
// before: `POST /api/baseline/sections` to save, `openSectionRatification` to ask for
// sign-off. A save of byte-identical text is said so, not claimed as a change.
function SectionEditor({
  orgId,
  repoId,
  slot,
  row,
  onSaved,
  onClose,
}: {
  orgId: string;
  repoId: string;
  slot: Slot;
  row: BaselineSectionRow | undefined;
  onSaved: () => void;
  onClose: () => void;
}) {
  const [text, setText] = useState("");
  const [loadedVersion, setLoadedVersion] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [unchanged, setUnchanged] = useState(false);
  const toast = useToast();

  useEffect(() => {
    setLoading(true);
    setError(null);
    setUnchanged(false);
    if (!row) {
      // An absent section has no text to load — start from an empty draft.
      setText("");
      setLoadedVersion(null);
      setLoading(false);
      return;
    }
    fetchBaselineSection(orgId, repoId, slot.key)
      .then((d) => {
        setText(d.text);
        setLoadedVersion(d.version);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }, [orgId, repoId, slot.key, row?.version]);

  async function handleSave() {
    setBusy(true);
    setError(null);
    setUnchanged(false);
    try {
      const result = await saveBaselineSection(repoId, slot.key, text);
      if (loadedVersion != null && result.version === loadedVersion) {
        setUnchanged(true);
      } else {
        setLoadedVersion(result.version);
        toast("Saved");
        onClose();
      }
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Loading />;
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={`write-${slot.key}`} className="sr-only">
        {sectionLabel(slot.key)}
      </label>
      <textarea
        id={`write-${slot.key}`}
        className={`${INPUT} min-h-40 w-full resize-y leading-relaxed`}
        rows={10}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setUnchanged(false);
        }}
        placeholder={`Describe this part of your product as you intend it. The ${slot.personaLabel} signs it off.`}
      />
      {error ? <ErrorState error={error} /> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={busy || !text.trim()} loading={busy} onClick={handleSave}>
          Save
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={onClose}>
          Cancel
        </Button>
        {unchanged && <span className="text-xs text-muted">Nothing changed since the last save.</span>}
      </div>
    </div>
  );
}

function SectionCard({
  orgId,
  repoId,
  slot,
  row,
  gate,
  onChanged,
}: {
  orgId: string;
  repoId: string;
  slot: Slot;
  row: BaselineSectionRow | undefined;
  gate: Approval | undefined;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const toast = useToast();
  const state = row ? sectionState(row, gate) : null;
  const derived = isDerived(row);

  async function handleAskForSignoff() {
    if (!row) return;
    setBusy(true);
    setError(null);
    try {
      await openSectionRatification(row.id, slot.persona);
      toast(`Sent to the ${slot.personaLabel} for sign-off`);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className={CARD} id={`section-${slot.key}`}>
      <header className={CARD_HEAD}>
        <h3 className={`${CARD_TITLE} flex-1`}>{sectionLabel(slot.key)}</h3>
        {state ? <Badge tone={state.tone}>{state.word}</Badge> : <Badge>Not written yet</Badge>}
      </header>
      <div className={CARD_BODY}>
        <p className="m-0 text-xs text-muted">
          {row ? (derived ? "Written from your code" : "Written by a person") : "Nobody has written this yet"}
          {" · "}signer: {slot.personaLabel}
          {row ? ` · ${codeCheckedLine(row)}` : ""}
        </p>
        {editing ? (
          <SectionEditor
            orgId={orgId}
            repoId={repoId}
            slot={slot}
            row={row}
            onSaved={onChanged}
            onClose={() => setEditing(false)}
          />
        ) : row ? (
          <SectionExcerpt key={row.version} orgId={orgId} repoId={repoId} slotKey={slot.key} />
        ) : null}
        {error ? <ErrorState error={error} /> : null}
        {!editing && !derived && (
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
              <PenLine className="size-3.5" aria-hidden />
              {row ? "Edit" : "Write it"}
            </Button>
            {row && row.status === "observed" && !gate && (
              <Button variant="ghost" size="sm" disabled={busy} onClick={handleAskForSignoff}>
                {VISION_SECTION_SUBMIT}
              </Button>
            )}
          </div>
        )}
      </div>
    </article>
  );
}

// The full write-up (ADR 0164 §3): all twelve sections of what the product is, as
// readable cards. One component for Product's *Full write-up* tab and the standalone
// `/repos/:repoId/vision-sections` route. Product passes its own product-wide rows in —
// the repo-scoped baseline route returns the same rows (`_app.py::api_get_repo_baseline`
// resolves the org's product) — so the tab adds no second read; the route fetches its own.
export function WriteUp({
  orgId,
  repoId,
  rows,
  error,
  openGates,
  onChanged,
}: {
  orgId: string;
  repoId: string;
  rows: BaselineSectionRow[] | null;
  error: unknown;
  openGates?: Map<string, Approval>;
  onChanged: () => void;
}) {
  if (error) return <ErrorState error={error} />;
  if (!rows) return <Loading />;
  const bySection = new Map(rows.map((r) => [r.arc42_section, r]));
  const written = SECTION_OWNERSHIP.filter((s) => bySection.has(s.key)).length;
  return (
    <div className="flex flex-col gap-4">
      <p className="m-0 flex items-center gap-2 text-sm text-muted">
        <FileText className="size-4" aria-hidden />
        {written} of {SECTION_OWNERSHIP.length} sections written. Sections written from your code update when
        understanding re-runs; the rest can be written by hand.
      </p>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        {SECTION_OWNERSHIP.map((slot) => {
          const row = bySection.get(slot.key);
          return (
            <SectionCard
              key={slot.key}
              orgId={orgId}
              repoId={repoId}
              slot={slot}
              row={row}
              gate={row ? openGates?.get(row.id) : undefined}
              onChanged={onChanged}
            />
          );
        })}
      </div>
    </div>
  );
}
