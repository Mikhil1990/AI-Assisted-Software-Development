import * as React from "react";
import { cn } from "@/lib/utils";

// A native checkbox exposed as a switch (no extra dependency). The state is also a word —
// callers render "On"/"Off" beside it (ADR 0145: never colour alone).
export const Switch = React.forwardRef<HTMLInputElement, Omit<React.InputHTMLAttributes<HTMLInputElement>, "type">>(
  ({ className, ...props }, ref) => (
    <span className={cn("relative inline-flex h-5 w-9 shrink-0 items-center", className)}>
      <input
        ref={ref}
        type="checkbox"
        role="switch"
        className="peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        {...props}
      />
      <span
        aria-hidden
        className="absolute inset-0 rounded-pill border border-border-strong bg-surface-sunken transition-colors peer-checked:border-transparent peer-checked:bg-accent peer-disabled:opacity-50 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent"
      />
      <span
        aria-hidden
        className="pointer-events-none absolute left-0.5 size-4 rounded-pill bg-surface shadow-1 transition-transform peer-checked:translate-x-4"
      />
    </span>
  ),
);
Switch.displayName = "Switch";
