// The dated validation report and the over-privilege banner (ADR 0081).
//
// Split out of the former single-file components/ConnectCloud.tsx. The banner stays
// beside the report in one module because ADR 0081 §1 ties them: the banner must render
// whether or not the report is on screen, and keeping them together is what makes that
// contract reviewable in one place.
//
// The check list is presented compactly — one status line per check, with the provider's
// exact response one click below it (`ProviderResponse.tsx`). That is a *presentation*
// change only: the same three states, the same stored evidence, the same verbatim text,
// and the two standing explainers now said once per group instead of once per row.

import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import { failureClassLabel } from "../../copy";
import { relativeTime } from "../../format";
import type {
  CloudGrant,
  CloudGrantCheck,
} from "../../types";
import { CLOUD_FAILURE_CLASS_COPY, CLOUD_PROPAGATION_COPY, CLOUD_UNVERIFIABLE_COPY } from "./copy";
import { ProviderFailure, RawProviderResponse, summariseDetail } from "./ProviderResponse";
import { isPinningOrLeastPrivilegeCheck } from "./validation";

// What the surface says when no rule in `knownErrors.ts` recognises the provider's text.
// Unchanged in substance from what shipped: we do not claim to know, and the exact string
// follows immediately.
export const UNRECOGNISED_GRANT_ERROR_COPY =
  "We do not recognise this failure. Here is exactly what your cloud returned, unchanged:";

// The inversion, stated once per check group rather than once per matching row (it used to
// repeat verbatim under every `least_privilege`/`bound`/`scoped` check).
const LEAST_PRIVILEGE_INVERSION_COPY =
  "This platform was able to read your access configuration to run the checks marked " +
  "above — which means the role grants more than the generated least-privilege artifact " +
  "needs. On a correctly scoped grant those checks read “could not verify”, and that is " +
  "the expected result.";

const CHECK_STATE_BADGE = {
  passed: { cls: "badge badge-succeeded", label: "passed" },
  unverified: { cls: "badge badge-queued", label: "could not verify" },
  failed: { cls: "badge badge-failed", label: "failed" },
} as const;

type CheckState = keyof typeof CHECK_STATE_BADGE;

function checkState(c: CloudGrantCheck): CheckState {
  return !c.checked ? "unverified" : c.ok ? "passed" : "failed";
}

// One compact status line: icon · check name · state · class, with the one-line outcome
// beneath it and the provider's full response behind a disclosure. Nothing is dropped —
// `summariseDetail` only decides what leads, and reports whether anything was left over.
function CheckRow({ check: c, provisional }: { check: CloudGrantCheck; provisional: boolean }) {
  const state = checkState(c);
  const { line, truncated } = summariseDetail(c.detail);
  // A recognised failure earns a hedged headline; an unrecognised one simply shows the
  // raw text with no headline at all, which is the honest default for a per-check detail
  // (the "we do not recognise this" sentence is said once, on the grant-level error).
  return (
    <li className={`cloud-check cloud-check-${state}`}>
      <div className="cloud-check-line">
        <span className={`step-icon ${state === "failed" ? "warn" : ""}`}>
          {state === "passed" ? (
            <CheckCircle2 size={14} />
          ) : state === "unverified" ? (
            <CircleDashed size={14} />
          ) : (
            <AlertTriangle size={14} />
          )}
        </span>{" "}
        <span className="cloud-check-name">{c.check}</span>{" "}
        <span className={CHECK_STATE_BADGE[state].cls}>
          <span className="badge-dot" />
          {CHECK_STATE_BADGE[state].label}
        </span>
        {state === "failed" && c.failure_class && (
          <span className="badge badge-queued" style={{ marginLeft: 6 }}>
            <span className="badge-dot" />
            {failureClassLabel(c.failure_class)}
          </span>
        )}
      </div>
      <div className="cloud-check-body">
        {line && <div className="hint cloud-check-outcome">{line}</div>}
        {/* The disclosure appears only when the summary left something out; when it did
            not, the line above already IS the provider's verbatim detail. */}
        {truncated && <RawProviderResponse raw={c.detail} />}
        {state === "failed" && c.remediation && !provisional && (
          <pre className="cloud-remediation" style={{ margin: "4px 0 0", whiteSpace: "pre-wrap" }}>
            <code>{c.remediation}</code>
          </pre>
        )}
      </div>
    </li>
  );
}

