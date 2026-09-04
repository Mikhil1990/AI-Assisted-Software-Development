import { useEffect, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import {
  ApiError,
  createCloudGrant,
  deleteCloudGrant,
  fetchCloudGrant,
  fetchCloudGrants,
  fetchCloudGrantTemplate,
  fetchRuntimeConfig,
  issueCloudDelegation,
  revokeCloudDelegation,
  updateCloudGrant,
  validateCloudGrant,
} from "../api";
import ConfirmDialog from "./ConfirmDialog";
import ErrorState from "./ErrorState";
import Loading from "./Loading";
import { BrandMark } from "./ui";
import { relativeTime } from "../format";
import { useIdentity } from "../identity";
import type {
  CloudGrant,
  CloudGrantCheck,
  CloudGrantDelegationIssued,
  CloudGrantPreflight,
  CloudGrantTemplate,
  CloudGrantValidation,
  CloudRemediationGuide,
  CloudRendererCorrection,
  RuntimeConfig,
} from "../types";

// ============================ unit R12 — Connect cloud ============================
// spec phase-b/30 tasks/05, then unit R14 (spec phase-b/32 `tasks/01`, ADR 0082). The
// panel where the product's central security claim is either made legible or lost: we
// hold NO customer credential (ADR 0078), the customer creates the trust in their own
// console, and disconnecting here revokes nothing.
//
// Everything below that looks like a design choice is a finding from a live run against
// a real third-party account — see docs/help/{aws-cloud-connect-field-record,
// gcp-cloud-connector-field-report,azure-cloud-connector-field-report}.md and the
// forward-looking docs/help/connector-experience-playbook.md.
//
// Unit R14 moved this flow out of Settings.tsx into its own file (it had grown past
// 2,100 lines) and added, without smoothing the three clouds into one shape (ADR 0082
// §6): a pre-flight readiness declaration stored on the grant; outcome-first copy with
// the playbook §5 answers one click away; an always-present "show me exactly what this
// runs" control; and the GCP one-paste-box parse (VD10). The asymmetries in playbook §4
// are load-bearing — a shared three-column component violates the first three of them.

// What the customer must delete in their OWN console. Deleting our row revokes nothing
// (VD7), and this text is a UI obligation, not just an API one: an admin who is told
// "disconnected" while a live trust relationship keeps standing has been misinformed by
// us. Shown on the confirm dialog, BEFORE the delete fires — not only in the response.
export const CLOUD_REVOCATION_STEP: Record<string, string> = {
  aws: "delete the CloudFormation stack (or the IAM role and the IAM OIDC identity provider) in your AWS account",
  gcp: "delete the Workload Identity Pool provider and the service account in your GCP project",
  azure: "delete the enterprise application in your Entra tenant",
};

// The one command / console path that actually cuts access, per cloud. AWS field record
// F8: the customer holds the real revocation and needs nothing from us — but that only
// counts if they know it.
const CLOUD_REVOCATION_COMMAND: Record<string, string> = {
  aws: "aws cloudformation delete-stack --stack-name vyomgrid-cloud-grant",
  gcp: "gcloud iam workload-identity-pools delete vyomgrid --location=global",
  azure: "az ad sp delete --id <the enterprise application's object id>",
};

// The feature scopes each cloud can express — mirrors CLOUD_GRANT_FEATURE_SCOPES in
// agent_monitoring/api.py. `pipeline_read` is **AWS-only** and Azure/GCP render it NOT AT
// ALL rather than disabled (ADR 0078 §5, spec Review Note 7): Azure Pipelines is ADO+PAT
// and GitHub Actions is a GitHub App token, so neither is on a cloud IAM plane and
// neither ever will be. A greyed-out checkbox would promise a capability that cannot exist.
const CLOUD_SCOPES: Record<string, { key: string; label: string; hint: string }[]> = {
  aws: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "read logs and error signals for an incident we were notified about" },
    { key: "pipeline_read", label: "Pipeline read", hint: "read CodePipeline / CodeBuild history — AWS only" },
  ],
  gcp: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "read Cloud Logging and Error Reporting for an incident we were notified about" },
  ],
  azure: [
    { key: "infra_read", label: "Infrastructure read", hint: "list resources and configuration for drift and inventory" },
    { key: "observability_read", label: "Observability read", hint: "query a Log Analytics workspace for an incident we were notified about" },
  ],
};

const CLOUD_LABEL: Record<string, string> = { aws: "AWS", gcp: "Google Cloud", azure: "Azure" };
const CLOUD_ORDER = ["aws", "gcp", "azure"];

// The security claim, stated once and reused wherever an artifact is shown. Step 3 of the
// task file: never present the artifact as something we run.
export const CLOUD_NEVER_RUN_COPY =
  "You run this in your own console. This platform never executes it, never asks for a " +
  "credential, and never holds one — the trust you create is a relationship your cloud " +
  "grants to our identity, and you can withdraw it at any time without telling us.";

// Outcome-first — ADR 0082 §4 / Step 3. Every step leads with what the grant *does*, in
// the customer's terms, before any mechanism. Per cloud because the identity and the
// least-privilege control differ (playbook §4).
export const CLOUD_OUTCOME_COPY: Record<string, string> = {
  aws:
    "When this is connected, this platform can read the names and configuration of your " +
    "AWS resources — and nothing else. No data-plane reads, no ability to create, change " +
    "or delete anything. The permissions are an inline policy listing exactly the API " +
    "calls the agents make.",
  gcp:
    "When this is connected, this platform can read the names and configuration of your " +
    "Google Cloud resources — and nothing else. No data-plane reads, no ability to " +
    "create, change or delete anything. The service account carries only the closed set " +
    "of read roles for the scopes you tick.",
  azure:
    "When this is connected, this platform can read the names and configuration of the " +
    "resources in one resource group — and nothing else. No data-plane reads, no ability " +
    "to create, change or delete anything. On Azure the resource-group scope is the " +
    "least-privilege control, which is why it is collected before anything is generated.",
};

// playbook §5 — the honest answer to "what stops you reading everything?", which is
// stronger than reassurance. Kept one disclosure-click away on every step, not buried.
export const CLOUD_WHAT_STOPS_YOU_COPY: Record<string, string> = {
  aws:
    "Your trust policy pins this grant's audience and subject with an exact match. A " +
    "token minted for any other customer is rejected by your own IAM before it reaches " +
    "anything of yours. We hold no credential; the stack runs in your console; you can " +
    "delete it at any time without telling us.",
  gcp:
    "Your Workload Identity provider pins this grant's audience and subject with an exact " +
    "match — never a wildcard — and impersonation admits one single subject, not the " +
    "pool. The script's own output prints the IAM policy so you can verify the service " +
    "account holds exactly one role per scope. We hold no key; you revoke by deleting the " +
    "pool and the account.",
  azure:
    "There is nothing to pin, and saying so is better than showing a blank field. What " +
    "isolates you is your tenant boundary, your admin's authorization of our application, " +
    "and the role assignments you made — all of which you control and can revoke without " +
    "us. We hold no secret or certificate for this application.",
};

// The pre-flight question — ADR 0082 §2 / Step 2. Plain terms, per cloud because the
// identity differs (an IAM role / a service account + a Workload Identity provider / an
// enterprise application + role assignments).
export const CLOUD_PREFLIGHT_QUESTION: Record<string, string> = {
  aws: "Can you create an IAM role in the AWS account you want to connect?",
  gcp:
    "Can you create a service account and a Workload Identity pool in the Google Cloud " +
    "project you want to connect?",
  azure:
    "Can you register an enterprise application and create role assignments in the Azure " +
    "tenant you want to connect?",
};

