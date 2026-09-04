// The copy-to-clipboard affordances shared across the Connect-cloud steps.
//
// Split out of the former single-file components/ConnectCloud.tsx.

import { useState, type ReactNode } from "react";
import { CLOUD_NEVER_RUN_COPY } from "./copy";

export function CopyBlock({ text, filename }: { text: string; filename?: string }) {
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
export function RevealArtifact({ children }: { children: ReactNode }) {
  return (
    <details className="cloud-artifact-reveal">
      <summary>Show me exactly what this runs</summary>
      <p className="hint" style={{ marginTop: 8 }}>{CLOUD_NEVER_RUN_COPY}</p>
      {children}
    </details>
  );
}

// A one-shot copy field for the freshly-minted delegation link. The link is shown ONCE,
// at generation — the server never returns the token again (ADR 0082 §3: it is a
// capability, not a stored secret we can re-display). If the admin loses it, they revoke
// and re-issue; the grant's audience is never touched by either.
export function CopyLinkField({ link }: { link: string }) {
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

