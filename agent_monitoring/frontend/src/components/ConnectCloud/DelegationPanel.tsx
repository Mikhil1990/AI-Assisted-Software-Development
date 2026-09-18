// The delegated-connect issue/revoke controls (unit R14, ADR 0082 §3).
//
// Split out of the former single-file components/ConnectCloud.tsx.

import { useState } from "react";
import {
  issueCloudDelegation,
  revokeCloudDelegation,
} from "../../api";
import ConfirmDialog from "../ConfirmDialog";
import ErrorState from "../ErrorState";
import { relativeTime } from "../../format";
import type {
  CloudGrant,
  CloudGrantDelegationIssued,
} from "../../types";
import { CopyLinkField } from "./CopyBlock";
import { CLOUD_LABEL } from "./copy";
import { Button } from "@/components/ui/button";
import { INPUT } from "../card-parts";
import { Disclosure, Field, NOTE, TEXT } from "./ui";

// unit R14 (ADR 0082 §3) — the wait state and the issue/revoke controls for the delegated
// cloud step. Admin-only (rendered under `canManage`). Everything it shows is derived from
// `grant.delegation` (VD1), so it is identical on every device the admin opens; the link
// itself is the one thing that is not stored and shows only right after issuing.
export function DelegationPanel({
  orgId,
  cloud,
  grant,
  busy,
  onChanged,
}: {
  orgId: string;
  cloud: string;
  grant: CloudGrant;
  busy: boolean;
  onChanged: () => void;
}) {
  const d = grant.delegation;
  const [recipient, setRecipient] = useState("");
  const [issued, setIssued] = useState<CloudGrantDelegationIssued | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [working, setWorking] = useState(false);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  // The pre-flight answer routes here — "no" / "I don't know" means the admin said they
  // cannot create the identity themselves. Open the panel by default in that case.
  const routed =
    grant.preflight_can_create_identity === "no" ||
    grant.preflight_can_create_identity === "unknown";

  async function issue() {
    setWorking(true);
    setError(null);
    try {
      setIssued(await issueCloudDelegation(orgId, cloud, recipient.trim()));
      setRecipient("");
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setWorking(false);
    }
  }

  async function revoke() {
    setWorking(true);
    setError(null);
    try {
      await revokeCloudDelegation(orgId, cloud);
      setIssued(null);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setWorking(false);
    }
  }

  const link = issued?.link ?? null;
  const issueForm = (
    <>
      <Field label="Who will finish this?" htmlFor={`delegate-${cloud}`}>
        <input
          id={`delegate-${cloud}`}
          className={INPUT}
          value={recipient}
          onChange={(e) => setRecipient(e.target.value)}
          placeholder="name or email — shown to you as the wait state, not sent anything"
        />
      </Field>
      <div>
        <Button
          variant="secondary"
          disabled={busy || working || recipient.trim().length === 0}
          onClick={issue}
        >
          {working ? "Generating…" : "Generate a connection link"}
        </Button>
      </div>
      {link && (
        <>
          <p className={NOTE}>
            Copy this now — it is shown only once. Send it to {issued?.delegation?.recipient} however you normally
            reach them.
          </p>
          <CopyLinkField link={link} />
        </>
      )}
    </>
  );

  return (
    <Disclosure
      open={routed && !d?.active}
      summary={
        <>
          Hand this step to whoever holds {CLOUD_LABEL[cloud]} access
          {routed && !d?.active ? " — recommended, from your readiness answer" : ""}
        </>
      }
    >
      <p className={NOTE}>
        A signed link that does exactly one thing: finish this {CLOUD_LABEL[cloud]} connection. It needs no
        account, it expires, and you can revoke it at any time. It cannot read anything else about your org or
        change what this grant may read, and every action through it is recorded against the link, not you. We do
        not send it: copy it and pass it on yourself.
      </p>
      {error ? <ErrorState error={error} /> : null}

      {d?.active ? (
        <div className="flex flex-col gap-2">
          <p className={TEXT}>
            <strong>Link sent to {d.recipient}.</strong> Issued {relativeTime(d.issued_at as string)}.{" "}
            {d.opened_at ? `Opened ${relativeTime(d.opened_at)}.` : "Not opened yet."} Expires{" "}
            {relativeTime(d.expires_at as string)}.
          </p>
          {link ? (
            <CopyLinkField link={link} />
          ) : (
            <p className={NOTE}>
              The link itself is shown only once, when it is generated. If you did not copy it, revoke this one and
              generate a new link.
            </p>
          )}
          <div>
            <Button variant="secondary" disabled={busy || working} onClick={() => setConfirmRevoke(true)}>
              Revoke link
            </Button>
          </div>
        </div>
      ) : d?.revoked_at ? (
        <>
          <p className={NOTE}>
            The previous link was revoked {relativeTime(d.revoked_at)}. Generate a new one if you still need to hand
            this step off.
          </p>
          {issueForm}
        </>
      ) : (
        issueForm
      )}

      <ConfirmDialog
        open={confirmRevoke}
        title="Revoke this connection link?"
        body={
          "Anyone holding the link will no longer be able to use it, effective immediately. " +
          "You can generate a new link afterwards — the connection and its audience are untouched."
        }
        confirmLabel="Revoke link"
        onCancel={() => setConfirmRevoke(false)}
        onConfirm={() => {
          setConfirmRevoke(false);
          revoke();
        }}
      />
    </Disclosure>
  );
}

