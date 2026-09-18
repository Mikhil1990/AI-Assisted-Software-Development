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
import { Badge } from "@/components/ui/badge";
import { CODE_BLOCK, Callout, NOTE, TEXT } from "./ui";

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
  passed: { tone: "success", label: "passed" },
  unverified: { tone: "warning", label: "could not verify" },
  failed: { tone: "danger", label: "failed" },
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
    <li className="flex flex-col gap-1 py-2 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-2">
        <span className={state === "failed" ? "text-danger" : state === "passed" ? "text-success" : "text-faint"}>
          {state === "passed" ? (
            <CheckCircle2 className="size-4" aria-hidden />
          ) : state === "unverified" ? (
            <CircleDashed className="size-4" aria-hidden />
          ) : (
            <AlertTriangle className="size-4" aria-hidden />
          )}
        </span>
        <span className="font-mono text-xs text-fg">{c.check}</span>
        <Badge tone={CHECK_STATE_BADGE[state].tone}>{CHECK_STATE_BADGE[state].label}</Badge>
        {state === "failed" && c.failure_class && <Badge tone="warning">{failureClassLabel(c.failure_class)}</Badge>}
      </div>
      <div className="flex flex-col gap-1.5 pl-6">
        {line && <div className={NOTE}>{line}</div>}
        {/* Only when the summary left something out; otherwise the line above IS the
            provider's verbatim detail. */}
        {truncated && <RawProviderResponse raw={c.detail} />}
        {state === "failed" && c.remediation && !provisional && (
          <pre className={CODE_BLOCK}>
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
      <ul className="m-0 flex list-none flex-col divide-y divide-border p-0">
        {checks.map((c) => (
          <CheckRow
            key={c.region ? `${c.check}@${c.region}` : c.check}
            check={c}
            provisional={provisional}
          />
        ))}
      </ul>
      {(anyUnverified || anyInverted) && (
        <div className="flex flex-col gap-1.5">
          {anyUnverified && <p className={NOTE}>{CLOUD_UNVERIFIABLE_COPY}</p>}
          {anyInverted && <p className={NOTE}>{LEAST_PRIVILEGE_INVERSION_COPY}</p>}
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
    <div className="flex flex-col gap-3">
      {/* check_failed is OUR problem, in our words, with a retry — never a reason to send the
          customer back to their console (ADR 0081 §2). It renders ABOVE the (possibly stale,
          dated) checks rather than replacing them. */}
      {checkFailed && (
        <Callout>
          <p className={TEXT}>
            <strong>We could not complete this check.</strong>{" "}
            {grant.last_error ?? "This is a problem on our side, not your configuration."} Use
            "Re-check now" to retry — the checks below are from the last time we could tell.
          </p>
        </Callout>
      )}
      {otherWarnings.length > 0 && (
        <Callout>
          {otherWarnings.map((w) => (
            <p key={w} className={TEXT}>
              {w}
            </p>
          ))}
        </Callout>
      )}
      {/* Propagation lag (~45–90s) is only a plausible read on the FIRST failure, and only
          when the class is `not_propagated` or unclassified. */}
      {provisional && (
        <Callout>
          <p className={TEXT}>{CLOUD_PROPAGATION_COPY}</p>
          <p className={TEXT}>
            Click <strong>{grant.status === "active" ? "Re-check now" : "Verify connection"}</strong> again in a
            moment. If it still fails, we will show what to fix.
          </p>
        </Callout>
      )}
      {/* The failure message is keyed on the stored class, not on provider prose (ADR 0081 §3).
          Held back while the failure is still provisional. */}
      {failed && classCopy && !provisional && (
        <Callout>
          <p className={TEXT}>{classCopy}</p>
          {failureClass === "service_disabled" && remediation && (
            <pre className={CODE_BLOCK}>
              <code>{remediation}</code>
            </pre>
          )}
        </Callout>
      )}
      {/* The stored provider error — the reload path. A recognised failure gets a hedged
          headline; the text itself is verbatim either way. */}
      {failed && grant.last_error && (
        <Callout tone="danger">
          <ProviderFailure raw={grant.last_error} unrecognisedCopy={UNRECOGNISED_GRANT_ERROR_COPY} />
        </Callout>
      )}
      {grant.last_check_attempted_at && (
        <p className={NOTE}>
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
              <div key={rgn} className="flex flex-col gap-1">
                <p className="m-0 text-xs font-semibold text-muted">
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
    <Callout>
      <p className={TEXT}>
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
        <p key={w} className={TEXT}>
          {w}
        </p>
      ))}
    </Callout>
  );
}
