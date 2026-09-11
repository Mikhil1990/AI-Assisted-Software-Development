import Markdown from "./Markdown";
import { Disclosure } from "./ui";
import { PACKET_CONTENTS } from "../copy";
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
    { key: "slice", label: "Slice" },
    { key: "seam_contracts", label: "Seam contracts" },
    { key: "dossier_id", label: "Dossier" },
    { key: "repo_connection_id", label: "Repository" },
    { key: "feature_description", label: "Feature description" },
    { key: "note", label: "Note" },
    { key: "unknown_consumer_seams", label: "Unknown consumer seams" },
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
  const parts = Object.entries(obj)
    .filter(([, v]) => v !== null && v !== undefined && typeof v !== "object")
    .map(([k, v]) => `${k}: ${v}`);
  return parts.length ? parts.join(" · ") : "(empty)";
}

function FieldValue({ value }: { value: unknown }) {
  if (typeof value === "string") {
    return value.trim() ? (
      <Markdown>{value}</Markdown>
    ) : (
      <p className="hint">{PACKET_CONTENTS.noneGiven}</p>
    );
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <p className="hint">{PACKET_CONTENTS.noneGiven}</p>;
    return (
      <ul>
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

// unit S7 (ADR 0113 §1, VD7): renders one packet's payload for a reader, before every
// Sign control. Keys starting `_` and `shape_review` are never in FIELD_MAP above, so
// they never appear here — only in the raw disclosure, which carries every key
// unfiltered. Rendering never changes what is signed (VD11): this reads `payload_json`
// as stored and nothing here is sent anywhere.
export default function PacketContents({ packet }: { packet: Packet }) {
  const fields = FIELD_MAP[packet.type];
  const payload = packet.payload_json ?? {};
  return (
    <div className="feature-spec-build">
      {fields ? (
        fields.map(({ key, label }) => {
          const value = payload[key];
          // unit A7 (ADR 0114 §2/§3, VD7): every other missing optional field is simply
          // skipped (unchanged) — `plain_summary` is the one exception, said plainly
          // rather than silently absent, since it is what a busy signer reads first.
          if (value === undefined) {
            if (key !== "plain_summary") return null;
            return (
              <div key={key}>
                <h3>{label}</h3>
                <p className="hint">{PACKET_CONTENTS.noSummaryProduced}</p>
              </div>
            );
          }
          return (
            <div key={key}>
              <h3>{label}</h3>
              <FieldValue value={value} />
            </div>
          );
        })
      ) : (
        <p className="hint">{PACKET_CONTENTS.unknownType}</p>
      )}
      <Disclosure open={false} summary={PACKET_CONTENTS.rawPayloadSummary}>
        <pre className="report">{JSON.stringify(payload, null, 2)}</pre>
      </Disclosure>
    </div>
  );
}
