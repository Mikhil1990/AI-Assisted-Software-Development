// One cloud's card: the whole deploy -> verify -> connected walk for a single provider.
//
// Split out of the former single-file components/ConnectCloud.tsx. Still the largest
// module in this folder — it is one continuous flow per playbook §4, not three
// interchangeable columns, and cutting it further would invent the shared shape
// ADR 0082 §6 rejects.

import { useEffect, useState } from "react";
import {
  createCloudGrant,
  deleteCloudGrant,
  fetchCloudGrantTemplate,
  updateCloudGrant,
  validateCloudGrant,
} from "../../api";
import ConfirmDialog from "../ConfirmDialog";
import ErrorState from "../ErrorState";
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
import { AWS_ROLE_ARN_RE, GCP_PROVIDER_RE, GCP_SA_EMAIL_RE, GUID_RE, awsRoleArnProblem, gcpPasteMismatch, grantBadge, grantStep, guidProblem, parseGcpPasteBack } from "./validation";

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

              {/* unit R17 (ADR 0090 §1): AWS's one branching question, asked before the
                  template is fetched at all — we have no credential and no read access to
                  a customer's account before a grant is `active` (VD2), so this is the
                  admin's answer, never a detected one. */}
              {cloud === "aws" && !awsAccountState && (
                <div className="settings-row">
                  <p className="hint" style={{ margin: 0 }}>{AWS_ACCOUNT_STATE_QUESTION}</p>
                  <div className="settings-row">
                    <button className="btn" onClick={() => setAwsAccountState("new")}>
                      {AWS_ACCOUNT_STATE_LABELS.new}
                    </button>
                    <button className="btn" onClick={() => setAwsAccountState("existing")}>
                      {AWS_ACCOUNT_STATE_LABELS.existing}
                    </button>
                  </div>
                </div>
              )}
              {cloud === "aws" && awsAccountState && (
                <p className="hint">
                  {AWS_ACCOUNT_STATE_LABELS[awsAccountState]} —{" "}
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => setAwsAccountState(null)}
                  >
                    change
                  </button>
                </p>
              )}

              {template && (
                <>
                  <ol className="cloud-steps">
                    {template.instructions.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ol>
                  {/* unit R17 (ADR 0090 §1): the `existing`-account branch — the two
                      commands that find and extend the account's OIDC provider, since
                      this stack cannot create one and has no quick-create link. */}
                  {cloud === "aws" && awsAccountState === "existing" && template.list_providers_command && (
                    <>
                      <CopyBlock text={template.list_providers_command} filename="list-providers.sh" />
                      {template.add_client_id_command && (
                        <CopyBlock text={template.add_client_id_command} filename="add-client-id.sh" />
                      )}
                    </>
                  )}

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
                          fetchCloudGrantTemplate(
                            orgId,
                            cloud,
                            capabilityToken,
                            awsAccountState ?? undefined
                          )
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
  );
}

