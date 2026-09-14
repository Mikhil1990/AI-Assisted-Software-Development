// Connect a repo — unit X1 (spec phase-b/38 tasks/03, ADR 0127 §5, ADR 0128).
//
// The sibling of components/ConnectCloud (unit R14, ADR 0082) on the same Settings page, and
// deliberately in its visual language: outcome first, the exact grant one click away behind a
// <details>, radio choices in `cloud-scope` rows. It is not a wizard (VD3): one form, and each
// provider says what it needs BEFORE the admin commits.
//
// The four providers are not interchangeable and the form stops pretending they are. GitHub
// has an app install; GitLab / Azure DevOps / Bitbucket do not, so their hosted path needs a
// token in the org's secret store. That is stated as information, not as a warning — local
// mode is the same default posture for every provider (ADR 0070 §4, Review Notes 3 and 5).

import { useState } from "react";
import { createRepoConnection, startGithubInstall } from "../../api";
import ErrorState from "../../components/ErrorState";

type ExecutionMode = "local" | "hosted";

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

const LOCAL_OUTCOME =
  "Your own machine or CI clones and indexes the repository. The source code never leaves it — only the results are sent here. After connecting, we show you the one command to run.";

export function ConnectRepoForm({ orgId, onConnected }: { orgId: string; onConnected: () => void }) {
  const [provider, setProvider] = useState("github");
  const [mode, setMode] = useState<ExecutionMode>("local");
  const [remoteUrl, setRemoteUrl] = useState("");
  const [scanRoot, setScanRoot] = useState("src");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const isGithub = provider === "github";
  const hostedGithub = isGithub && mode === "hosted";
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
        execution_mode: hostedGithub ? "hosted" : "local",
        scan_root: scanRoot.trim() || "src",
      });
      setRemoteUrl("");
      onConnected();
      if (hostedGithub) {
        // The connection now exists without an id — if anything below fails or the admin
        // closes GitHub's tab, the table shows "install not finished" with a way to resume.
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
            onChange={() => {
              setProvider(p.key);
              if (p.key !== "github") setMode("local");
            }}
          />
          <span>{p.label}</span>
        </label>
      ))}

      {isGithub ? (
        <>
          <p style={{ margin: "12px 0 6px", fontWeight: 600 }}>Where should onboarding run?</p>
          <label className="cloud-scope">
            <input type="radio" name="repo-mode" checked={mode === "local"} disabled={busy} onChange={() => setMode("local")} />
            <span>
              On your own machine or CI <span className="hint" style={{ margin: 0 }}>— {LOCAL_OUTCOME}</span>
            </span>
          </label>
          <label className="cloud-scope">
            <input type="radio" name="repo-mode" checked={mode === "hosted"} disabled={busy} onChange={() => setMode("hosted")} />
            <span>
              Hosted, by installing the VyomGrid GitHub App{" "}
              <span className="hint" style={{ margin: 0 }}>
                — a VyomGrid worker clones and indexes for you. Nothing to run yourself.
              </span>
            </span>
          </label>
          {hostedGithub && (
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
          )}
        </>
      ) : (
        <>
          <p className="cloud-outcome">{LOCAL_OUTCOME}</p>
          <p className="hint">
            {current.label} has no app to install, so there is no one-click hosted option for it. Hosted onboarding
            for {current.label} needs a read-only access token stored in your org's own secret store under the name{" "}
            <code>{TOKEN_SECRET_NAME[provider]}</code> — we never hold it. This form connects the repository to run
            locally.
          </p>
        </>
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
          {busy ? (hostedGithub ? "Opening GitHub…" : "Connecting…") : hostedGithub ? "Connect and install GitHub App" : "Connect"}
        </button>
      </div>
      <div className="settings-row" style={{ marginTop: 6 }}>
        <label className="hint" style={{ margin: 0 }}>Where does your code live? (a folder inside the repository — leave as "src" if you're not sure)</label>
        <input
          className="input"
          type="text"
          placeholder="src"
          value={scanRoot}
          disabled={busy}
          onChange={(e) => setScanRoot(e.target.value)}
          style={{ maxWidth: 160 }}
        />
      </div>
    </div>
  );
}