// A group of checks plus the two standing explainers, each said at most once for the
// group. Which explainers apply is derived from the group's own rows, so a group with no
// unverified check does not carry the least-privilege sentence and vice versa.
function CheckGroup({
  checks,
  provisional,
}: {
  checks: CloudGrantCheck[];
  provisional: boolean;
}) {
  if (checks.length === 0) return null;
  const anyUnverified = checks.some((c) => checkState(c) === "unverified");
  const anyInverted = checks.some((c) => c.checked && isPinningOrLeastPrivilegeCheck(c.check));
  return (
    <>
      <ul className="onboarding-checklist cloud-check-list">
        {checks.map((c) => (
          <CheckRow
            key={c.region ? `${c.check}@${c.region}` : c.check}
            check={c}
            provisional={provisional}
          />
        ))}
      </ul>
      {(anyUnverified || anyInverted) && (
        <div className="cloud-check-notes">
          {anyUnverified && <p className="hint">{CLOUD_UNVERIFIABLE_COPY}</p>}
          {anyInverted && <p className="hint">{LEAST_PRIVILEGE_INVERSION_COPY}</p>}
        </div>
      )}
    </>
  );
}

// The validate report — rendered from the STORED grant (unit R13, ADR 0081 §1), never
// from a validate response held in component state: that is what makes the warning below
// survive a page reload (spec Evaluation Criterion 9). Three states per check.
//
// The over-privilege warning does NOT live here — it is `OverPrivilegeBanner`, rendered
// beside the badge on every load whether or not this report is on screen (ADR 0081 §1:
// "beside the green badge … until the customer narrows the grant"). This component keeps
// the failure-class message, the propagation hold, and the dated three-state check list.
export function ValidationReport({ grant, attempts }: { grant: CloudGrant; attempts: number }) {
  const overPrivileged =
    grant.validation_failure_class === "over_privileged" ||
    (grant.write_capable_roles ?? []).length > 0;
  // Warnings that are NOT the over-privilege signal (a trust policy that is not pinned, for
  // instance) still belong here — the over-privilege ones are on the badge-adjacent banner.
  const otherWarnings = overPrivileged
    ? []
    : (grant.warnings ?? []).filter((w) => !w.startsWith("WRITE ACCESS GRANTED"));
  const checkFailed = grant.status === "check_failed";
  const failed = grant.status !== "active" && !checkFailed;
  // Key the failure message on the deterministic class the backend stored (unit R13
  // tasks/02, ADR 0081 §3), never on `last_error` prose. `over_privileged` is handled by
  // `OverPrivilegeBanner`, so it is excluded here.
  const failureClass = grant.validation_failure_class;
  const classCopy =
    failureClass && failureClass !== "over_privileged"
      ? CLOUD_FAILURE_CLASS_COPY[failureClass]
      : undefined;
  const remediation = (grant.checks ?? [])
    .map((c) => c.remediation)
    .find((r): r is string => Boolean(r));
  // Step 6 / Review Note 4: a first failure whose class is `not_propagated` (or which we
  // could not classify) is *provisional* — IAM/ARM propagation runs ~45–90s. Present it
  // as "too early, try again" and hold the remediation until a SECOND failure; a
  // `permission_denied` or `service_disabled` is never provisional and shows its guidance
  // at once.
  const provisional =
    failed && attempts <= 1 && (!failureClass || failureClass === "not_propagated");

  return (
    <div className="cloud-validation">
      {/* check_failed is presented as OUR problem, in our words, with a retry — never a
          reason to send the customer back to their console (ADR 0081 §2, Step 7). It never
          clears the evidence below, which is why this renders ABOVE the (possibly stale,
          dated) checks rather than replacing them. */}
      {checkFailed && (
        <div className="urgency-banner">
          <strong>We could not complete this check.</strong>{" "}
          {grant.last_error ?? "This is a problem on our side, not your configuration."} Use
          "Re-check now" to retry — the checks below are from the last time we could tell.
        </div>
      )}
      {otherWarnings.length > 0 && (
        <div className="urgency-banner">
          {otherWarnings.map((w) => (
            <p key={w} style={{ margin: 0 }}>
              {w}
            </p>
          ))}
        </div>
      )}
      {/* Propagation lag (~45–90s) is only a plausible read on the FIRST failure, and only
          when the class is `not_propagated` or we could not classify it — a
          `permission_denied` or `service_disabled` will not fix itself by waiting. */}
      {provisional && (
        <div className="urgency-banner" style={{ marginTop: 8 }}>
          <p style={{ margin: 0 }}>{CLOUD_PROPAGATION_COPY}</p>
          <p style={{ margin: "8px 0 0" }}>
            Click <strong>{grant.status === "active" ? "Re-check now" : "Verify connection"}</strong>{" "}
            again in a moment. If it still fails, we will show what to fix.
          </p>
        </div>
      )}
      {/* The failure message is keyed on the stored class, not on provider prose (ADR 0081
          §3). `service_disabled` shows the exact `gcloud services enable …` line the
          backend derived — never rendered with the same words as `permission_denied`,
          because that denial proves nothing about least privilege (§5). Held back while
          the failure is still provisional (Step 6). */}
      {failed && classCopy && !provisional && (
        <div className="urgency-banner" style={{ marginTop: 8 }}>
          <p style={{ margin: 0 }}>{classCopy}</p>
          {failureClass === "service_disabled" && remediation && (
            <pre className="cloud-remediation" style={{ margin: "8px 0 0", whiteSpace: "pre-wrap" }}>
              <code>{remediation}</code>
            </pre>
          )}
        </div>
      )}
      {/* The stored provider error. This is the reload path — the per-attempt
          `RemediationGuide` is gone by then — and until now it rendered as a bare banner
          with no reading of any kind attached. A recognised failure gets a hedged headline;
          an unrecognised one keeps the "we do not recognise this" wording. The text itself
          is verbatim in both cases. */}
      {failed && grant.last_error && (
        <div className="error-banner" style={{ marginTop: 8 }}>
          <ProviderFailure
            raw={grant.last_error}
            unrecognisedCopy={UNRECOGNISED_GRANT_ERROR_COPY}
          />
        </div>
      )}
      {grant.last_check_attempted_at && (
        <p className="hint" style={{ margin: "4px 0 0" }}>
          {checkFailed ? "check attempted" : "checked"} {relativeTime(grant.last_check_attempted_at)}
          {grant.last_validated_at && grant.last_validated_at !== grant.last_check_attempted_at
            ? ` · evidence from ${relativeTime(grant.last_validated_at)}`
            : ""}
        </p>
      )}
      {(() => {
        // unit R16 (ADR 0087 §3): the per-scope read checks now carry a `region`. Group the
        // list by it so a customer with 3 regions × 2 scopes sees all 6 pairs under their
        // region rather than an undifferentiated list. Checks with no region — the exchange,
        // the trust-policy and least-privilege checks, which are role properties and not
        // regional (spec Review Note 3) — stay in one leading group. When nothing carries a
        // region (GCP, Azure, a pre-R16 AWS grant) this is the flat list it has always been.
        const regional = grant.checks.filter((c) => c.region);
        if (regional.length === 0) {
          return <CheckGroup checks={grant.checks} provisional={provisional} />;
        }
        const roleLevel = grant.checks.filter((c) => !c.region);
        const regions = [...new Set(regional.map((c) => c.region as string))];
        return (
          <>
            <CheckGroup checks={roleLevel} provisional={provisional} />
            {regions.map((rgn) => (
              <div key={rgn} className="cloud-region-checks">
                <p className="hint" style={{ margin: "8px 0 2px", fontWeight: 600 }}>
                  Region <code>{rgn}</code>
                </p>
                <CheckGroup
                  checks={regional.filter((c) => c.region === rgn)}
                  provisional={provisional}
                />
              </div>
            ))}
          </>
        );
      })()}
    </div>
  );
}

