// One cloud's card: the whole deploy -> verify -> connected walk for a single provider.
//
// Split out of the former single-file components/ConnectCloud.tsx. Still the largest
// module in this folder — it is one continuous flow per playbook §4, not three
// interchangeable columns, and cutting it further would invent the shared shape
// ADR 0082 §6 rejects.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, Cloud, Loader2 } from "lucide-react";
import {
  createCloudGrant,
  deleteCloudGrant,
  fetchCloudGrantTemplate,
  updateCloudGrant,
  validateCloudGrant,
} from "../../api";
import ConfirmDialog from "../ConfirmDialog";
import ErrorState from "../ErrorState";
import { INPUT } from "../card-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { relativeTime } from "../../format";
import type {
  CloudGrant,
  CloudGrantPreflight,
  CloudGrantTemplate,
  CloudGrantValidation,
  CloudRemediationGuide,
  CloudRendererCorrection,
} from "../../types";
import { CopyBlock, RevealArtifact } from "./CopyBlock";
import { DelegationPanel } from "./DelegationPanel";
import { EvidencePanel } from "./EvidencePanel";
import { PREFLIGHT_LABELS, PreflightQuestion, WhatStopsYou } from "./Preflight";
import { RemediationGuide, RendererCorrection } from "./Remediation";
import { OverPrivilegeBanner, ValidationReport } from "./ValidationReport";
import { AWS_ACCOUNT_STATE_LABELS, AWS_ACCOUNT_STATE_QUESTION, AWS_REGION_CHOICES, AZURE_ISOLATION_COPY, CLOUD_LABEL, CLOUD_NEVER_RUN_COPY, CLOUD_OUTCOME_COPY, CLOUD_RECONNECT_COST, CLOUD_REVOCATION_COMMAND, CLOUD_REVOCATION_STEP, CLOUD_SCOPES, cloudRevocationCommand } from "./copy";
import { Callout, Choice, Disclosure, Field, NOTE, TEXT } from "./ui";
import { AWS_ROLE_ARN_RE, GCP_PROVIDER_RE, GCP_SA_EMAIL_RE, GUID_RE, awsRoleArnProblem, gcpPasteMismatch, grantStep, guidProblem, parseGcpPasteBack } from "./validation";


// The state as a word + an icon (ADR 0145): never colour alone.
function statusBadge(g: CloudGrant | undefined): { label: string; tone: "success" | "danger" | "warning" | "info" | "neutral"; icon: typeof CheckCircle2 } {
  if (!g) return { label: "Not connected", tone: "neutral", icon: CircleDashed };
  if (g.status === "active") return { label: "Connected", tone: "success", icon: CheckCircle2 };
  if (g.status === "invalid") return { label: "Not verified", tone: "danger", icon: AlertTriangle };
  // check_failed is OUR failure (unit R13, ADR 0081 §2) — it never reads as the customer's fault.
  if (g.status === "check_failed") return { label: "Check failed — retry", tone: "warning", icon: AlertTriangle };
  if (g.status === "revoked") return { label: "Revoked", tone: "danger", icon: AlertTriangle };
  return { label: "Awaiting setup", tone: "info", icon: Loader2 };
}

// The one next step, as one line, for whoever can act on it.
const NEXT_STEP: Record<string, string> = {
  none: "Next: choose what we may read, then connect.",
  deploy: "Next: run the commands in your own console, then paste back what they print.",
  verify: "Next: verify the connection.",
  connected: "Connected. Re-check any time.",
};

