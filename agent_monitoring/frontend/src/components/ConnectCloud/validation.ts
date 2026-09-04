// Client-side paste validation for the Connect-cloud fields, plus the two grant-state
// derivations the card and its subcomponents share.
//
// Split out of the former single-file components/ConnectCloud.tsx. Pure functions and
// regexes only — no React, so this stays importable from anywhere without pulling a
// component tree in.

import type {
  CloudGrant,
} from "../../types";

export const AWS_ROLE_ARN_RE = /^arn:aws:iam::\d{12}:role\/.+$/;
export const GCP_PROVIDER_RE =
  /^projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/]+\/providers\/[^/]+$/;
export const GCP_SA_EMAIL_RE = /^[a-z0-9][a-z0-9-]*@[a-z0-9-]+\.iam\.gserviceaccount\.com$/;
export const GUID_RE = /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

// AWS field record F2: "How do I get the Role ARN?" was asked out loud by an expert user
// who had just deployed the stack, because CloudFormation opens on Events, not Outputs.
// Every one of these three is a likely paste, so each gets its own message rather than a
// generic "invalid" several minutes later at validate time.
export function awsRoleArnProblem(value: string): string | null {
  const v = value.trim();
  if (!v) return null;
  if (AWS_ROLE_ARN_RE.test(v)) return null;
  if (/^\d{12}$/.test(v)) return "That is your AWS account id, not the role ARN.";
  if (/^arn:aws:cloudformation:/.test(v))
    return "That is the stack's ARN. Open the stack's Outputs tab and copy the RoleArn value.";
  if (!v.startsWith("arn:"))
    return "That looks like a role name. Open the stack → Outputs tab and copy the full RoleArn.";
  return "That is not an IAM role ARN — it should look like arn:aws:iam::123456789012:role/…";
}

// VD10 / playbook Q5 + §6 item 10: the customer pastes the connect script's raw two-line
// `echo` block as-is and the client pulls both values out of it — one field, not two.
// The script prints, verbatim:
//   Workload Identity provider: projects/<NUMBER>/locations/global/workloadIdentityPools/<pool>/providers/<provider>
//   Service account:            <name>@<PROJECT_ID>.iam.gserviceaccount.com
export const GCP_PROVIDER_ANYWHERE_RE =
  /projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/\s]+\/providers\/[^/\s]+/;
export const GCP_SA_EMAIL_ANYWHERE_RE = /[a-z0-9][a-z0-9-]*@[a-z0-9-]+\.iam\.gserviceaccount\.com/;

export function parseGcpPasteBack(pasted: string): { provider: string | null; email: string | null } {
  return {
    provider: pasted.match(GCP_PROVIDER_ANYWHERE_RE)?.[0] ?? null,
    email: pasted.match(GCP_SA_EMAIL_ANYWHERE_RE)?.[0] ?? null,
  };
}

// The cross-check that runs BEFORE any API call (spec Evaluation Criterion 7). The
// provider resource name carries the project *number*; the service-account email carries
// the project *id* — the same derivation `gcp_project_hint()` does server-side. They are
// not textually equal in general, but when the id is itself numeric (a project whose id
// equals its number) they must match, and a disagreement then means the two lines came
// from two different projects — detectable with no network call at all.
export function gcpPasteMismatch(provider: string, email: string): string | null {
  const providerNumber = provider.match(/^projects\/(\d+)\//)?.[1];
  const emailProject = email.match(/@([a-z0-9-]+)\.iam\.gserviceaccount\.com$/)?.[1];
  if (!providerNumber || !emailProject) return null;
  if (/^\d+$/.test(emailProject) && emailProject !== providerNumber) {
    return (
      `The provider names project ${providerNumber} but the service account belongs to ` +
      `project ${emailProject} — those are two different projects. Paste both lines from ` +
      `the same run of the script.`
    );
  }
  return null;
}

// The pinning and least-privilege checks — `trust_policy_bound_to_this_grant` (AWS),
// `provider_bound_to_this_grant` (GCP), `scoped_to_resource_group` (Azure), `least_privilege`
// (all) — are the ones whose meaning inverts: they need an IAM read the closed role list
// deliberately does not grant, so `checked: true` on them means the role carries MORE than
// the artifact does (spec Step 3). Matched by shape, not by an assumed set of names, because
// names are not stable across clouds (Review Note 12 / playbook §3).
export function isPinningOrLeastPrivilegeCheck(name: string): boolean {
  return /bound|privilege|scoped/i.test(name);
}

export function guidProblem(value: string, what: string): string | null {
  const v = value.trim();
  if (!v || GUID_RE.test(v)) return null;
  return `${what} should be a GUID (8-4-4-4-12 hex characters).`;
}

// Which step of the handshake this grant is actually at. GCP field report §6.1: the grant
// row already models the whole flow, so the panel reads its step from the row rather than
// from local UI state — a customer who closes the tab between "run the script" and "paste
// back" (which is the normal case, not an edge case: AWS field record F1) returns to the
// step they were on, with the same artifact and, crucially, the same audience.
export type GrantStep = "none" | "deploy" | "verify" | "connected";

export function grantStep(cloud: string, g: CloudGrant | undefined): GrantStep {
  if (!g) return "none";
  if (g.status === "active") return "connected";
  const refs =
    cloud === "aws"
      ? // unit R16 (ADR 0087 §2, VD2): a region is as much a precondition for verifying an
        // AWS grant as the role ARN — an empty list blocks validate the same way a missing
        // ARN does, so the step machine holds at `deploy` until both are set.
        Boolean(g.aws_role_arn) && g.aws_regions.length > 0
      : cloud === "gcp"
        ? Boolean(g.gcp_workload_identity_provider && g.gcp_service_account_email)
        : Boolean(g.azure_tenant_id && g.azure_subscription_id && g.azure_resource_group);
  return refs ? "verify" : "deploy";
}

export function grantBadge(g: CloudGrant | undefined): { label: string; cls: string } {
  if (!g) return { label: "not connected", cls: "badge" };
  if (g.status === "active") return { label: "connected", cls: "badge badge-succeeded" };
  if (g.status === "invalid") return { label: "not verified", cls: "badge badge-failed" };
  // check_failed is OUR failure (unit R13, ADR 0081 §2) — a distinct badge so it never
  // reads as "you did something wrong," which "not verified" would imply here.
  if (g.status === "check_failed") return { label: "check failed — retry", cls: "badge badge-queued" };
  if (g.status === "revoked") return { label: "revoked", cls: "badge badge-failed" };
  return { label: "awaiting setup", cls: "badge badge-queued" };
}

