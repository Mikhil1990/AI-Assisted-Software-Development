// The remediation guide and the corrected-artifact renderer (unit R15).
//
// Split out of the former single-file components/ConnectCloud.tsx.

import type {
  CloudGrant,
  CloudRemediationGuide,
  CloudRendererCorrection,
} from "../../types";
import { ProviderFailure } from "./ProviderResponse";

export const REMEDIATION_PROVENANCE_LABEL: Record<CloudRemediationGuide["provenance"], string> = {
  knowledge_base: "Known fix",
  model_proposal: "Suggested — from reading your cloud's error",
  unavailable: "Detailed diagnosis unavailable",
};

// unit R15 tasks/01, ADR 0083 — T1 Guide. Rendered from the LAST validate RESPONSE, not the
// stored grant: it is a per-attempt aid tied to clicking Verify, not durable evidence (the
// classified evidence on the grant row is what persists — R13). Every field shown here is
// server-provided and typed (`CloudRemediationGuide`); the steps come from a deterministic
// per-class list, and there is no raw-model-text field to render (VD11). It stays silent
// while a first `not_propagated` failure is still provisional — same rule ValidationReport
// uses — so "wait and retry" is said once, not twice (spec Criterion 9).
export function RemediationGuide({
  guide,
  status,
  attempts,
}: {
  guide: CloudRemediationGuide | null;
  status: CloudGrant["status"];
  attempts: number;
}) {
  if (!guide || status === "active") return null;
  const provisional =
    attempts <= 1 && (!guide.failure_class || guide.failure_class === "not_propagated");
  if (provisional) return null;

  return (
    <div className="cloud-remediation-guide">
      <p className="hint" style={{ margin: "0 0 4px" }}>
        {REMEDIATION_PROVENANCE_LABEL[guide.provenance]}
      </p>
      {guide.steps.length > 0 && (
        <ol className="onboarding-checklist" style={{ margin: "0 0 8px" }}>
          {guide.steps.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
      )}
      {/* Two shapes share this one field. When `unrecognised` is false, `explanation` is
          OUR prose about a class we know, and it reads as prose. When it is true,
          `explanation` IS the provider's byte-equal text (connector_remediation.py, the
          `unclassified` branch) — so it goes through the raw renderer, which keeps it
          verbatim and selectable, and a rule-based hedged headline is offered above it
          when one of `knownErrors.ts`'s patterns fits. On no match the wording is the one
          that always shipped: we say plainly that we do not recognise it. */}
      {guide.unrecognised ? (
        <ProviderFailure
          raw={guide.explanation}
          unrecognisedCopy="We don’t recognise this error your cloud returned. Here it is exactly as your cloud sent it:"
          label="Show your cloud’s exact response"
        />
      ) : (
        <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{guide.explanation}</p>
      )}
      {guide.command && (
        <pre
          className="cloud-remediation"
          style={{ margin: "8px 0 0", whiteSpace: "pre-wrap" }}
        >
          <code>{guide.command}</code>
        </pre>
      )}
      {guide.retry_offered && (
        <p className="hint" style={{ margin: "8px 0 0" }}>
          Once that is done, click <strong>Verify connection</strong> again.
        </p>
      )}
    </div>
  );
}

// unit R15 tasks/03 — T2 re-render. `correction.diff` is a unified diff against the
// artifact the customer already ran; it can be empty (nothing textually changed) and the
// message below is still shown, because the grant was still demoted to `pending` (Step 3)
// — never silently, even when there is nothing to show a diff of.
export function RendererCorrection({ correction }: { correction: CloudRendererCorrection | null }) {
  if (!correction || !correction.corrected_artifact) return null;
  return (
    <div className="cloud-remediation-guide">
      <p style={{ margin: "0 0 4px", fontWeight: 600 }}>Corrected connect artifact</p>
      {correction.message && (
        <p style={{ margin: "0 0 8px" }}>{correction.message}</p>
      )}
      {correction.diff && (
        <pre
          className="cloud-remediation"
          style={{ margin: "0 0 8px", whiteSpace: "pre-wrap" }}
        >
          <code>{correction.diff}</code>
        </pre>
      )}
      <pre className="cloud-remediation" style={{ margin: 0, whiteSpace: "pre-wrap" }}>
        <code>{correction.corrected_artifact}</code>
      </pre>
    </div>
  );
}

