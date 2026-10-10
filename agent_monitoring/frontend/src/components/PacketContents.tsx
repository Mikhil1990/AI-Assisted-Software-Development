import Markdown from "./Markdown";
import { PROSE, RawJson, Reveal, SubHeading } from "./card-parts";
import { PACKET_CONTENTS, decisionRowLine, humaniseKey } from "../copy";
import type { Packet } from "../types";

interface FieldSpec {
  key: string;
  label: string;
}

// unit S7 (ADR 0113 §1/VD7): a per-type field map — label and display order only,
// mirroring `PACKET_TYPES`' `required_fields` + `optional_fields`
// (agent_monitoring/packet_types.py). How a field renders is decided from its runtime
// value below (string / list of strings / list of objects), not from this map.
// `feature_spec` additionally carries `spec_markdown` — the document text a PM actually
// signs — which packet_types.py does not declare as required/optional (ADR 0099 froze
// the producer/consumer shape, not every payload key).
const FIELD_MAP: Record<string, FieldSpec[]> = {
  feature_intent: [
    { key: "summary", label: "Summary" },
    { key: "business_goal", label: "Business goal" },
    { key: "success_criteria", label: "Success criteria" },
  ],
  feature_spec: [
    // unit A7 (ADR 0114 §1/§2/§3, VD1/VD6): the summary leads — first entry, existing
    // fields keep their order after it. `summary` (the first-line-of-request field) is
    // untouched and keeps its own separate label (Review Note 3).
    { key: "plain_summary", label: PACKET_CONTENTS.plainSummaryLabel },
    { key: "summary", label: "Summary" },
    { key: "spec_markdown", label: "The spec" },
    { key: "alternatives_considered", label: PACKET_CONTENTS.alternativesLabel },
    { key: "acceptance_criteria", label: "Acceptance criteria" },
    { key: "out_of_scope", label: "Out of scope" },
    // ADR 0247: the risks Design itself found in how to build it (the Analysis risks stay theirs).
    { key: "design_risks", label: "Design risks" },
    // unit U13 (ADR 0190 §1/§3): the decision ledger — verified first, then what is still open.
    // Optional payload keys, so a packet without them skips both (never an empty block); the
    // open rows are content in front of the Sign control, never a gate on it.
    { key: "decisions_verified", label: PACKET_CONTENTS.decisionsVerifiedLabel },
    { key: "decisions_required", label: PACKET_CONTENTS.decisionsRequiredLabel },
    // spec phase-b/92 VD9 (ADR 0252 §1): the evidence page — rendered by `EvidencePage`
    // below, not the generic list path. Absent key → skipped like any optional field.
    { key: "evidence", label: PACKET_CONTENTS.evidenceLabel },
  ],
  ux_intent: [
    { key: "summary", label: "Summary" },
    { key: "wireframe_refs", label: "Wireframe references" },
    { key: "flows", label: "Flows" },
  ],
  test_plan: [
    { key: "cases", label: "Cases" },
    { key: "coverage_notes", label: "Coverage notes" },
  ],
  repo_handoff: [
    { key: "slice", label: "Parts it touches" },
    { key: "seam_contracts", label: "Shared interfaces" },
    { key: "dossier_id", label: "Feature" },
    { key: "repo_connection_id", label: "Repository" },
    { key: "feature_description", label: "Feature description" },
    { key: "note", label: "Note" },
    { key: "unknown_consumer_seams", label: "Shared interfaces with unconfirmed users" },
  ],
  deployment_view: [
    // unit A7 (ADR 0114 §2/§3, VD2/VD6): from the Infrastructure narration that already
    // runs — fail-open, so its absence (Review Note 5) is shown, not hidden.
    { key: "plain_summary", label: PACKET_CONTENTS.plainSummaryLabel },
    { key: "resources", label: "Resources" },
    { key: "drift", label: "Drift" },
    { key: "pipeline_status", label: "Pipeline status" },
  ],
};

// A list-of-objects item ("one line per item") — join the item's own primitive fields,
// leaning on whichever of `name`/`description` it has for a readable lead, falling back
// to every primitive key it carries.
function objectLine(obj: Record<string, unknown>): string {
  if ("question" in obj && "answer" in obj) return decisionRowLine(obj); // a decision-ledger row (ADR 0246)
  const parts = Object.entries(obj)
    .filter(([, v]) => v !== null && v !== undefined && typeof v !== "object")
    .map(([k, v]) => `${humaniseKey(k)}: ${v}`);
  return parts.length ? parts.join(" · ") : "(empty)";
}

function FieldValue({ value }: { value: unknown }) {
  if (typeof value === "string") {
    return value.trim() ? (
      <Markdown>{value}</Markdown>
    ) : (
      <p className="m-0 text-sm text-faint">{PACKET_CONTENTS.noneGiven}</p>
    );
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <p className="m-0 text-sm text-faint">{PACKET_CONTENTS.noneGiven}</p>;
    return (
      <ul className="m-0 flex list-disc flex-col gap-1 pl-5 text-sm text-fg">
        {value.map((v, i) => (
          <li key={i}>
            {v !== null && typeof v === "object" ? objectLine(v as Record<string, unknown>) : String(v)}
          </li>
        ))}
      </ul>
    );
  }
  // Object / other shapes: not one of the three documented cases — left to the raw
  // payload disclosure below rather than guessed at.
  return null;
}

