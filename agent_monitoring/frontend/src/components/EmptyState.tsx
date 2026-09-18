import { Inbox } from "lucide-react";
import type { ReactNode } from "react";

export default function EmptyState({
  message,
  title,
  icon,
}: {
  message: string;
  title?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-1 px-6 py-10 text-center text-muted">
      <div className="mb-2 grid size-10 place-items-center rounded-lg border border-border bg-surface-sunken text-faint">{icon ?? <Inbox size={18} />}</div>
      {title && <div className="text-base font-semibold text-fg">{title}</div>}
      <div className="max-w-[380px] text-sm">{message}</div>
    </div>
  );
}
