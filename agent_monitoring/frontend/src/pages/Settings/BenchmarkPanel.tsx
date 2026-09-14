// The callback-counter / drift benchmark panel (unit D8, ADR 0094 §5, spec phase-d/17
// tasks/09). Read-only: the two signals side by side and the pending count, no
// configuration, no target, no traffic-light — the benchmark gates nothing.
import { useEffect, useState } from "react";
import { ensureOrgProductProfile, fetchProductBenchmark } from "../../api";
import type { ProductBenchmark } from "../../types";

export function BenchmarkPanel({ orgId }: { orgId: string }) {
  const [benchmark, setBenchmark] = useState<ProductBenchmark | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await ensureOrgProductProfile(orgId);
        const data = await fetchProductBenchmark(profile.id);
        if (!cancelled) setBenchmark(data);
      } catch (e) {
        if (!cancelled) setError(e);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [orgId]);

  if (error) return null; // best-effort — a benchmark read failing must not break Product
  if (!benchmark) return null;
  // VD6: hidden until a feature has closed — meaningless before then.
  if (benchmark.per_feature.length === 0) return null;

  const pending = benchmark.per_feature.filter((f) => f.human_classification === "pending").length;

  return (
    <section className="card">
      <h2>Rework tracker</h2>
      <p className="hint">how often finished features came back with questions</p>
      <p className="hint">{benchmark.window} — computed fresh on every load, never cached.</p>
      <div className="benchmark-signals">
        <div>
          <strong>{benchmark.callbacks}</strong>
          <span className="hint"> callbacks</span>
        </div>
        <div>
          <strong>{benchmark.unknown_consumer_callbacks}</strong>
          <span className="hint"> caused by an unknown consumer</span>
        </div>
        <div>
          <strong>{pending}</strong>
          <span className="hint"> drift questions pending</span>
        </div>
      </div>
      <table className="table">
        <thead>
          <tr>
            <th>Feature</th>
            <th>Callbacks</th>
            <th>Unknown-caused</th>
            <th>Drift</th>
            <th>Reading</th>
          </tr>
        </thead>
        <tbody>
          {benchmark.per_feature.map((f) => (
            <tr key={f.dossier_id}>
              <td>{f.dossier_id}</td>
              <td>{f.callbacks}</td>
              <td>{f.unknown_consumer_callbacks}</td>
              <td>
                {f.unpredicted}/{f.unreached} unpredicted/unreached · {f.human_classification}
              </td>
              <td>{f.joint_reading}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
