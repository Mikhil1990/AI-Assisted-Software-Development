// Product location (unit U1, ADR 0129): what the platform has learned about the product,
// which is org-scoped (one product per org, ADR 0077) — not filed under Settings, and not
// repeated per connected repo (VD3). Same for every member; no role or persona branch here.
//
// U1 moves existing panels and reads an existing route; it decides no stage model, no new
// API field, and no answer/confirm/sign-off control — those are U2 (VD1).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ensureOrgProductProfile,
  fetchProductBaseline,
  fetchRepoConnections,
  type BaselineSectionRow,
} from "../api";
import { ARC42_SECTION_LABEL } from "../copy";
import ErrorState from "../components/ErrorState";
import Loading from "../components/Loading";
import { PageHeader } from "../components/ui";
import { useIdentity } from "../identity";
import type { RepoConnection } from "../types";
import { BenchmarkPanel } from "./Settings/BenchmarkPanel";
import { ProductProfilePanel } from "./Settings/ProductProfilePanel";

// unit U1 (ADR 0129 VD3/VD6): the architecture description, read once for the whole
// product from `GET /products/{id}/baseline` — never per repo, never re-derived here.
function ArchitectureDescription({ productId }: { productId: string }) {
  const [rows, setRows] = useState<BaselineSectionRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    fetchProductBaseline(productId)
      .then((r) => {
        if (!cancelled) setRows(r);
      })
      .catch((e) => {
        if (!cancelled) setError(e);
      });
    return () => {
      cancelled = true;
    };
  }, [productId]);

  return (
    <section className="card">
      <h2>Architecture description</h2>
      {error ? (
        <ErrorState error={error} />
      ) : !rows ? (
        <Loading />
      ) : rows.length === 0 ? (
        <p className="hint">Not drafted yet — it's written the first time a repository is set up.</p>
      ) : (
        <ul className="onboarding-checklist">
          {rows.map((s) => (
            <li key={s.arc42_section}>
              {ARC42_SECTION_LABEL[s.arc42_section] ?? `Section ${s.arc42_section}`}
              <span className="hint" style={{ margin: "0 0 0 6px" }}>v{s.version}</span>{" "}
              <span className={`badge ${s.status === "ratified" ? "badge-succeeded" : "badge-queued"}`}>
                <span className="badge-dot" />
                {s.status === "ratified" ? "signed" : "draft"}
              </span>
              {s.status === "ratified" && s.ratified_against_version != null && (
                <span className="hint" style={{ margin: "0 0 0 6px" }}>
                  against v{s.ratified_against_version}
                </span>
              )}
              {s.has_stale_ratification && (
                <span
                  className="badge badge-failed"
                  style={{ margin: "0 0 0 6px" }}
                  title="This was signed off, and the section has changed since — the sign-off is out of date"
                >
                  <span className="badge-dot" />
                  ⚠ stale — signed against v{s.ratified_against_version ?? "?"}, now v{s.version}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// unit U1: one link per connected repo to the existing vision-sections route — unchanged
// route, unchanged behavior, only a new place to find it (VD3).
function ProductVisionLinks({ orgId, repos }: { orgId: string; repos: RepoConnection[] }) {
  return (
    <section className="card">
      <h2>Product vision</h2>
      {repos.length === 0 ? (
        <p className="hint">
          Connect a repo in <Link to={`/orgs/${orgId}/settings`}>Settings → Connected repos</Link> to see
          its product vision.
        </p>
      ) : (
        <ul className="onboarding-checklist">
          {repos.map((r) => (
            <li key={r.id}>
              <Link to={`/orgs/${orgId}/repos/${r.id}/vision-sections`}>
                Product vision — for a product you haven't built yet
              </Link>
              <span className="hint" style={{ margin: "0 0 0 6px" }}>{r.remote_url}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function Product() {
  const identity = useIdentity();
  const orgId = identity.org_id;
  const [productId, setProductId] = useState<string | null>(null);
  const [repos, setRepos] = useState<RepoConnection[]>([]);

  useEffect(() => {
    let cancelled = false;
    ensureOrgProductProfile(orgId)
      .then((p) => {
        if (!cancelled) setProductId(p.id);
      })
      .catch(() => undefined);
    fetchRepoConnections(orgId)
      .then((r) => {
        if (!cancelled) setRepos(r);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  return (
    <div>
      <PageHeader
        title="Product"
        description="What the platform has learned about your product, and what still needs a person."
      />

      <ProductProfilePanel orgId={orgId} />
      {productId ? <ArchitectureDescription productId={productId} /> : <Loading />}
      <BenchmarkPanel orgId={orgId} />
      <ProductVisionLinks orgId={orgId} repos={repos} />
    </div>
  );
}