export function CloudGrantCard({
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
  const badge = statusBadge(grant);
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

  // unit R17 (ADR 0090 §1): the AWS panel's one branching question, answered before the
  // template is fetched. Session-only — stored on neither the grant nor the request
  // beyond the one fetch that needs it (VD2), so a wrong answer is retriable by simply
  // re-asking, never a stuck state.
  const [awsAccountState, setAwsAccountState] = useState<"new" | "existing" | null>(null);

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
    // unit R17: AWS waits for the branching question before fetching at all — there is
    // nothing to render until it is answered, and answering it wrong must be retriable by
    // re-asking rather than by re-fetching an already-wrong artifact.
    if (cloud === "aws" && !awsAccountState) {
      setTemplate(null);
      return;
    }
    let cancelled = false;
    fetchCloudGrantTemplate(
      orgId,
      cloud,
      capabilityToken,
      cloud === "aws" ? awsAccountState ?? undefined : undefined
    )
      .then((t) => !cancelled && setTemplate(t))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [orgId, cloud, grant?.updated_at, canEdit, step, capabilityToken, awsAccountState]);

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
    <article className="rounded-lg border border-border bg-surface shadow-1" aria-label={CLOUD_LABEL[cloud]}>
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 pb-3 pt-4">
        <span className="grid size-8 place-items-center rounded-md bg-surface-sunken text-muted" aria-hidden>
          <Cloud className="size-4" />
        </span>
        <h3 className="m-0 text-md font-semibold text-fg">{CLOUD_LABEL[cloud]}</h3>
        <Badge tone={badge.tone}>
          <badge.icon className={badge.icon === Loader2 ? "animate-spin" : undefined} aria-hidden />
          {badge.label}
        </Badge>
        <span className={`${NOTE} ml-auto`}>
          {grant?.last_validated_at ? `Verified ${relativeTime(grant.last_validated_at)}` : null}
          {grant?.last_validated_at && grant.feature_scopes.length > 0 ? " · " : null}
          {grant && grant.feature_scopes.length > 0 ? grant.feature_scopes.join(", ") : null}
        </span>
      </header>

      <div className="flex flex-col gap-3 px-5 pb-4">
        {/* The over-privilege warning sits beside the badge, for everyone (state, not a
            mutation — ADR 0045), on every load, and is never collapsible (Criteria 6, 7). */}
        {grant && <OverPrivilegeBanner grant={grant} />}

        {/* A member sees state and nothing else — ADR 0045 gates mutation, not visibility. A
            delegate (unit R14) is not a member but IS authorized to run the editable steps, so
            `canEdit` — not `isAdmin` — decides the editor branch. */}
        {!canEdit ? (
          <p className={TEXT}>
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
            {(step !== "none" || canManage) && <p className={`${TEXT} font-medium`}>{NEXT_STEP[step]}</p>}

            {/* ---------------- step 1 — choose scopes (and, on Azure, the references) --- */}
            {canManage && step === "none" && (
              <>
                {/* Outcome first (ADR 0082 §4), then the mechanism. */}
                <p className={TEXT}>{CLOUD_OUTCOME_COPY[cloud]}</p>
                <WhatStopsYou cloud={cloud} />
                <fieldset className="m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0">
                  <legend className="mb-1 p-0 text-sm font-semibold text-fg">What may we read?</legend>
                  {scopeOptions.map((s) => (
                    <Choice key={s.key}>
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
                        {s.label} <span className="text-muted">— {s.hint}</span>
                      </span>
                    </Choice>
                  ))}
                </fieldset>
                {cloud === "azure" && (
                  <div className="flex flex-col gap-3">
                    <Field label="Directory (tenant) ID" htmlFor="azure-tenant">
                      <input id="azure-tenant" className={INPUT} value={tenantId} onChange={(e) => setTenantId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                    </Field>
                    {guidProblem(tenantId, "The tenant ID") && <Callout><p className={TEXT}>{guidProblem(tenantId, "The tenant ID")}</p></Callout>}
                    <Field label="Subscription ID" htmlFor="azure-sub">
                      <input id="azure-sub" className={INPUT} value={subscriptionId} onChange={(e) => setSubscriptionId(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" />
                    </Field>
                    {guidProblem(subscriptionId, "The subscription ID") && <Callout><p className={TEXT}>{guidProblem(subscriptionId, "The subscription ID")}</p></Callout>}
                    <Field label="Resource group" htmlFor="azure-rg">
                      <input id="azure-rg" className={INPUT} value={resourceGroup} onChange={(e) => setResourceGroup(e.target.value)} placeholder="rg-my-workload" />
                    </Field>
                    {scopes.includes("observability_read") && (
                      <Field label="Log Analytics workspace ID" htmlFor="azure-ws">
                        <input id="azure-ws" className={INPUT} value={workspaceId} onChange={(e) => setWorkspaceId(e.target.value)} placeholder="workspace GUID" />
                      </Field>
                    )}
                    <p className={NOTE}>
                      The role assignment is scoped to exactly this resource group, so a hand-edited scope string is
                      where an over-grant would sneak in.
                    </p>
                  </div>
                )}
                {cloud === "gcp" && (
                  <p className={NOTE}>
                    Before you start, check that the project has billing linked and that you can manage IAM in it —
                    the script fails partway through otherwise, and we cannot check either for you.
                    {gcpProject ? (
                      ` The script will target ${gcpProject}, from this org's model & connection settings.`
                    ) : (
                      <>
                        {" "}
                        Set your GCP project in{" "}
                        <Link to={`/orgs/${orgId}/settings/advanced`}>Model &amp; connection settings</Link>, or edit
                        PROJECT_ID at the top of the generated script.
                      </>
                    )}
                  </p>
                )}
                {cloud === "aws" && (
                  <p className={NOTE}>
                    After the grant is created you will choose which AWS region(s) this platform reads, with no
                    default.
                  </p>
                )}

                {/* Pre-flight, before anything is minted (ADR 0082 §2). */}
                <PreflightQuestion cloud={cloud} value={preflight} onChange={setPreflight} disabled={busy} />

                <div>
                  <Button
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
                  </Button>
                </div>
              </>
            )}

            {/* ---------------- step 2 — run the artifact in YOUR console --------------- */}
            {(step === "deploy" || step === "verify") && (
              <>
                {/* Outcome first, on every step (ADR 0082 §4). */}
                <p className={TEXT}>{CLOUD_OUTCOME_COPY[cloud]}</p>

                <Disclosure summary="How this connection works">
                  <p className={NOTE}>{CLOUD_NEVER_RUN_COPY}</p>
                  {cloud === "azure" ? (
                    <>
                      <p className={NOTE}>{AZURE_ISOLATION_COPY}</p>
                      <p className={NOTE}>
                        Azure's setup is a shell block — <code>az ad sp create</code> then role assignments. There
                        is no "click to authorize" page for this, and there deliberately cannot be: our application
                        requests no API permissions at all, so Entra has nothing to render a consent screen for. The
                        first command grants access to nothing on its own; it only makes the application known to
                        your directory.
                      </p>
                    </>
                  ) : (
                    grant?.audience && (
                      <p className={NOTE}>
                        Your connection's audience is <code>{grant.audience}</code>. Your cloud pins it, so a token
                        minted for any other customer is rejected by your own trust policy before it reaches
                        anything of yours.
                      </p>
                    )
                  )}
                  <WhatStopsYou cloud={cloud} />
                </Disclosure>

                {/* The readiness answer given at step 1, shown from the grant and still
                    changeable — an admin who learns they can do it themselves should not have
                    to delete the grant (which re-mints the audience, VD2) to switch. A delegate
                    never sees or changes it (ADR 0082 §3). */}
                {canManage && grant?.preflight_can_create_identity && (
                  <Disclosure summary={`Readiness: ${PREFLIGHT_LABELS[grant.preflight_can_create_identity]}`}>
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
                  </Disclosure>
                )}

                {/* unit R17 (ADR 0090 §1): AWS's one branching question, asked before the
                    template is fetched at all — the admin's answer, never a detected one. */}
                {cloud === "aws" && !awsAccountState && (
                  <div className="flex flex-col gap-2">
                    <p className={`${TEXT} font-medium`}>{AWS_ACCOUNT_STATE_QUESTION}</p>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" onClick={() => setAwsAccountState("new")}>
                        {AWS_ACCOUNT_STATE_LABELS.new}
                      </Button>
                      <Button variant="secondary" onClick={() => setAwsAccountState("existing")}>
                        {AWS_ACCOUNT_STATE_LABELS.existing}
                      </Button>
                    </div>
                  </div>
                )}
                {cloud === "aws" && awsAccountState && (
                  <p className={NOTE}>
                    {AWS_ACCOUNT_STATE_LABELS[awsAccountState]} —{" "}
                    <Button type="button" variant="link" size="sm" onClick={() => setAwsAccountState(null)}>
                      change
                    </Button>
                  </p>
                )}

                {template && (
                  <>
                    <ol className="m-0 flex list-decimal flex-col gap-1 pl-5 text-sm text-fg">
                      {template.instructions.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ol>
                    {/* unit R17 (ADR 0090 §1): the `existing`-account branch — the two commands
                        that find and extend the account's OIDC provider. */}
                    {cloud === "aws" && awsAccountState === "existing" && template.list_providers_command && (
                      <>
                        <CopyBlock text={template.list_providers_command} filename="list-providers.sh" />
                        {template.add_client_id_command && (
                          <CopyBlock text={template.add_client_id_command} filename="add-client-id.sh" />
                        )}
                      </>
                    )}

                    {/* ADR 0082 §4 / Step 4: the exact artifact is ALWAYS one click away,
                        never hidden, never flagged. It defaults closed so the outcome leads. */}
                    <RevealArtifact>
                      {cloud === "aws" && template.template && (
                        <CopyBlock text={JSON.stringify(template.template, null, 2)} filename={template.filename} />
                      )}
                      {cloud === "gcp" && template.gcloud && (
                        <>
                          <CopyBlock text={template.gcloud} filename={template.filename} />
                          {template.terraform && (
                            <>
                              <p className={NOTE}>
                                Or the Terraform / OpenTofu equivalent — <strong>run one, not both</strong>. They
                                provision the same thing.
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
                        reveal above is never removed. The link is a short-lived signed URL. */}
                    {cloud === "aws" && template.quick_create && (
                      <p className={NOTE}>
                        <a href={template.quick_create.console_url} target="_blank" rel="noopener noreferrer">
                          Open CloudFormation with this template pre-loaded
                        </a>{" "}
                        (stack <code>{template.quick_create.stack_name}</code>). The link is signed and expires in
                        about {Math.round(template.quick_create.expires_in_seconds / 60)} minutes — if it has, use{" "}
                        <Button
                          type="button"
                          variant="link"
                          size="sm"
                          disabled={busy}
                          onClick={() =>
                            fetchCloudGrantTemplate(orgId, cloud, capabilityToken, awsAccountState ?? undefined)
                              .then(setTemplate)
                              .catch(setError)
                          }
                        >
                          a new link
                        </Button>{" "}
                        or the download in "show me exactly what this runs" above.
                      </p>
                    )}
                  </>
                )}

                {/* -------- unit R16 — the AWS regions this grant reads (ADR 0087 §2) ----
                    A closed-list multi-select. A delegate may set this too. `grantStep` holds at
                    `deploy` until at least one is saved, so Verify cannot appear on an
                    unconfigured grant (VD2). */}
                {cloud === "aws" && (
                  <fieldset className="m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0">
                    <legend className="mb-1 p-0 text-sm font-semibold text-fg">AWS regions to read</legend>
                    <p className={NOTE}>
                      Reads fan out across exactly this list. There is no default; the connection cannot be
                      verified until at least one is chosen.
                    </p>
                    {AWS_REGION_CHOICES.map((r) => (
                      <Choice key={r.key}>
                        <input
                          type="checkbox"
                          checked={awsRegions.includes(r.key)}
                          onChange={(e) =>
                            setAwsRegions((prev) =>
                              e.target.checked ? [...prev, r.key] : prev.filter((k) => k !== r.key)
                            )
                          }
                        />
                        <span>{r.label}</span>
                      </Choice>
                    ))}
                    {(grant?.aws_regions.length ?? 0) === 0 && (
                      <Callout>
                        <p className={TEXT}>
                          No AWS region is configured for this grant yet. Choose at least one and save it — until
                          then this connection cannot be verified or read from.
                        </p>
                      </Callout>
                    )}
                    <div>
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy || awsRegions.length === 0}
                        onClick={() =>
                          run(() => updateCloudGrant(orgId, cloud, { aws_regions: awsRegions }, capabilityToken))
                        }
                      >
                        Save regions
                      </Button>
                    </div>
                  </fieldset>
                )}

                {/* -------- step 3 — paste back what THEIR console produced ------------- */}
                {cloud === "aws" && (
                  <div className="flex flex-col gap-2">
                    <Field label="Role ARN" htmlFor="aws-role-arn">
                      <input
                        id="aws-role-arn"
                        className={INPUT}
                        value={roleArn || grant?.aws_role_arn || ""}
                        onChange={(e) => setRoleArn(e.target.value)}
                        placeholder="arn:aws:iam::123456789012:role/VyomGridFederatedReadRole"
                      />
                    </Field>
                    <p className={NOTE}>
                      CloudFormation opens on the Events tab — the value you need is on the stack's{" "}
                      <strong>Outputs</strong> tab, as <code>RoleArn</code>.
                    </p>
                    {awsRoleArnProblem(roleArn) && <Callout><p className={TEXT}>{awsRoleArnProblem(roleArn)}</p></Callout>}
                    <div>
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy || !AWS_ROLE_ARN_RE.test(roleArn.trim())}
                        onClick={() => run(() => updateCloudGrant(orgId, cloud, { aws_role_arn: roleArn.trim() }, capabilityToken))}
                      >
                        Save role ARN
                      </Button>
                    </div>
                  </div>
                )}
                {cloud === "gcp" && (() => {
                  // VD10: one paste box. The customer pastes the script's two `echo` lines as-is;
                  // the client parses the provider resource name and the service-account email,
                  // then cross-checks them (a disagreement means two different projects) BEFORE
                  // any API call.
                  const parsed = parseGcpPasteBack(gcpPaste);
                  const savedProvider = grant?.gcp_workload_identity_provider ?? null;
                  const savedEmail = grant?.gcp_service_account_email ?? null;
                  const provider = parsed.provider ?? "";
                  const email = parsed.email ?? "";
                  const mismatch = provider && email ? gcpPasteMismatch(provider, email) : null;
                  const providerOk = GCP_PROVIDER_RE.test(provider);
                  const emailOk = GCP_SA_EMAIL_RE.test(email);
                  return (
                    <div className="flex flex-col gap-2">
                      <Field label="Paste the script's last two lines" htmlFor="gcp-paste">
                        <textarea
                          id="gcp-paste"
                          className={INPUT}
                          rows={3}
                          value={gcpPaste}
                          onChange={(e) => setGcpPaste(e.target.value)}
                          placeholder={
                            "Workload Identity provider: projects/123456789/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc\n" +
                            "Service account:            vyomgrid-federated-read@my-project.iam.gserviceaccount.com"
                          }
                        />
                      </Field>
                      {gcpPaste.trim() && (
                        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm text-fg">
                          <li>
                            Workload Identity provider:{" "}
                            {providerOk ? <code>{provider}</code> : <em>not found in the pasted text</em>}
                          </li>
                          <li>
                            Service account: {emailOk ? <code>{email}</code> : <em>not found in the pasted text</em>}
                          </li>
                        </ul>
                      )}
                      {mismatch && <Callout><p className={TEXT}>{mismatch}</p></Callout>}
                      {(savedProvider || savedEmail) && !gcpPaste.trim() && (
                        <p className={NOTE}>
                          Saved: <code>{savedProvider}</code> · <code>{savedEmail}</code>
                        </p>
                      )}
                      <div>
                        <Button
                          variant="secondary"
                          size="sm"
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
                        </Button>
                      </div>
                    </div>
                  );
                })()}
              </>
            )}

            {/* ---------------- step 4 — verify (the ONLY path to connected) ------------ */}
            {(step === "verify" || step === "connected") && (
              <div>
                <Button
                  variant={step === "connected" ? "secondary" : "default"}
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
                </Button>
              </div>
            )}
            {/* The report is behind a reveal, but a failed or unfinished check opens it — a
                failure is never hidden (ADR 0081). */}
            {grant &&
              (grant.checks.length > 0 ||
                grant.warnings.length > 0 ||
                grant.status === "check_failed") && (
                <Disclosure
                  summary="Verification report"
                  open={grant.status !== "active"}
                >
                  <ValidationReport grant={grant} attempts={attempts} />
                </Disclosure>
              )}
            {grant && <RemediationGuide guide={remediation} status={grant.status} attempts={attempts} />}
            {grant && <RendererCorrection correction={correction} />}

            {/* -------- delegate this step by a signed link (unit R14, ADR 0082 §3) ---- */}
            {canManage && grant && step !== "connected" && (
              <DelegationPanel orgId={orgId} cloud={cloud} grant={grant} busy={busy} onChanged={onChanged} />
            )}

            {/* ---------------- disconnect (VD7 — a UI obligation) --------------------- */}
            {canManage && grant && (
              <div>
                <Button variant="danger" size="sm" disabled={busy} onClick={() => setConfirmDelete(true)}>
                  Disconnect {CLOUD_LABEL[cloud]}
                </Button>
              </div>
            )}
            {canManage && (
            <ConfirmDialog
              open={confirmDelete}
              title={`Disconnect ${CLOUD_LABEL[cloud]}?`}
              // Two obligations, both BEFORE the delete fires. The first (VD7) has always
              // been here: we revoke nothing. The second is the cost of coming back —
              // the DELETE response carries it too, but a warning that arrives after the
              // irreversible click is a receipt, not a warning, and `run()` discards the
              // response body anyway. Only stated for a grant that HAS a live trust to
              // orphan: on a `pending` grant there is nothing deployed yet to lose.
              body={
                `This removes this platform's record of the connection. It does NOT revoke access. ` +
                `Your ${CLOUD_LABEL[cloud]} account keeps trusting us until you ` +
                `${CLOUD_REVOCATION_STEP[cloud]} — only you can do that, and it takes effect ` +
                `immediately: ${cloudRevocationCommand(cloud, grant)}` +
                (cloud === "azure"
                  ? ` Last resort only, and it affects every org sharing your tenant: ` +
                    `${CLOUD_REVOCATION_COMMAND.azure}.`
                  : "") +
                (grant?.status === "active" ? ` ${CLOUD_RECONNECT_COST[cloud]}` : "") +
                // unit R17 tasks/03 (VD5): a same-database, read-only count — never the
                // other org's id or name — surfaced BEFORE the irreversible click.
                (cloud === "azure" && grant?.other_orgs_share_tenant
                  ? ` WARNING: at least one other org shares this Entra tenant with an ` +
                    `active VyomGrid connection. Deleting the enterprise application ` +
                    `(the last-resort action above) would break their access too — ` +
                    `removing this org's own role assignments (the primary action ` +
                    `above) does not.`
                  : "")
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
    </article>
  );
}

