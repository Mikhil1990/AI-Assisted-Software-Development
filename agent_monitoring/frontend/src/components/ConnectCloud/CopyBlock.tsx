// The copy-to-clipboard affordances shared across the Connect-cloud steps. Copy-only: the
// platform never runs a customer command (ADR 0057).
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { INPUT } from "../card-parts";
import { CLOUD_NEVER_RUN_COPY } from "./copy";
import { CODE_BLOCK, Disclosure, NOTE } from "./ui";

export function CopyBlock({ text, filename }: { text: string; filename?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex flex-col gap-2">
      <pre className={CODE_BLOCK}>{text}</pre>
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="secondary"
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
        </Button>
        {filename && (
          <Button
            size="sm"
            variant="secondary"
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
          </Button>
        )}
      </div>
    </div>
  );
}

// ADR 0082 §4 / Step 4: plain language is the default, and the exact artifact — the
// CloudFormation JSON, the `gcloud` / Terraform text, the `az` block — is always one click
// away, never hidden, never removed. It defaults closed so the outcome leads.
export function RevealArtifact({ children }: { children: ReactNode }) {
  return (
    <Disclosure summary="Show me exactly what this runs">
      <p className={NOTE}>{CLOUD_NEVER_RUN_COPY}</p>
      {children}
    </Disclosure>
  );
}

// A one-shot copy field for the freshly created delegation link. It is shown ONCE, at
// generation — the server never returns the token again (ADR 0082 §3).
export function CopyLinkField({ link }: { link: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex items-center gap-2">
      <input
        aria-label="Connection link"
        className={`${INPUT} min-w-0 flex-1`}
        readOnly
        value={link}
        onFocus={(e) => e.currentTarget.select()}
      />
      <Button
        size="sm"
        variant="secondary"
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
      </Button>
    </div>
  );
}