// spec phase-b/92 VD4/VD9: `evidence` is `{status, items[], calls, error?}`; an item may carry
// `also_in` (the same statement on other pages, VD3 note 2026-10-04). Shown as a list,
// never as JSON (Review Note 7). An unrecognised shape renders nothing here; the raw
// disclosure still carries it.
// ADR 0259: on `partial` and `failed`, `failed_batches` names the sources that were not read.
function EvidenceNotRead({ value }: { value: unknown }) {
  const batches = Array.isArray(value) ? (value as Record<string, unknown>[]) : [];
  if (batches.length === 0) return null;
  const label = (src: string) =>
    src.startsWith("brain ")
      ? PACKET_CONTENTS.evidenceSourceBrain + src.slice(6)
      : src.startsWith("repo_docs ")
        ? PACKET_CONTENTS.evidenceSourceRepoDocs + src.slice(10)
        : src;
  const sources = [...new Set(batches.flatMap((b) => (Array.isArray(b.sources) ? b.sources.map((x) => label(String(x))) : [])))];
  const reasons = [...new Set(batches.map((b) => String(b.error ?? "")).filter(Boolean))];
  return (
    <p className="m-0 text-sm text-fg">
      {PACKET_CONTENTS.evidenceNotRead} {sources.join(", ")} ({reasons.join("; ")})
    </p>
  );
}

function EvidencePage({ value }: { value: unknown }) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return null;
  const ev = value as { status?: string; items?: unknown; error?: unknown; failed_batches?: unknown };
  if (ev.status === "failed") {
    return (
      <div className="flex flex-col gap-1">
        <p className="m-0 text-sm text-fg">
          {PACKET_CONTENTS.evidenceFailed} {String(ev.error ?? "")}
        </p>
        <EvidenceNotRead value={ev.failed_batches} />
      </div>
    );
  }
  const items = Array.isArray(ev.items) ? (ev.items as Record<string, unknown>[]) : [];
  if (ev.status === "partial" && items.length === 0) {
    return (
      <div className="flex flex-col gap-1">
        <p className="m-0 text-sm text-faint">{PACKET_CONTENTS.evidencePartialEmpty}</p>
        <EvidenceNotRead value={ev.failed_batches} />
      </div>
    );
  }
  if (ev.status === "empty" || items.length === 0) {
    return <p className="m-0 text-sm text-faint">{PACKET_CONTENTS.evidenceEmpty}</p>;
  }
  return (
    <div className="flex flex-col gap-2">
      <ul className="m-0 flex list-none flex-col gap-2 p-0 text-sm text-fg">
        {items.map((it, i) => (
          <li key={String(it.id ?? i)} className="flex flex-col gap-0.5">
            <span>
              <strong>{String(it.id ?? "")}</strong> · {it.source === "brain" ? PACKET_CONTENTS.evidenceSourceBrain : PACKET_CONTENTS.evidenceSourceRepoDocs}
              {String(it.ref ?? "")}
            </span>
            {Array.isArray(it.also_in) && it.also_in.length > 0 && (
              <span className="text-faint">
                {PACKET_CONTENTS.evidenceAlsoIn}{" "}
                {(it.also_in as Record<string, unknown>[])
                  .map((w) => (w.source === "brain" ? PACKET_CONTENTS.evidenceSourceBrain : PACKET_CONTENTS.evidenceSourceRepoDocs) + String(w.ref ?? ""))
                  .join(", ")}
              </span>
            )}
            <blockquote className="m-0 border-l-2 border-border pl-3 text-muted">{String(it.quote ?? "")}</blockquote>
            <span className="text-muted">{String(it.why ?? "")}</span>
          </li>
        ))}
      </ul>
      {ev.status === "partial" && <EvidenceNotRead value={ev.failed_batches} />}
    </div>
  );
}

// unit S7 (ADR 0113 §1, VD7): renders one packet's payload for a reader, before every
// Sign control. Keys starting `_` and `shape_review` are never in FIELD_MAP above, so
// they never appear here — only in the raw disclosure, which carries every key
// unfiltered. Rendering never changes what is signed (VD11): this reads `payload_json`
// as stored and nothing here is sent anywhere.
export default function PacketContents({ packet }: { packet: Packet }) {
  const fields = FIELD_MAP[packet.type];
  const payload = packet.payload_json ?? {};
  return (
    <div className={`flex flex-col gap-3 ${PROSE}`}>
      {fields ? (
        fields.map(({ key, label }) => {
          const value = payload[key];
          // unit A7 (ADR 0114 §2/§3, VD7): every other missing optional field is simply
          // skipped (unchanged) — `plain_summary` is the one exception, said plainly
          // rather than silently absent, since it is what a busy signer reads first.
          if (value === undefined) {
            if (key !== "plain_summary") return null;
            return (
              <section key={key} className="flex flex-col gap-1">
                <SubHeading>{label}</SubHeading>
                <p className="m-0 text-sm text-muted">{PACKET_CONTENTS.noSummaryProduced}</p>
              </section>
            );
          }
          return (
            <section key={key} className="flex flex-col gap-1">
              <SubHeading>{label}</SubHeading>
              {key === "evidence" ? <EvidencePage value={value} /> : <FieldValue value={value} />}
            </section>
          );
        })
      ) : (
        <p className="m-0 text-sm text-muted">{PACKET_CONTENTS.unknownType}</p>
      )}
      <Reveal label={PACKET_CONTENTS.rawPayloadSummary}>
        <RawJson value={payload} />
      </Reveal>
    </div>
  );
}