// ADR 0082 §2 / VD3: we genuinely cannot verify this — there is no access to the
// customer's cloud at connect time, by design — and the copy must say so. It is a
// routing question, not a gate.
export const CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY =
  "We cannot check this for you: we have no access to your cloud yet, by design. Your " +
  "answer only routes the setup — if you cannot do it yourself, the next step lets you " +
  "hand the cloud part to whoever can. It is not a gate, and you can change it later.";

// unit R16 tasks/03, ADR 0087 §2 — the AWS regions this grant reads. There is no default:
// inventory, pipeline and incident-enrichment reads fan out across exactly this list, and
// a federated grant with none set cannot validate and cannot be read from (VD2). A short
// closed list is enough for v1 — the same closed-list convention `CLOUD_SCOPES` uses; an
// admin whose region is not here still has the `aws_regions` PATCH, and this list can grow.
// The picker starts empty: ADR 0087 rejects any pre-filled default, operator or otherwise.
export const AWS_REGION_CHOICES: { key: string; label: string }[] = [
  { key: "us-east-1", label: "us-east-1 — N. Virginia" },
  { key: "us-east-2", label: "us-east-2 — Ohio" },
  { key: "us-west-1", label: "us-west-1 — N. California" },
  { key: "us-west-2", label: "us-west-2 — Oregon" },
  { key: "ca-central-1", label: "ca-central-1 — Canada" },
  { key: "eu-west-1", label: "eu-west-1 — Ireland" },
  { key: "eu-west-2", label: "eu-west-2 — London" },
  { key: "eu-central-1", label: "eu-central-1 — Frankfurt" },
  { key: "eu-north-1", label: "eu-north-1 — Stockholm" },
  { key: "ap-south-1", label: "ap-south-1 — Mumbai" },
  { key: "ap-southeast-1", label: "ap-southeast-1 — Singapore" },
  { key: "ap-southeast-2", label: "ap-southeast-2 — Sydney" },
  { key: "ap-northeast-1", label: "ap-northeast-1 — Tokyo" },
  { key: "sa-east-1", label: "sa-east-1 — São Paulo" },
];

// AWS field record F6 / GCP §6.6 / Azure §6.5: `checked: false` is the EXPECTED answer on
// a correctly least-privileged grant, because the check needs a permission the closed role
// list deliberately does not ask for. Three visual states, never two.
export const CLOUD_UNVERIFIABLE_COPY =
  "We could not read your IAM configuration — which is correct, because we did not ask " +
  "for permission to. This is the expected result on a least-privilege grant.";

// Azure field report §6.1 / §2.7: ARM takes ~45–90 seconds to propagate role assignments.
// A first failing validate inside that window is not evidence of a misconfiguration, and
// presenting it as final sends an admin hunting a mistake that does not exist.
export const CLOUD_PROPAGATION_COPY =
  "Role assignments and IAM changes can take up to about 90 seconds to take effect. " +
  "This first result may simply be too early — wait a moment and try again before " +
  "changing anything.";

// unit R13 tasks/02 / ADR 0081 §3 §5 / GCP field report §4.2 + §6.5: a GCP 403 is EITHER
// `service_disabled` (a one-command fix, NOT a permissions problem — and identical on an
// over-privileged account, so never evidence of least privilege) OR `permission_denied`
// (the script did not fully run). The panel keys on the deterministic class the backend
// stored, never on Google's prose, and for `service_disabled` shows the exact enable line.
const CLOUD_FAILURE_CLASS_COPY: Record<string, string> = {
  service_disabled:
    "An API this connection depends on is switched off in your project. This is not a " +
    "permissions problem — it is a one-command fix, and running it changes nothing about " +
    "what we can read:",
  permission_denied:
    "The provider evaluated the identity we present and refused it. The artifact you ran " +
    "did not fully take effect, or the scope was not granted — re-run it and validate again.",
  not_propagated:
    "The grant looks correct, but your cloud's authorization plane has not caught up yet. " +
    "This usually clears within 90 seconds — wait, then re-check.",
  principal_not_found:
    "The identity we federate as does not exist in your account yet. Run the connect " +
    "artifact in the account you mean to connect, then validate again.",
  resource_conflict:
    "A name we generate for the connect artifact is already taken in your account — that " +
    "is ours to resolve, not a mistake on your side. Re-render the artifact here for a " +
    "uniquely-named copy (each carries a per-grant suffix), then run that one.",
  input_invalid:
    "One of the values pasted back is malformed or inconsistent. Check the fields above " +
    "against what your console printed.",
  unclassified:
    "We do not recognise this failure. The provider's exact response is shown below, " +
    "unedited — nothing has been interpreted for you.",
};

// Azure field report §6.4 / VD6a: there is no minted audience on Azure, and saying so is
// a better answer than an empty field. What isolates an Azure customer is real, just
// different — so state the real thing.
const AZURE_ISOLATION_COPY =
  "Azure has no audience for you to pin, and that is deliberate: this leg federates " +
  "through a managed identity in our own tenant on Entra's fixed exchange audience " +
  "(ADR 0080). What isolates your tenant is your tenant boundary, your admin's " +
  "authorization of our application, and the role assignments you made — all of which " +
  "you control and can revoke without us.";

// ===================== unit R14 tasks/03 — the evidence panel copy =====================
// ADR 0082 §5 + ADR 0081 §5. Once a grant is connected this is the product's strongest and
// most differentiating artifact: it shows what the grant *cannot* do, from stored,
// classified evidence only (no probe runs on view — spec Criteria 9/10), and it points the
// customer at their OWN cloud's audit trail so they can verify us without trusting our
// copy. The one rule that governs every line: a denial is evidence of a boundary ONLY when
// R13 classified it `permission_denied` — read from `grant.validation_denial_is_evidence`
// and `check.denial_is_evidence`, both computed server-side by
// `connector_failures.is_evidence_of_least_privilege`, never re-derived here and never
// pattern-matched off a provider message. A `service_disabled` denial is byte-identical on
// an over-privileged account (on the live GCP run, Error Reporting returned
// `403 SERVICE_DISABLED` on both a correct and an over-privileged identity), so it is shown
// as INCONCLUSIVE, in those words — never hidden, never counted as proof (Review Note 10).

// Each cloud's own audit surface. We link the customer to THEIR console, not to our docs:
// a customer who can see our calls in their own logs does not have to trust our copy
// (playbook §3, ADR 0082 §5). The full queries and expected event names live in the
// customer-facing onboarding guide §5 — referenced, not restated here.
const CLOUD_AUDIT_TRAIL: Record<
  string,
  { name: string; url: string; how: string }
> = {
  aws: {
    name: "AWS CloudTrail",
    url: "https://console.aws.amazon.com/cloudtrailv2/home#/events",
    how:
      "Every call this platform makes assumes a role whose name AND STS session name both " +
      "carry this grant's own external id, so CloudTrail attributes each call to a " +
      "specific grant with no cooperation from us. Filter the event history on the " +
      "assumed-role identity below.",
  },
  gcp: {
    name: "Cloud Audit Logs",
    url: "https://console.cloud.google.com/logs/query",
    how:
      "Filter Logs Explorer on the impersonated service account (principalEmail): every " +
      "read this platform performs is logged against it, and nothing else can act as it.",
  },
  azure: {
    name: "the Activity Log",
    url: "https://portal.azure.com/#view/Microsoft_Azure_ActivityLog/ActivityLogBlade",
    how:
      "Filter the Activity Log by Caller = the VyomGrid enterprise application you " +
      "consented: every operation is logged against it and matches a read-only action.",
  },
};

