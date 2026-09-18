// Small Tailwind pieces the Connect-cloud files share. They replace the legacy
// `.cloud-*` / `.settings-row` / `.urgency-banner` classes and their inline styles.
import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

export const NOTE = "m-0 text-xs text-muted";
export const TEXT = "m-0 text-sm text-fg";
export const CODE_BLOCK =
  "m-0 overflow-x-auto whitespace-pre-wrap break-words rounded-sm border border-border bg-surface-sunken p-3 font-mono text-xs text-fg";

// A native <details>: the exact artifact and the provider's exact text stay one click away
// with no script involved (ADR 0082 §4, ADR 0081 §5).
export function Disclosure({
  summary,
  children,
  open,
  onToggle,
  className,
}: {
  summary: ReactNode;
  children: ReactNode;
  open?: boolean;
  onToggle?: (open: boolean) => void;
  className?: string;
}) {
  return (
    <details
      className={cn("group rounded-md border border-border bg-surface", className)}
      open={open}
      onToggle={onToggle ? (e) => onToggle((e.target as HTMLDetailsElement).open) : undefined}
    >
      <summary className="flex cursor-pointer list-none items-center gap-1.5 px-3 py-2 text-sm font-medium text-fg [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-4 shrink-0 text-muted transition-transform group-open:rotate-90" aria-hidden />
        {summary}
      </summary>
      <div className="flex flex-col gap-2 border-t border-border px-3 py-3">{children}</div>
    </details>
  );
}

// A soft band for a warning or an error. State is carried by the words inside it, never the
// colour alone (ADR 0145). Never collapsible — the over-privilege warning depends on that.
export function Callout({
  tone = "warning",
  children,
  className,
}: {
  tone?: "warning" | "danger" | "info";
  children: ReactNode;
  className?: string;
}) {
  const tones = {
    warning: "border-warning-border bg-warning-soft",
    danger: "border-danger-border bg-danger-soft",
    info: "border-info-border bg-info-soft",
  } as const;
  return (
    <div className={cn("flex flex-col gap-2 rounded-md border px-3 py-2 text-sm text-fg", tones[tone], className)}>
      {children}
    </div>
  );
}

export function Field({ label, htmlFor, children }: { label: ReactNode; htmlFor?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-sm font-medium text-fg" htmlFor={htmlFor}>
        {label}
      </label>
      {children}
    </div>
  );
}

// A check row / choice row: a native checkbox or radio with its words beside it.
export function Choice({ children }: { children: ReactNode }) {
  return <label className="flex cursor-pointer items-start gap-2 text-sm text-fg">{children}</label>;
}
