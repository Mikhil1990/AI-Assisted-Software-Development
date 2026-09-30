// ============================ unit R12 — Connect cloud ============================
// spec phase-b/30 tasks/05, then unit R14 (spec phase-b/32 `tasks/01`, ADR 0082). The
// panel where the product's central security claim is either made legible or lost: we
// hold NO customer credential (ADR 0078), the customer creates the trust in their own
// console, and disconnecting here revokes nothing.
//
// Everything below that looks like a design choice is a finding from a live run against
// a real third-party account — see docs/archive/help/{aws-cloud-connect-field-record,
// gcp-cloud-connector-field-report,azure-cloud-connector-field-report}.md and the
// forward-looking docs/roadmap/connector-experience-playbook.md.
//
// Unit R14 moved this flow out of Settings.tsx into its own file (it had grown past
// 2,100 lines) and added, without smoothing the three clouds into one shape (ADR 0082
// §6): a pre-flight readiness declaration stored on the grant; outcome-first copy with
// the playbook §5 answers one click away; an always-present "show me exactly what this
// runs" control; and the GCP one-paste-box parse (VD10). The asymmetries in playbook §4
// are load-bearing — a shared three-column component violates the first three of them.

// What the customer must delete in their OWN console. Deleting our row revokes nothing
// (VD7), and this text is a UI obligation, not just an API one: an admin who is told
// "disconnected" while a live trust relationship keeps standing has been misinformed by
//
// This panel was one 1,932-line file until it was split into this folder. The split is
// layout only: the module specifier `components/ConnectCloud` is unchanged, so
// pages/Settings.tsx's default import and App.tsx's lazy `m.DelegatedConnect` both still
// resolve here. The copy tables stay publicly re-exported below because they are the
// panel's contract with the field records, not private implementation.

import { useEffect, useState } from "react";
import {
  ApiError,
  fetchCloudGrant,
  fetchCloudGrants,
  fetchRuntimeConfig,
} from "../../api";
import ErrorState from "../ErrorState";
import Loading from "../Loading";
import { BrandMark } from "../ui/brand-mark";
import { useIdentity } from "../../identity";
import type {
  CloudGrant,
  RuntimeConfig,
} from "../../types";
import { CloudGrantCard } from "./CloudGrantCard";
import { CLOUD_LABEL, CLOUD_ORDER } from "./copy";

// The copy tables were named exports of the old single file; keep them reachable from the
// same specifier so nothing outside this folder has to know it became a folder.
export {
  AWS_REGION_CHOICES,
  CLOUD_NEVER_RUN_COPY,
  CLOUD_OUTCOME_COPY,
  CLOUD_PREFLIGHT_CANNOT_VERIFY_COPY,
  CLOUD_PREFLIGHT_QUESTION,
  CLOUD_PROPAGATION_COPY,
  CLOUD_REVOCATION_STEP,
  CLOUD_UNVERIFIABLE_COPY,
  CLOUD_WHAT_STOPS_YOU_COPY,
} from "./copy";


export function ConnectCloudSection() {
  const identity = useIdentity();
  const isAdmin = identity.role === "admin";
  const [grants, setGrants] = useState<CloudGrant[] | null>(null);
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchCloudGrants(identity.org_id)
      .then((r) => !cancelled && setGrants(r.grants))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [identity.org_id, nonce]);

  useEffect(() => {
    let cancelled = false;
    fetchRuntimeConfig(identity.org_id)
      .then((c) => !cancelled && setConfig(c))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [identity.org_id]);

  const byCloud = new Map((grants ?? []).map((g) => [g.cloud, g]));

  const connected = (grants ?? []).filter((g) => g.status === "active").length;

  return (
    <section className="flex flex-col gap-4" aria-label="Connect cloud">
      <header className="flex flex-col gap-0.5">
        <h2 className="m-0 text-md font-semibold text-fg">Connect cloud</h2>
        <p className="m-0 text-sm text-muted">
          {grants === null ? "" : `${connected} of ${CLOUD_ORDER.length} connected · `}Read-only access to your own
          cloud, granted by you in your console with no credential anywhere. This platform reads and proposes; it
          never applies a change.
        </p>
      </header>
      {error ? <ErrorState error={error} /> : null}
      {grants === null && !error ? (
        <Loading />
      ) : (
        CLOUD_ORDER.map((cloud) => (
          <CloudGrantCard
            key={cloud}
            cloud={cloud}
            grant={byCloud.get(cloud)}
            orgId={identity.org_id}
            isAdmin={isAdmin}
            gcpProject={config?.secret_manager_project ?? null}
            onChanged={() => setNonce((n) => n + 1)}
          />
        ))
      )}
    </section>
  );
}

// ============ unit R14 (ADR 0082 §3) — the delegate's view of the cloud step ============
// Reached by a signed single-purpose link with no account. It is NOT part of the SPA's
// authenticated shell — App.tsx renders it *instead of* the shell when the URL carries a
// delegation token, before `fetchMe` runs, so a delegate never sees the sign-in screen.
// Every API call it makes carries the capability as a bearer token; the server enforces
// that the token can reach exactly this grant and nothing else.
export function DelegatedConnect({
  token,
  orgId,
  cloud,
}: {
  token: string;
  orgId: string;
  cloud: string;
}) {
  const [grant, setGrant] = useState<CloudGrant | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchCloudGrant(orgId, cloud, token)
      .then((g) => !cancelled && setGrant(g))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [orgId, cloud, token, nonce]);

  // A dead link — expired, revoked, tampered, or for a grant that no longer exists —
  // explains itself and offers nothing else: no login prompt, no signup, no org data
  // (ADR 0082 §3, tasks/02 Step 5).
  const dead =
    error instanceof ApiError && (error.status === 401 || error.status === 403 || error.status === 404);

  return (
    <div className="mx-auto flex max-w-[720px] flex-col gap-4 px-4 py-8">
      <div className="flex items-center gap-2">
        <BrandMark size={22} />
        <strong className="text-fg">VyomGrid</strong>
      </div>
      <section className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-5 shadow-1">
        <h2 className="m-0 text-lg font-semibold text-fg">Finish connecting {CLOUD_LABEL[cloud] ?? cloud}</h2>
        {dead ? (
          <p className="m-0 text-sm text-muted">
            This connection link is no longer valid — it may have expired or been revoked. Ask the person who sent it
            to you to generate a new one. There is nothing else to do on this page.
          </p>
        ) : error ? (
          <ErrorState error={error} />
        ) : grant === null ? (
          <Loading />
        ) : (
          <>
            <p className="m-0 text-sm text-muted">
              Someone at this organization asked you to finish connecting their {CLOUD_LABEL[cloud] ?? cloud} account,
              because you hold the access to do it. You only see this one connection, and the link expires.
            </p>
            <CloudGrantCard
              cloud={cloud}
              grant={grant}
              orgId={orgId}
              isAdmin={false}
              isDelegate
              capabilityToken={token}
              gcpProject={null}
              onChanged={() => setNonce((n) => n + 1)}
            />
          </>
        )}
      </section>
    </div>
  );
}

export default ConnectCloudSection;
