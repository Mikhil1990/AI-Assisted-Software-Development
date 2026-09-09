import type { OrgMember } from "./types";

/**
 * A member as a person should read it: their name, else their email, else — only as a
 * last resort — the raw user id. Screens that skip this render an opaque id where a
 * name belongs ("assigned to a3f8-…"), which no amount of surrounding copy can fix.
 */
export function memberName(member: OrgMember | undefined, fallback: string): string {
  if (!member) return fallback;
  return member.display_name || member.email || member.user_id;
}

/** Index a member list by user id, for the lookup above. */
export function membersById(members: OrgMember[]): Map<string, OrgMember> {
  return new Map(members.map((m) => [m.user_id, m]));
}