const CLOUD_AUDIT_GUIDE_COPY =
  "The full queries, and the exact list of calls to expect, are in the Security & SecOps " +
  "Verification Guide — section 5 of the onboarding guide.";

// Step 6 / playbook §5 last paragraph: the GCP connect script's OWN printed output is
// least-privilege evidence, available at connect time before any validate runs — we do not
// store it, we tell the customer what they already have in their terminal.
const GCP_SCRIPT_OUTPUT_EVIDENCE_COPY =
  "The script you ran in your own project printed two things worth keeping: the project " +
  "IAM policy, showing this service account holds exactly one role per scope you granted " +
  "and nothing else; and the service-account IAM policy, showing a single " +
  "principal://…/subject/org:<your-org-id> member with no principalSet — one subject, not " +
  "the whole identity pool. That is proof of least privilege you captured yourself, before " +
  "this platform validated anything.";

const AWS_ROLE_ARN_RE = /^arn:aws:iam::\d{12}:role\/.+$/;
const GCP_PROVIDER_RE =
  /^projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/]+\/providers\/[^/]+$/;
const GCP_SA_EMAIL_RE = /^[a-z0-9][a-z0-9-]*@[a-z0-9-]+\.iam\.gserviceaccount\.com$/;
const GUID_RE = /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

// AWS field record F2: "How do I get the Role ARN?" was asked out loud by an expert user
// who had just deployed the stack, because CloudFormation opens on Events, not Outputs.
// Every one of these three is a likely paste, so each gets its own message rather than a
// generic "invalid" several minutes later at validate time.
function awsRoleArnProblem(value: string): string | null {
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
const GCP_PROVIDER_ANYWHERE_RE =
  /projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/\s]+\/providers\/[^/\s]+/;
const GCP_SA_EMAIL_ANYWHERE_RE = /[a-z0-9][a-z0-9-]*@[a-z0-9-]+\.iam\.gserviceaccount\.com/;

function parseGcpPasteBack(pasted: string): { provider: string | null; email: string | null } {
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
function gcpPasteMismatch(provider: string, email: string): string | null {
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
function isPinningOrLeastPrivilegeCheck(name: string): boolean {
  return /bound|privilege|scoped/i.test(name);
}

function guidProblem(value: string, what: string): string | null {
  const v = value.trim();
  if (!v || GUID_RE.test(v)) return null;
  return `${what} should be a GUID (8-4-4-4-12 hex characters).`;
}

// Which step of the handshake this grant is actually at. GCP field report §6.1: the grant
// row already models the whole flow, so the panel reads its step from the row rather than
// from local UI state — a customer who closes the tab between "run the script" and "paste
// back" (which is the normal case, not an edge case: AWS field record F1) returns to the
// step they were on, with the same artifact and, crucially, the same audience.
type GrantStep = "none" | "deploy" | "verify" | "connected";

function grantStep(cloud: string, g: CloudGrant | undefined): GrantStep {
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

function grantBadge(g: CloudGrant | undefined): { label: string; cls: string } {
  if (!g) return { label: "not connected", cls: "badge" };
  if (g.status === "active") return { label: "connected", cls: "badge badge-succeeded" };
  if (g.status === "invalid") return { label: "not verified", cls: "badge badge-failed" };
  // check_failed is OUR failure (unit R13, ADR 0081 §2) — a distinct badge so it never
  // reads as "you did something wrong," which "not verified" would imply here.
  if (g.status === "check_failed") return { label: "check failed — retry", cls: "badge badge-queued" };
  if (g.status === "revoked") return { label: "revoked", cls: "badge badge-failed" };
  return { label: "awaiting setup", cls: "badge badge-queued" };
}

function CopyBlock({ text, filename }: { text: string; filename?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="cloud-artifact">
      <pre>{text}</pre>
      <div className="settings-row" style={{ gap: 8 }}>
        <button
          className="btn"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(text);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 2000);
            } catch {
              setCopied(false);
            }
          }}
        >
          {copied ? "Copied" : "Copy"}
        </button>
        {filename && (
          <button
            className="btn"
            onClick={() => {
              const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
              const a = document.createElement("a");
              a.href = url;
              a.download = filename;
              a.click();
              URL.revokeObjectURL(url);
            }}
          >
            Download {filename}
          </button>
        )}
      </div>
    </div>
  );
}

// ADR 0082 §4 / Step 4: plain language is the default, and the exact artifact — the
// CloudFormation JSON, the `gcloud` / Terraform text, the `az` block — is always one
// click away. This control is ALWAYS present on a step that has an artifact, never
// hidden, never removed, never behind a feature flag: it is the affordance that lets one
// screen serve both a founder and a security reviewer, and the reviewer's half is
// non-negotiable. It defaults closed so the outcome copy leads; `<details>` keeps "read
// exactly what you are about to run, before you run it, without asking us" one click and
// zero JavaScript away.
function RevealArtifact({ children }: { children: ReactNode }) {
  return (
    <details className="cloud-artifact-reveal">
      <summary>Show me exactly what this runs</summary>
      <p className="hint" style={{ marginTop: 8 }}>{CLOUD_NEVER_RUN_COPY}</p>
      {children}
    </details>
  );
}

// playbook §5 one click away, never buried (Step 3). A `<details>` so the honest answer
// — which is stronger than reassurance — is there for the security reviewer without
// pushing it at the founder.
function WhatStopsYou({ cloud }: { cloud: string }) {
  return (
    <details className="cloud-what-stops-you">
      <summary>What stops you reading everything?</summary>
      <p className="hint" style={{ marginTop: 8 }}>{CLOUD_WHAT_STOPS_YOU_COPY[cloud]}</p>
    </details>
  );
}

const PREFLIGHT_LABELS: Record<CloudGrantPreflight, string> = {
  yes: "Yes, I can",
  no: "No — someone else holds that access",
  unknown: "I don't know",
};

// The pre-flight readiness declaration (ADR 0082 §2, Step 2). *I don't know* is a
// first-class answer, not a dead end — it routes to delegation (`tasks/02`), it does not
// block. We cannot verify any of this and the copy says so (VD3).
function PreflightQuestion({
  cloud,
  value,
  onChange,
  disabled,
}: {
  cloud: string;
  value: CloudGrantPreflight | null;
  onChange: (v: CloudGrantPreflight) => void;
  disabled?: boolean;
}) {
  return (
    <div className="cloud-preflight">
      <p style={{ margin: "0 0 6px", fontWeight: 600 }}>{CLOUD_PREFLIGHT_QUESTION[cloud]}</p>
      {(["yes", "no", "unknown"] as CloudGrantPreflight[]).map((v) => (
        <label key={v} className="cloud-scope">
          <input
            type="radio"
            name={`preflight-${cloud}`}
            checked={value === v}
            disabled={disabled}
            onChange={() => onChange(v)}
          />
          <span>{PREFLIGHT_LABELS[v]}</span>
        </label>
      ))}
      <p className="hint" style={{ marginTop: 6 }}>{CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY}</p>
    </div>
  );
}

