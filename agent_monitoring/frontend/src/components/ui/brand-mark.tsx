import { ChevronsDown } from "lucide-react";
import { cn } from "@/lib/utils";

/** Brand mark: Lucide `ChevronsDown` — overlapping V strokes, closest public
 *  match to a geometric light-trail V (https://lucide.dev/icons/chevrons-down). */
export function BrandMark({ size = 15, className }: { size?: number; className?: string }) {
  return (
    <span
      className={cn(
        "grid size-[26px] shrink-0 place-items-center rounded-[7px] border border-[var(--brand-mark-border)] bg-[image:var(--brand-mark-bg)] text-[var(--brand-mark-fg)] shadow-[var(--brand-mark-glow)]",
        className,
      )}
      aria-hidden
    >
      <ChevronsDown size={size} strokeWidth={2.4} />
    </span>
  );
}
