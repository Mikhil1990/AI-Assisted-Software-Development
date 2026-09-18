import * as React from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";

// A tooltip holds the explanation a card no longer spells out (ADR 0162 principle 4).
// Never put the only copy of something a person must know to act in one — it is
// unreachable on touch screens.
export function Tooltip({
  content,
  children,
  side = "top",
}: {
  content: React.ReactNode;
  children: React.ReactElement;
  side?: "top" | "right" | "bottom" | "left";
}) {
  return (
    // Each tooltip carries its own provider (as current shadcn does), so any tree —
    // the app, a test render, the visual story — can use one without a wrapper.
    <TooltipPrimitive.Provider delayDuration={250}>
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={6}
          className="z-[120] max-w-72 rounded-sm bg-fg px-2.5 py-1.5 text-xs leading-normal text-bg shadow-2"
        >
          {content}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}
