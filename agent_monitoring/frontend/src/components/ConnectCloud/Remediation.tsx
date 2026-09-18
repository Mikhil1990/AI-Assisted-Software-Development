// The remediation guide and the corrected-artifact renderer (unit R15).
//
// Split out of the former single-file components/ConnectCloud.tsx.

import type {
  CloudGrant,
  CloudRemediationGuide,
  CloudRendererCorrection,
} from "../../types";
import { ProviderFailure } from "./ProviderResponse";
import { CODE_BLOCK, NOTE, TEXT } from "./ui";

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
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken p-3">
      <p className={NOTE}>{REMEDIATION_PROVENANCE_LABEL[guide.provenance]}</p>
      {guide.steps.length > 0 && (
        <ol className="m-0 flex list-decimal flex-col gap-1 pl-5 text-sm text-fg">
          {guide.steps.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
      )}
      {/* Two shapes share this one field. When `unrecognised` is false, `explanation` is OUR
          prose about a class we know. When it is true, `explanation` IS the provider's
          byte-equal text, so it goes through the raw renderer, verbatim and selectable. */}
      {guide.unrecognised ? (
        <ProviderFailure
          raw={guide.explanation}
          unrecognisedCopy="We don’t recognise this error your cloud returned. Here it is exactly as your cloud sent it:"
          label="Show your cloud’s exact response"
        />
      ) : (
        <p className={`${TEXT} whitespace-pre-wrap`}>{guide.explanation}</p>
      )}
      {guide.command && (
        <pre className={CODE_BLOCK}>
          <code>{guide.command}</code>
        </pre>
      )}
      {guide.retry_offered && (
        <p className={NOTE}>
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
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-sunken p-3">
      <p className="m-0 text-sm font-semibold text-fg">Corrected connect artifact</p>
      {correction.message && <p className={TEXT}>{correction.message}</p>}
      {correction.diff && (
        <pre className={CODE_BLOCK}>
          <code>{correction.diff}</code>
        </pre>
      )}
      <pre className={CODE_BLOCK}>
        <code>{correction.corrected_artifact}</code>
      </pre>
    </div>
  );
}