const REMEDIATION_PROVENANCE_LABEL: Record<CloudRemediationGuide["provenance"], string> = {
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
function RemediationGuide({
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
      {guide.unrecognised && (
        <p style={{ margin: "0 0 4px" }}>
          We don&rsquo;t recognise this error your cloud returned. Here it is exactly as your
          cloud sent it:
        </p>
      )}
      <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{guide.explanation}</p>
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
function RendererCorrection({ correction }: { correction: CloudRendererCorrection | null }) {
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

// The validate report — rendered from the STORED grant (unit R13, ADR 0081 §1), never
// from a validate response held in component state: that is what makes the warning below
// survive a page reload (spec Evaluation Criterion 9). Three states per check.
//
// The over-privilege warning does NOT live here — it is `OverPrivilegeBanner`, rendered
// beside the badge on every load whether or not this report is on screen (ADR 0081 §1:
// "beside the green badge … until the customer narrows the grant"). This component keeps
// the failure-class message, the propagation hold, and the dated three-state check list.
function ValidationReport({ grant, attempts }: { grant: CloudGrant; attempts: number }) {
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
      {failed && grant.last_error && (
        <div className="error-banner" style={{ marginTop: 8 }}>
          <span>{grant.last_error}</span>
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
        const renderCheck = (c: CloudGrantCheck) => {
          const state = !c.checked ? "unverified" : c.ok ? "passed" : "failed";
          return (
            <li key={c.region ? `${c.check}@${c.region}` : c.check}>
              <span className={`step-icon ${state === "failed" ? "warn" : ""}`}>
                {state === "passed" ? (
                  <CheckCircle2 size={14} />
                ) : state === "unverified" ? (
                  <CircleDashed size={14} />
                ) : (
                  <AlertTriangle size={14} />
                )}
              </span>{" "}
              {c.check}{" "}
              <span
                className={
                  state === "passed"
                    ? "badge badge-succeeded"
                    : state === "unverified"
                      ? "badge badge-queued"
                      : "badge badge-failed"
                }
              >
                <span className="badge-dot" />
                {state === "passed" ? "passed" : state === "unverified" ? "could not verify" : "failed"}
              </span>
              {state === "failed" && c.failure_class && (
                <span className="badge badge-queued" style={{ marginLeft: 6 }}>
                  <span className="badge-dot" />
                  {c.failure_class.replace(/_/g, " ")}
                </span>
              )}
              <div className="hint" style={{ margin: "2px 0 0 20px" }}>{c.detail}</div>
              {state === "unverified" && (
                <div className="hint" style={{ margin: "2px 0 0 20px" }}>
                  {CLOUD_UNVERIFIABLE_COPY}
                </div>
              )}
              {/* Step 3: the inversion, stated where the customer reads it. */}
              {c.checked && isPinningOrLeastPrivilegeCheck(c.check) && (
                <div className="hint" style={{ margin: "2px 0 0 20px" }}>
                  This platform was able to read your access configuration to run this
                  check — which means the role grants more than the generated
                  least-privilege artifact needs. On a correctly scoped grant this check
                  reads "could not verify", and that is the expected result.
                </div>
              )}
              {state === "failed" && c.remediation && !provisional && (
                <pre
                  className="cloud-remediation"
                  style={{ margin: "4px 0 0 20px", whiteSpace: "pre-wrap" }}
                >
                  <code>{c.remediation}</code>
                </pre>
              )}
            </li>
          );
        };

        // unit R16 (ADR 0087 §3): the per-scope read checks now carry a `region`. Group the
        // list by it so a customer with 3 regions × 2 scopes sees all 6 pairs under their
        // region rather than an undifferentiated list. Checks with no region — the exchange,
        // the trust-policy and least-privilege checks, which are role properties and not
        // regional (spec Review Note 3) — stay in one leading group. When nothing carries a
        // region (GCP, Azure, a pre-R16 AWS grant) this is byte-for-byte the flat list it
        // has always been.
        const regional = grant.checks.filter((c) => c.region);
        if (regional.length === 0) {
          return (
            <ul className="onboarding-checklist">{grant.checks.map(renderCheck)}</ul>
          );
        }
        const roleLevel = grant.checks.filter((c) => !c.region);
        const regions = [...new Set(regional.map((c) => c.region as string))];
        return (
          <>
            {roleLevel.length > 0 && (
              <ul className="onboarding-checklist">{roleLevel.map(renderCheck)}</ul>
            )}
            {regions.map((rgn) => (
              <div key={rgn} className="cloud-region-checks">
                <p className="hint" style={{ margin: "8px 0 2px", fontWeight: 600 }}>
                  Region <code>{rgn}</code>
                </p>
                <ul className="onboarding-checklist">
                  {regional.filter((c) => c.region === rgn).map(renderCheck)}
                </ul>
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
function OverPrivilegeBanner({ grant }: { grant: CloudGrant }) {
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

// unit R14 tasks/03 — the evidence panel (ADR 0082 §5). Rendered once a grant is connected:
// what it CANNOT do, from stored classified evidence only, plus a pointer to the customer's
// own audit trail. No probe runs here (Criteria 9, 10) — it renders `grant`, dated.
function EvidencePanel({ grant, cloud }: { grant: CloudGrant; cloud: string }) {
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

// A one-shot copy field for the freshly-minted delegation link. The link is shown ONCE,
// at generation — the server never returns the token again (ADR 0082 §3: it is a
// capability, not a stored secret we can re-display). If the admin loses it, they revoke
// and re-issue; the grant's audience is never touched by either.
function CopyLinkField({ link }: { link: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="settings-row" style={{ gap: 8, alignItems: "center" }}>
      <input className="input" readOnly value={link} onFocus={(e) => e.currentTarget.select()} style={{ flex: 1 }} />
      <button
        className="btn"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(link);
            setCopied(true);
            window.setTimeout(() => setCopied(false), 2000);
          } catch {
            setCopied(false);
          }
        }}
      >
        {copied ? "Copied" : "Copy link"}
      </button>
    </div>
  );
}

// unit R14 (ADR 0082 §3) — the wait state and the issue/revoke controls for the delegated
// cloud step. Admin-only (rendered under `canManage`). Everything it shows is derived from
// `grant.delegation` (VD1), so it is identical on every device the admin opens; the link
// itself is the one thing that is not stored and shows only right after issuing.
function DelegationPanel({
  orgId,
  cloud,
  grant,
  busy,
  onChanged,
}: {
  orgId: string;
  cloud: string;
  grant: CloudGrant;
  busy: boolean;
  onChanged: () => void;
}) {
  const d = grant.delegation;
  const [recipient, setRecipient] = useState("");
  const [issued, setIssued] = useState<CloudGrantDelegationIssued | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [working, setWorking] = useState(false);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  // The pre-flight answer routes here — "no" / "I don't know" means the admin said they
  // cannot create the identity themselves. Open the panel by default in that case.
  const routed =
    grant.preflight_can_create_identity === "no" ||
    grant.preflight_can_create_identity === "unknown";

  async function issue() {
    setWorking(true);
    setError(null);
    try {
      setIssued(await issueCloudDelegation(orgId, cloud, recipient.trim()));
      setRecipient("");
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setWorking(false);
    }
  }

  async function revoke() {
    setWorking(true);
    setError(null);
    try {
      await revokeCloudDelegation(orgId, cloud);
      setIssued(null);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setWorking(false);
    }
  }

  const link = issued?.link ?? null;
  const issueForm = (
    <>
      <div className="settings-row">
        <label>Who will finish this?</label>
        <input
          className="input"
          value={recipient}
          onChange={(e) => setRecipient(e.target.value)}
          placeholder="name or email — shown to you as the wait state, not sent anything"
        />
      </div>
      <div className="settings-row">
        <button
          className="btn"
          disabled={busy || working || recipient.trim().length === 0}
          onClick={issue}
        >
          {working ? "Generating…" : "Generate a connection link"}
        </button>
      </div>
      {link && (
        <>
          <p className="hint">
            Copy this now — it is shown only once. Send it to {issued?.delegation?.recipient}{" "}
            however you normally reach them.
          </p>
          <CopyLinkField link={link} />
        </>
      )}
    </>
  );

  return (
    <details className="cloud-delegation" open={routed && !d?.active}>
      <summary>
        Hand this step to whoever holds {CLOUD_LABEL[cloud]} access
        {routed && !d?.active ? " — recommended, from your readiness answer" : ""}
      </summary>
      <p className="hint">
        Generates a signed link that does exactly one thing: finish this{" "}
        {CLOUD_LABEL[cloud]} connection for this organization. It needs no account, it
        expires, and you can revoke it at any time. It cannot read anything else about your
        org, it cannot change what this grant may read, and every action taken through it
        is recorded against the link — not against you. We do not send it: copy it and pass
        it to them yourself.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {d?.active ? (
        <div className="cloud-delegation-wait">
          <p style={{ margin: "0 0 6px" }}>
            <strong>Link sent to {d.recipient}.</strong> Issued{" "}
            {relativeTime(d.issued_at as string)}.{" "}
            {d.opened_at
              ? `Opened ${relativeTime(d.opened_at)}.`
              : "Not opened yet."}{" "}
            Expires {relativeTime(d.expires_at as string)}.
          </p>
          {link ? (
            <CopyLinkField link={link} />
          ) : (
            <p className="hint">
              The link itself is shown only once, when it is generated. If you did not copy
              it, revoke this one and generate a new link.
            </p>
          )}
          <div className="settings-row">
            <button
              className="btn"
              disabled={busy || working}
              onClick={() => setConfirmRevoke(true)}
            >
              Revoke link
            </button>
          </div>
        </div>
      ) : d?.revoked_at ? (
        <>
          <p className="hint">
            The previous link was revoked {relativeTime(d.revoked_at)}. Generate a new one
            if you still need to hand this step off.
          </p>
          {issueForm}
        </>
      ) : (
        issueForm
      )}

      <ConfirmDialog
        open={confirmRevoke}
        title="Revoke this connection link?"
        body={
          "Anyone holding the link will no longer be able to use it, effective immediately. " +
          "You can generate a new link afterwards — the connection and its audience are untouched."
        }
        confirmLabel="Revoke link"
        onCancel={() => setConfirmRevoke(false)}
        onConfirm={() => {
          setConfirmRevoke(false);
          revoke();
        }}
      />
    </details>
  );
}

function CloudGrantCard({
  cloud,
  grant,
  orgId,
  isAdmin,
  isDelegate = false,
  capabilityToken,
  gcpProject,
  onChanged,
}: {
  cloud: string;
  grant: CloudGrant | undefined;
  orgId: string;
  isAdmin: boolean;
  // unit R14 (ADR 0082 §3): the card is also the delegate's view. A delegate can run the
  // paste-back and validate steps (they were chosen precisely because they hold cloud
  // access) but never the config/destructive ones — choosing scopes, changing the
  // pre-flight answer, disconnecting, or issuing a delegation link of their own.
  isDelegate?: boolean;
  capabilityToken?: string;
  gcpProject: string | null;
  onChanged: () => void;
}) {
  const step = grantStep(cloud, grant);
  const badge = grantBadge(grant);
  // `canEdit` — may run the connect flow's editable steps. `canManage` — may also do the
  // admin-only config and destructive actions. A delegate has the first, never the second.
  const canEdit = isAdmin || isDelegate;
  const canManage = isAdmin && !isDelegate;

  const [scopes, setScopes] = useState<string[]>(["infra_read"]);
  const [template, setTemplate] = useState<CloudGrantTemplate | null>(null);
  // Session-only "did I just click verify" counter for the propagation hint — NOT a copy
  // of a validate response. The evidence itself always renders from `grant` (spec
  // Evaluation Criterion 9); `onChanged()` refetches it after every validate call.
  const [attempts, setAttempts] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  // unit R15 — the T1 Guide from the LAST validate call. Transient by design (see
  // `RemediationGuide`); cleared when the grant reaches `active`.
  const [remediation, setRemediation] = useState<CloudRemediationGuide | null>(null);
  // unit R15 tasks/03 — T2's corrected artifact from the LAST validate call. Transient the
  // same way `remediation` is; the grant itself already reflects the `pending` demotion.
  const [correction, setCorrection] = useState<CloudRendererCorrection | null>(null);

  // Pre-flight readiness (ADR 0082 §2). Asked before the grant is minted, then stored ON
  // the grant and shown from there on re-entry. `null` = not answered yet.
  const [preflight, setPreflight] = useState<CloudGrantPreflight | null>(null);

  // unit R16 tasks/03 — the AWS region list the admin selects for this grant (ADR 0087 §2).
  // Starts empty; synced from the grant once one exists (VD2 — no default is ever filled in).
  const [awsRegions, setAwsRegions] = useState<string[]>([]);

  // Paste-back / pre-artifact reference fields.
  const [roleArn, setRoleArn] = useState("");
  const [gcpPaste, setGcpPaste] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [subscriptionId, setSubscriptionId] = useState("");
  const [resourceGroup, setResourceGroup] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");

  useEffect(() => {
    if (grant) setScopes(grant.feature_scopes.length ? grant.feature_scopes : ["infra_read"]);
  }, [grant?.feature_scopes.join(",")]);

  // Once a grant exists its stored `aws_regions` is the source of truth (same pattern as
  // `feature_scopes` above) — an admin resuming from another device sees the regions they
  // chose, not an empty control.
  useEffect(() => {
    if (grant) setAwsRegions(grant.aws_regions);
  }, [grant?.aws_regions.join(",")]);

  // Once a grant exists its stored declaration is the source of truth (VD1) — a customer
  // resuming from another device sees the answer they gave, not an empty control.
  useEffect(() => {
    if (grant) setPreflight(grant.preflight_can_create_identity);
  }, [grant?.preflight_can_create_identity]);

  // The artifact is fetched whenever the grant exists and is not yet connected — that is
  // what makes re-entry work (AWS field record F1). It never re-creates the grant, so it
  // never mints a second audience, which would invalidate a stack the customer already
  // deployed.
  useEffect(() => {
    if (!grant || !canEdit || step === "connected") {
      setTemplate(null);
      return;
    }
    let cancelled = false;
    fetchCloudGrantTemplate(orgId, cloud, capabilityToken)
      .then((t) => !cancelled && setTemplate(t))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [orgId, cloud, grant?.updated_at, canEdit, step, capabilityToken]);

  async function run<T>(fn: () => Promise<T>, after?: (r: T) => void) {
    setBusy(true);
    setError(null);
    try {
      const r = await fn();
      after?.(r);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const azureRefs = {
    azure_tenant_id: tenantId.trim() || null,
    azure_subscription_id: subscriptionId.trim() || null,
    azure_resource_group: resourceGroup.trim() || null,
    azure_log_analytics_workspace_id: workspaceId.trim() || null,
  };
  // Azure field report §6.3: `render_azure_grant_template` falls back to
  // YOUR_SUBSCRIPTION_ID / YOUR_RESOURCE_GROUP placeholders when the grant does not carry
  // them, and `--scope` is exactly where a hand-edit becomes a silent over-grant or a
  // confusing 403. So Azure collects its three references FIRST and renders a
  // copy-paste-ready block second — the reverse of the AWS and GCP order.
  const azureFormReady =
    GUID_RE.test(tenantId.trim()) && GUID_RE.test(subscriptionId.trim()) && resourceGroup.trim().length > 0;

  const scopeOptions = CLOUD_SCOPES[cloud];

  return (
    <div className="cloud-grant-card">
      <div className="cloud-grant-head">
        <strong>{CLOUD_LABEL[cloud]}</strong>
        <span className={badge.cls}>
          <span className="badge-dot" />
          {badge.label}
        </span>
        {grant?.last_validated_at && (
          <span className="hint" style={{ margin: 0 }}>
            last verified {relativeTime(grant.last_validated_at)}
          </span>
        )}
        {grant && grant.feature_scopes.length > 0 && (
          <span className="hint" style={{ margin: 0 }}>
            {grant.feature_scopes.join(", ")}
          </span>
        )}
      </div>

      {/* The over-privilege warning sits beside the badge, for everyone (state, not a
          mutation — ADR 0045), on every load, and is never collapsible (Criteria 6, 7). */}
      {grant && <OverPrivilegeBanner grant={grant} />}

      {/* A member sees state and nothing else — ADR 0045 gates mutation, not visibility.
          A delegate (unit R14) is not a member but IS authorized to run the editable
          steps, so `canEdit` — not `isAdmin` — decides the editor branch. */}
      {!canEdit ? (
        <p className="hint">
          {grant
            ? grant.status === "active"
              ? "Connected. An org admin manages this connection."
              : "Setup is not finished. An org admin manages this connection."
            : "Not connected. An org admin can connect this cloud."}
          {grant?.status === "invalid" && grant.last_error ? ` Last error: ${grant.last_error}` : ""}
        </p>
      ) : (
        <>
          {error ? <ErrorState error={error} /> : null}

          {/* ---------------- step 1 — choose scopes (and, on Azure, the references) --- */}
          {canManage && step === "none" && (
            <>
              {/* Outcome first (ADR 0082 §4), then the mechanism. */}
              <p className="cloud-outcome">{CLOUD_OUTCOME_COPY[cloud]}</p>
              <WhatStopsYou cloud={cloud} />
              <p className="hint">
                Pick what this platform may read. Each scope maps to exactly the API calls
                the agents make — nothing broader is ever requested, and the artifact you
                will run is generated from this list.
              </p>
              {scopeOptions.map((s) => (
                <label key={s.key} className="cloud-scope">
                  <input
                    type="checkbox"
                    checked={scopes.includes(s.key)}
                    onChange={(e) =>
                      setScopes((prev) =>
                        e.target.checked ? [...prev, s.key] : prev.filter((k) => k !== s.key)
                      )
                    }
                  />
                  <span>
                    {s.label} <span className="hint" style={{ margin: 0 }}>— {s.hint}</span>
                  </span>
                </label>
              ))}
              {cloud === "azure" && (
                <>
                  <p className="hint">
                    Azure needs three references before the commands are worth copying — the
                    role assignment is scoped to exactly this resource group, so a
                    hand-edited scope string is where an over-grant would sneak in.
                  </p>
                  <div className="settings-row">
                    <label>Directory (tenant) ID</label>
                    <input className="input" value={tenantId} onChange={(e) => setTenantId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                  </div>
                  {guidProblem(tenantId, "The tenant ID") && <p className="hint cloud-warning">{guidProblem(tenantId, "The tenant ID")}</p>}
                  <div className="settings-row">
                    <label>Subscription ID</label>
                    <input className="input" value={subscriptionId} onChange={(e) => setSubscriptionId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                  </div>
                  {guidProblem(subscriptionId, "The subscription ID") && <p className="hint cloud-warning">{guidProblem(subscriptionId, "The subscription ID")}</p>}
                  <div className="settings-row">
                    <label>Resource group</label>
                    <input className="input" value={resourceGroup} onChange={(e) => setResourceGroup(e.target.value)} placeholder="rg-my-workload" />
                  </div>
                  {scopes.includes("observability_read") && (
                    <div className="settings-row">
                      <label>Log Analytics workspace ID</label>
                      <input className="input" value={workspaceId} onChange={(e) => setWorkspaceId(e.target.value)} placeholder="workspace GUID" />
                    </div>
                  )}
                </>
              )}
              {cloud === "gcp" && (
                <p className="hint">
                  Before you start, check that the project has billing linked and that you
                  can manage IAM in it — the script fails partway through otherwise, and
                  neither is something we can check for you, because we have no access yet.
                  {gcpProject
                    ? ` The script will target ${gcpProject}, from this org's runtime routing config.`
                    : " Set your GCP project in Runtime routing config above, or edit PROJECT_ID at the top of the generated script."}
                </p>
              )}
              {cloud === "aws" && (
                <p className="hint">
                  After the grant is created you will choose which AWS region(s) this
                  platform reads — inventory and incident reads fan out across exactly the
                  regions you pick, and there is no default.
                </p>
              )}

              {/* Pre-flight, before anything is minted (ADR 0082 §2). */}
              <PreflightQuestion cloud={cloud} value={preflight} onChange={setPreflight} disabled={busy} />

              <div className="settings-row">
                <button
                  className="btn"
                  disabled={
                    busy ||
                    scopes.length === 0 ||
                    preflight === null ||
                    (cloud === "azure" && !azureFormReady)
                  }
                  onClick={() =>
                    run(async () => {
                      await createCloudGrant(orgId, cloud, scopes, preflight);
                      if (cloud === "azure") await updateCloudGrant(orgId, cloud, azureRefs);
                    })
                  }
                >
                  {busy ? "Working…" : `Connect ${CLOUD_LABEL[cloud]}`}
                </button>
              </div>
            </>
          )}

          {/* ---------------- step 2 — run the artifact in YOUR console --------------- */}
          {(step === "deploy" || step === "verify") && (
            <>
              {/* Outcome first, on every step (ADR 0082 §4). */}
              <p className="cloud-outcome">{CLOUD_OUTCOME_COPY[cloud]}</p>
              <p className="hint cloud-claim">{CLOUD_NEVER_RUN_COPY}</p>
              <WhatStopsYou cloud={cloud} />
              {cloud === "azure" ? (
                <p className="hint">{AZURE_ISOLATION_COPY}</p>
              ) : (
                grant?.audience && (
                  <p className="hint">
                    Your connection's audience is <code>{grant.audience}</code>. Your cloud
                    pins it, so a token minted for any other customer is rejected by your own
                    trust policy before it reaches anything of yours.
                  </p>
                )
              )}

              {/* The readiness answer given at step 1, shown from the grant and still
                  changeable — an admin who learns they can do it themselves should not
                  have to delete the grant (which re-mints the audience, VD2) to switch.
                  A delegate never sees or changes it — it is the routing input, not
                  theirs (ADR 0082 §3). */}
              {canManage && grant?.preflight_can_create_identity && (
                <details className="cloud-preflight-resume">
                  <summary>
                    Readiness: {PREFLIGHT_LABELS[grant.preflight_can_create_identity]}
                  </summary>
                  <PreflightQuestion
                    cloud={cloud}
                    value={preflight}
                    onChange={(v) => {
                      setPreflight(v);
                      run(() =>
                        updateCloudGrant(orgId, cloud, {
                          preflight_can_create_identity: v,
                        })
                      );
                    }}
                    disabled={busy}
                  />
                </details>
              )}

              {cloud === "azure" && (
                <p className="hint">
                  Azure's setup is a shell block — <code>az ad sp create</code> then role
                  assignments. There is no "click to authorize" page for this, and there
                  deliberately cannot be: our application requests no API permissions at
                  all, so Entra has nothing to render a consent screen for. The first
                  command grants access to nothing on its own; it only makes the
                  application known to your directory.
                </p>
              )}

              {template && (
                <>
                  <ol className="cloud-steps">
                    {template.instructions.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ol>

                  {/* ADR 0082 §4 / Step 4: the exact artifact is ALWAYS one click away,
                      never hidden, never flagged — the affordance the security reviewer
                      needs. It defaults closed so the plain-language outcome leads. */}
                  <RevealArtifact>
                    {cloud === "aws" && template.template && (
                      <CopyBlock
                        text={JSON.stringify(template.template, null, 2)}
                        filename={template.filename}
                      />
                    )}
                    {cloud === "gcp" && template.gcloud && (
                      <>
                        <CopyBlock text={template.gcloud} filename={template.filename} />
                        {template.terraform && (
                          <>
                            <p className="hint">
                              Or the Terraform / OpenTofu equivalent — <strong>run one, not
                              both</strong>. They provision the same thing.
                            </p>
                            <CopyBlock text={template.terraform} filename="vyomgrid-cloud-grant.tf" />
                          </>
                        )}
                      </>
                    )}
                    {cloud === "azure" && template.commands && (
                      <CopyBlock text={template.commands} filename={template.filename} />
                    )}
                  </RevealArtifact>

                  {/* ADR 0084 §3: quick-create is ADDITIVE. Download-and-upload inside the
                      reveal above is never removed — it is how a security reviewer reads
                      the template before running it. The link below carries a short-lived
                      signed URL (no audience in it); "a new link" re-issues it without
                      touching the grant. */}
                  {cloud === "aws" && template.quick_create && (
                    <p className="hint">
                      <a
                        href={template.quick_create.console_url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Open CloudFormation with this template pre-loaded
                      </a>{" "}
                      (stack <code>{template.quick_create.stack_name}</code>). The link is
                      signed and expires in about{" "}
                      {Math.round(template.quick_create.expires_in_seconds / 60)} minutes —
                      if it has, use{" "}
                      <button
                        type="button"
                        className="link-button"
                        disabled={busy}
                        onClick={() =>
                          fetchCloudGrantTemplate(orgId, cloud, capabilityToken)
                            .then(setTemplate)
                            .catch(setError)
                        }
                      >
                        a new link
                      </button>{" "}
                      or the download in "show me exactly what this runs" above.
                    </p>
                  )}
                </>
              )}

              {/* -------- unit R16 — the AWS regions this grant reads (ADR 0087 §2) ----
                  The same closed-list multi-select shape as the scope checkboxes. A
                  delegate may set this too (they hold the cloud access and know where the
                  resources are) — the server only refuses `feature_scopes`/pre-flight on a
                  capability, not this. `grantStep` holds at `deploy` until at least one is
                  saved, so the Verify button below cannot appear on an unconfigured grant
                  (VD2) — this is the same precondition gate the Role ARN uses. */}
              {cloud === "aws" && (
                <div className="cloud-region-picker">
                  <p style={{ margin: "0 0 4px", fontWeight: 600 }}>AWS regions to read</p>
                  <p className="hint" style={{ marginTop: 0 }}>
                    This platform reads each region you select — inventory, pipeline and
                    incident-enrichment reads all fan out across exactly this list, tagging
                    every result with its region. There is no default: a region not listed
                    here is never read, and the connection cannot be verified until at least
                    one is chosen.
                  </p>
                  {AWS_REGION_CHOICES.map((r) => (
                    <label key={r.key} className="cloud-scope">
                      <input
                        type="checkbox"
                        checked={awsRegions.includes(r.key)}
                        onChange={(e) =>
                          setAwsRegions((prev) =>
                            e.target.checked
                              ? [...prev, r.key]
                              : prev.filter((k) => k !== r.key)
                          )
                        }
                      />
                      <span>{r.label}</span>
                    </label>
                  ))}
                  {(grant?.aws_regions.length ?? 0) === 0 && (
                    <p className="hint cloud-warning">
                      No AWS region is configured for this grant yet. Choose at least one and
                      save it — until then this connection cannot be verified or read from
                      (ADR 0087 §2).
                    </p>
                  )}
                  <div className="settings-row">
                    <button
                      className="btn"
                      disabled={busy || awsRegions.length === 0}
                      onClick={() =>
                        run(() =>
                          updateCloudGrant(
                            orgId,
                            cloud,
                            { aws_regions: awsRegions },
                            capabilityToken
                          )
                        )
                      }
                    >
                      Save regions
                    </button>
                  </div>
                </div>
              )}

              {/* -------- step 3 — paste back what THEIR console produced ------------- */}
              {cloud === "aws" && (
                <>
                  <div className="settings-row">
                    <label>Role ARN</label>
                    <input
                      className="input"
                      value={roleArn || grant?.aws_role_arn || ""}
                      onChange={(e) => setRoleArn(e.target.value)}
                      placeholder="arn:aws:iam::123456789012:role/VyomGridFederatedReadRole"
                    />
                  </div>
                  <p className="hint">
                    CloudFormation opens on the Events tab — the value you need is on the
                    stack's <strong>Outputs</strong> tab, as <code>RoleArn</code>.
                  </p>
                  {awsRoleArnProblem(roleArn) && <p className="hint cloud-warning">{awsRoleArnProblem(roleArn)}</p>}
                  <div className="settings-row">
                    <button
                      className="btn"
                      disabled={busy || !AWS_ROLE_ARN_RE.test(roleArn.trim())}
                      onClick={() => run(() => updateCloudGrant(orgId, cloud, { aws_role_arn: roleArn.trim() }, capabilityToken))}
                    >
                      Save role ARN
                    </button>
                  </div>
                </>
              )}
              {cloud === "gcp" && (() => {
                // VD10: one paste box. The customer pastes the script's two `echo` lines
                // as-is; the client parses both the provider resource name and the
                // service-account email out of it, then cross-checks them (the provider
                // carries the project number, the email the project id — a disagreement
                // means two different projects) BEFORE any API call.
                const parsed = parseGcpPasteBack(gcpPaste);
                const savedProvider = grant?.gcp_workload_identity_provider ?? null;
                const savedEmail = grant?.gcp_service_account_email ?? null;
                const provider = parsed.provider ?? "";
                const email = parsed.email ?? "";
                const mismatch = provider && email ? gcpPasteMismatch(provider, email) : null;
                const providerOk = GCP_PROVIDER_RE.test(provider);
                const emailOk = GCP_SA_EMAIL_RE.test(email);
                return (
                  <>
                    <div className="settings-row">
                      <label>Paste the script's last two lines</label>
                      <textarea
                        className="input"
                        rows={3}
                        value={gcpPaste}
                        onChange={(e) => setGcpPaste(e.target.value)}
                        placeholder={
                          "Workload Identity provider: projects/123456789/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc\n" +
                          "Service account:            vyomgrid-federated-read@my-project.iam.gserviceaccount.com"
                        }
                      />
                    </div>
                    {gcpPaste.trim() && (
                      <ul className="onboarding-checklist">
                        <li>
                          Workload Identity provider:{" "}
                          {providerOk ? <code>{provider}</code> : <em>not found in the pasted text</em>}
                        </li>
                        <li>
                          Service account:{" "}
                          {emailOk ? <code>{email}</code> : <em>not found in the pasted text</em>}
                        </li>
                      </ul>
                    )}
                    {mismatch && <p className="hint cloud-warning">{mismatch}</p>}
                    {(savedProvider || savedEmail) && !gcpPaste.trim() && (
                      <p className="hint">
                        Saved: <code>{savedProvider}</code> · <code>{savedEmail}</code>
                      </p>
                    )}
                    <div className="settings-row">
                      <button
                        className="btn"
                        disabled={busy || !providerOk || !emailOk || Boolean(mismatch)}
                        onClick={() =>
                          run(() =>
                            updateCloudGrant(orgId, cloud, {
                              gcp_workload_identity_provider: provider,
                              gcp_service_account_email: email,
                            }, capabilityToken)
                          )
                        }
                      >
                        Save the two values
                      </button>
                    </div>
                  </>
                );
              })()}
            </>
          )}

          {/* ---------------- step 4 — verify (the ONLY path to connected) ------------ */}
          {(step === "verify" || step === "connected") && (
            <div className="settings-row">
              <button
                className="btn"
                disabled={busy}
                onClick={() =>
                  run(
                    () => validateCloudGrant(orgId, cloud, capabilityToken),
                    (r: CloudGrantValidation) => {
                      setAttempts((n) => n + 1);
                      setRemediation(r.status === "active" ? null : r.remediation ?? null);
                      setCorrection(r.status === "active" ? null : r.t2 ?? null);
                    }
                  )
                }
              >
                {busy ? "Checking…" : step === "connected" ? "Re-check now" : "Verify connection"}
              </button>
            </div>
          )}
          {grant &&
            (grant.checks.length > 0 ||
              grant.warnings.length > 0 ||
              grant.status === "check_failed") && (
              <ValidationReport grant={grant} attempts={attempts} />
            )}
          {grant && (
            <RemediationGuide guide={remediation} status={grant.status} attempts={attempts} />
          )}
          {grant && <RendererCorrection correction={correction} />}

          {/* -------- delegate this step by a signed link (unit R14, ADR 0082 §3) ---- */}
          {canManage && grant && step !== "connected" && (
            <DelegationPanel
              orgId={orgId}
              cloud={cloud}
              grant={grant}
              busy={busy}
              onChanged={onChanged}
            />
          )}

          {/* ---------------- disconnect (VD7 — a UI obligation) --------------------- */}
          {canManage && grant && (
            <div className="settings-row">
              <button className="btn btn-danger" disabled={busy} onClick={() => setConfirmDelete(true)}>
                Disconnect {CLOUD_LABEL[cloud]}
              </button>
            </div>
          )}
          {canManage && (
            <ConfirmDialog
              open={confirmDelete}
              title={`Disconnect ${CLOUD_LABEL[cloud]}?`}
              body={
                `This removes this platform's record of the connection. It does NOT revoke access. ` +
                `Your ${CLOUD_LABEL[cloud]} account keeps trusting us until you ` +
                `${CLOUD_REVOCATION_STEP[cloud]} — only you can do that, and it takes effect ` +
                `immediately: ${CLOUD_REVOCATION_COMMAND[cloud]}`
              }
              confirmLabel="Remove our record"
              onCancel={() => setConfirmDelete(false)}
              onConfirm={() => {
                setConfirmDelete(false);
                setAttempts(0);
                run(() => deleteCloudGrant(orgId, cloud));
              }}
            />
          )}
        </>
      )}

      {/* The evidence panel (ADR 0082 §5) — once connected, what the grant CANNOT do, from
          stored classified evidence only, plus the customer's own audit trail. Visible to
          members too: it is state, and the "verify us in your own logs" pointer is for
          whoever does the security review, admin or not. */}
      {grant && step === "connected" && <EvidencePanel grant={grant} cloud={cloud} />}
    </div>
  );
}

export function ConnectCloudSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [grants, setGrants] = useState<CloudGrant[] | null>(null);
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchCloudGrants(identity.org_id)
      .then((r) => !cancelled && setGrants(r.grants))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [identity.org_id, nonce]);

  useEffect(() => {
    let cancelled = false;
    fetchRuntimeConfig(identity.org_id)
      .then((c) => !cancelled && setConfig(c))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [identity.org_id]);

  const byCloud = new Map((grants ?? []).map((g) => [g.cloud, g]));

  return (
    <section className="card settings-section">
      <h2>Connect cloud</h2>
      <p className="hint">
        Read-only access to your own Azure, AWS or Google Cloud, granted by you, in your
        console, with no credential anywhere. This platform reads and proposes; it never
        applies a change to your cloud.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {grants === null && !error ? (
        <Loading />
      ) : (
        CLOUD_ORDER.map((cloud) => (
          <CloudGrantCard
            key={cloud}
            cloud={cloud}
            grant={byCloud.get(cloud)}
            orgId={identity.org_id}
            isAdmin={isAdmin}
            gcpProject={config?.secret_manager_project ?? null}
            onChanged={() => setNonce((n) => n + 1)}
          />
        ))
      )}
    </section>
  );
}

// ============ unit R14 (ADR 0082 §3) — the delegate's view of the cloud step ============
// Reached by a signed single-purpose link with no account. It is NOT part of the SPA's
// authenticated shell — App.tsx renders it *instead of* the shell when the URL carries a
// delegation token, before `fetchMe` runs, so a delegate never sees the sign-in screen.
// Every API call it makes carries the capability as a bearer token; the server enforces
// that the token can reach exactly this grant and nothing else.
export function DelegatedConnect({
  token,
  orgId,
  cloud,
}: {
  token: string;
  orgId: string;
  cloud: string;
}) {
  const [grant, setGrant] = useState<CloudGrant | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchCloudGrant(orgId, cloud, token)
      .then((g) => !cancelled && setGrant(g))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [orgId, cloud, token, nonce]);

  // A dead link — expired, revoked, tampered, or for a grant that no longer exists —
  // explains itself and offers nothing else: no login prompt, no signup, no org data
  // (ADR 0082 §3, tasks/02 Step 5).
  const dead =
    error instanceof ApiError && (error.status === 401 || error.status === 403 || error.status === 404);

  return (
    <div className="page" style={{ maxWidth: 720, margin: "0 auto", padding: "32px 16px" }}>
      <div className="settings-row" style={{ marginBottom: 16 }}>
        <BrandMark size={22} />
        <strong style={{ marginLeft: 8 }}>VyomGrid</strong>
      </div>
      <section className="card settings-section">
        <h2>Finish connecting {CLOUD_LABEL[cloud] ?? cloud}</h2>
        {dead ? (
          <p className="hint">
            This connection link is no longer valid — it may have expired or been revoked.
            Ask the person who sent it to you to generate a new one. There is nothing else
            to do on this page.
          </p>
        ) : error ? (
          <ErrorState error={error} />
        ) : grant === null ? (
          <Loading />
        ) : (
          <>
            <p className="hint">
              Someone at this organization asked you to finish connecting their{" "}
              {CLOUD_LABEL[cloud] ?? cloud} account, because you hold the access to do it.
              You are only seeing this one connection — nothing else about their
              organization is reachable from this link, and it expires.
            </p>
            <CloudGrantCard
              cloud={cloud}
              grant={grant}
              orgId={orgId}
              isAdmin={false}
              isDelegate
              capabilityToken={token}
              gcpProject={null}
              onChanged={() => setNonce((n) => n + 1)}
            />
          </>
        )}
      </section>
    </div>
  );
}

export default ConnectCloudSection;
