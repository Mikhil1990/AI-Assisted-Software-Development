// The post-connect evidence panel — what the grant CANNOT do (unit R14, ADR 0082 §5).
//
// Split out of the former single-file components/ConnectCloud.tsx.

import { CheckCircle2, CircleDashed } from "lucide-react";
import { relativeTime } from "../../format";
import type {
  CloudGrant,
} from "../../types";
import { CLOUD_AUDIT_GUIDE_COPY, CLOUD_AUDIT_TRAIL, CLOUD_SCOPES, GCP_SCRIPT_OUTPUT_EVIDENCE_COPY } from "./copy";

// unit R14 tasks/03 — the evidence panel (ADR 0082 §5). Rendered once a grant is connected:
// what it CANNOT do, from stored classified evidence only, plus a pointer to the customer's
// own audit trail. No probe runs here (Criteria 9, 10) — it renders `grant`, dated.
export function EvidencePanel({ grant, cloud }: { grant: CloudGrant; cloud: string }) {
  const scopeOptions = CLOUD_SCOPES[cloud] ?? [];
  const notRequested = scopeOptions.filter((s) => !grant.feature_scopes.includes(s.key));
  // "A read that was attempted and refused" — from the stored check array, nothing
  // re-derived. Branch STRICTLY on the server-computed `denial_is_evidence` (ADR 0081 §5):
  // `permission_denied` → a verified boundary; anything else (a `service_disabled`, an
  // unclassified denial) → inconclusive, in those words, shown but never counted.
  const denials = (grant.checks ?? []).filter((c) => c.ok === false);
  const gatheredAt = grant.last_validated_at ?? grant.last_check_attempted_at;
  const audit = CLOUD_AUDIT_TRAIL[cloud];
  const extPrefix = grant.external_id ? grant.external_id.slice(0, 8) : null;

  return (
    <div className="cloud-evidence">
      <h4 style={{ margin: "12px 0 4px" }}>What this connection cannot do</h4>
      {gatheredAt && (
        <p className="hint" style={{ margin: "0 0 8px" }}>
          Evidence gathered {relativeTime(gatheredAt)}. It is not re-checked when you open
          this page — staleness is shown, never chased.
        </p>
      )}

      {notRequested.length > 0 && (
        <>
          <p className="hint" style={{ margin: "0 0 4px" }}>
            You did not grant these scopes, so the artifact you ran contains no permission
            for them — the identity it created cannot perform them at all:
          </p>
          <ul className="onboarding-checklist">
            {notRequested.map((s) => (
              <li key={s.key}>
                <span className="step-icon">
                  <CheckCircle2 size={14} />
                </span>{" "}
                {s.label}{" "}
                <span className="hint" style={{ margin: 0 }}>
                  — not requested; not readable
                </span>
              </li>
            ))}
          </ul>
        </>
      )}

      {denials.length > 0 && (
        <ul className="onboarding-checklist">
          {denials.map((c) =>
            c.denial_is_evidence ? (
              <li key={c.check}>
                <span className="step-icon">
                  <CheckCircle2 size={14} />
                </span>{" "}
                <strong>Verified boundary:</strong> a <code>{c.check}</code> read was
                evaluated by your cloud and refused.{" "}
                <span className="hint" style={{ margin: 0 }}>
                  {c.detail}
                </span>{" "}
                This is direct evidence the grant does not carry that access.
              </li>
            ) : (
              <li key={c.check}>
                <span className="step-icon warn">
                  <CircleDashed size={14} />
                </span>{" "}
                <strong>Inconclusive:</strong> the <code>{c.check}</code> read did not
                establish a permission boundary.{" "}
                <span className="hint" style={{ margin: 0 }}>
                  {c.detail}
                </span>{" "}
                {c.failure_class === "service_disabled"
                  ? "The API is switched off in your project — a one-command fix that is " +
                    "identical on an over-privileged account, so it tells us nothing about " +
                    "permissions."
                  : "This is not counted as proof of anything about what the grant can read."}
              </li>
            )
          )}
        </ul>
      )}

      {cloud === "gcp" && (
        <details className="cloud-what-stops-you">
          <summary>The connect script already printed your proof</summary>
          <p className="hint" style={{ marginTop: 8 }}>
            {GCP_SCRIPT_OUTPUT_EVIDENCE_COPY}
          </p>
        </details>
      )}

      {audit && (
        <div className="cloud-audit-trail" style={{ marginTop: 12 }}>
          <h4 style={{ margin: "0 0 4px" }}>Verify this yourself, in your own logs</h4>
          <p className="hint" style={{ margin: "0 0 4px" }}>
            {audit.how}
          </p>
          {cloud === "aws" && (
            <p className="hint" style={{ margin: "0 0 4px" }}>
              The caller identity to filter on is{" "}
              <code>
                {`arn:aws:sts::<account>:assumed-role/VyomGridFederatedReadRole-${
                  extPrefix ?? "<external-id prefix>"
                }/vyomgrid-${extPrefix ?? "<external-id prefix>"}…`}
              </code>{" "}
              — both the role name and the session name carry this grant's{" "}
              <code>external_id</code>.
            </p>
          )}
          <p className="hint" style={{ margin: "0 0 4px" }}>
            <a href={audit.url} target="_blank" rel="noopener noreferrer">
              Open {audit.name}
            </a>
          </p>
          <p className="hint" style={{ margin: 0 }}>
            {CLOUD_AUDIT_GUIDE_COPY}
          </p>
        </div>
      )}
    </div>
  );
}

