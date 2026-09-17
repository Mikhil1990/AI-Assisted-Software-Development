// Connect a repo — unit X1 (spec phase-b/38 tasks/03, ADR 0127 §5, ADR 0128), rewired for
// unit R19 (ADR 0149): our servers always do the reading now, so there is no more choice of
// where onboarding runs — every connection is hosted.
//
// The sibling of components/ConnectCloud (unit R14, ADR 0082) on the same Settings page, and
// deliberately in its visual language: outcome first, the exact grant one click away behind a
// <details>. It is not a wizard (VD3): one form, and each provider says what it needs BEFORE
// the admin commits.
//
// The four providers are not interchangeable. GitHub has an app install; GitLab / Azure
// DevOps / Bitbucket do not, so hosted onboarding for them needs a token in the org's own
// secret store instead.

import { useState } from "react";
import { createRepoConnection, startGithubInstall } from "../../api";
import ErrorState from "../../components/ErrorState";

const PROVIDERS: { key: string; label: string; placeholder: string }[] = [
  { key: "github", label: "GitHub", placeholder: "https://github.com/your-org/your-repo" },
  { key: "gitlab", label: "GitLab", placeholder: "https://gitlab.com/your-group/your-repo" },
  { key: "azure_devops", label: "Azure DevOps", placeholder: "https://dev.azure.com/your-org/your-project/_git/your-repo" },
  { key: "bitbucket", label: "Bitbucket", placeholder: "https://bitbucket.org/your-workspace/your-repo" },
];

// The secret name `agent_core/git_credentials.py::_ADAPTERS` resolves for each token provider.
const TOKEN_SECRET_NAME: Record<string, string> = {
  gitlab: "gitlab-token",
  azure_devops: "ado-pat",
  bitbucket: "bitbucket-token",
};

export function ConnectRepoForm({ orgId, onConnected }: { orgId: string; onConnected: () => void }) {
  const [provider, setProvider] = useState("github");
  const [remoteUrl, setRemoteUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const isGithub = provider === "github";
  const current = PROVIDERS.find((p) => p.key === provider)!;

  async function handleConnect() {
    if (!remoteUrl.trim()) return;
    setBusy(true);
    setError(null);
    try {
      // `_validate_remote_url`'s 422s surface verbatim through ErrorState (ADR 0070 §5).
      const repo = await createRepoConnection(orgId, {
        provider,
        remote_url: remoteUrl.trim(),
      });
      setRemoteUrl("");
      onConnected();
      if (isGithub) {
        // The connection now exists without an installation — if anything below fails or
        // the admin closes GitHub's tab, the table shows "install not finished" with a way
        // to resume.
        const { install_url } = await startGithubInstall(orgId, repo.id);
        window.location.assign(install_url);
        return;
      }
    } catch (e) {
      setError(e);
    }
    setBusy(false);
  }

  return (
    <div className="cloud-grant-card">
      <div className="cloud-grant-head">
        <strong>Connect a repo</strong>
      </div>
      {error ? <ErrorState error={error} /> : null}

      <p style={{ margin: "0 0 6px", fontWeight: 600 }}>Where is the repository hosted?</p>
      {PROVIDERS.map((p) => (
        <label key={p.key} className="cloud-scope">
          <input
            type="radio"
            name="repo-provider"
            checked={provider === p.key}
            disabled={busy}
            onChange={() => setProvider(p.key)}
          />
          <span>{p.label}</span>
        </label>
      ))}

      {isGithub ? (
        <>
          <p className="cloud-outcome">
            You will be sent to GitHub to choose exactly which repositories VyomGrid may read, then asked to
            authorize VyomGrid so we can confirm the installation is yours. Read-only, and you can remove it any
            time from your GitHub settings without contacting us.
          </p>
          <details className="cloud-artifact-reveal">
            <summary>Show me exactly what this grants</summary>
            <ul className="hint" style={{ marginTop: 8 }}>
              <li>
                <strong>Repository contents: read</strong> and <strong>metadata: read</strong> — on only the
                repositories you pick. No write access, no issues, no pull requests, no webhooks.
              </li>
              <li>
                We store the installation's number and nothing else. Each clone uses a token that GitHub issues for
                about an hour, limited to that one repository, and never saved.
              </li>
              <li>
                GitHub shows you two screens: <em>Install</em> (choose repositories) and <em>Authorize</em>. The
                authorization is used once, to check the installation belongs to you, and then thrown away.
              </li>
              <li>
                To revoke: GitHub → Settings → Applications → Installed GitHub Apps → VyomGrid → Uninstall. This
                connection then stops cloning.
              </li>
            </ul>
          </details>
        </>
      ) : (
        <p className="hint">
          {current.label} has no app to install. Onboarding {current.label} needs a read-only access token stored in
          your org's own secret store under the name <code>{TOKEN_SECRET_NAME[provider]}</code> — we never hold it.
        </p>
      )}

      <div className="settings-row" style={{ marginTop: 12 }}>
        <input
          className="input"
          type="text"
          placeholder={current.placeholder}
          value={remoteUrl}
          disabled={busy}
          onChange={(e) => setRemoteUrl(e.target.value)}
        />
        <button className="btn btn-primary" disabled={busy || !remoteUrl.trim()} onClick={handleConnect}>
          {busy ? (isGithub ? "Opening GitHub…" : "Connecting…") : isGithub ? "Connect and install GitHub App" : "Connect"}
        </button>
      </div>
    </div>
  );
}
