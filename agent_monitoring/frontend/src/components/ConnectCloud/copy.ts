// The customer-facing copy tables for the Connect-cloud panel.
//
// Split out of the former single-file components/ConnectCloud.tsx. Kept in ONE module
// on purpose: playbook §4 says the three clouds are deliberately not smoothed into one
// shape, and having every per-cloud string side by side is what makes an asymmetry
// visible when someone edits one cloud and not the others.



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
export const CLOUD_REVOCATION_COMMAND: Record<string, string> = {
  aws: "aws cloudformation delete-stack --stack-name vyomgrid-cloud-grant",
  gcp: "gcloud iam workload-identity-pools delete vyomgrid --location=global",
  azure: "az ad sp delete --id <the enterprise application's object id>",
};

// The feature scopes each cloud can express — mirrors CLOUD_GRANT_FEATURE_SCOPES in
// agent_monitoring/api.py. `pipeline_read` is **AWS-only** and Azure/GCP render it NOT AT
// ALL rather than disabled (ADR 0078 §5, spec Review Note 7): Azure Pipelines is ADO+PAT
// and GitHub Actions is a GitHub App token, so neither is on a cloud IAM plane and
// neither ever will be. A greyed-out checkbox would promise a capability that cannot exist.
export const CLOUD_SCOPES: Record<string, { key: string; label: string; hint: string }[]> = {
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

export const CLOUD_LABEL: Record<string, string> = { aws: "AWS", gcp: "Google Cloud", azure: "Azure" };
export const CLOUD_ORDER = ["aws", "gcp", "azure"];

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
export const CLOUD_FAILURE_CLASS_COPY: Record<string, string> = {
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
export const AZURE_ISOLATION_COPY =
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
export const CLOUD_AUDIT_TRAIL: Record<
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

export const CLOUD_AUDIT_GUIDE_COPY =
  "The full queries, and the exact list of calls to expect, are in the Security & SecOps " +
  "Verification Guide — section 5 of the onboarding guide.";

// Step 6 / playbook §5 last paragraph: the GCP connect script's OWN printed output is
// least-privilege evidence, available at connect time before any validate runs — we do not
// store it, we tell the customer what they already have in their terminal.
export const GCP_SCRIPT_OUTPUT_EVIDENCE_COPY =
  "The script you ran in your own project printed two things worth keeping: the project " +
  "IAM policy, showing this service account holds exactly one role per scope you granted " +
  "and nothing else; and the service-account IAM policy, showing a single " +
  "principal://…/subject/org:<your-org-id> member with no principalSet — one subject, not " +
  "the whole identity pool. That is proof of least privilege you captured yourself, before " +
  "this platform validated anything.";

