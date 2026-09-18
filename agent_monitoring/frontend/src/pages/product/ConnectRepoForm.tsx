// Connect a repo — units X1/R19 (ADRs 0127, 0128, 0149): every connection is hosted, so there
// is no choice of where onboarding runs. One form; each provider says what it needs BEFORE the
// admin commits. GitHub has an app install; GitLab / Azure DevOps / Bitbucket need a token in
// the org's own secret store instead. Lives on Product's Repositories view (ADR 0165).
import { useState } from "react";
import { createRepoConnection, startGithubInstall } from "../../api";
import ErrorState from "../../components/ErrorState";
import { INPUT, Reveal } from "../../components/card-parts";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";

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
      const repo = await createRepoConnection(orgId, { provider, remote_url: remoteUrl.trim() });
      setRemoteUrl("");
      onConnected();
      if (isGithub) {
        // The connection now exists without an installation — if anything below fails, the
        // row shows "install not finished" with a way to resume.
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
    <div className="flex flex-col gap-3">
      {error ? <ErrorState error={error} /> : null}

      <div role="radiogroup" aria-label="Where is the repository hosted?" className="flex flex-wrap gap-2">
        {PROVIDERS.map((p) => (
          <Button
            key={p.key}
            variant="secondary"
            size="sm"
            role="radio"
            aria-checked={provider === p.key}
            disabled={busy}
            onClick={() => setProvider(p.key)}
            className={provider === p.key ? "border-accent bg-accent-soft text-accent-fg" : undefined}
          >
            {p.label}
          </Button>
        ))}
      </div>

      {isGithub ? (
        <>
          <p className="m-0 text-sm text-muted">
            You will choose which repositories VyomGrid may read on GitHub. Read-only; remove it any time.
          </p>
          <Reveal label="Show me exactly what this grants">
            <ul className="m-0 flex list-disc flex-col gap-1.5 pl-5 text-sm text-muted">
              <li>
                <strong className="text-fg">Repository contents: read</strong> and{" "}
                <strong className="text-fg">metadata: read</strong> — on only the repositories you pick. No write
                access, no issues, no pull requests, no webhooks.
              </li>
              <li>
                We store the installation's number and nothing else. Each clone uses a token GitHub issues for about
                an hour, limited to that one repository, and never saved.
              </li>
              <li>
                GitHub shows two screens: <em>Install</em> (choose repositories) and <em>Authorize</em>. The
                authorization is used once, to check the installation is yours, then thrown away.
              </li>
              <li>
                To revoke: GitHub → Settings → Applications → Installed GitHub Apps → VyomGrid → Uninstall.
              </li>
            </ul>
          </Reveal>
        </>
      ) : (
        <p className="m-0 text-sm text-muted">
          {current.label} needs a read-only access token in your org's own secret store, named{" "}
          <code>{TOKEN_SECRET_NAME[provider]}</code>.
          <Tooltip content="We never hold the token; hosted onboarding reads it from your secret store when it clones.">
            <span className="ml-1 cursor-help text-faint" tabIndex={0}>
              (why?)
            </span>
          </Tooltip>
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label="Repository address"
          className={`${INPUT} min-w-[260px] flex-1`}
          type="text"
          placeholder={current.placeholder}
          value={remoteUrl}
          disabled={busy}
          onChange={(e) => setRemoteUrl(e.target.value)}
        />
        <Button disabled={busy || !remoteUrl.trim()} onClick={handleConnect}>
          {busy ? (isGithub ? "Opening GitHub…" : "Connecting…") : isGithub ? "Connect and install GitHub App" : "Connect"}
        </Button>
      </div>
    </div>
  );
}
