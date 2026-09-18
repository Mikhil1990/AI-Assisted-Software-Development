import * as AvatarPrimitive from "@radix-ui/react-avatar";
import { cn } from "@/lib/utils";

// Initials from a display name or email; falls back to "?" for an id-shaped string.
export function initials(name: string | null | undefined): string {
  if (!name) return "?";
  const base = name.includes("@") ? name.split("@")[0] : name;
  const parts = base.split(/[\s._-]+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts[1]?.[0] ?? "")).toUpperCase();
}

export function Avatar({ name, className }: { name: string | null | undefined; className?: string }) {
  return (
    <AvatarPrimitive.Root
      className={cn("inline-flex size-7 shrink-0 items-center justify-center overflow-hidden rounded-full bg-accent-soft", className)}
    >
      <AvatarPrimitive.Fallback className="text-xs font-semibold text-accent-fg">{initials(name)}</AvatarPrimitive.Fallback>
    </AvatarPrimitive.Root>
  );
}
