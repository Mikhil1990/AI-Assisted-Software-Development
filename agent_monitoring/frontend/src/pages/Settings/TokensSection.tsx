// API tokens: create, list, revoke. A created token is shown once and never again.
import { useEffect, useState } from "react";
import { createApiToken, fetchApiTokens, revokeApiToken } from "../../api";
import ErrorState from "../../components/ErrorState";
import Loading from "../../components/Loading";
import { INPUT } from "../../components/card-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { formatDateTime, relativeTime } from "../../format";
import type { ApiToken, MintedApiToken } from "../../types";
import { NOTE, Panel, Row, RowList } from "./parts";

// The one show-once display for a created secret, so there is a single convention for it.
export function MintedTokenReveal({ minted }: { minted: MintedApiToken }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(minted.token);
      setCopied(true);
    } catch {
      // Clipboard access can be denied — the plaintext stays visible to select by hand.
    }
  }

  return (
    <div className="flex flex-col gap-2 rounded-md border border-warning-border bg-warning-soft p-3" role="status">
      <p className="m-0 text-sm text-fg">
        <strong>{minted.name}</strong> created. Copy it now — <strong>you will not see this again</strong>.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <code className="min-w-0 flex-1 break-all rounded-sm bg-surface px-2 py-1 text-xs text-fg">{minted.token}</code>
        <Button size="sm" variant="secondary" onClick={handleCopy}>
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
    </div>
  );
}

export function TokensSection() {
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [minted, setMinted] = useState<MintedApiToken | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    fetchApiTokens()
      .then(setTokens)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function handleCreate() {
    if (!name.trim()) return;
    setBusy(true);
    setCreateError(null);
    try {
      const token = await createApiToken(name.trim());
      setMinted(token);
      setName("");
      load();
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(tokenId: string) {
    setBusy(true);
    try {
      await revokeApiToken(tokenId);
      if (minted?.id === tokenId) setMinted(null);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const active = tokens.filter((t) => !t.revoked_at).length;
  const summary = loading || error ? undefined : `${active} active ${active === 1 ? "token" : "tokens"}`;

  return (
    <Panel
      title="API tokens"
      summary={summary}
      action={
        <Tooltip content="Paste a token into the VS Code extension to sign it in. It acts like a signed-in browser session; revoking it takes effect on its next request.">
          <span className="cursor-help text-xs text-muted" tabIndex={0}>
            What is this?
          </span>
        </Tooltip>
      }
    >
      {error ? <ErrorState error={error} /> : null}
      {minted && <MintedTokenReveal key={minted.id} minted={minted} />}

      {loading ? (
        <Loading />
      ) : tokens.length === 0 ? (
        <p className={NOTE}>No tokens yet.</p>
      ) : (
        <RowList label="API tokens">
          {tokens.map((t) => (
            <Row key={t.id}>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-sm font-medium text-fg">{t.name}</span>
                <span className="text-xs text-muted">
                  <code>{t.prefix}…</code> · created {formatDateTime(t.created_at)} · last used{" "}
                  {t.last_used_at ? relativeTime(t.last_used_at) : "never"}
                </span>
              </div>
              <Badge tone={t.revoked_at ? "neutral" : "success"}>{t.revoked_at ? "Revoked" : "Active"}</Badge>
              {!t.revoked_at && (
                <Button size="sm" variant="danger" disabled={busy} onClick={() => handleRevoke(t.id)}>
                  Revoke
                </Button>
              )}
            </Row>
          ))}
        </RowList>
      )}

      <div className="flex flex-col gap-2 border-t border-border pt-3">
        {createError ? <ErrorState error={createError} /> : null}
        <div className="flex flex-wrap items-center gap-2">
          <input
            aria-label="Token name"
            className={`${INPUT} min-w-[240px] flex-1`}
            type="text"
            placeholder="e.g. laptop VS Code"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Button disabled={busy || !name.trim()} onClick={handleCreate}>
            {busy ? "Creating…" : "Create a token"}
          </Button>
        </div>
      </div>
    </Panel>
  );
}
