// ============================ unit R12 — Connect cloud ============================
// spec phase-b/30 tasks/05, then unit R14 (spec phase-b/32 `tasks/01`, ADR 0082). The
// panel where the product's central security claim is either made legible or lost: we
// hold NO customer credential (ADR 0078), the customer creates the trust in their own
// console, and disconnecting here revokes nothing.
//
// Everything below that looks like a design choice is a finding from a live run against
// a real third-party account — see docs/help/{aws-cloud-connect-field-record,
// gcp-cloud-connector-field-report,azure-cloud-connector-field-report}.md and the
// forward-looking docs/help/connector-experience-playbook.md.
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
import { BrandMark } from "../ui";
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

  return (
    <section className="card settings-section">
      <h2>Connect cloud</h2>
      <p className="hint">
        Read-only access to your own Azure, AWS or Google Cloud, granted by you, in your
        console, with no credential anywhere. This platform reads and proposes; it never
        applies a change to your cloud.
      </p>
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
    <div className="page" style={{ maxWidth: 720, margin: "0 auto", padding: "32px 16px" }}>
      <div className="settings-row" style={{ marginBottom: 16 }}>
        <BrandMark size={22} />
        <strong style={{ marginLeft: 8 }}>VyomGrid</strong>
      </div>
      <section className="card settings-section">
        <h2>Finish connecting {CLOUD_LABEL[cloud] ?? cloud}</h2>
        {dead ? (
          <p className="hint">
            This connection link is no longer valid — it may have expired or been revoked.
            Ask the person who sent it to you to generate a new one. There is nothing else
            to do on this page.
          </p>
        ) : error ? (
          <ErrorState error={error} />
        ) : grant === null ? (
          <Loading />
        ) : (
          <>
            <p className="hint">
              Someone at this organization asked you to finish connecting their{" "}
              {CLOUD_LABEL[cloud] ?? cloud} account, because you hold the access to do it.
              You are only seeing this one connection — nothing else about their
              organization is reachable from this link, and it expires.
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
