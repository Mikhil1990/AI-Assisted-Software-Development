// The one panel and list-row shape every Settings page uses: a title, a summary line first
// (ADR 0162 principle 6), then the list, with at most one primary action in the header.
import type { ReactNode } from "react";

export function Panel({
  title,
  summary,
  action,
  children,
}: {
  title: string;
  summary?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-border bg-surface shadow-1" aria-label={title}>
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 pb-3 pt-4">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 className="m-0 text-md font-semibold leading-tight text-fg">{title}</h2>
          {summary ? <p className="m-0 text-sm text-muted">{summary}</p> : null}
        </div>
        {action}
      </header>
      <div className="flex flex-col gap-3 px-5 pb-4">{children}</div>
    </section>
  );
}

export function RowList({ children, label }: { children: ReactNode; label: string }) {
  return (
    <ul aria-label={label} className="m-0 flex list-none flex-col divide-y divide-border p-0">
      {children}
    </ul>
  );
}

export function Row({ children }: { children: ReactNode }) {
  return <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-2.5 first:pt-0 last:pb-0">{children}</li>;
}

export const NOTE = "m-0 text-xs text-muted";
