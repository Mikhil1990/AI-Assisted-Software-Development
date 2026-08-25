import type { ReactNode } from "react";
import { ChevronsDown } from "lucide-react";

/** Brand mark: Lucide `ChevronsDown` — overlapping V strokes, closest public
 *  match to a geometric light-trail V (https://lucide.dev/icons/chevrons-down). */
export function BrandMark({ size = 15 }: { size?: number }) {
  return (
    <span className="brand-mark" aria-hidden>
      <ChevronsDown size={size} strokeWidth={2.4} />
    </span>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="skeleton-rows" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton" style={{ height: 38, opacity: 1 - i * 0.18 }} />
      ))}
    </div>
  );
}
