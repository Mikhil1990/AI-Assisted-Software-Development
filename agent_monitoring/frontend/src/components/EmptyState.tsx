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
    <div className="empty-state">
      <div className="empty-icon">{icon ?? <Inbox size={18} />}</div>
      {title && <div className="empty-title">{title}</div>}
      <div className="empty-message">{message}</div>
    </div>
  );
}
