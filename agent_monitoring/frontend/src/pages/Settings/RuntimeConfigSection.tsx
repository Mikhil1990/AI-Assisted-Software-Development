// Org runtime configuration, including the per-cloud binding fields (unit P7).
//
// Split out of the former single-file pages/Settings.tsx.
import { useEffect, useState } from "react";
import {
  fetchRuntimeConfig,
  updateRuntimeConfig,
} from "../../api";
import { optionLabel } from "../../copy";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { useIdentity } from "../../identity";
import type {
  RuntimeConfig,
} from "../../types";

export const CLOUD_BINDING_FIELD: Record<string, keyof RuntimeConfig> = {
  azure: "key_vault_uri",
  aws: "secrets_manager_arn",
  gcp: "secret_manager_project",
};
export const CLOUD_BINDING_LABEL: Record<string, string> = {
  azure: "Key Vault URI",
  aws: "Secrets Manager ARN",
  gcp: "Secret Manager project id",
};

// unit P7 (ADR 0065): the org's runtime routing config — what the execution runtime needs
// to route a job (deployment model, cloud target, secret-store binding *reference*, GitHub
// App installation id, ADO org/project). Replaces a hand-edited config/tenants.json entry.
// Admin-only to edit (ADR 0045); every member sees the values (ADR 0037). The binding is a
// reference the runtime resolves through a secret store — never paste a credential here.
export function RuntimeConfigSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const [deploymentModel, setDeploymentModel] = useState("B");
  const [cloudProvider, setCloudProvider] = useState("");
  const [binding, setBinding] = useState("");
  const [adoOrg, setAdoOrg] = useState("");
  const [adoProject, setAdoProject] = useState("");

  function hydrate(c: RuntimeConfig) {
    setConfig(c);
    setDeploymentModel(c.deployment_model);
    setCloudProvider(c.cloud_provider ?? "");
    setBinding(
      (c.cloud_provider && (c[CLOUD_BINDING_FIELD[c.cloud_provider]] as string | null)) ?? ""
    );
    setAdoOrg(c.ado_organization ?? "");
    setAdoProject(c.ado_project ?? "");
  }

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchRuntimeConfig(identity.org_id)
      .then(hydrate)
      .catch(setError)
      .finally(() => setLoading(false));
  }, [identity.org_id]);

  async function handleSave() {
    setBusy(true);
    setSaveError(null);
    setSaved(false);
    const body: Record<string, string | number | null> = {
      deployment_model: deploymentModel,
      cloud_provider: cloudProvider || null,
      key_vault_uri: null,
      secrets_manager_arn: null,
      secret_manager_project: null,
      github_installation_id: config?.github_installation_id ?? null,
      ado_organization: adoOrg.trim() || null,
      ado_project: adoProject.trim() || null,
    };
    if (cloudProvider && binding.trim()) {
      body[CLOUD_BINDING_FIELD[cloudProvider]] = binding.trim();
    }
    try {
      hydrate(await updateRuntimeConfig(identity.org_id, body));
      setSaved(true);
    } catch (e) {
      setSaveError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card settings-section">
      <h2>Runtime routing config</h2>
      <p className="hint">
        How the execution runtime routes a job for this org: deployment model, cloud target,
        and the secret-store <em>reference</em> it resolves credentials through. This is not a
        place for a credential — enter a Key Vault URI, a Secrets Manager ARN, or a GCP project id.
      </p>
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : !isAdmin ? (
        <table>
          <tbody>
            <tr><td>Deployment model</td><td className="cell-muted">{config?.deployment_model ? optionLabel(config.deployment_model, undefined, "deployment_model") : undefined}</td></tr>
            <tr><td>Cloud provider</td><td className="cell-muted">{config?.cloud_provider ?? "—"}</td></tr>
            <tr>
              <td>Secret-store binding</td>
              <td className="cell-muted">
                {config?.cloud_provider
                  ? (config[CLOUD_BINDING_FIELD[config.cloud_provider]] as string | null) ?? "—"
                  : "—"}
              </td>
            </tr>
            <tr><td>GitHub installation id</td><td className="cell-muted">{config?.github_installation_id ?? "—"}</td></tr>
            <tr><td>Azure DevOps org / project</td><td className="cell-muted">{config?.ado_organization ?? "—"} / {config?.ado_project ?? "—"}</td></tr>
          </tbody>
        </table>
      ) : (
        <>
          {saveError ? <ErrorState error={saveError} /> : null}
          <div className="settings-row">
            <label>Deployment model</label>
            <select className="select" value={deploymentModel} onChange={(e) => { setDeploymentModel(e.target.value); setSaved(false); }}>
              {["A", "B", "A-prime"].map((v) => (
                <option key={v} value={v}>{optionLabel(v, undefined, "deployment_model")}</option>
              ))}
            </select>
          </div>
          <div className="settings-row">
            <label>Cloud provider</label>
            <select
              className="select"
              value={cloudProvider}
              onChange={(e) => { setCloudProvider(e.target.value); setBinding(""); setSaved(false); }}
            >
              <option value="">— none —</option>
              <option value="azure">azure</option>
              <option value="aws">aws</option>
              <option value="gcp">gcp</option>
            </select>
          </div>
          {cloudProvider && (
            <div className="settings-row">
              <label>{CLOUD_BINDING_LABEL[cloudProvider]}</label>
              <input
                className="input"
                type="text"
                placeholder={cloudProvider === "azure" ? "https://your-vault.vault.azure.net/" : cloudProvider === "aws" ? "arn:aws:secretsmanager:…" : "my-gcp-project-id"}
                value={binding}
                onChange={(e) => { setBinding(e.target.value); setSaved(false); }}
              />
            </div>
          )}
          {/* unit X1 (spec phase-b/38 Review Note 6): display-only. Installation ids now arrive
              per connection through the GitHub install flow under Connected repos. A hand-typed
              value here re-routed every hosted GitHub connection without its own install and
              could silently break a working one, so it is shown (a legacy fallback may exist)
              and sent back unchanged on save — never edited. */}
          <div className="settings-row">
            <label>Org-level GitHub installation (fallback)</label>
            <span className="cell-muted">{config?.github_installation_id ?? "none"}</span>
          </div>
          <p className="hint">
            Used only by a hosted GitHub connection that has no installation of its own. To install the GitHub
            App, use <em>Connect a repo</em> under Connected repos.
          </p>
          <div className="settings-row">
            <label>Azure DevOps organization</label>
            <input className="input" type="text" value={adoOrg} onChange={(e) => { setAdoOrg(e.target.value); setSaved(false); }} />
          </div>
          <div className="settings-row">
            <label>Azure DevOps project</label>
            <input className="input" type="text" value={adoProject} onChange={(e) => { setAdoProject(e.target.value); setSaved(false); }} />
          </div>
          <div className="settings-row">
            <button className="btn" disabled={busy} onClick={handleSave}>
              {busy ? "Saving…" : "Save runtime config"}
            </button>
          </div>
          {saved && <p className="hint">Saved.</p>}
        </>
      )}
    </section>
  );
}

