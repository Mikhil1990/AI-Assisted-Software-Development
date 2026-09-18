import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A `<details>` disclosure — the browser owns `aria-expanded`.
 *
 *  `open` is typed as a plain boolean and every caller passes a LITERAL (or a value derived
 *  from the data, never the viewer). It must never depend on who is viewing — role, persona
 *  slot, org membership or permission. ADR 0018 and ADR 0037 want one shell that renders the
 *  same content, in the same default state, for every member of an org; a disclosure that
 *  starts open for an admin and closed for everyone else is exactly the per-role shell those
 *  decisions rule out. Whether a viewer may *act* is enforced on the server. */
export function Disclosure({
  summary,
  open = false,
  className,
  summaryClassName,
  children,
}: {
  summary: ReactNode;
  open?: boolean;
  className?: string;
  summaryClassName?: string;
  children: ReactNode;
}) {
  return (
    <details className={cn("group mt-4 rounded-md border border-border bg-surface", className)} open={open}>
      <summary
        className={cn(
          "cursor-pointer rounded-md px-5 py-3 text-xs font-semibold text-muted hover:text-fg group-open:rounded-b-none group-open:border-b group-open:border-border",
          summaryClassName,
        )}
      >
        {summary}
      </summary>
      {children}
    </details>
  );
}
