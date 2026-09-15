import { Fragment, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  fetchBaseline,
  fetchBaselineSection,
  openSectionRatification,
  saveBaselineSection,
} from "../api";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { useToast } from "../components/Toast";
import type { BaselineSectionRow } from "../api";
import { VISION_SECTION_SUBMIT } from "../copy";

// The accountable persona per arc42 section (spec-ontology.md § Section ownership).
// Hard-coded here per unit D5 `tasks/02` — stable reference data, not something to
// fetch. This is the *ownership* table, distinct from `Dossier.tsx`'s SECTIONS (the
// five dossier-amendment gates, a narrower and differently-scoped mapping). Exported so
// unit U2 (`tasks/06`) can ask for a sign-off from Product without a second copy of it —
// it must match `agent_monitoring/api/_helpers.py::SECTION_ACCOUNTABLE_PERSONA`, which
// validates `persona` server-side.
export const SECTION_OWNERSHIP: { key: string; label: string; persona: string; personaLabel: string }[] = [
  { key: "01", label: "Introduction & Goals", persona: "product_manager", personaLabel: "Product Manager" },
  { key: "02", label: "Constraints", persona: "architect", personaLabel: "Architect" },
  { key: "03", label: "Context & Scope", persona: "product_manager", personaLabel: "Product Manager" },
  { key: "04", label: "Solution Strategy", persona: "architect", personaLabel: "Architect" },
  { key: "05", label: "Building Block View", persona: "architect", personaLabel: "Architect" },
  { key: "06", label: "Runtime View", persona: "architect", personaLabel: "Architect" },
  { key: "07", label: "Deployment View", persona: "sre_ops", personaLabel: "SRE / Ops" },
  { key: "08", label: "Cross-cutting Concepts", persona: "architect", personaLabel: "Architect" },
  { key: "09", label: "Architecture Decisions", persona: "architect", personaLabel: "Architect" },
  { key: "10", label: "Quality Requirements", persona: "qa_test_owner", personaLabel: "QA / Test Owner" },
  { key: "11", label: "Risks & Technical Debt", persona: "tech_lead", personaLabel: "Tech Lead" },
  { key: "12", label: "Glossary", persona: "domain_expert", personaLabel: "Domain Expert" },
];

function isAuthored(producedBy: string | null): boolean {
  return !!producedBy && producedBy.startsWith("authored:");
}

function SectionEditor({
  orgId,
  repoId,
  slot,
  row,
  onSaved,
}: {
  orgId: string;
  repoId: string;
  slot: (typeof SECTION_OWNERSHIP)[number];
  row: BaselineSectionRow | undefined;
  onSaved: () => void;
}) {
  const [text, setText] = useState("");
  const [loadedVersion, setLoadedVersion] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saved" | "unchanged">("idle");
  const toast = useToast();

  useEffect(() => {
    setLoading(true);
    setError(null);
    setSaveState("idle");
    if (!row) {
      // An absent slot has no text to load — start from an empty draft.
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
    setSaveState("idle");
    try {
      const result = await saveBaselineSection(repoId, slot.key, text);
      if (loadedVersion != null && result.version === loadedVersion) {
        setSaveState("unchanged");
      } else {
        setSaveState("saved");
        setLoadedVersion(result.version);
        toast("Saved");
      }
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRatify() {
    if (!row) return;
    setBusy(true);
    setError(null);
    try {
      await openSectionRatification(row.id, slot.persona);
      toast(`Submitted for ${slot.personaLabel} ratification`);
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" style={{ marginTop: 12 }}>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : (
        <>
          <textarea
            className="input"
            rows={10}
            style={{ width: "100%", fontFamily: "monospace" }}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setSaveState("idle");
            }}
            placeholder={`Describe "${slot.label}" as you intend it. ${slot.personaLabel} signs this off.`}
          />
          <div className="row-controls" style={{ marginTop: 8 }}>
            <button className="btn btn-primary" disabled={busy || !text.trim()} onClick={handleSave}>
              {busy ? "Saving…" : "Save"}
            </button>
            {row && row.status === "observed" && (
              <button className="btn btn-sm" disabled={busy} onClick={handleRatify}>
                {VISION_SECTION_SUBMIT}
              </button>
            )}
            {saveState === "unchanged" && <span className="hint">no change — text is byte-identical to the last save</span>}
          </div>
        </>
      )}
    </div>
  );
}

export default function VisionSections() {
  const { orgId, repoId } = useParams<{ orgId: string; repoId: string }>();
  const [rows, setRows] = useState<BaselineSectionRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [openSlot, setOpenSlot] = useState<string | null>(null);

  function load() {
    if (!orgId || !repoId) return;
    fetchBaseline(orgId, repoId).then(setRows).catch(setError);
  }

  useEffect(load, [orgId, repoId]);

  if (!orgId || !repoId) return null;

  const bysection = new Map((rows ?? []).map((r) => [r.arc42_section, r]));

  return (
    <div>
      <PageHeader
        title="Product vision"
        description="For a product you haven't built yet. Describe what you intend to build, before there is code to describe it. What you write here is treated exactly like a section we derived from a real codebase: once the code exists and says something different, this is marked out of date. It is never a target the code is measured against."
      />
      {error ? <ErrorState error={error} /> : null}
      {rows === null ? (
        <Loading />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Section</th>
                <th>Owner</th>
                <th>Status</th>
                <th>Version</th>
                <th>Produced by</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {SECTION_OWNERSHIP.map((slot) => {
                const row = bysection.get(slot.key);
                return (
                  <Fragment key={slot.key}>
                    <tr>
                      <td>
                        {slot.label}
                      </td>
                      <td className="cell-muted">{slot.personaLabel}</td>
                      <td>
                        {row ? (
                          <span className={`badge ${row.status === "ratified" ? "badge-succeeded" : "badge-queued"}`}>
                            <span className="badge-dot" />
                            {row.status === "ratified" ? "signed" : "draft"}
                          </span>
                        ) : (
                          <span className="hint">not authored yet</span>
                        )}
                      </td>
                      <td className="cell-muted">{row ? `v${row.version}` : "—"}</td>
                      <td className="cell-muted">
                        {row ? (
                          <span title={isAuthored(row.produced_by) ? "hand-authored" : "agent-derived"}>
                            {row.produced_by ?? "—"}
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <button
                          className="btn btn-sm"
                          onClick={() => setOpenSlot(openSlot === slot.key ? null : slot.key)}
                        >
                          {openSlot === slot.key ? "Close" : row ? "Edit" : "Author"}
                        </button>
                      </td>
                    </tr>
                    {openSlot === slot.key && (
                      <tr>
                        <td colSpan={6}>
                          <SectionEditor orgId={orgId} repoId={repoId} slot={slot} row={row} onSaved={load} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
