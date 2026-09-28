// Org runtime configuration, including the per-cloud binding fields (unit P7, ADR 0065).
// Admin-only to edit (ADR 0045); every member sees the values (ADR 0037). The binding is a
// pointer the runtime looks up in a secret store — never paste a credential here.
import { useEffect, useState } from "react";
import { Info } from "lucide-react";
import { fetchRuntimeConfig, updateRuntimeConfig } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { useIdentity } from "../../identity";
import type { RuntimeConfig } from "../../types";
import { Panel, Row, RowList } from "./parts";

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

const LABEL = "min-w-[200px] flex-1 text-sm font-medium text-fg";

export function RuntimeConfigSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const [cloudProvider, setCloudProvider] = useState("");
  const [binding, setBinding] = useState("");
  const [adoOrg, setAdoOrg] = useState("");
  const [adoProject, setAdoProject] = useState("");

  function hydrate(c: RuntimeConfig) {
    setConfig(c);
    setCloudProvider(c.cloud_provider ?? "");
    setBinding((c.cloud_provider && (c[CLOUD_BINDING_FIELD[c.cloud_provider]] as string | null)) ?? "");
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
      cloud_provider: cloudProvider || null,
      key_vault_uri: null,
      secrets_manager_arn: null,
      secret_manager_project: null,
      github_installation_id: config?.github_installation_id ?? null,
      ado_organization: adoOrg.trim() || null,
      ado_project: adoProject.trim() || null,
    };
    if (cloudProvider && binding.trim()) body[CLOUD_BINDING_FIELD[cloudProvider]] = binding.trim();
    try {
      hydrate(await updateRuntimeConfig(identity.org_id, body));
      setSaved(true);
    } catch (e) {
      setSaveError(e);
    } finally {
      setBusy(false);
    }
  }

  const bindingLabel = cloudProvider ? CLOUD_BINDING_LABEL[cloudProvider] : "Secret-store binding";
  const summary = loading || error ? undefined : config?.cloud_provider ? `Cloud: ${config.cloud_provider}` : "No cloud chosen yet";

  return (
    <Panel
      title="Model & connection settings"
      summary={summary}
      action={
        <Tooltip content="Which cloud this org runs in and where its secrets live. Enter a Key Vault URI, a Secrets Manager ARN or a GCP project id — never a credential itself.">
          <span className="inline-flex text-muted" tabIndex={0} aria-label="About these settings">
            <Info className="size-4" aria-hidden />
          </span>
        </Tooltip>
      }
    >
      {error ? <ErrorState error={error} /> : null}
      {loading ? (
        <Loading />
      ) : !isAdmin ? (
        <RowList label="Model and connection settings">
          <Row>
            <span className={LABEL}>Cloud provider</span>
            <span className="text-sm text-muted">{config?.cloud_provider ?? "—"}</span>
          </Row>
          <Row>
            <span className={LABEL}>{bindingLabel}</span>
            <span className="text-sm text-muted">
              {config?.cloud_provider ? ((config[CLOUD_BINDING_FIELD[config.cloud_provider]] as string | null) ?? "—") : "—"}
            </span>
          </Row>
          <Row>
            <span className={LABEL}>GitHub installation id</span>
            <span className="text-sm text-muted">{config?.github_installation_id ?? "—"}</span>
          </Row>
          <Row>
            <span className={LABEL}>Azure Pipelines org / project</span>
            <span className="text-sm text-muted">
              {config?.ado_organization ?? "—"} / {config?.ado_project ?? "—"}
            </span>
          </Row>
        </RowList>
      ) : (
        <>
          {saveError ? <ErrorState error={saveError} /> : null}
          <RowList label="Model and connection settings">
            <Row>
              <label className={LABEL} htmlFor="cloud-provider">
                Cloud provider
              </label>
              <select
                id="cloud-provider"
                className={INPUT}
                value={cloudProvider}
                onChange={(e) => {
                  setCloudProvider(e.target.value);
                  setBinding("");
                  setSaved(false);
                }}
              >
                <option value="">— none —</option>
                <option value="azure">azure</option>
                <option value="aws">aws</option>
                <option value="gcp">gcp</option>
              </select>
            </Row>
            {cloudProvider && (
              <Row>
                <label className={LABEL} htmlFor="cloud-binding">
                  {CLOUD_BINDING_LABEL[cloudProvider]}
                </label>
                <input
                  id="cloud-binding"
                  className={`${INPUT} min-w-[280px]`}
                  type="text"
                  placeholder={
                    cloudProvider === "azure"
                      ? "https://your-vault.vault.azure.net/"
                      : cloudProvider === "aws"
                        ? "arn:aws:secretsmanager:…"
                        : "my-gcp-project-id"
                  }
                  value={binding}
                  onChange={(e) => {
                    setBinding(e.target.value);
                    setSaved(false);
                  }}
                />
              </Row>
            )}
            {/* unit X1 (phase-b/38 Review Note 6): display-only. Installation ids arrive per
                connection through the GitHub install flow; a hand-typed value here would
                re-route every hosted GitHub connection without its own install, so it is shown
                and sent back unchanged on save — never edited. */}
            <Row>
              <span className={LABEL}>
                Org-level GitHub installation (fallback)
                <span className="block text-xs font-normal text-muted">
                  Install the GitHub App from a repository on the Product page's Repositories tab.
                </span>
              </span>
              <span className="text-sm text-muted">{config?.github_installation_id ?? "none"}</span>
            </Row>
            <Row>
              <label className={LABEL} htmlFor="ado-org">
                Azure Pipelines organization
              </label>
              <input
                id="ado-org"
                className={`${INPUT} min-w-[280px]`}
                type="text"
                value={adoOrg}
                onChange={(e) => {
                  setAdoOrg(e.target.value);
                  setSaved(false);
                }}
              />
            </Row>
            <Row>
              <label className={LABEL} htmlFor="ado-project">
                Azure Pipelines project
              </label>
              <input
                id="ado-project"
                className={`${INPUT} min-w-[280px]`}
                type="text"
                value={adoProject}
                onChange={(e) => {
                  setAdoProject(e.target.value);
                  setSaved(false);
                }}
              />
            </Row>
          </RowList>
          <div className="flex items-center gap-2">
            <Button disabled={busy} onClick={handleSave}>
              {busy ? "Saving…" : "Save settings"}
            </Button>
            {saved && <span className="text-sm text-success">Saved</span>}
          </div>
        </>
      )}
    </Panel>
  );
}
