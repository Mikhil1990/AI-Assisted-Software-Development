import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { fetchBaseline, type BaselineSectionRow } from "../api";
import { WriteUp } from "./product/WriteUp";

// The standalone full write-up, kept at `/orgs/:orgId/repos/:repoId/vision-sections` so old
// links keep working (ADR 0164 §3). It renders the same `WriteUp` as Product's *Full
// write-up* tab, fetching its own rows because nothing above it already has them.
export default function VisionSections() {
  const { orgId, repoId } = useParams<{ orgId: string; repoId: string }>();
  const [rows, setRows] = useState<BaselineSectionRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    if (!orgId || !repoId) return;
    fetchBaseline(orgId, repoId)
      .then((r) => {
        setRows(r);
        setError(null);
      })
      .catch(setError);
  }, [orgId, repoId]);

  useEffect(load, [load]);

  if (!orgId || !repoId) return null;

  return (
    <div className="flex max-w-[1180px] flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <Link to={`/orgs/${orgId}/product?tab=writeup`} className="inline-flex items-center gap-1 text-sm">
          <ArrowLeft className="size-3.5" aria-hidden /> Product
        </Link>
        <h1 className="m-0 text-2xl font-semibold tracking-tight text-fg">Full write-up</h1>
      </div>
      <WriteUp orgId={orgId} repoId={repoId} rows={rows} error={error} onChanged={load} />
    </div>
  );
}
