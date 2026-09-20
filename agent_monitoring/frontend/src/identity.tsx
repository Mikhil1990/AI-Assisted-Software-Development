import { createContext, useContext } from "react";
import type { Me } from "./types";

// `Me.org_id`/`role` are nullable on the wire (ADR 0091 — a waiting user with zero org
// memberships). Every consumer of this context lives under `OrgShell`, which never
// renders for a zero-org identity (App.tsx routes to the waiting screen first), so by
// the time a page reads `useIdentity()` the org fields are guaranteed resolved. This
// narrows the type for that guarantee rather than pushing a `| null` check onto every
// page that reads `.org_id`.
export type OrgIdentity = Me & { org_id: string; role: "admin" | "member" };

// Populated once, in App.tsx, after GET /api/me resolves (task 03 step 1 — "every page
// waits on the resolved identity before rendering"). Pages read the caller's own org via
// this context rather than trusting anything the client could pass in a query param —
// that hole is exactly what phase-d/01 task 02 closed server-side.
export const IdentityContext = createContext<OrgIdentity | null>(null);

// Lets a page replace the cached identity after it changes it (the Profile save), so the
// nav's account row updates without a reload. Provided next to IdentityContext in App.tsx.
export const SetIdentityContext = createContext<(me: Me) => void>(() => {});

export function useSetIdentity(): (me: Me) => void {
  return useContext(SetIdentityContext);
}

export function useIdentity(): OrgIdentity {
  const identity = useContext(IdentityContext);
  if (!identity) {
    throw new Error("useIdentity() called outside IdentityContext.Provider — identity isn't resolved yet");
  }
  return identity;
}
