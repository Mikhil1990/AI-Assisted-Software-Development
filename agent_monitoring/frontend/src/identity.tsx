import { createContext, useContext } from "react";
import type { Me } from "./types";

// Populated once, in App.tsx, after GET /api/me resolves (task 03 step 1 — "every page
// waits on the resolved identity before rendering"). Pages read the caller's own org via
// this context rather than trusting anything the client could pass in a query param —
// that hole is exactly what phase-d/01 task 02 closed server-side.
export const IdentityContext = createContext<Me | null>(null);

export function useIdentity(): Me {
  const identity = useContext(IdentityContext);
  if (!identity) {
    throw new Error("useIdentity() called outside IdentityContext.Provider — identity isn't resolved yet");
  }
  return identity;
}
