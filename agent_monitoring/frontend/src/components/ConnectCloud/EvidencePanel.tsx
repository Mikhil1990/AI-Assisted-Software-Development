// The post-connect evidence panel — what the grant CANNOT do (unit R14, ADR 0082 §5).
//
// Split out of the former single-file components/ConnectCloud.tsx.
//
// Presentation note: the two halves ("what this cannot do" and "verify this yourself")
// are now consistent cards with the same heading/hint/list rhythm, and a denial's
// provider text goes through the shared verbatim renderer rather than being inlined as a
// long hint. Nothing was cut, nothing is derived here that was not derived here before,
// and the staleness line is still stated and still never chased (ADR 0068).

import { CheckCircle2, CircleDashed } from "lucide-react";
import { relativeTime } from "../../format";
import type {
  CloudGrant,
  CloudGrantCheck,
} from "../../types";
import { CLOUD_AUDIT_GUIDE_COPY, CLOUD_AUDIT_TRAIL, CLOUD_SCOPES, GCP_SCRIPT_OUTPUT_EVIDENCE_COPY } from "./copy";
import { RawProviderResponse, summariseDetail } from "./ProviderResponse";
import { Disclosure, NOTE } from "./ui";

// One refused read. Branches STRICTLY on the server-computed `denial_is_evidence`
// (ADR 0081 §5) — a `permission_denied` is a verified boundary, anything else is
// inconclusive in those words. The client never re-derives that judgement.
function DenialRow({ check: c }: { check: CloudGrantCheck }) {
  const evidence = Boolean(c.denial_is_evidence);
  const { line, truncated } = summariseDetail(c.detail);
  return (
    <li className="flex flex-col gap-1 py-2 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-1.5 text-sm text-fg">
        <span className={evidence ? "text-success" : "text-warning"}>
          {evidence ? <CheckCircle2 className="size-4" aria-hidden /> : <CircleDashed className="size-4" aria-hidden />}
        </span>
        <strong>{evidence ? "Verified boundary:" : "Inconclusive:"}</strong>
        {evidence ? (
          <span>
            a <code>{c.check}</code> read was evaluated by your cloud and refused.
          </span>
        ) : (
          <span>
            the <code>{c.check}</code> read did not establish a permission boundary.
          </span>
        )}
      </div>
      <div className="flex flex-col gap-1.5 pl-6">
        {line && <div className={NOTE}>{line}</div>}
        {truncated && <RawProviderResponse raw={c.detail} />}
        <div className={NOTE}>
          {evidence
            ? "This is direct evidence the grant does not carry that access."
            : c.failure_class === "service_disabled"
              ? "The API is switched off in your project — a one-command fix that is " +
                "identical on an over-privileged account, so it tells us nothing about " +
                "permissions."
              : "This is not counted as proof of anything about what the grant can read."}
        </div>
      </div>
    </li>
  );
}

// unit R14 tasks/03 — the evidence panel (ADR 0082 §5). Rendered once a grant is connected:
// what it CANNOT do, from stored classified evidence only, plus a pointer to the customer's
// own audit trail. No probe runs here (Criteria 9, 10) — it renders `grant`, dated.
export function EvidencePanel({ grant, cloud }: { grant: CloudGrant; cloud: string }) {
  const scopeOptions = CLOUD_SCOPES[cloud] ?? [];
  const notRequested = scopeOptions.filter((s) => !grant.feature_scopes.includes(s.key));
  // "A read that was attempted and refused" — from the stored check array, nothing re-derived.
  const denials = (grant.checks ?? []).filter((c) => c.ok === false);
  const gatheredAt = grant.last_validated_at ?? grant.last_check_attempted_at;
  const audit = CLOUD_AUDIT_TRAIL[cloud];
  const extPrefix = grant.external_id ? grant.external_id.slice(0, 8) : null;

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-3">
      <Disclosure summary="What this connection cannot do">
        {gatheredAt && (
          <p className={NOTE}>
            Evidence gathered {relativeTime(gatheredAt)}. It is not re-checked when you open this page — staleness
            is shown, never chased.
          </p>
        )}

        {notRequested.length > 0 && (
          <>
            <p className={NOTE}>
              You did not grant these scopes, so the artifact you ran contains no permission for them — the
              identity it created cannot perform them at all:
            </p>
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {notRequested.map((s) => (
                <li key={s.key} className="flex flex-wrap items-center gap-1.5 text-sm text-fg">
                  <CheckCircle2 className="size-4 text-success" aria-hidden />
                  <span>{s.label}</span>
                  <span className={NOTE}>— not requested; not readable</span>
                </li>
              ))}
            </ul>
          </>
        )}

        {denials.length > 0 && (
          <ul className="m-0 flex list-none flex-col divide-y divide-border p-0">
            {denials.map((c) => (
              <DenialRow key={c.region ? `${c.check}@${c.region}` : c.check} check={c} />
            ))}
          </ul>
        )}

        {cloud === "gcp" && (
          <Disclosure summary="The connect script already printed your proof">
            <p className={NOTE}>{GCP_SCRIPT_OUTPUT_EVIDENCE_COPY}</p>
          </Disclosure>
        )}
      </Disclosure>

      {audit && (
        <Disclosure summary="Verify this yourself, in your own logs">
          <p className={NOTE}>{audit.how}</p>
          {cloud === "aws" && (
            <p className={NOTE}>
              The caller identity to filter on is{" "}
              <code>
                {`arn:aws:sts::<account>:assumed-role/VyomGridFederatedReadRole-${
                  extPrefix ?? "<external-id prefix>"
                }/vyomgrid-${extPrefix ?? "<external-id prefix>"}…`}
              </code>{" "}
              — both the role name and the session name carry this grant's <code>external_id</code>.
            </p>
          )}
          <p className="m-0 text-sm">
            <a href={audit.url} target="_blank" rel="noopener noreferrer">
              Open {audit.name}
            </a>
          </p>
          <p className={NOTE}>{CLOUD_AUDIT_GUIDE_COPY}</p>
        </Disclosure>
      )}
    </div>
  );
}
