// A rule-based reading of a raw provider failure string — presentation only.
//
// This is a DISPLAY AID and nothing else. It never replaces, edits, truncates or
// reorders the provider's text: a match adds a short hedged headline ABOVE the raw
// block, and a miss leaves today's "we do not recognise this" wording in place. The
// raw string renders verbatim either way (ADR 0081 §5, ADR 0083 §4.3 / VD11, playbook
// §8 trap 13) — which is why every headline here is phrased as a *likely* reading and
// never as an assertion. If a pattern is wrong, the customer still has the authoritative
// text one line below it, and the hedge is what tells them which of the two to trust.
//
// Deliberately NOT a classifier. The server owns classification (`failure_class`,
// `denial_is_evidence`) and the UI keys its *behaviour* on those, never on this file.
// Nothing here may gate an action, change a badge, or suppress any content.

export interface KnownErrorRule {
  /** Stable id — for tests and for keying the rendered headline. */
  id: string;
  /** Every pattern must match for the rule to fire. */
  all: RegExp[];
  /** If any of these match, the rule does not fire. */
  none?: RegExp[];
  /** One hedged sentence. Always "usually means" / "generally means" — never a claim. */
  headline: string;
}

// Ordered: the first rule that matches wins, so the most specific readings come first.
// A rule that cannot be stated as a single hedged sentence does not belong here — the
// detailed diagnosis is the backend's remediation pass (ADR 0083), not this table.
export const KNOWN_ERROR_RULES: KnownErrorRule[] = [
  // ---------------------------------------------------------------- GCP ----------
  {
    id: "gcp_audience_mismatch",
    all: [/invalid_grant/i, /audience/i],
    headline:
      "This usually means the audience configured on your workload-identity provider " +
      "does not match the one this grant was issued for — often because the provider " +
      "was created before the audience shown above, or from a different grant.",
  },
  {
    id: "gcp_token_expired",
    all: [/invalid_grant/i, /(expired|used too late|too early|clock)/i],
    headline:
      "This usually means a clock or token-lifetime problem rather than a permissions " +
      "one — the credential was rejected as out of its valid window.",
  },
  {
    id: "gcp_provider_not_found",
    all: [
      /workloadIdentityPools|workload identity/i,
      /(not found|does not exist|NOT_FOUND|was deleted|is deleted)/i,
    ],
    headline:
      "This usually means the workload-identity pool or provider named in this grant no " +
      "longer exists in your project — it may have been deleted, or the connect script " +
      "may not have completed.",
  },
  {
    id: "gcp_service_account_gone",
    all: [
      /(gserviceaccount\.com|service account)/i,
      /(does not exist|was deleted|is deleted|disabled|DELETED)/i,
    ],
    headline:
      "This usually means the service account this grant federates as has been deleted " +
      "or disabled in your project.",
  },
  {
    id: "gcp_service_disabled",
    all: [/(SERVICE_DISABLED|accessNotConfigured|has not been used in project|is disabled)/i],
    none: [/service account/i],
    headline:
      "This usually means an API this connection reads is switched off in your project. " +
      "That is a one-command fix and says nothing about what permissions the grant holds.",
  },
  // ---------------------------------------------------------------- AWS ----------
  {
    id: "aws_no_iam_read",
    all: [/AccessDenied|not authorized/i, /iam:(Get|List|Simulate)|iam:[A-Za-z]+Policy/i],
    headline:
      "This usually means the role does not carry IAM read permission. On a correctly " +
      "scoped least-privilege grant that is the expected result, not a fault to fix.",
  },
  {
    id: "aws_assume_role_denied",
    all: [
      /(AssumeRoleWithWebIdentity|sts:AssumeRole)/i,
      /(AccessDenied|not authorized|InvalidIdentityToken)/i,
    ],
    headline:
      "This usually means the role's trust policy is not accepting the identity we " +
      "present — commonly a mismatched audience, subject or external id, or a stack " +
      "that has not finished deploying.",
  },
  {
    id: "aws_external_id_mismatch",
    all: [/ExternalId|external id/i, /(Incorrect|mismatch|does not match|AccessDenied)/i],
    headline:
      "This usually means the external id on the role's trust policy differs from the " +
      "one this grant was issued with — re-running the current artifact normally fixes it.",
  },
  {
    id: "aws_role_not_found",
    all: [/(arn:aws:iam|role)/i, /(NoSuchEntity|cannot be found|does not exist)/i],
    headline:
      "This usually means the IAM role named in this grant no longer exists in your " +
      "account, or the ARN was pasted from a different account.",
  },
  // -------------------------------------------------------------- Azure ----------
  {
    id: "azure_authorization_failed",
    all: [/AuthorizationFailed/i],
    headline:
      "This usually means the role assignment has not been made on the scope shown, or " +
      "has not propagated yet — Azure can take about 90 seconds to apply one.",
  },
  {
    id: "azure_subscription_not_found",
    all: [/(SubscriptionNotFound|ResourceGroupNotFound|could not be found)/i],
    headline:
      "This usually means the subscription or resource group recorded on this grant does " +
      "not exist or is not visible to the identity we federate as.",
  },
  {
    id: "azure_app_not_consented",
    all: [/(AADSTS|unauthorized_client|invalid_client)/i],
    headline:
      "This usually means our application is not present or not authorized in your " +
      "tenant — the connect artifact creates it, so a partial run leaves this state.",
  },
];

/**
 * The hedged one-line reading of a raw provider string, or `null` when nothing matches.
 *
 * A `null` return is the normal, honest outcome and callers MUST keep rendering the raw
 * text unchanged — this function only ever adds a sentence, it never authorises hiding
 * anything. Any throw inside a pattern is swallowed for the same reason: a broken rule
 * must degrade to "no headline", never to a blank error panel.
 */
export function matchKnownError(raw: string | null | undefined): KnownErrorRule | null {
  if (!raw || typeof raw !== "string") return null;
  const text = raw.trim();
  if (!text) return null;
  try {
    for (const rule of KNOWN_ERROR_RULES) {
      if (!rule.all.every((re) => re.test(text))) continue;
      if (rule.none?.some((re) => re.test(text))) continue;
      return rule;
    }
  } catch {
    return null;
  }
  return null;
}