// unit R14 tasks/03 — the over-privilege warning, beside the badge, on every load, until
// the customer narrows the grant (ADR 0081 §1, spec Step 4 / Criteria 6, 7). It is keyed
// on the STORED top-level class `over_privileged`, which the validator sets for BOTH the
// Azure structured `write_capable_roles` signal AND the AWS/GCP prose-only signal
// (playbook §3) — so it does NOT silently vanish for an AWS role carrying `ReadOnlyAccess`
// or a GCP service account carrying `roles/viewer`, which is the Azure-only-field trap
// (Criterion 6). It is a plain <div> — never a <details>, never inside one (Criterion 7):
// the one grant where ADR 0057's read-and-propose guarantee is actually void is the one
// grant that must say so where nobody can collapse it.
export function OverPrivilegeBanner({ grant }: { grant: CloudGrant }) {
  const writeCapable = grant.write_capable_roles ?? [];
  const overPrivileged =
    grant.validation_failure_class === "over_privileged" || writeCapable.length > 0;
  if (!overPrivileged) return null;
  const warnings = grant.warnings ?? [];
  return (
    <div className="urgency-banner cloud-overprivilege">
      <p style={{ margin: 0 }}>
        <strong>
          This grant carries more access than this platform asks for
          {writeCapable.length > 0 ? ` — ${writeCapable.join(", ")}` : ""}.
        </strong>{" "}
        The connection is active because your own access control is the authority on what
        you grant. This platform only ever reads and proposes — it never applies a change to
        your cloud — so a write-capable or read-all role grants far more than it will ever
        use, and narrowing it to the generated least-privilege artifact costs you nothing.
      </p>
      {warnings.map((w) => (
        <p key={w} style={{ margin: "8px 0 0" }}>
          {w}
        </p>
      ))}
    </div>
  );
}
